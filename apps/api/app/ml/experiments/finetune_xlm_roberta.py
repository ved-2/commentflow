"""Optional XLM-R fine-tuning on the fixed CommentFlow dataset split."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

try:
    from .classical_models import (
        DEFAULT_DATASET,
        DEFAULT_OUTPUT,
        INTENTS,
        SEED,
        create_or_load_splits,
        read_dataset,
    )
except ImportError:
    from classical_models import (
        DEFAULT_DATASET,
        DEFAULT_OUTPUT,
        INTENTS,
        SEED,
        create_or_load_splits,
        read_dataset,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_DATASET)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT / "xlm_roberta",
    )
    parser.add_argument("--model", default="FacebookAI/xlm-roberta-base")
    parser.add_argument("--epochs", type=float, default=5.0)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--cpu", action="store_true")
    args = parser.parse_args()

    try:
        import numpy as np
        import torch
        from sklearn.metrics import accuracy_score, f1_score
        from transformers import (
            AutoModelForSequenceClassification,
            AutoTokenizer,
            EarlyStoppingCallback,
            Trainer,
            TrainingArguments,
        )
    except ImportError as exc:
        raise SystemExit(
            "XLM-R fine-tuning requires transformers, torch, numpy, and "
            f"scikit-learn: {exc}"
        ) from exc

    rows = read_dataset(args.input)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    splits = create_or_load_splits(
        rows,
        DEFAULT_OUTPUT / "splits.json",
        args.seed,
    )
    rows_by_id = {row["comment_id"]: row for row in rows}
    train_rows = [rows_by_id[item] for item in splits["train"]]
    validation_rows = [rows_by_id[item] for item in splits["validation"]]
    test_rows = [rows_by_id[item] for item in splits["test"]]
    label_to_id = {label: index for index, label in enumerate(INTENTS)}
    tokenizer = AutoTokenizer.from_pretrained(args.model)

    class CommentDataset(torch.utils.data.Dataset):
        def __init__(self, dataset_rows):
            self.rows = dataset_rows

        def __len__(self):
            return len(self.rows)

        def __getitem__(self, index):
            row = self.rows[index]
            encoded = tokenizer(
                row["comment_text"],
                truncation=True,
                max_length=256,
            )
            encoded["labels"] = label_to_id[row["intent"]]
            return encoded

    train_dataset = CommentDataset(train_rows)
    validation_dataset = CommentDataset(validation_rows)
    test_dataset = CommentDataset(test_rows)
    model = AutoModelForSequenceClassification.from_pretrained(
        args.model,
        num_labels=len(INTENTS),
        id2label={index: label for label, index in label_to_id.items()},
        label2id=label_to_id,
    )

    def compute_metrics(eval_prediction):
        predictions, labels = eval_prediction
        predicted = np.argmax(predictions, axis=-1)
        return {
            "accuracy": accuracy_score(labels, predicted),
            "macro_f1": f1_score(
                labels,
                predicted,
                average="macro",
                zero_division=0,
            ),
        }

    training_args = TrainingArguments(
        output_dir=str(args.output_dir / "checkpoints"),
        eval_strategy="epoch",
        save_strategy="epoch",
        logging_strategy="epoch",
        learning_rate=2e-5,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        num_train_epochs=args.epochs,
        weight_decay=0.01,
        load_best_model_at_end=True,
        metric_for_best_model="macro_f1",
        greater_is_better=True,
        seed=args.seed,
        data_seed=args.seed,
        report_to="none",
        use_cpu=args.cpu or not torch.cuda.is_available(),
    )
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=validation_dataset,
        processing_class=tokenizer,
        compute_metrics=compute_metrics,
        callbacks=[EarlyStoppingCallback(early_stopping_patience=2)],
    )
    trainer.train()
    validation_metrics = trainer.evaluate(validation_dataset)
    test_metrics = trainer.evaluate(test_dataset, metric_key_prefix="test")
    trainer.save_model(str(args.output_dir / "best_model"))
    tokenizer.save_pretrained(str(args.output_dir / "best_model"))
    (args.output_dir / "metrics.json").write_text(
        json.dumps(
            {
                "model": args.model,
                "seed": args.seed,
                "validation": validation_metrics,
                "test": test_metrics,
                "test_was_used_for_model_selection": False,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(json.dumps(test_metrics, indent=2))


if __name__ == "__main__":
    main()

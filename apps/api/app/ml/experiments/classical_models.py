"""Reproducible classical intent-classification experiments.

The original CSV is read-only. This module creates fixed splits, tunes models
on train data only, selects on validation macro F1, and evaluates the winner
on the untouched test split once.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.feature_selection import SelectKBest, chi2
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import LinearSVC

INTENTS = (
    "question",
    "resource_request",
    "appreciation",
    "feedback",
    "spam",
    "other",
)
LANGUAGES = ("English", "Hindi", "Hinglish")
SEED = 20261227

ML_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = ML_DIR / "datasets" / "youtube_comments_500_dataset.csv"
DEFAULT_OUTPUT = ML_DIR / "outputs" / "classical"


def read_dataset(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    required = {"comment_id", "comment_text", "intent", "language"}
    missing = required - set(rows[0] if rows else [])
    if missing:
        raise ValueError(f"Missing dataset columns: {sorted(missing)}")
    if not rows:
        raise ValueError("Dataset is empty.")
    for row in rows:
        if row["intent"] not in INTENTS:
            raise ValueError(f"Unsupported intent: {row['intent']}")
        if not row["comment_id"]:
            raise ValueError("Dataset contains an empty comment_id.")
    return rows


def normalize_for_grouping(value: str) -> str:
    return " ".join(value.casefold().split())


def _stratified_group_split(
    rows: list[dict[str, str]],
    seed: int,
) -> dict[str, list[str]]:
    """Split normalized-text groups so no group can cross a split."""
    groups: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        groups[normalize_for_grouping(row["comment_text"])].append(row)

    conflicting = {
        key
        for key, group in groups.items()
        if len({row["intent"] for row in group}) > 1
    }
    if conflicting:
        raise ValueError(
            "Cannot create a stratified split: normalized duplicate groups "
            f"have conflicting labels ({len(conflicting)} groups)."
        )

    group_rows = [
        {
            "group_key": key,
            "intent": group[0]["intent"],
            "ids": [row["comment_id"] for row in group],
        }
        for key, group in groups.items()
    ]
    labels = [group["intent"] for group in group_rows]
    train_groups, test_groups = train_test_split(
        group_rows,
        test_size=0.15,
        random_state=seed,
        stratify=labels,
    )
    train_labels = [group["intent"] for group in train_groups]
    train_groups, validation_groups = train_test_split(
        train_groups,
        test_size=0.15 / 0.85,
        random_state=seed,
        stratify=train_labels,
    )

    def ids(groups_to_use: list[dict[str, Any]]) -> list[str]:
        return [comment_id for group in groups_to_use for comment_id in group["ids"]]

    return {
        "train": ids(train_groups),
        "validation": ids(validation_groups),
        "test": ids(test_groups),
    }


def create_or_load_splits(
    rows: list[dict[str, str]],
    path: Path,
    seed: int = SEED,
) -> dict[str, list[str]]:
    if path.exists():
        splits = json.loads(path.read_text(encoding="utf-8"))
        split_ids = {key: value for key, value in splits["splits"].items()}
        known_ids = {row["comment_id"] for row in rows}
        if set().union(*split_ids.values()) != known_ids:
            raise ValueError("Saved split IDs do not match the current dataset.")
        if sum(len(value) for value in split_ids.values()) != len(known_ids):
            raise ValueError("Saved split IDs overlap.")
        return split_ids

    split_ids = _stratified_group_split(rows, seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "seed": seed,
                "strategy": "grouped normalized-text, stratified 70/15/15",
                "splits": split_ids,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return split_ids


def _make_features(kind: str) -> FeatureUnion | TfidfVectorizer:
    word = TfidfVectorizer(
        analyzer="word",
        ngram_range=(1, 2),
        token_pattern=r"(?u)\b\w+\b",
        sublinear_tf=True,
        min_df=1,
        strip_accents=None,
    )
    char = TfidfVectorizer(
        analyzer="char",
        ngram_range=(3, 5),
        sublinear_tf=True,
        min_df=1,
        strip_accents=None,
    )
    if kind == "word":
        return word
    if kind == "char":
        return char
    if kind == "word_char":
        return FeatureUnion([("word", word), ("char", char)])
    raise ValueError(f"Unknown feature kind: {kind}")


def _make_pipeline(model_kind: str, feature_kind: str) -> Pipeline:
    classifier = (
        LogisticRegression(
            max_iter=2000,
            solver="lbfgs",
            random_state=SEED,
        )
        if model_kind == "logistic_regression"
        else LinearSVC(random_state=SEED)
    )
    return Pipeline([
        ("features", _make_features(feature_kind)),
        ("classifier", classifier),
    ])


def _grid(model_kind: str, feature_kind: str) -> dict[str, list[Any]]:
    values = {
        "classifier__C": [0.25, 0.5, 1.0, 2.0, 4.0],
        "classifier__class_weight": [None, "balanced"],
    }
    if feature_kind == "word_char":
        values.update({
            "features__word__ngram_range": [(1, 1), (1, 2)],
            "features__char__ngram_range": [(3, 5), (3, 6)],
        })
    elif feature_kind == "word":
        values["features__ngram_range"] = [(1, 1), (1, 2)]
    else:
        values["features__ngram_range"] = [(3, 5), (3, 6)]
    return values


def _metrics(
    y_true: list[str],
    y_pred: list[str],
    labels: tuple[str, ...] = INTENTS,
) -> dict[str, Any]:
    report = classification_report(
        y_true,
        y_pred,
        labels=list(labels),
        output_dict=True,
        zero_division=0,
    )
    return {
        "accuracy": accuracy_score(y_true, y_pred),
        "macro_f1": f1_score(
            y_true,
            y_pred,
            labels=list(labels),
            average="macro",
            zero_division=0,
        ),
        "weighted_f1": f1_score(
            y_true,
            y_pred,
            labels=list(labels),
            average="weighted",
            zero_division=0,
        ),
        "classification_report": report,
        "confusion_matrix": confusion_matrix(
            y_true,
            y_pred,
            labels=list(labels),
        ).tolist(),
    }


def _language_metrics(
    rows: list[dict[str, str]],
    predictions: list[str],
) -> dict[str, Any]:
    by_language: dict[str, list[int]] = defaultdict(list)
    for index, row in enumerate(rows):
        by_language[row["language"]].append(index)
    output = {}
    for language, indexes in sorted(by_language.items()):
        y_true = [rows[index]["intent"] for index in indexes]
        y_pred = [predictions[index] for index in indexes]
        output[language] = {
            "total_comments": len(indexes),
            "accuracy": accuracy_score(y_true, y_pred),
            "macro_f1": f1_score(
                y_true,
                y_pred,
                labels=list(INTENTS),
                average="macro",
                zero_division=0,
            ),
        }
    return output


def _write_misclassified(
    path: Path,
    rows: list[dict[str, str]],
    predictions: list[str],
) -> None:
    fieldnames = [
        "comment_id",
        "comment_text",
        "language",
        "intent",
        "predicted_intent",
    ]
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for row, prediction in zip(rows, predictions):
            if row["intent"] != prediction:
                writer.writerow({
                    **{key: row[key] for key in fieldnames[:-1]},
                    "predicted_intent": prediction,
                })


def run_experiments(
    dataset_path: Path = DEFAULT_DATASET,
    output_dir: Path = DEFAULT_OUTPUT,
    seed: int = SEED,
) -> dict[str, Any]:
    rows = read_dataset(dataset_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    split_ids = create_or_load_splits(rows, output_dir / "splits.json", seed)
    rows_by_id = {row["comment_id"]: row for row in rows}

    def split_rows(name: str) -> list[dict[str, str]]:
        return [rows_by_id[comment_id] for comment_id in split_ids[name]]

    train_rows = split_rows("train")
    validation_rows = split_rows("validation")
    test_rows = split_rows("test")
    x_train = [row["comment_text"] for row in train_rows]
    y_train = [row["intent"] for row in train_rows]
    x_validation = [row["comment_text"] for row in validation_rows]
    y_validation = [row["intent"] for row in validation_rows]
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)

    results = []
    for model_kind in ("logistic_regression", "linear_svc"):
        for feature_kind in ("word", "char", "word_char"):
            name = f"{model_kind}_{feature_kind}"
            search = GridSearchCV(
                _make_pipeline(model_kind, feature_kind),
                _grid(model_kind, feature_kind),
                scoring="f1_macro",
                cv=cv,
                n_jobs=-1,
                refit=True,
            )
            search.fit(x_train, y_train)
            predictions = search.predict(x_validation).tolist()
            metrics = _metrics(y_validation, predictions)
            results.append({
                "name": name,
                "model": model_kind,
                "features": feature_kind,
                "best_params": search.best_params_,
                "cv_macro_f1": search.best_score_,
                "validation": metrics,
            })

    best = max(
        results,
        key=lambda result: (
            result["validation"]["macro_f1"],
            result["validation"]["accuracy"],
        ),
    )
    best_pipeline = _make_pipeline(best["model"], best["features"])
    best_pipeline.set_params(**best["best_params"])
    best_pipeline.fit(
        x_train + x_validation,
        y_train + y_validation,
    )
    test_predictions = best_pipeline.predict([
        row["comment_text"] for row in test_rows
    ]).tolist()
    test_metrics = _metrics(
        [row["intent"] for row in test_rows],
        test_predictions,
    )
    test_metrics["language_metrics"] = _language_metrics(
        test_rows,
        test_predictions,
    )

    joblib.dump(
        {
            "pipeline": best_pipeline,
            "intents": list(INTENTS),
            "model_name": best["name"],
            "seed": seed,
        },
        output_dir / "selected_model.joblib",
    )
    _write_misclassified(
        output_dir / "misclassified_comments.csv",
        test_rows,
        test_predictions,
    )

    split_distribution = {}
    for name in ("train", "validation", "test"):
        counts = defaultdict(int)
        for row in split_rows(name):
            counts[row["intent"]] += 1
        split_distribution[name] = dict(counts)

    report = {
        "dataset": str(dataset_path.resolve()),
        "seed": seed,
        "existing_zero_shot_baseline": {
            "model": "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli",
            "evaluation_scope": "all 500 rows; no held-out split was saved",
            "accuracy": 0.468,
            "macro_f1": 0.394242306012939,
            "comparable_to_final_test": False,
        },
        "split_sizes": {
            name: len(split_ids[name])
            for name in ("train", "validation", "test")
        },
        "split_class_distribution": split_distribution,
        "validation_experiments": results,
        "selected_model": best["name"],
        "selected_model_validation": best["validation"],
        "selected_model_test": test_metrics,
        "test_was_used_for_model_selection": False,
        "limitations": [
            "The dataset labels are not independently human-verified.",
            "The existing zero-shot baseline was evaluated on all 500 rows, "
            "so its score is not directly comparable to this held-out test score.",
            "Fine-tuning XLM-R was not run in this classical experiment.",
        ],
    }
    (output_dir / "experiment_report.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    report = run_experiments(args.input, args.output_dir, args.seed)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

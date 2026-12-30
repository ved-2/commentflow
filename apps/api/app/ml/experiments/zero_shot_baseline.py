
from pathlib import Path
import json

import pandas as pd
import torch
import matplotlib.pyplot as plt

from transformers import pipeline
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)

# --------------------------------------------------
# Paths and configuration
# --------------------------------------------------

ML_DIR = Path(__file__).resolve().parents[1]

DATASET_PATH = (
    ML_DIR / "datasets" / "youtube_comments_500_dataset.csv"
)

OUTPUT_DIR = ML_DIR / "outputs"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

MODEL_NAME = "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"

INTENTS = [
    "question",
    "resource_request",
    "appreciation",
    "feedback",
    "spam",
    "other",
]

# Descriptive labels help the zero-shot model
# understand the meaning of each category.
CANDIDATE_LABELS = [
    "a viewer asking a question about the video's topic or explanation",
    "a viewer requesting resources such as source code, notes, files, links, or downloads",
    "a viewer expressing praise, thanks, or appreciation",
    "a viewer giving feedback, criticism, or a suggestion about the video",
    "a viewer posting spam, promotions, scams, or irrelevant advertising",
    "a viewer making an unrelated statement that does not fit the other categories",
]

LABEL_TO_INTENT = dict(zip(CANDIDATE_LABELS, INTENTS))


def load_dataset():
    if not DATASET_PATH.exists():
        raise FileNotFoundError(
            f"Dataset not found: {DATASET_PATH}"
        )

    df = pd.read_csv(DATASET_PATH)

    required_columns = {
        "comment_id",
        "comment_text",
        "intent",
        "language",
    }

    missing = required_columns - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing dataset columns: {missing}"
        )

    if df[list(required_columns)].isnull().any().any():
        raise ValueError("Dataset contains missing values.")

    df["comment_text"] = df["comment_text"].astype(str).str.strip()
    df["intent"] = df["intent"].astype(str).str.strip().str.lower()

    invalid_labels = set(df["intent"]) - set(INTENTS)

    if invalid_labels:
        raise ValueError(
            f"Unexpected intent labels: {invalid_labels}"
        )

    return df



def load_model():
    import sys

    print("Python executable:", sys.executable)
    print("PyTorch version:", torch.__version__)
    print("PyTorch location:", torch.__file__)
    print("CUDA version:", torch.version.cuda)
    print("CUDA available:", torch.cuda.is_available())

    if not torch.cuda.is_available():
        raise RuntimeError(
            "CUDA is unavailable. Check the active Python environment."
        )

    print("GPU:", torch.cuda.get_device_name(0))

    classifier = pipeline(
        task="zero-shot-classification",
        model=MODEL_NAME,
        device=0,
    )

    return classifier



def classify_comments(classifier, df):
    comments = df["comment_text"].tolist()

    print(f"Classifying {len(comments)} comments...")

    results = classifier(
        comments,
        candidate_labels=CANDIDATE_LABELS,
        hypothesis_template="The intent of this comment is {}.",
        multi_label=False,
        batch_size=4,
    )

    predicted_intents = []
    confidence_scores = []
    top_predictions = []

    for result in results:
        best_label = result["labels"][0]

        predicted_intents.append(
            LABEL_TO_INTENT[best_label]
        )

        confidence_scores.append(
            float(result["scores"][0])
        )

        top_predictions.append(
            " | ".join(
                f"{LABEL_TO_INTENT[label]}: {score:.3f}"
                for label, score in zip(
                    result["labels"][:3],
                    result["scores"][:3],
                )
            )
        )

    output = df.copy()

    output["predicted_intent"] = predicted_intents
    output["model_score"] = confidence_scores
    output["top_3_predictions"] = top_predictions

    return output


def evaluate_predictions(df):
    y_true = df["intent"]
    y_pred = df["predicted_intent"]

    accuracy = accuracy_score(y_true, y_pred)

    macro_f1 = f1_score(
        y_true,
        y_pred,
        labels=INTENTS,
        average="macro",
        zero_division=0,
    )

    report = classification_report(
        y_true,
        y_pred,
        labels=INTENTS,
        target_names=INTENTS,
        output_dict=True,
        zero_division=0,
    )

    metrics = {
        "model": MODEL_NAME,
        "total_comments": len(df),
        "accuracy": accuracy,
        "macro_f1": macro_f1,
        "classification_report": report,
    }

    print("\n========== RESULTS ==========")
    print(f"Accuracy: {accuracy:.4f}")
    print(f"Macro F1: {macro_f1:.4f}")

    print(
        classification_report(
            y_true,
            y_pred,
            labels=INTENTS,
            target_names=INTENTS,
            zero_division=0,
        )
    )

    return metrics


def evaluate_by_language(df):
    language_metrics = {}

    for language, group in df.groupby("language"):
        language_metrics[language] = {
            "total_comments": len(group),
            "accuracy": accuracy_score(
                group["intent"],
                group["predicted_intent"],
            ),
            "macro_f1": f1_score(
                group["intent"],
                group["predicted_intent"],
                labels=INTENTS,
                average="macro",
                zero_division=0,
            ),
        }

    return language_metrics


def save_confusion_matrix(df):
    matrix = confusion_matrix(
        df["intent"],
        df["predicted_intent"],
        labels=INTENTS,
    )

    fig, ax = plt.subplots(figsize=(10, 8))

    image = ax.imshow(matrix)

    ax.set_xticks(range(len(INTENTS)))
    ax.set_yticks(range(len(INTENTS)))

    ax.set_xticklabels(INTENTS, rotation=35, ha="right")
    ax.set_yticklabels(INTENTS)

    ax.set_xlabel("Predicted intent")
    ax.set_ylabel("Actual intent")
    ax.set_title("CommentFlow - Zero-Shot Confusion Matrix")

    for i in range(len(INTENTS)):
        for j in range(len(INTENTS)):
            ax.text(j, i, matrix[i, j], ha="center", va="center")

    fig.colorbar(image, ax=ax)
    fig.tight_layout()

    fig.savefig(
        OUTPUT_DIR / "confusion_matrix.png",
        dpi=150,
    )

    plt.close(fig)


def main():
    df = load_dataset()

    print(f"Loaded {len(df)} comments.")

    classifier = load_model()

    predictions = classify_comments(classifier, df)

    metrics = evaluate_predictions(predictions)

    language_metrics = evaluate_by_language(predictions)

    predictions.to_csv(
        OUTPUT_DIR / "predictions.csv",
        index=False,
    )

    with open(
        OUTPUT_DIR / "metrics.json",
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(metrics, file, indent=4)

    with open(
        OUTPUT_DIR / "language_metrics.json",
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(language_metrics, file, indent=4)

    save_confusion_matrix(predictions)

    print("\nLanguage-wise results:")
    print(json.dumps(language_metrics, indent=4))

    print("\nExperiment completed!")
    print(f"Results saved in: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()

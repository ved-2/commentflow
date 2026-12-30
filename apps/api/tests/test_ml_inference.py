import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.ml.experiments.classical_models import (
    create_or_load_splits,
    normalize_for_grouping,
)
from app.ml.inference import IntentClassifier, IntentModelError, normalize_comment


class FakePipeline:
    classes_ = ["question", "feedback", "spam"]

    def predict(self, values):
        assert values == ["hello world"]
        return ["question"]

    def decision_function(self, values):
        assert values == ["hello world"]

        import numpy as np

        return np.array([[1.8, 0.4, -0.2]])


def test_reproducible_preprocessing_and_label_output():
    assert normalize_comment("  नमस्ते	भाई  ") == "नमस्ते भाई"
    assert normalize_for_grouping(" Great" + chr(10) + "Video ") == "great video"


def test_empty_and_unsupported_inference_input():
    with pytest.raises(ValueError):
        normalize_comment(123)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        IntentClassifier().predict("  ")


def test_model_loading_error_is_clear(tmp_path):
    classifier = IntentClassifier(tmp_path / "missing.joblib")
    with pytest.raises(IntentModelError, match="artifact not found"):
        classifier.predict("hello")


def test_split_ids_are_isolated_and_reused(tmp_path):
    rows = [
        {
            "comment_id": str(index),
            "comment_text": f"comment {index}",
            "intent": intent,
            "language": "English",
        }
        for index, intent in enumerate(
            ["question", "feedback", "spam", "other"] * 10
        )
    ]
    path = tmp_path / "splits.json"
    first = create_or_load_splits(rows, path, seed=7)
    second = create_or_load_splits(rows, path, seed=999)

    assert first == second
    assert set(first["train"]).isdisjoint(first["validation"])
    assert set(first["train"]).isdisjoint(first["test"])
    assert set(first["validation"]).isdisjoint(first["test"])
    assert set().union(*first.values()) == {row["comment_id"] for row in rows}
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["strategy"].startswith("grouped normalized-text")


def test_prediction_output_contract_with_fake_artifact(tmp_path):
    import joblib

    artifact_path = tmp_path / "model.joblib"

    joblib.dump(
        {
            "pipeline": FakePipeline(),
            "intents": ["question", "feedback", "spam"],
            "model_name": "test-model",
            "seed": 20261227,
        },
        artifact_path,
    )

    result = IntentClassifier(artifact_path).predict(
        " hello   world "
    )

    assert result["intent"] == "question"
    assert result["model_name"] == "test-model"
    assert result["decision_margin"] == pytest.approx(1.4)

    assert result["decision_scores"] == {
        "question": 1.8,
        "feedback": 0.4,
        "spam": -0.2,
    }

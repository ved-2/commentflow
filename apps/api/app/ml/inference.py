"""Lazy-loading inference for a trained CommentFlow intent model."""

from __future__ import annotations

from pathlib import Path
from typing import Any

DEFAULT_MODEL_PATH = (
    Path(__file__).resolve().parent
    / "outputs"
    / "classical"
    / "selected_model.joblib"
)


class IntentModelError(RuntimeError):
    """Raised when the trained intent model cannot be loaded or used."""


def normalize_comment(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("Comment text must be a string.")

    return " ".join(value.split())


class IntentClassifier:
    def __init__(self, model_path: Path = DEFAULT_MODEL_PATH):
        self.model_path = model_path
        self._artifact: dict[str, Any] | None = None

    def _load(self) -> dict[str, Any]:
        if self._artifact is not None:
            return self._artifact

        if not self.model_path.exists():
            raise IntentModelError(
                f"Intent model artifact not found: {self.model_path}"
            )

        try:
            import joblib

            artifact = joblib.load(self.model_path)
        except Exception as exc:
            raise IntentModelError(
                f"Could not load intent model: {exc}"
            ) from exc

        if (
            not isinstance(artifact, dict)
            or "pipeline" not in artifact
            or "intents" not in artifact
            or "model_name" not in artifact
        ):
            raise IntentModelError(
                "Intent model artifact has an invalid format."
            )

        self._artifact = artifact
        return artifact

    def predict(self, comment_text: str) -> dict[str, Any]:
        normalized = normalize_comment(comment_text)

        if not normalized:
            raise ValueError("Comment text cannot be empty.")

        artifact = self._load()
        pipeline = artifact["pipeline"]

        try:
            prediction = pipeline.predict([normalized])[0]
            raw_scores = pipeline.decision_function([normalized])

            classes = list(pipeline.classes_)

            # LinearSVC returns one decision score for binary
            # classification and one score per class otherwise.
            if len(classes) == 2 and getattr(raw_scores, "ndim", 0) == 2:
                scores = raw_scores[0].tolist()

                if len(scores) == 1:
                    binary_score = float(scores[0])
                    score_map = {
                        str(classes[0]): -binary_score,
                        str(classes[1]): binary_score,
                    }
                else:
                    score_map = {
                        str(label): float(score)
                        for label, score in zip(classes, scores)
                    }
            elif len(classes) == 2:
                binary_score = float(raw_scores[0])
                score_map = {
                    str(classes[0]): -binary_score,
                    str(classes[1]): binary_score,
                }
            else:
                scores = raw_scores[0].tolist()
                score_map = {
                    str(label): float(score)
                    for label, score in zip(classes, scores)
                }

            ranked_scores = sorted(
                score_map.values(),
                reverse=True,
            )

            decision_margin = (
                ranked_scores[0] - ranked_scores[1]
                if len(ranked_scores) >= 2
                else None
            )

        except Exception as exc:
            raise IntentModelError(
                f"Intent prediction failed: {exc}"
            ) from exc

        return {
            "intent": str(prediction),
            "model_name": artifact["model_name"],
            "decision_margin": decision_margin,
            "decision_scores": score_map,
        }
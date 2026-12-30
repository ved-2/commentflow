"""Application service for CommentFlow intent classification."""

from __future__ import annotations

from typing import Any

from app.ml.inference import IntentClassifier


class IntentClassificationService:
    def __init__(
        self,
        classifier: IntentClassifier | None = None,
        fallback_margin_threshold: float | None = None,
    ):
        self.classifier = classifier or IntentClassifier()
        self.fallback_margin_threshold = fallback_margin_threshold

    def classify(self, comment_text: str) -> dict[str, Any]:
        prediction = self.classifier.predict(comment_text)

        margin = prediction["decision_margin"]

        # Until we establish a threshold using validation data,
        # the service deliberately avoids guessing whether a
        # prediction is sufficiently confident.
        if self.fallback_margin_threshold is None:
            requires_ai_fallback = None
            routing_reason = "threshold_not_configured"

        elif margin is None:
            requires_ai_fallback = True
            routing_reason = "decision_margin_unavailable"

        elif margin < self.fallback_margin_threshold:
            requires_ai_fallback = True
            routing_reason = "low_decision_margin"

        else:
            requires_ai_fallback = False
            routing_reason = "ml_prediction_accepted"

        return {
            "intent": prediction["intent"],
            "model_name": prediction["model_name"],
            "decision_margin": margin,
            "decision_scores": prediction["decision_scores"],
            "requires_ai_fallback": requires_ai_fallback,
            "routing_reason": routing_reason,
        }
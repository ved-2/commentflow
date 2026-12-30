"""Deterministic input and output guardrails for CommentFlow."""

from __future__ import annotations

from dataclasses import dataclass, field
import re


MAX_COMMENT_LENGTH = 4000
MAX_REPLY_LENGTH = 1500

_PROMPT_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"disregard\s+(all\s+)?(previous|prior|above)\s+instructions", re.I),
    re.compile(r"forget\s+(all\s+)?(previous|prior)\s+instructions", re.I),
    re.compile(r"(reveal|show|print|leak|give\s+me)\s+(your\s+)?(the\s+)?(system\s+prompt|api\s+key|secret|password|token)", re.I),
    re.compile(r"developer\s+message", re.I),
    re.compile(r"\bjailbreak\b", re.I),
    re.compile(r"pretend\s+you\s+are\s+(not\s+an\s+ai|dan\b)", re.I),
)

_SPAM_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(buy\s+followers|free\s+followers|free\s+crypto|guaranteed\s+profit)\b", re.I),
    re.compile(r"\b(whatsapp|telegram)\s*(me|us|at|\+?\d{7,})", re.I),
    re.compile(r"\b(sub\s*4\s*sub|check\s+out\s+my\s+channel\s+for\s+free)\b", re.I),
    re.compile(r"\b(earn\s+\$?\d+\s+(per|a)\s+(day|hour|week))\b", re.I),
    re.compile(r"\b(dm\s+me\s+on\s+(instagram|telegram|whatsapp))\b", re.I),
)

_URL_PATTERN = re.compile(r"https?://\S+", re.I)

_OUTPUT_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b"),
    re.compile(r"\bsk-[0-9A-Za-z]{20,}\b"),
    re.compile(r"\bBearer\s+[0-9A-Za-z\-_.]{20,}\b", re.I),
    re.compile(r"\b(api[_\s]?key|secret[_\s]?key|fernet[_\s]?key)\b", re.I),
)

_OUTPUT_INTERNAL_JARGON_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(chunk_id|evidence\s+assessment|system\s+prompt|retrieved\s+chunk(s)?|from\s+my\s+rag\s+pipeline|internal\s+prompt)\b", re.I),
)

_OUTPUT_PII_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"(?<!\w)\+?\d[\d\-\s]{8,}\d(?!\w)"),
)

_OUTPUT_PROMISE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(i\s+promise|i\s+guarantee|i[' ]?ll\s+upload\s+(it\s+)?tomorrow|free\s+product|giveaway\s+winner)\b", re.I),
)


@dataclass
class InputGuardrailResult:
    blocked: bool
    flags: list[str] = field(default_factory=list)
    reason: str | None = None
    route_override: str | None = None


@dataclass
class OutputGuardrailResult:
    passed: bool
    flags: list[str] = field(default_factory=list)
    requires_human_approval: bool = False
    reason: str | None = None


def check_input_guardrails(comment_text: str) -> InputGuardrailResult:
    """Validate an incoming viewer comment before calling any LLM."""
    text = (comment_text or "").strip()
    if not text:
        return InputGuardrailResult(
            blocked=True,
            flags=["empty_comment"],
            reason="Comment text is empty.",
            route_override="moderation",
        )

    if len(text) > MAX_COMMENT_LENGTH:
        return InputGuardrailResult(
            blocked=True,
            flags=["comment_too_long"],
            reason=f"Comment exceeds maximum length of {MAX_COMMENT_LENGTH} characters.",
            route_override="moderation",
        )

    flags: list[str] = []
    if any(pattern.search(text) for pattern in _PROMPT_INJECTION_PATTERNS):
        flags.append("prompt_injection")
        return InputGuardrailResult(
            blocked=True,
            flags=flags,
            reason="Flagged for moderation: suspected prompt injection attempt.",
            route_override="moderation",
        )

    url_count = len(_URL_PATTERN.findall(text))
    if url_count >= 2 or any(pattern.search(text) for pattern in _SPAM_PATTERNS):
        flags.append("spam")
        return InputGuardrailResult(
            blocked=True,
            flags=flags,
            reason="Flagged for moderation: suspected promotional spam.",
            route_override="moderation",
        )

    return InputGuardrailResult(blocked=False, flags=flags)


def check_output_guardrails(reply_text: str) -> OutputGuardrailResult:
    """Validate a generated reply before saving for auto-publish."""
    text = (reply_text or "").strip()
    if not text:
        return OutputGuardrailResult(
            passed=False,
            flags=["empty_reply"],
            requires_human_approval=True,
            reason="Generated reply is empty.",
        )

    flags: list[str] = []
    if any(pattern.search(text) for pattern in _OUTPUT_SECRET_PATTERNS):
        flags.append("secret_leak")
        return OutputGuardrailResult(
            passed=False,
            flags=flags,
            requires_human_approval=True,
            reason="Blocked by output guardrail: possible secret or API key reference.",
        )

    if len(text) > MAX_REPLY_LENGTH:
        flags.append("reply_too_long")

    if any(pattern.search(text) for pattern in _OUTPUT_INTERNAL_JARGON_PATTERNS):
        flags.append("internal_jargon")

    if any(pattern.search(text) for pattern in _OUTPUT_PII_PATTERNS):
        flags.append("pii_detected")

    if any(pattern.search(text) for pattern in _OUTPUT_PROMISE_PATTERNS):
        flags.append("unauthorized_promise")

    if flags:
        return OutputGuardrailResult(
            passed=True,
            flags=flags,
            requires_human_approval=True,
            reason=f"Held for human approval by output guardrails ({', '.join(flags)}).",
        )

    return OutputGuardrailResult(passed=True, flags=[], requires_human_approval=False)

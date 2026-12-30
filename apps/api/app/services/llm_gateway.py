"""Lightweight multi-provider LLM Gateway with round-robin balancing & failover.

Supports multiple Gemini and Groq API keys so concurrent requests spread
across providers and automatically fail over on 503/429/transient errors.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import itertools
import logging
import threading

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"

_rr_lock = threading.Lock()
_rr_counter = itertools.count()


@dataclass(frozen=True)
class LLMTarget:
    provider: str  # "gemini" | "groq"
    api_key: str
    model: str


@dataclass(frozen=True)
class LLMResponse:
    text: str
    provider: str
    model: str


def _build_targets(gemini_model: str) -> tuple[list[LLMTarget], list[LLMTarget]]:
    """Return (primary_pool, fallback_pool) based on configured env vars."""
    settings = get_settings()
    primary: list[LLMTarget] = []
    fallback: list[LLMTarget] = []

    for key in (settings.GOOGLE_API_KEY, settings.GOOGLE_API_KEY_2):
        cleaned = (key or "").strip()
        if cleaned:
            primary.append(LLMTarget("gemini", cleaned, gemini_model))

    groq_keys = [
        (k or "").strip()
        for k in (settings.GROQ_API_KEY, settings.GROQ_API_KEY_2)
        if (k or "").strip()
    ]
    for key in groq_keys:
        primary.append(LLMTarget("groq", key, settings.GROQ_MODEL))
    for key in groq_keys:
        if settings.GROQ_FALLBACK_MODEL and settings.GROQ_FALLBACK_MODEL != settings.GROQ_MODEL:
            fallback.append(LLMTarget("groq", key, settings.GROQ_FALLBACK_MODEL))

    return primary, fallback


def _rotate(targets: list[LLMTarget]) -> list[LLMTarget]:
    """Rotate target order via round-robin so concurrent requests load-balance."""
    if len(targets) <= 1:
        return targets
    with _rr_lock:
        offset = next(_rr_counter) % len(targets)
    return targets[offset:] + targets[:offset]


async def _call_gemini(
    target: LLMTarget,
    prompt: str,
    *,
    temperature: float,
    json_mode: bool,
    client_factory=None,
) -> str:
    def _invoke() -> str:
        from google import genai
        from google.genai import types

        client = client_factory() if client_factory is not None else genai.Client(api_key=target.api_key)
        config_kwargs: dict = {"temperature": temperature}
        if json_mode:
            config_kwargs["response_mime_type"] = "application/json"
        response = client.models.generate_content(
            model=target.model,
            contents=prompt,
            config=types.GenerateContentConfig(**config_kwargs),
        )
        return getattr(response, "text", None) or ""

    return await asyncio.to_thread(_invoke)


async def _call_groq(
    target: LLMTarget,
    prompt: str,
    *,
    temperature: float,
    json_mode: bool,
) -> str:
    payload: dict = {
        "model": target.model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            GROQ_CHAT_URL,
            headers={
                "Authorization": f"Bearer {target.api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
        )
        response.raise_for_status()
        data = response.json()

    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("Groq returned no choices.")
    return (choices[0].get("message") or {}).get("content") or ""


async def generate_with_fallback(
    prompt: str,
    *,
    gemini_model: str,
    temperature: float = 0.2,
    json_mode: bool = True,
    gemini_client_factory=None,
) -> LLMResponse:
    """Round-robin across configured Gemini/Groq keys and fail over on errors."""
    primary, fallback = _build_targets(gemini_model)
    ordered = _rotate(primary) + fallback
    if not ordered:
        raise RuntimeError(
            "No LLM API keys configured. Set GOOGLE_API_KEY or GROQ_API_KEY."
        )

    last_error: Exception | None = None
    for idx, target in enumerate(ordered):
        try:
            if target.provider == "gemini":
                use_factory = (
                    gemini_client_factory
                    if gemini_client_factory is not None
                    and target.api_key == (get_settings().GOOGLE_API_KEY or "").strip()
                    else None
                )
                text = await _call_gemini(
                    target,
                    prompt,
                    temperature=temperature,
                    json_mode=json_mode,
                    client_factory=use_factory,
                )
            else:
                text = await _call_groq(
                    target, prompt, temperature=temperature, json_mode=json_mode
                )
            if not text.strip():
                raise RuntimeError(f"{target.provider}/{target.model} returned empty text.")
            if idx > 0:
                logger.info(
                    "LLM failover succeeded via %s/%s (attempt %d/%d)",
                    target.provider,
                    target.model,
                    idx + 1,
                    len(ordered),
                )
            return LLMResponse(text=text, provider=target.provider, model=target.model)
        except Exception as exc:
            last_error = exc
            logger.warning(
                "LLM target %s/%s failed (%d/%d): %s",
                target.provider,
                target.model,
                idx + 1,
                len(ordered),
                exc,
            )

    raise RuntimeError(f"All LLM providers failed. Last error: {last_error}") from last_error

"""Thin OpenAI client with graceful fallback when no key is configured.

We keep all LLM calls schema-validated via pydantic so downstream code can
trust the shape, regardless of whether the call hit the API or the local
deterministic fallback.
"""

from __future__ import annotations

import json
import os
from typing import Any, TypeVar

from pydantic import BaseModel

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover
    OpenAI = None  # type: ignore

T = TypeVar("T", bound=BaseModel)

_DEFAULT_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")


def llm_enabled() -> bool:
    """True iff we should attempt real OpenAI calls."""
    if os.environ.get("PIPELINE_USE_LLM", "1") == "0":
        return False
    if OpenAI is None:
        return False
    return bool(os.environ.get("OPENAI_API_KEY"))


def _client():
    if not llm_enabled():
        return None
    return OpenAI()


def chat_json(
    system: str,
    user: str,
    schema: type[T],
    *,
    model: str | None = None,
    temperature: float = 0.0,
    fallback: T | None = None,
) -> T:
    """Call the chat API forcing JSON output and validate against ``schema``.

    Returns ``fallback`` (must be provided) if the LLM is disabled or errors out.
    """
    client = _client()
    if client is None:
        if fallback is None:
            raise RuntimeError(
                "LLM disabled and no fallback supplied; either set OPENAI_API_KEY "
                "or pass a fallback value."
            )
        return fallback

    try:
        resp = client.chat.completions.create(
            model=model or _DEFAULT_MODEL,
            temperature=temperature,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        content = resp.choices[0].message.content or "{}"
        data = json.loads(content)
        return schema.model_validate(data)
    except Exception as e:  # pragma: no cover - network/runtime resilience
        print(f"[llm] call failed ({e}); using fallback")
        if fallback is None:
            raise
        return fallback


def chat_text(system: str, user: str, *, model: str | None = None,
              temperature: float = 0.2, fallback: str = "") -> str:
    client = _client()
    if client is None:
        return fallback
    try:
        resp = client.chat.completions.create(
            model=model or _DEFAULT_MODEL,
            temperature=temperature,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        return resp.choices[0].message.content or fallback
    except Exception as e:  # pragma: no cover
        print(f"[llm] text call failed ({e}); using fallback")
        return fallback


def safe_dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)

"""Root-cause analysis with free LLMs only.

Fallback chain: Groq (free tier, needs GROQ_API_KEY) -> Ollama (local, no
key, no cost) -> a fixed "review the logs manually" message. No paid API is
called. Leave GROQ_API_KEY empty to run fully locally.
"""

import json
import logging
from typing import Any, Literal

import httpx
from groq import Groq
from pydantic import BaseModel, ValidationError, field_validator

from core.config import settings
from services.redact import redact

groq_client = Groq(api_key=settings.GROQ_API_KEY or "unset", timeout=12, max_retries=0)

FALLBACK_ANALYSIS = {
    "root_cause": "LLM analysis failed.",
    "suggested_fix": "Review the logs manually.",
    "confidence": "low",
}


class LLMAnalysis(BaseModel):
    """The shape every provider's answer must have before we store it."""

    root_cause: str
    suggested_fix: str
    confidence: Literal["low", "medium", "high"]

    @field_validator("suggested_fix", mode="before")
    @classmethod
    def _join_steps(cls, value: Any) -> Any:
        """Models asked for a "step-by-step" fix often answer with a list of steps."""
        if isinstance(value, list) and value and all(isinstance(s, str) for s in value):
            if len(value) == 1:
                return value[0]
            return "\n".join(f"{i}. {step.strip()}" for i, step in enumerate(value, 1))
        return value


# Ollama (>= 0.5) accepts a JSON schema as `format` and constrains decoding to it.
ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "root_cause": {"type": "string"},
        "suggested_fix": {"type": "string"},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
    },
    "required": ["root_cause", "suggested_fix", "confidence"],
}


def _build_prompt(log_content: str, failure_tag: str) -> str:
    return f"""
    Analyze the following CI/CD pipeline failure log.
    The failure has been categorized as: {failure_tag}.
    
    Log snippet:
    {log_content}
    
    Provide a JSON response with the following format exactly:
    {{
        "root_cause": "A concise explanation of why the build failed.",
        "suggested_fix": "A step-by-step recommendation to fix the issue.",
        "confidence": "low | medium | high"
    }}
    """


def parse_analysis(text: str | None) -> dict | None:
    """Pull the JSON object out of an LLM reply and validate it.

    Returns None when the reply is missing, not JSON, or has the wrong shape.
    """
    if not text or "{" not in text or "}" not in text:
        return None
    try:
        data = json.loads(text[text.find("{"): text.rfind("}") + 1])
    except json.JSONDecodeError:
        return None
    if isinstance(data, dict) and isinstance(data.get("confidence"), str):
        data["confidence"] = data["confidence"].strip().lower()
    try:
        return LLMAnalysis.model_validate(data).model_dump()
    except ValidationError:
        return None


def analyze_error(log_content: str, failure_tag: str) -> dict:
    """Ask Groq, then a local Ollama model, for a root cause and fix.

    Secrets are masked before the log leaves the process. The result always
    has root_cause, suggested_fix, confidence and provider ("groq",
    "ollama", or "fallback" for the fixed message).
    """
    prompt = _build_prompt(redact(log_content), failure_tag)

    if settings.GROQ_API_KEY:
        try:
            response = groq_client.chat.completions.create(
                messages=[{"role": "user", "content": prompt}],
                model=settings.GROQ_MODEL,
                response_format={"type": "json_object"}
            )
            result = parse_analysis(response.choices[0].message.content)
            if result is not None:
                return {**result, "provider": "groq"}
            logging.warning("Groq returned an invalid analysis. Falling back to Ollama.")
        except Exception as e:  # noqa: BLE001 - any provider failure must fall through to the next one
            logging.warning("Groq API failed: %s status=%s code=%s", type(e).__name__,
                            getattr(e, "status_code", None), getattr(e, "code", None))
    return fallback_analyze_error(prompt)


def _ollama_chat(prompt: str) -> str:
    response = httpx.post(
        f"{settings.OLLAMA_URL.rstrip('/')}/api/chat",
        json={
            "model": settings.OLLAMA_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "format": ANALYSIS_SCHEMA,
            "stream": False,
        },
        timeout=httpx.Timeout(120.0, connect=5.0),
    )
    response.raise_for_status()
    return response.json()["message"]["content"]


def fallback_analyze_error(prompt: str) -> dict:
    """Local Ollama model, then the fixed message."""
    if settings.OLLAMA_URL:
        try:
            result = parse_analysis(_ollama_chat(prompt))
            if result is not None:
                return {**result, "provider": "ollama"}
            print("Ollama returned an invalid analysis.")
        except Exception as e:  # noqa: BLE001 - any provider failure must fall through to the next one
            print(f"Ollama also failed: {e}")
    return {**FALLBACK_ANALYSIS, "provider": "fallback"}

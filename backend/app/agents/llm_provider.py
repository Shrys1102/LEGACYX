"""Provider-independent LLM gateway with structured Pydantic validation, retries, and timeouts."""

from __future__ import annotations

import json
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Generic, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import Settings

logger = logging.getLogger("legacyx.llm")

TModel = TypeVar("TModel", bound=BaseModel)

_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


class LLMProviderError(RuntimeError):
    """Raised when an LLM call fails or returns invalid structured output."""


@dataclass(frozen=True)
class StructuredLLMResult(Generic[TModel]):
    """Validated structured response plus non-secret provider/token metadata."""

    parsed: TModel
    provider: str
    model: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


def _extract_json_object(raw_text: str) -> str:
    stripped = raw_text.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        return stripped
    match = _JSON_BLOCK_RE.search(stripped)
    if match:
        return match.group(1)
    first = stripped.find("{")
    last = stripped.rfind("}")
    if first != -1 and last > first:
        return stripped[first : last + 1]
    return stripped


class LLMProvider(ABC):
    """Provider-independent interface for structured LLM calls."""

    provider_name: str
    model_name: str

    @abstractmethod
    def is_available(self) -> bool:
        """Return True when credentials and model configuration are ready."""

    @abstractmethod
    def complete_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[TModel],
        timeout_seconds: int = 20,
        max_retries: int = 2,
    ) -> StructuredLLMResult[TModel]:
        """Execute a bounded, schema-validated completion."""


class NoOpLLMProvider(LLMProvider):
    """Fallback provider when LLM_PROVIDER=none or no API key is configured."""

    provider_name = "none"
    model_name = "none"

    def is_available(self) -> bool:
        return False

    def complete_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[TModel],
        timeout_seconds: int = 20,
        max_retries: int = 2,
    ) -> StructuredLLMResult[TModel]:
        raise LLMProviderError("No LLM provider is configured.")


class _BaseHttpLLMProvider(LLMProvider):
    """Shared retry + Pydantic validation loop over HTTP provider transports."""

    def __init__(self, *, provider_name: str, model_name: str, api_key: str, base_url: str) -> None:
        self.provider_name = provider_name
        self.model_name = model_name
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")

    def is_available(self) -> bool:
        return bool(self._api_key and self.model_name)

    @abstractmethod
    def _send_request(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_json: dict,
        timeout_seconds: int,
    ) -> tuple[str, int | None, int | None]:
        """Send raw HTTP request and return (text, prompt_tokens, completion_tokens)."""

    def complete_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[TModel],
        timeout_seconds: int = 20,
        max_retries: int = 2,
    ) -> StructuredLLMResult[TModel]:
        schema_json = response_model.model_json_schema()
        last_error: Exception | None = None

        for attempt in range(max_retries + 1):
            try:
                raw_text, prompt_tok, comp_tok = self._send_request(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    schema_json=schema_json,
                    timeout_seconds=timeout_seconds,
                )
                json_text = _extract_json_object(raw_text)
                parsed = response_model.model_validate_json(json_text)
                return StructuredLLMResult(
                    parsed=parsed,
                    provider=self.provider_name,
                    model=self.model_name,
                    prompt_tokens=prompt_tok,
                    completion_tokens=comp_tok,
                )
            except (httpx.HTTPError, ValidationError, json.JSONDecodeError, ValueError) as exc:
                last_error = exc
                logger.warning(
                    "LLM structured call failed (provider=%s, attempt=%d/%d): %s",
                    self.provider_name,
                    attempt + 1,
                    max_retries + 1,
                    exc.__class__.__name__,
                )

        raise LLMProviderError(
            f"LLM provider '{self.provider_name}' failed after {max_retries + 1} attempts: "
            f"{last_error.__class__.__name__ if last_error else 'UnknownError'}"
        )


class OpenAICompatibleLLMProvider(_BaseHttpLLMProvider):
    """Supports OpenAI and any OpenAI-compatible local/enterprise endpoint."""

    def _send_request(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_json: dict,
        timeout_seconds: int,
    ) -> tuple[str, int | None, int | None]:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model_name,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": f"{system_prompt}\nReturn ONLY valid JSON matching schema: {json.dumps(schema_json)}"},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=timeout_seconds) as client:
            resp = client.post(f"{self._base_url}/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return text, usage.get("prompt_tokens"), usage.get("completion_tokens")


class AnthropicLLMProvider(_BaseHttpLLMProvider):
    """Anthropic Messages API transport."""

    def _send_request(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_json: dict,
        timeout_seconds: int,
    ) -> tuple[str, int | None, int | None]:
        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model_name,
            "max_tokens": 800,
            "temperature": 0.1,
            "system": f"{system_prompt}\nRespond ONLY with JSON matching schema: {json.dumps(schema_json)}",
            "messages": [{"role": "user", "content": user_prompt}],
        }
        with httpx.Client(timeout=timeout_seconds) as client:
            resp = client.post(f"{self._base_url}/v1/messages", headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        text = "".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text")
        usage = data.get("usage", {})
        return text, usage.get("input_tokens"), usage.get("output_tokens")


class GeminiLLMProvider(_BaseHttpLLMProvider):
    """Google Gemini REST API transport."""

    def _send_request(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_json: dict,
        timeout_seconds: int,
    ) -> tuple[str, int | None, int | None]:
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._api_key,
        }
        payload = {
            "systemInstruction": {"parts": [{"text": f"{system_prompt}\nOutput JSON schema: {json.dumps(schema_json)}"}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        url = f"{self._base_url}/models/{self.model_name}:generateContent"
        with httpx.Client(timeout=timeout_seconds) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        usage = data.get("usageMetadata", {})
        return text, usage.get("promptTokenCount"), usage.get("candidatesTokenCount")


def build_llm_provider(settings: Settings) -> LLMProvider:
    """Instantiate configured LLMProvider without exposing API keys."""
    if not settings.is_llm_configured or settings.llm_api_key is None:
        return NoOpLLMProvider()

    api_key = settings.llm_api_key.get_secret_value()
    model = settings.llm_model or ""

    if settings.llm_provider in ("openai", "openai_compatible"):
        return OpenAICompatibleLLMProvider(
            provider_name=settings.llm_provider,
            model_name=model or "gpt-4o-mini",
            api_key=api_key,
            base_url=settings.llm_base_url or "https://api.openai.com/v1",
        )
    if settings.llm_provider == "anthropic":
        return AnthropicLLMProvider(
            provider_name="anthropic",
            model_name=model or "claude-3-5-sonnet-latest",
            api_key=api_key,
            base_url=settings.llm_base_url or "https://api.anthropic.com",
        )
    if settings.llm_provider == "gemini":
        return GeminiLLMProvider(
            provider_name="gemini",
            model_name=model or "gemini-2.0-flash",
            api_key=api_key,
            base_url=settings.llm_base_url or "https://generativelanguage.googleapis.com/v1beta",
        )
    return NoOpLLMProvider()

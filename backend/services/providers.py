"""Official API adapters for OpenAI, Anthropic Claude, and Ollama Local AI."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

import httpx


class ProviderError(Exception):
    """Raised when an AI provider call fails (network, auth, rate limit, or server error)."""

    def __init__(self, provider_key: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.provider_key = provider_key
        self.retryable = retryable


@dataclass
class ProviderResponse:
    text: str
    provider_key: str
    model_id: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    raw_json: dict[str, Any] | None = None


def estimate_tokens(text: str) -> int:
    """Fast local heuristic (~4 chars per token) for pre-flight budget estimation."""
    return max(1, (len(text) + 3) // 4)


class BaseProviderAdapter:
    provider_key: str = ""

    def check_health(self, base_url: str, api_key: str | None, timeout: int = 5) -> dict[str, Any]:
        raise NotImplementedError

    def generate(
        self,
        *,
        base_url: str,
        api_key: str | None,
        model_id: str,
        prompt: str,
        system_prompt: str = "",
        json_mode: bool = False,
        timeout: int = 60,
        max_retries: int = 2,
        context_limit: int = 4096,
    ) -> ProviderResponse:
        raise NotImplementedError


class OpenAIAdapter(BaseProviderAdapter):
    """Official OpenAI REST API adapter (no consumer ChatGPT scraping)."""

    provider_key = "openai"

    def check_health(self, base_url: str, api_key: str | None, timeout: int = 5) -> dict[str, Any]:
        if not api_key:
            return {"available": False, "status": "unconfigured", "detail": "OpenAI API key not configured."}
        url = f"{base_url.rstrip('/')}/models"
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.get(url, headers={"Authorization": f"Bearer {api_key}"})
                if resp.status_code == 200:
                    return {"available": True, "status": "healthy", "detail": "Connected to OpenAI API."}
                return {"available": False, "status": "auth_error", "detail": f"HTTP {resp.status_code}"}
        except httpx.RequestError as exc:
            return {"available": False, "status": "unreachable", "detail": str(exc)}

    def generate(
        self,
        *,
        base_url: str,
        api_key: str | None,
        model_id: str,
        prompt: str,
        system_prompt: str = "",
        json_mode: bool = False,
        timeout: int = 60,
        max_retries: int = 2,
        context_limit: int = 4096,
    ) -> ProviderResponse:
        if not api_key:
            raise ProviderError("openai", "OpenAI API key is not configured.", retryable=False)

        url = f"{base_url.rstrip('/')}/chat/completions"
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": model_id,
            "messages": messages,
            "max_tokens": min(1024, max(256, context_limit // 4)),
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        last_err: Exception | None = None
        for attempt in range(max_retries + 1):
            t0 = time.monotonic()
            try:
                with httpx.Client(timeout=timeout) as client:
                    resp = client.post(url, headers=headers, json=payload)
                latency_ms = int((time.monotonic() - t0) * 1000)

                if resp.status_code == 200:
                    data = resp.json()
                    content = data["choices"][0]["message"]["content"]
                    usage = data.get("usage", {})
                    return ProviderResponse(
                        text=content,
                        provider_key="openai",
                        model_id=model_id,
                        input_tokens=int(usage.get("prompt_tokens") or estimate_tokens(prompt + system_prompt)),
                        output_tokens=int(usage.get("completion_tokens") or estimate_tokens(content)),
                        latency_ms=latency_ms,
                        raw_json=data,
                    )
                if resp.status_code in (429, 500, 502, 503, 504) and attempt < max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise ProviderError("openai", f"OpenAI API error HTTP {resp.status_code}: {resp.text[:200]}", retryable=resp.status_code >= 500)
            except httpx.RequestError as exc:
                last_err = exc
                if attempt < max_retries:
                    time.sleep(0.4 * (attempt + 1))
                    continue
        raise ProviderError("openai", f"OpenAI network error: {last_err}", retryable=True)


class ClaudeAdapter(BaseProviderAdapter):
    """Official Anthropic Messages API adapter (disabled by default)."""

    provider_key = "claude"

    def check_health(self, base_url: str, api_key: str | None, timeout: int = 5) -> dict[str, Any]:
        if not api_key:
            return {"available": False, "status": "disabled", "detail": "Anthropic API key not configured."}
        url = f"{base_url.rstrip('/')}/models"
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.get(
                    url,
                    headers={
                        "x-api-key": api_key,
                        "anthropic-version": "2023-06-01",
                    },
                )
                if resp.status_code == 200:
                    return {"available": True, "status": "healthy", "detail": "Connected to Anthropic Claude API."}
                return {"available": False, "status": "auth_error", "detail": f"HTTP {resp.status_code}"}
        except httpx.RequestError as exc:
            return {"available": False, "status": "unreachable", "detail": str(exc)}

    def generate(
        self,
        *,
        base_url: str,
        api_key: str | None,
        model_id: str,
        prompt: str,
        system_prompt: str = "",
        json_mode: bool = False,
        timeout: int = 60,
        max_retries: int = 2,
        context_limit: int = 4096,
    ) -> ProviderResponse:
        if not api_key:
            raise ProviderError("claude", "Anthropic Claude API key is not configured.", retryable=False)

        url = f"{base_url.rstrip('/')}/messages"
        user_prompt = prompt + ("\n\nRespond strictly with valid JSON." if json_mode else "")
        payload: dict[str, Any] = {
            "model": model_id,
            "max_tokens": min(1024, max(256, context_limit // 4)),
            "messages": [{"role": "user", "content": user_prompt}],
        }
        if system_prompt:
            payload["system"] = system_prompt

        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

        last_err: Exception | None = None
        for attempt in range(max_retries + 1):
            t0 = time.monotonic()
            try:
                with httpx.Client(timeout=timeout) as client:
                    resp = client.post(url, headers=headers, json=payload)
                latency_ms = int((time.monotonic() - t0) * 1000)

                if resp.status_code == 200:
                    data = resp.json()
                    blocks = data.get("content", [])
                    text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
                    usage = data.get("usage", {})
                    return ProviderResponse(
                        text=text,
                        provider_key="claude",
                        model_id=model_id,
                        input_tokens=int(usage.get("input_tokens") or estimate_tokens(user_prompt + system_prompt)),
                        output_tokens=int(usage.get("output_tokens") or estimate_tokens(text)),
                        latency_ms=latency_ms,
                        raw_json=data,
                    )
                if resp.status_code in (429, 500, 502, 503, 529) and attempt < max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise ProviderError("claude", f"Claude API error HTTP {resp.status_code}: {resp.text[:200]}", retryable=resp.status_code >= 500)
            except httpx.RequestError as exc:
                last_err = exc
                if attempt < max_retries:
                    time.sleep(0.4 * (attempt + 1))
                    continue
        raise ProviderError("claude", f"Claude network error: {last_err}", retryable=True)


class OllamaAdapter(BaseProviderAdapter):
    """Official local Ollama REST API adapter (CPU-first, default offline provider)."""

    provider_key = "ollama"

    def check_health(self, base_url: str, api_key: str | None = None, timeout: int = 3) -> dict[str, Any]:
        url = f"{base_url.rstrip('/')}/api/tags"
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.get(url)
                if resp.status_code == 200:
                    models = [m.get("name") for m in resp.json().get("models", []) if m.get("name")]
                    return {
                        "available": True,
                        "status": "healthy",
                        "detail": f"Ollama running ({len(models)} model(s) installed).",
                        "installed_models": models,
                    }
                return {"available": False, "status": "error", "detail": f"HTTP {resp.status_code}"}
        except httpx.RequestError as exc:
            return {"available": False, "status": "offline", "detail": f"Ollama service not reachable: {exc}"}

    def generate(
        self,
        *,
        base_url: str,
        api_key: str | None,
        model_id: str,
        prompt: str,
        system_prompt: str = "",
        json_mode: bool = False,
        timeout: int = 90,
        max_retries: int = 1,
        context_limit: int = 4096,
    ) -> ProviderResponse:
        url = f"{base_url.rstrip('/')}/api/chat"
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": model_id,
            "messages": messages,
            "stream": False,
            "options": {
                "num_ctx": context_limit,
                "num_gpu": 0,  # CPU-first default for Ryzen 3 / GTX 750 Ti
            },
        }
        if json_mode:
            payload["format"] = "json"

        last_err: Exception | None = None
        for attempt in range(max_retries + 1):
            t0 = time.monotonic()
            try:
                with httpx.Client(timeout=timeout) as client:
                    resp = client.post(url, json=payload)
                latency_ms = int((time.monotonic() - t0) * 1000)
                if resp.status_code == 200:
                    data = resp.json()
                    content = data.get("message", {}).get("content", "")
                    return ProviderResponse(
                        text=content,
                        provider_key="ollama",
                        model_id=model_id,
                        input_tokens=int(data.get("prompt_eval_count") or estimate_tokens(prompt + system_prompt)),
                        output_tokens=int(data.get("eval_count") or estimate_tokens(content)),
                        latency_ms=latency_ms,
                        raw_json=data,
                    )
                raise ProviderError("ollama", f"Ollama error HTTP {resp.status_code}: {resp.text[:200]}", retryable=resp.status_code >= 500)
            except httpx.RequestError as exc:
                last_err = exc
                if attempt < max_retries:
                    time.sleep(0.3)
                    continue
        raise ProviderError("ollama", f"Ollama service unreachable: {last_err}", retryable=True)


ADAPTER_REGISTRY: dict[str, BaseProviderAdapter] = {
    "openai": OpenAIAdapter(),
    "claude": ClaudeAdapter(),
    "ollama": OllamaAdapter(),
}

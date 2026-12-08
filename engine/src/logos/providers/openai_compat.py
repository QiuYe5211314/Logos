from __future__ import annotations

import base64
import json
import mimetypes
import time
from pathlib import Path
from typing import Any

import httpx

from ..config import ProviderSettings
from .base import LLMResponse, Provider, ProviderError


class OpenAICompatProvider(Provider):
    def __init__(self, settings: ProviderSettings, *, client: httpx.Client | None = None) -> None:
        self.settings = settings
        key = settings.resolved_api_key()
        if not key:
            raise ProviderError(
                "API key mancante: imposta DEEPSEEK_API_KEY o ~/.config/logos/config.toml",
                code="E_PROVIDER_AUTH",
            )
        self._client = client or httpx.Client(
            timeout=httpx.Timeout(settings.timeout_s, connect=20.0),
            follow_redirects=False,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        )

    @property
    def endpoint(self) -> str:
        base = self.settings.base_url.rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        return f"{base}/chat/completions"

    def _payload(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        max_tokens: int,
        temperature: float,
        json_mode: bool,
        reasoning_effort: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        if reasoning_effort:
            payload["reasoning_effort"] = reasoning_effort
        return payload

    def _request(self, payload: dict[str, Any]) -> LLMResponse:
        attempts = max(1, self.settings.max_retries + 1)
        last_error: Exception | None = None
        for attempt in range(attempts):
            try:
                response = self._client.post(self.endpoint, json=payload)
            except httpx.TimeoutException as exc:
                last_error = exc
                if attempt + 1 < attempts:
                    time.sleep(min(8.0, 1.5 * (2**attempt)))
                    continue
                raise ProviderError("timeout del provider", code="E_PROVIDER_TIMEOUT", retryable=True) from exc
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt + 1 < attempts:
                    time.sleep(min(8.0, 1.5 * (2**attempt)))
                    continue
                raise ProviderError(
                    f"errore di rete verso il provider: {exc.__class__.__name__}",
                    code="E_PROVIDER_NETWORK",
                    retryable=True,
                ) from exc
            if response.status_code == 200:
                return self._parse(response.json(), payload["model"])
            if response.status_code == 400 and "response_format" in payload:
                # Some OpenAI-compatible endpoints reject JSON mode even though
                # the same feature is advertised. Retry once without it.
                fallback = dict(payload)
                fallback.pop("response_format", None)
                payload = fallback
                continue
            retryable = response.status_code in {408, 409, 429, 500, 502, 503, 504}
            if retryable and attempt + 1 < attempts:
                retry_after = response.headers.get("retry-after")
                try:
                    delay = float(retry_after) if retry_after else 1.5 * (2**attempt)
                except ValueError:
                    delay = 1.5 * (2**attempt)
                time.sleep(min(30.0, max(0.5, delay)))
                continue
            message = self._error_message(response)
            code = "E_PROVIDER_AUTH" if response.status_code in {401, 403} else "E_PROVIDER"
            raise ProviderError(message, code=code, retryable=retryable)
        raise ProviderError(
            f"provider non raggiungibile: {last_error}" if last_error else "provider non raggiungibile",
            code="E_PROVIDER",
            retryable=True,
        )

    @staticmethod
    def _error_message(response: httpx.Response) -> str:
        try:
            body = response.json()
            error = body.get("error", body) if isinstance(body, dict) else body
            message = (
                str(error.get("message", "")) if isinstance(error, dict) else str(error)
            )
        except ValueError:
            message = response.text[:300]
        message = " ".join(message.split())
        return f"HTTP {response.status_code}: {message[:300]}"

    def _parse(self, data: dict[str, Any], model: str) -> LLMResponse:
        choices = data.get("choices") or []
        if not choices:
            raise ProviderError("risposta del provider senza choices", code="E_PROVIDER_FORMAT")
        message = choices[0].get("message") or {}
        text = message.get("content") or ""
        if isinstance(text, list):
            text = "".join(part.get("text", "") for part in text if isinstance(part, dict))
        usage = data.get("usage") or {}
        input_tokens = int(usage.get("prompt_tokens") or 0)
        output_tokens = int(usage.get("completion_tokens") or 0)
        image_tokens = int(
            (usage.get("prompt_tokens_details") or {}).get("image_tokens")
            or usage.get("image_tokens")
            or 0
        )
        cost = (
            input_tokens / 1_000_000 * self.settings.input_price_per_mtok
            + output_tokens / 1_000_000 * self.settings.output_price_per_mtok
        )
        return LLMResponse(
            text=text,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            image_tokens=image_tokens,
            cost_usd=round(cost, 6),
            raw_usage=usage,
        )

    def complete(
        self,
        *,
        model: str,
        system: str,
        user: str,
        json_mode: bool = False,
        max_tokens: int = 4096,
        temperature: float = 0.0,
    ) -> LLMResponse:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        return self._request(
            self._payload(
                model=model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
                json_mode=json_mode,
                reasoning_effort=self.settings.text_reasoning_effort or None,
            )
        )

    def transcribe_image(
        self,
        *,
        model: str,
        system: str,
        user: str,
        image_path: Path,
        max_tokens: int = 8192,
        temperature: float = 0.0,
    ) -> LLMResponse:
        data = image_path.read_bytes()
        if len(data) > 32 * 1024 * 1024:
            raise ProviderError("immagine troppo grande (max 32 MiB)", code="E_IMAGE_TOO_LARGE")
        mime = mimetypes.guess_type(image_path.name)[0] or "image/png"
        encoded = base64.b64encode(data).decode("ascii")
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime};base64,{encoded}", "detail": "high"},
                    },
                ],
            },
        ]
        return self._request(
            self._payload(
                model=model,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
                json_mode=False,
                reasoning_effort=self.settings.vision_reasoning_effort or None,
            )
        )

    def close(self) -> None:
        self._client.close()


def parse_json_response(text: str) -> Any:
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise

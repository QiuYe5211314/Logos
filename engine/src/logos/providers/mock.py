from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .base import LLMResponse, Provider


class MockProvider(Provider):
    """Deterministic provider for tests and for exercising the pipeline offline."""

    def __init__(
        self,
        *,
        text: str | Callable[..., str] = "",
        vision: str | Callable[..., str] = "",
        model: str = "mock",
    ) -> None:
        self._text = text
        self._vision = vision
        self._model = model
        self.calls: list[dict[str, object]] = []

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
        self.calls.append({"kind": "text", "model": model, "system": system, "user": user})
        value = self._text(model=model, system=system, user=user) if callable(self._text) else self._text
        return LLMResponse(text=str(value), model=model)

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
        self.calls.append(
            {"kind": "vision", "model": model, "system": system, "user": user, "image": str(image_path)}
        )
        value = (
            self._vision(model=model, system=system, user=user, image_path=image_path)
            if callable(self._vision)
            else self._vision
        )
        return LLMResponse(text=str(value), model=model)

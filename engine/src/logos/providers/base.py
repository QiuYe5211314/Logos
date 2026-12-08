from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ProviderError(RuntimeError):
    def __init__(self, message: str, *, code: str = "E_PROVIDER", retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.retryable = retryable


@dataclass(frozen=True)
class LLMResponse:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    image_tokens: int = 0
    cost_usd: float = 0.0
    raw_usage: dict[str, Any] = field(default_factory=dict)


class Provider(ABC):
    @abstractmethod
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
        raise NotImplementedError

    @abstractmethod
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
        raise NotImplementedError

    def close(self) -> None:
        return None

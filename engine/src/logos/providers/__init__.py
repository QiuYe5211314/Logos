from __future__ import annotations

from ..config import AppConfig
from .base import Provider
from .mock import MockProvider
from .openai_compat import OpenAICompatProvider, parse_json_response

__all__ = ["MockProvider", "OpenAICompatProvider", "Provider", "build_provider", "parse_json_response"]


def build_provider(config: AppConfig, *, mock: Provider | None = None) -> Provider:
    if mock is not None:
        return mock
    if config.provider.name == "mock":
        return MockProvider()
    return OpenAICompatProvider(config.provider)

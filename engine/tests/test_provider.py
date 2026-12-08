from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from logos.config import ProviderSettings
from logos.providers.openai_compat import OpenAICompatProvider, parse_json_response


@pytest.fixture()
def settings() -> ProviderSettings:
    return ProviderSettings(
        base_url="https://api.deepseek.com",
        api_key="test-key",
        vision_model="deepseek-flash",
        text_model="deepseek-flash",
        input_price_per_mtok=0.30,
        output_price_per_mtok=1.20,
    )


@respx.mock
def test_complete_sends_openai_compatible_json(settings: ProviderSettings) -> None:
    route = respx.post("https://api.deepseek.com/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={
                "model": "deepseek-flash",
                "choices": [{"message": {"content": "OK"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 2},
            },
        )
    )
    provider = OpenAICompatProvider(settings)
    response = provider.complete(
        model="deepseek-flash",
        system="system",
        user="user",
        json_mode=True,
        max_tokens=10,
    )
    assert response.text == "OK"
    assert response.input_tokens == 10
    assert response.cost_usd > 0
    request = route.calls[0].request
    assert request.headers["authorization"] == "Bearer test-key"
    body = json.loads(request.content)
    assert body["model"] == "deepseek-flash"
    assert body["response_format"] == {"type": "json_object"}
    assert body["messages"][0]["role"] == "system"
    provider.close()


@respx.mock
def test_vision_sends_base64_png(settings: ProviderSettings, tmp_path: Path) -> None:
    from PIL import Image

    image = tmp_path / "page.png"
    Image.new("RGB", (20, 20), "white").save(image)
    route = respx.post("https://api.deepseek.com/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "trascrizione"}}],
                "usage": {"prompt_tokens": 1024, "completion_tokens": 3},
            },
        )
    )
    provider = OpenAICompatProvider(settings)
    response = provider.transcribe_image(
        model="deepseek-flash",
        system="system",
        user="page",
        image_path=image,
    )
    assert response.text == "trascrizione"
    body = json.loads(route.calls[0].request.content)
    content = body["messages"][1]["content"]
    assert content[0]["type"] == "text"
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert content[1]["image_url"]["detail"] == "high"
    provider.close()


@respx.mock
def test_json_mode_falls_back_when_provider_rejects_it(settings: ProviderSettings) -> None:
    route = respx.post("https://api.deepseek.com/chat/completions").mock(
        side_effect=[
            httpx.Response(400, json={"error": {"message": "response_format unsupported"}}),
            httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": '{"ok": true}'}}],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 2},
                },
            ),
        ]
    )
    provider = OpenAICompatProvider(settings)
    response = provider.complete(
        model="deepseek-flash",
        system="system",
        user="user",
        json_mode=True,
    )
    assert response.text == '{"ok": true}'
    assert route.call_count == 2
    second = json.loads(route.calls[1].request.content)
    assert "response_format" not in second
    provider.close()


def test_parse_json_response_strips_fence() -> None:
    assert parse_json_response('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_response('testo {"a": 2} fine') == {"a": 2}

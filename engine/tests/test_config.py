from __future__ import annotations

from pathlib import Path

from logos.config import (
    AppConfig,
    LinkSettings,
    default_config_text,
    load_config,
    save_config,
    set_api_key,
)


def test_config_roundtrip_and_permissions(tmp_path: Path) -> None:
    config = AppConfig()
    config.links.max_per_note = 7
    config.provider.vision_model = "deepseek-flash"
    path = tmp_path / "config.toml"
    save_config(config, path)
    assert path.stat().st_mode & 0o777 == 0o600
    loaded = load_config(path)
    assert loaded.links.max_per_note == 7
    assert loaded.provider.vision_model == "deepseek-flash"


def test_api_key_from_env(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "env-key")
    config = load_config(tmp_path / "missing.toml")
    assert config.provider.resolved_api_key() == "env-key"


def test_set_api_key_writes_0600(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    set_api_key("secret", path)
    assert path.stat().st_mode & 0o777 == 0o600
    assert load_config(path).provider.api_key == "secret"


def test_generic_terms() -> None:
    settings = LinkSettings()
    assert settings.is_generic("funzione")
    assert settings.is_generic("FUNZIONE")
    assert not settings.is_generic("Teorema di Rolle")


def test_empty_reasoning_setting_becomes_none() -> None:
    from logos.config import ProviderSettings

    provider = ProviderSettings(text_reasoning_effort="", vision_reasoning_effort="")
    assert provider.text_reasoning_effort == "none"
    assert provider.vision_reasoning_effort == "none"


def test_default_config_text_is_parseable(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text(default_config_text(), encoding="utf-8")
    config = load_config(path)
    assert config.links.max_per_note == 15

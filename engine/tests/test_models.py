from __future__ import annotations

from logos.model_catalog import DEEPSEEK_MODELS, model_by_id, models_for_provider


def test_deepseek_catalog_has_vision_and_text_models() -> None:
    models = models_for_provider("deepseek")
    assert [model.id for model in models] == ["deepseek-flash", "deepseek-v4-pro"]
    flash = model_by_id("deepseek-flash")
    pro = model_by_id("deepseek-v4-pro")
    assert flash is not None and flash.vision is True
    assert pro is not None and pro.vision is False
    assert DEEPSEEK_MODELS[0].recommended is True


def test_unknown_provider_has_no_catalog() -> None:
    assert models_for_provider("custom") == []
    assert model_by_id("whatever", "custom") is None

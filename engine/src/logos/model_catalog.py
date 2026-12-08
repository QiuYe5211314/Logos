from __future__ import annotations

from pydantic import BaseModel


class ModelInfo(BaseModel):
    id: str
    label: str
    vision: bool = False
    note: str = ""
    recommended: bool = False


DEEPSEEK_MODELS: list[ModelInfo] = [
    ModelInfo(
        id="deepseek-flash",
        label="DeepSeek Flash",
        vision=True,
        note="Legge immagini e formule. Consigliato per i PDF.",
        recommended=True,
    ),
    ModelInfo(
        id="deepseek-v4-pro",
        label="DeepSeek V4 Pro",
        vision=False,
        note="Solo testo: organizzazione e link, non trascrizione PDF.",
    ),
]


def models_for_provider(provider: str) -> list[ModelInfo]:
    if provider == "deepseek":
        return list(DEEPSEEK_MODELS)
    return []


def model_by_id(model_id: str, provider: str = "deepseek") -> ModelInfo | None:
    for model in models_for_provider(provider):
        if model.id == model_id:
            return model
    return None

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

import tomlkit
from pydantic import BaseModel, Field, field_validator

from .util import atomic_write_text

DEFAULT_GENERIC_TERMS = [
    "funzione",
    "funzioni",
    "limite",
    "limiti",
    "derivata",
    "derivate",
    "integrale",
    "integrali",
    "insieme",
    "insiemi",
    "numero",
    "numeri",
    "punto",
    "punti",
    "valore",
    "valori",
    "retta",
    "rette",
    "curva",
    "curve",
    "area",
    "aree",
    "somma",
    "somme",
    "prodotto",
    "prodotti",
    "successione",
    "successioni",
    "serie",
    "teorema",
    "teoremi",
    "definizione",
    "definizioni",
    "dominio",
    "codominio",
    "grafico",
    "grafici",
    "espressione",
    "espressioni",
    "formula",
    "formule",
    "equazione",
    "equazioni",
    "ipotesi",
    "tesi",
    "dimostrazione",
    "dimostrazioni",
    "relazione",
    "relazioni",
    "proprietà",
    "intervallo",
    "intervalli",
    "intorno",
    "intorni",
    "massimo",
    "minimo",
    "estremo",
    "estremi",
    "continuità",
    "derivabile",
    "derivabili",
    "continua",
    "continue",
]


class ProviderSettings(BaseModel):
    name: str = "deepseek"
    base_url: str = "https://api.deepseek.com"
    api_key_env: str = "DEEPSEEK_API_KEY"
    api_key: str | None = None
    vision_model: str = "deepseek-flash"
    text_model: str = "deepseek-flash"
    # The transcription task is OCR, not reasoning: thinking tokens only
    # consume the output budget and can truncate the page to an empty answer.
    vision_reasoning_effort: str = "none"
    # Link/structure calls are JSON extraction, not open-ended reasoning. Keeping
    # thinking off avoids consuming the output budget and truncating the JSON.
    text_reasoning_effort: str = "none"
    timeout_s: float = 180.0
    max_retries: int = 3
    json_mode: bool = True
    input_price_per_mtok: float = 0.30
    output_price_per_mtok: float = 1.20
    image_token_price_per_mtok: float | None = None

    @field_validator("vision_reasoning_effort", "text_reasoning_effort", mode="after")
    @classmethod
    def _empty_reasoning_means_none(cls, value: str) -> str:
        return value or "none"

    def resolved_api_key(self) -> str | None:
        if self.api_key:
            return self.api_key
        for name in ("LOGOS_API_KEY", self.api_key_env):
            value = os.environ.get(name)
            if value:
                return value.strip()
        return None


class LinkSettings(BaseModel):
    max_per_note: int = Field(default=15, ge=0, le=50)
    max_per_block: int = Field(default=2, ge=0, le=10)
    min_anchor_chars: int = 3
    max_anchor_chars: int = 80
    allow_related: bool = True
    allow_tables: bool = False
    max_proposals_per_note: int = Field(default=40, ge=0, le=100)
    max_blocks_per_call: int = Field(default=40, ge=5, le=200)
    generic_terms: list[str] = Field(default_factory=lambda: list(DEFAULT_GENERIC_TERMS))

    def is_generic(self, term: str) -> bool:
        normalized = term.casefold().strip()
        return normalized in {t.casefold() for t in self.generic_terms}


class PdfSettings(BaseModel):
    dpi: int = Field(default=200, ge=120, le=400)
    image_format: str = "png"
    tile_mode: str = "auto"  # full | halves | quadrants | auto
    tile_overlap: float = Field(default=0.12, ge=0.0, le=0.3)
    max_output_tokens: int = Field(default=16384, ge=1024, le=32768)
    concurrency: int = Field(default=2, ge=1, le=8)
    temperature: float = Field(default=0.0, ge=0.0, le=1.0)


class OrganizeSettings(BaseModel):
    max_note_words: int = Field(default=3000, ge=300, le=20000)
    max_note_blocks: int = Field(default=120, ge=5, le=1000)


class AppConfig(BaseModel):
    provider: ProviderSettings = Field(default_factory=ProviderSettings)
    links: LinkSettings = Field(default_factory=LinkSettings)
    pdf: PdfSettings = Field(default_factory=PdfSettings)
    organize: OrganizeSettings = Field(default_factory=OrganizeSettings)
    state_dir: str | None = None
    max_job_cost_usd: float = Field(default=1.00, ge=0.0)

    def path_for_state(self) -> Path:
        if self.state_dir:
            return Path(self.state_dir).expanduser()
        return state_dir()


def config_path() -> Path:
    override = os.environ.get("LOGOS_CONFIG")
    if override:
        return Path(override).expanduser()
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "logos" / "config.toml"


def state_dir() -> Path:
    override = os.environ.get("LOGOS_STATE_DIR")
    if override:
        return Path(override).expanduser()
    base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    return base / "logos"


def cache_dir() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return base / "logos"


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(path: Path | None = None) -> AppConfig:
    target = path or config_path()
    if not target.exists():
        return AppConfig()
    with target.open("rb") as fh:
        raw = tomllib.load(fh)
    defaults = AppConfig().model_dump()
    merged = _merge(defaults, raw)
    return AppConfig.model_validate(merged)


def save_config(config: AppConfig, path: Path | None = None, *, mode: int = 0o600) -> Path:
    target = path or config_path()
    document = tomlkit.document()
    data = config.model_dump(exclude_none=True)
    for section, values in data.items():
        if isinstance(values, dict):
            table = tomlkit.table()
            for key, value in values.items():
                table[key] = value
            document[section] = table
        else:
            document[section] = values
    atomic_write_text(target, tomlkit.dumps(document), mode=mode)
    return target


def default_config_text() -> str:
    config = AppConfig()
    document = tomlkit.document()
    document.add(tomlkit.comment("Logos — configurazione locale. Non committare questo file."))
    document.add(tomlkit.comment("La chiave può stare qui (0600) oppure in DEEPSEEK_API_KEY."))
    provider = tomlkit.table()
    provider["name"] = config.provider.name
    provider["base_url"] = config.provider.base_url
    provider["api_key_env"] = config.provider.api_key_env
    provider["vision_model"] = config.provider.vision_model
    provider["text_model"] = config.provider.text_model
    provider["vision_reasoning_effort"] = config.provider.vision_reasoning_effort
    provider["text_reasoning_effort"] = config.provider.text_reasoning_effort
    provider["timeout_s"] = config.provider.timeout_s
    provider["max_retries"] = config.provider.max_retries
    provider["json_mode"] = config.provider.json_mode
    provider["input_price_per_mtok"] = config.provider.input_price_per_mtok
    provider["output_price_per_mtok"] = config.provider.output_price_per_mtok
    document["provider"] = provider

    links = tomlkit.table()
    links["max_per_note"] = config.links.max_per_note
    links["max_per_block"] = config.links.max_per_block
    links["allow_related"] = config.links.allow_related
    links["allow_tables"] = config.links.allow_tables
    links["max_proposals_per_note"] = config.links.max_proposals_per_note
    document["links"] = links

    pdf = tomlkit.table()
    pdf["dpi"] = config.pdf.dpi
    pdf["tile_mode"] = config.pdf.tile_mode
    pdf["tile_overlap"] = config.pdf.tile_overlap
    pdf["max_output_tokens"] = config.pdf.max_output_tokens
    pdf["concurrency"] = config.pdf.concurrency
    document["pdf"] = pdf

    organize = tomlkit.table()
    organize["max_note_words"] = config.organize.max_note_words
    organize["max_note_blocks"] = config.organize.max_note_blocks
    document["organize"] = organize

    document["max_job_cost_usd"] = config.max_job_cost_usd
    return tomlkit.dumps(document)


def ensure_config(path: Path | None = None) -> Path:
    target = path or config_path()
    if not target.exists():
        atomic_write_text(target, default_config_text(), mode=0o600)
    return target


def set_api_key(key: str, path: Path | None = None) -> Path:
    target = path or config_path()
    config = load_config(target)
    config.provider.api_key = key.strip()
    return save_config(config, target)

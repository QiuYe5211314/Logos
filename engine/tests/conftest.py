from __future__ import annotations

from pathlib import Path

import pytest

SAMPLE = """# Analisi 1

Introduzione al corso.

## Derivate

Testo introduttivo sulle derivate.

### Definizione di derivata

La derivata di $f$ in $x_0$ è il limite del rapporto incrementale.

### Teorema di Rolle

Sia $f$ continua su $[a,b]$ e derivabile in $(a,b)$ con $f(a)=f(b)$.
Allora esiste $c \\in (a,b)$ tale che $f'(c)=0$.

## Integrali

### Definizione di integrale

L'integrale definito misura l'area con segno.
"""


@pytest.fixture()
def sample_markdown() -> str:
    return SAMPLE


@pytest.fixture()
def sample_file(tmp_path: Path) -> Path:
    path = tmp_path / "analisi.md"
    path.write_text(SAMPLE, encoding="utf-8")
    return path


@pytest.fixture()
def temp_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.setenv("LOGOS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("LOGOS_CONFIG", str(tmp_path / "config.toml"))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("LOGOS_API_KEY", raising=False)
    from logos.config import load_config

    return load_config()

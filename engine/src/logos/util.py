from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

_ILLEGAL_FILENAME = re.compile(r'[<>:"/\\|?*#^\[\]\x00-\x1f]')
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WHITESPACE = re.compile(r"\s+")
_LIGATURES = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\ufb05": "st",
    "\ufb06": "st",
}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_text(path: Path, text: str, *, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def atomic_write_bytes(path: Path, data: bytes, *, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        if mode is not None:
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def write_json(path: Path, value: Any) -> None:
    atomic_write_text(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def sanitize_filename(name: str, *, max_length: int = 120, fallback: str = "Nota") -> str:
    name = unicodedata.normalize("NFC", name)
    name = _ILLEGAL_FILENAME.sub(" ", name)
    name = _WHITESPACE.sub(" ", name).strip(" .")
    name = name[:max_length].strip(" .")
    return name or fallback


def clean_display(text: str, *, max_length: int = 160, fallback: str = "") -> str:
    """Clean a title for metadata/filenames without touching the source body."""
    text = unicodedata.normalize("NFC", text)
    text = _CONTROL_CHARS.sub(" ", text)
    text = text.replace("\u200b", "").replace("\ufeff", "")
    text = _WHITESPACE.sub(" ", text).strip(" .:-")
    text = text[:max_length].strip(" .:-")
    return text or fallback


def slugify(text: str, *, max_length: int = 64) -> str:
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()
    return (text[:max_length].strip("-") or "job")


def normalize_word(word: str) -> str:
    word = word.translate(
        str.maketrans({ord(key): value for key, value in _LIGATURES.items()})  # type: ignore[arg-type]
    )
    word = unicodedata.normalize("NFKC", word)
    word = word.casefold()
    word = word.replace("\u2019", "'").replace("\u2018", "'")
    return word.strip(".,;:!?()[]{}\"'`\u00b4\u00ab\u00bb\u201c\u201d\u2018\u2019")


_WORD_RE = re.compile(r"[^\W_]+(?:['\u2019][^\W_]+)*", re.UNICODE)


def word_tokens(text: str) -> list[str]:
    text = text.translate(str.maketrans({ord(key): value for key, value in _LIGATURES.items()}))  # type: ignore[arg-type]
    tokens: list[str] = []
    for raw in _WORD_RE.findall(text):
        token = normalize_word(raw)
        if token:
            tokens.append(token)
    return tokens


def dehyphenate(text: str) -> str:
    return re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", text)


def is_word_char(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def truncate(text: str, length: int = 160) -> str:
    text = " ".join(text.split())
    return text if len(text) <= length else text[: length - 1] + "…"


def safe_relative_path(base: Path, candidate: Path) -> Path:
    base = base.resolve()
    candidate = candidate.resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise ValueError(f"path escapes base directory: {candidate}") from exc
    return candidate


def ensure_within(path: Path, root: Path) -> Path:
    root = root.resolve()
    resolved = path.resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(f"path escapes root: {resolved}")
    return resolved

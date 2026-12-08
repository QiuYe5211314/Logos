# Third-party software

Logos is MIT-licensed. The runtime dependencies are chosen to avoid AGPL
libraries. This file must be updated whenever a dependency is added.

## Runtime (Python)

| Package | License | Use |
|---|---|---|
| pypdfium2 | Apache-2.0 (PDFium: BSD-3-Clause) | PDF page rendering |
| pdfminer.six | MIT | PDF font/math-layout diagnostics |
| pypdf | BSD-3-Clause | PDF metadata and embedded images |
| Pillow | HPND / MIT-CMU | Image cropping and PNG output |
| markdown-it-py | MIT | Markdown block parsing |
| pydantic | MIT | Data models and validation |
| httpx | BSD-3-Clause | OpenAI-compatible HTTP client |
| python-docx | MIT | DOCX inspection |
| PyYAML | MIT | Frontmatter parsing/writing |
| tomlkit | MIT | TOML config writing |
| platformdirs | MIT | XDG paths |

**PyMuPDF (AGPL-3.0) is deliberately not used.** A test/CI check should fail if
`pymupdf`, `fitz`, `pymupdf4llm` or MinerU enter the dependency graph.

## External programs (not bundled)

| Program | License | Use |
|---|---|---|
| pandoc | GPL-2.0-or-later | DOCX → Markdown conversion, invoked as a separate process |
| Tesseract | Apache-2.0 | Optional OCR for scanned pages (not in the MVP) |
| Zenity | LGPL-3.0 | File/folder picker from the Omarchy panel |
| Obsidian | Proprietary | The vault is plain Markdown; Obsidian is not required to write it |

Calling pandoc as an external program does not relicense Logos, but bundling
pandoc inside a single-file installer would trigger GPL obligations. Logos does
not bundle it.

## Development only

`pytest`, `pytest-cov`, `hypothesis` (MPL-2.0), `ruff`, `mypy`, `respx`,
`reportlab` (BSD-3-Clause), `types-PyYAML`.

## AI provider

DeepSeek API terms apply to requests sent with the user's key. The document
content is sent to the configured provider; see the README privacy warning.

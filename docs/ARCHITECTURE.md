# Architettura

```text
Pannello QML (Omarchy)
      │  argv + NDJSON su stdout
      ▼
logos CLI ── convert/transcribe ── source.md + blocks.json
      │
      ├── provider OpenAI-compatible (DeepSeek vision + testo)
      ├── organize (schema | auto) ── plan.json
      ├── preview.html
      └── staging → verifica → vault Obsidian
```

## Moduli

| Modulo | Responsabilità |
|---|---|
| `blocks.py` | Segmentazione Markdown in blocchi con offset esatti |
| `convert/pdf.py` | Render pagine, text layer, trascrizione, report parole |
| `convert/docx.py` | Conversione pandoc, controllo parole |
| `convert/markdown.py` | Copia byte-per-byte e blocchi |
| `links.py` | Maschera linkable, risoluzione anchor, selezione, applicazione |
| `ai.py` | Piano automatico e proposte di link via provider |
| `organize.py` | Modalità schema, folder/note, validazione partizione |
| `render.py` | Note, indice, frontmatter, verifica dell'invariante |
| `vault.py` | Catalogo note esistenti, staging, backup, manifest |
| `jobs.py` | Directory job, stato, ripresa |
| `cli.py` | Comandi e orchestrazione |

## Perché niente demone

Il pannello lancia `logos` come sottoprocesso e legge eventi NDJSON. Non ci sono
socket, systemd o servizi da installare; il motore resta usabile da terminale.
Se il pannello si chiude durante un job, il lavoro è già checkpointato e
`logos resume JOB` riparte senza rifare le pagine completate.

## Job

```text
~/.local/state/logos/jobs/<id>/
├── job.json
├── inspect.json
├── source.md
├── blocks.json
├── pages/page-0001.png
├── transcription/page-0001.json/.md
├── transcription/report.json
├── plan/plan.json
├── cost.json
├── preview.html
└── verify.json
```

Niente database: i file sono ispezionabili, versionabili e facili da riparare.
Un lock `flock` protegge la scrittura nel vault; un lock implicito sul job evita
due processi sullo stesso stato.

## Provider

`OpenAICompatProvider` parla `/chat/completions` con immagini base64. DeepSeek
`deepseek-flash` è il modello vision; `deepseek-v4-pro` è solo testo. La chiave è
opzionale a livello di engine: Markdown e DOCX possono essere convertiti senza
AI; PDF e link richiedono un provider.

## Plugin

La radice del repository è il plugin (`manifest.json` + `BarWidget.qml`); l'engine
vive in `engine/` e viene installato con `uv tool install --editable`, fuori
dalla cartella plugin. Questo è obbligatorio perché `omarchy plugin validate`
rifiuta symlink e `.venv` dentro un plugin.

Il pannello è un `Panel` + `KeyboardPanel` agganciato all'icona, con tre viste
(`PrepareStep`, `RunStep`, `ResultStep`) orchestrate da `LogosPanel.qml`.
`logos jobs status JOB --json` alimenta riepilogo, costo e revisione.

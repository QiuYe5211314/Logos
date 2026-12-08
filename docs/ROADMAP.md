# Roadmap

| Milestone | Contenuto | Criterio di uscita |
|---|---|---|
| **M0 — spike PDF** | 3–5 pagine reali con formule; DeepSeek `deepseek-flash`; pagina intera vs metà vs 2×2 tile; 200/300 DPI | Report su copertura parole, formule corrette/errate, latenza, costo; scelta del render default |
| **M1 — motore CLI** | `inspect`, `transcribe`, `organize` schema, `relink`, `review`, `apply`, `verify`; MD identico, DOCX via pandoc, PDF vision; anteprima | MD byte-identico dopo strip; nessun blocco perso; nessuna sovrascrittura; resume; test verdi |
| **M2 — automatica** | confini AI, titoli, split note lunghe, link con priorità; fallback schema | Partizione 100% contigua; link tutti risolti o scartati con motivo; valutazione su documenti reali |
| **M3 — vault esistente** | catalogo note, conflitti, link unidirezionali, backup, indice | Note esistenti intatte di default; conflitti bloccati; rollback testato |
| **M4 — pannello** | manifest, QML, picker, config, progressi, revisione, apply/resume | Import end-to-end dal pannello; `omarchy plugin validate` verde; nessun `.venv`/symlink |
| **M5 — scansioni** | OCR/vision senza text layer, confidenza, revisione; scrittura a mano dopo | PDF scansionato importabile con avvisi chiari |
| **M6 — GitHub** | README, privacy, licenze, CI, release, install | Installazione da zero; nessun segreto; license scan pulito |

## Fuori MVP

- consolidamento semantico tra documenti diversi;
- backlink nelle note esistenti con autorizzazione;
- riordino concettuale dei blocchi (richiede una modalità separata e una
  verifica a multiset, non a sequenza);
- job in background;
- bar widget.

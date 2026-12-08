# Logos

[![CI](https://github.com/QiuYe5211314/Logos/actions/workflows/ci.yml/badge.svg)](https://github.com/QiuYe5211314/Logos/actions/workflows/ci.yml)

**Documenti → note Obsidian collegate, senza riscrivere il testo.**

Logos prende un PDF, un DOCX o un Markdown, lo converte in un testo canonico, lo divide in blocchi immutabili e lascia che l'IA decida soltanto **dove tagliare**, **come chiamare le note** e **quali parole collegare**. Il corpo delle note è sempre una copia esatta dei blocchi: l'IA non può riscriverlo.

> **Stato:** M0 eseguito su un PDF reale di 57 pagine: trascrizione, struttura, 107 note, apply e verifica completati. Il link AI è stato provato su un estratto; DOCX richiede `pandoc`. Vedi [docs/M0_REPORT.md](docs/M0_REPORT.md).

## Installazione

Requisiti: Python ≥ 3.12, [`uv`](https://docs.astral.sh/uv/), Omarchy 4.x. Per i DOCX serve `pandoc` (`sudo pacman -S pandoc`); per le scansioni, in una fase successiva, `tesseract`.

```bash
git clone https://github.com/QiuYe5211314/Logos.git Logos
cd Logos
./scripts/install.sh
logos config init
omarchy bar put qiuye.logos --section right
omarchy-shell shell summon qiuye.logos
```

La chiave si può mettere dal pannello (sezione **Modello AI**, campo mascherato) oppure con:

```bash
printf '%s\n' "$DEEPSEEK_API_KEY" | logos config set-key
```

Lo script installa l'engine con `uv tool install --editable` **fuori** dalla cartella plugin: Omarchy rifiuta symlink e `.venv` dentro un plugin. La radice del repository è il plugin (`manifest.json` + `BarWidget.qml`); l'engine è in `engine/`.

## Uso da terminale

```bash
# Crea il job e stima pagine/parole/costo (non chiama l'AI)
logos inspect "documento.pdf" --vault ~/Vault --subject "Analisi Matematica" --mode schema

# Converte o trascrive; per PDF usa DeepSeek vision
logos transcribe <job>

# Crea note e link, poi anteprima HTML
logos organize <job>

# Crea i link su un piano già esistente, senza rifare la struttura
logos link <job> --max-links 15

# Riseleziona i link già proposti, senza richiamare l'AI
logos relink <job> --max-links 20

# Revisione visiva delle pagine (PDF)
logos review <job> --mark 43,44,49
# oppure: logos review <job> --all

logos apply <job> --yes
logos verify <job> --vault
logos jobs status <job> --json
```

Il pannello Omarchy è un **popup nativo agganciato all'icona** (come Audio e Bluetooth), non una finestra a tutto schermo. È organizzato in tre passi:

1. **Prepara** — file, vault, materia, modalità, modello AI, chiave e limite link.
2. **Elabora** — riepilogo, avanzamento, trascrizione/organizzazione e revisione.
3. **Risultato** — capitoli, note, link, formule, anteprima e scrittura nel vault.

Ogni passo ha una sola azione primaria nel footer; le altre sono secondarie. La sezione **Modello AI** permette di scegliere separatamente il modello visione per i PDF (`deepseek-flash`) e il modello testo per organizzazione/link (`deepseek-flash` o `deepseek-v4-pro`), testarli e salvare la chiave API senza scriverla in chiaro nel terminale.

Il plugin compare nella **tabella dei widget** come `bar-widget`. Click sull'icona libro per aprire il pannello; per metterlo sulla barra:

```bash
omarchy bar put qiuye.logos --section right
```

Con l'icona presente, `omarchy-shell shell summon qiuye.logos` apre lo stesso pannello. Scorciatoie: `Ctrl+Invio` azione primaria, `Ctrl+1/2/3` cambio passo.

### Filtro indice nel grafo Obsidian

Il repository include un piccolo plugin Obsidian che aggiunge la casella **“Nascondi indice Logos”** nella sezione **Filters** del grafo:

```bash
./scripts/install-obsidian-filter.sh /percorso/del/vault
```

Dopo aver ricaricato Obsidian: Grafo → ingranaggio → **Filters** → casella “Nascondi indice Logos”. In alternativa ci sono l’icona ribbon e il comando `Logos: nascondi/mostra indice nel grafo`.

## Regole dei link

- Massimo **15 per nota** di partenza, nessun minimo; il limite è modificabile nel pannello.
- Una sola volta per nota di destinazione, alla prima occorrenza utile.
- Niente link in titoli, formule, code block, link esistenti o tabelle (le tabelle sono disattivate di default).
- Solo concetti precisi: l'anchor deve corrispondere al titolo/alias della nota di destinazione; le parole generiche (“funzione”, “limite”, “derivata”…) da sole sono rifiutate.
- Le note di destinazione sono definizioni, teoremi o metodi. I link “related” hanno priorità inferiore.
- Se le proposte superano il limite, restano prima definizioni e teoremi usati nella dimostrazione, poi i prerequisiti, poi i related. Le proposte scartate restano salvate: alzare il limite e usare `logos relink` non richiama l'AI.
- `logos organize` chiede all'AI nuovi candidati; `logos relink` riseleziona quelli già presenti.

## Testo e verifiche

Per Markdown il testo è copiato byte per byte. Per PDF/DOCX la conversione è l'unico passaggio lossy: viene mostrata e controllata, poi congelata. Da lì in poi:

1. ogni nota è una partizione contigua di `source.md`;
2. l'IA restituisce solo ID dei blocchi, titoli e anchor;
3. `verify` ricostruisce le note e confronta il testo con `source.md`;
4. un test property-based riprova l'invariante su testi, partizioni e link casuali.

Per i PDF il text layer è usato per il controllo parole; le formule sono verificate **solo visivamente**. La copertura parole è un segnale, non una certificazione.

## Spike PDF (M0)

Con la chiave DeepSeek configurata:

```bash
uv run --project engine python scripts/spike_pdf.py \
  "/percorso/formule.pdf" --pages 43,44,49,53 --dpi 200
```

Confronta pagina intera, due metà e 2×2 tile sullo stesso campione; salva i
markdown e un `report.json` con copertura parole, latenza, costo e formule
rilevate. Il PDF non viene copiato nel repository.

## Privacy e licenze

Il contenuto dei documenti viene inviato al provider AI configurato. Per documenti riservati usa un endpoint locale compatibile OpenAI. Non importare materiale di cui non possiedi i diritti.

La chiave API non va mai nel repository: usa `DEEPSEEK_API_KEY` o `~/.config/logos/config.toml` con permessi `0600`. Vedi [THIRD_PARTY.md](THIRD_PARTY.md): il progetto evita PyMuPDF (AGPL); pandoc è una dipendenza esterna GPL, non bundlata. La licenza di Logos è MIT.

## Documentazione

- [Report M0: spike PDF e prima pipeline reale](docs/M0_REPORT.md)
- [Architettura](docs/ARCHITECTURE.md)
- [Contratto di preservazione](docs/PRESERVATION.md)
- [Roadmap](docs/ROADMAP.md)
- [Sicurezza](SECURITY.md)
- [Licenze di terze parti](THIRD_PARTY.md)

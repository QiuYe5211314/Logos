# M0 — Spike PDF e prima pipeline reale

Data: 2026-12-08
Modello: DeepSeek `deepseek-flash` (visione), `reasoning_effort = none`
PDF di prova: 57 pagine, A4, LaTeX/pdfTeX, text layer presente

## Confronto di resa (pagina 44: Rolle + Lagrange)

| Modalità | Immagini | Tempo | Copertura parole | Precisione | Formule | Esito |
|---|---:|---:|---:|---:|---:|---|
| Pagina intera 200 DPI | 1 | 7,0 s | 76,3% | 98,3% | 46 | **scelta** |
| Due metà 250 DPI | 2 | 27,0 s | 76,3% | 98,0% | 52 | duplica il testo al taglio |
| 2×2 tile 200 DPI | 4 | 38,0 s | 76,3% | 89,4% | 58 | tronca le righe ai bordi |

La copertura parole è bassa perché il text layer contiene i simboli matematici, che
non sono parole; la precisione resta alta. La pagina intera è l’unica che non
duplica né tronca il testo. **Default: pagina intera, 200 DPI.**

## Problema trovato e corretto: thinking

Con `max_tokens=8192` e thinking attivo, le pagine 3 e 11 hanno consumato tutti i
token in ragionamento e restituito testo vuoto. Correzione:

- `reasoning_effort = "none"` per la visione (è OCR, non ragionamento);
- `max_output_tokens = 16384`;
- retry delle sole pagine vuote, con cache delle altre.

Dopo il retry: pagina 3 copertura 93,3%, pagina 11 86,4%.

## Pipeline completa 57 pagine

- 57 pagine trascritte, 25.893 parole;
- 1.083 blocchi: 550 paragrafi, 197 math, 180 heading, 151 liste;
- 1.846 formule rilevate su 51 pagine;
- **8 capitoli, 107 note** dopo aver separato l’indice del PDF;
- l’indice originale è conservato in `Indice del documento.md`;
- costo effettivo: **$0.1958** (incluso il retry);
- `apply` + `verify` su vault temporaneo: **partition ok, links ok, text ok**.

## Link reali

Estratto di 2 pagine (Fermat/Rolle/Lagrange), 4 note, 1 link selezionato:

> nel teorema di Rolle, `[[…Teorema di Fermat…|Teorema di Fermat]]`

Il link è stato proposto come `theorem_used`, ancorato alla prima occorrenza nel
testo, e la verifica ha confermato che il testo originale è intatto.

## Modalità automatica

Testata sul PDF completo (1.012 blocchi): il provider ha restituito un piano JSON
valido con **8 capitoli e 107 note** in una sola chiamata, 4.218 token di output.
Il thinking è disattivato anche per il piano (`reasoning_effort = none`); il
budget del piano è 32.768 token.

Le note lunghe (117–120 blocchi) vengono inoltre spezzate in gruppi di massimo
40 blocchi per la generazione dei link, con retry JSON. Le tre note che prima
restituivano `invalid JSON` ora non producono più quell’errore.

## Limiti residui

- La copertura parole media sul PDF completo è 71,8% perché il text layer
  contiene formule e simboli; non è una misura di qualità delle formule.
- Le formule richiedono ancora la revisione visiva: il pannello ha “Segna
  riviste” e l’anteprima HTML affianca pagina e trascrizione.
- La generazione link sull’intero PDF non è stata eseguita (107 chiamate);
  è stata provata su un estratto reale.
- DOCX resta da provare con `pandoc` installato.

# Contratto di preservazione

## Definizioni

- `S` = `source.md`, il testo canonico del job. Per Markdown è il file originale;
  per DOCX/PDF è l'output della conversione, approvato e poi congelato.
- `B = b1…bn` = partizione di `S` in blocchi contigui, con offset e hash.
- `P` = piano: capitoli, note, link. Le note sono una partizione contigua di `B`
  nell'ordine di `S`; nessun blocco è duplicato o perso.
- L'AI restituisce solo confini (`start`/`end`), titoli, `target` e `anchor`.
  Non restituisce mai il corpo delle note.

## Rendering

1. Il corpo di una nota è `S[first.start:last.end]`, cioè una fetta esatta della
   fonte, non una ricostruzione.
2. I link vengono inseriti solo avvolgendo uno span esatto:
   `[[Nota|testo originale]]`. L'anchor dell'AI è un localizzatore; il testo
   inserito è sempre quello della fonte.
3. Frontmatter e sezioni generate sono marcati e rimossi dalla verifica.
4. I titoli generati non vengono iniettati come H1 nel corpo: stanno nel
   frontmatter/nome file. Se un giorno verrà aggiunto un H1 generato, sarà
   dentro i marker `logos:generated`.

## Verifica

- `validate_plan` controlla che i blocchi assegnati siano esattamente quelli di
  `S`, in ordine, senza buchi o duplicati.
- `verify_rendered` ricalcola ogni corpo da `S` + link selezionati e confronta
  il risultato con la nota renderizzata.
- Un test property-based riprova l'invariante su testi, partizioni e link
  casuali.
- Dopo l'applicazione, `logos verify JOB --vault` rilegge i file scritti e li
  confronta con il rendering atteso.

## Limite dichiarato

Per PDF e DOCX la conversione è l'unico passaggio lossy. Per i PDF la
trascrizione è generata da un modello vision e verificata con:

- copertura parole contro il text layer, quando esiste;
- revisione visiva obbligatoria delle pagine con formule.

La garanzia “il testo non cambia” vale dal testo convertito in poi. Non è una
garanzia di trascrizione perfetta del PDF originale.

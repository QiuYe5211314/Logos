from __future__ import annotations

import html
from pathlib import Path

from .models import Job, Plan, WordReport
from .util import atomic_write_text


def _page_images(job_dir: Path) -> dict[int, list[Path]]:
    pages: dict[int, list[Path]] = {}
    pages_dir = job_dir / "pages"
    if not pages_dir.exists():
        return pages
    for path in sorted(pages_dir.glob("page-*.png")):
        stem = path.stem.split("-")
        if len(stem) < 2 or not stem[1].isdigit():
            continue
        page = int(stem[1])
        pages.setdefault(page, []).append(path)
    return pages


def _transcription(job_dir: Path, page: int) -> str:
    path = job_dir / "transcription" / f"page-{page:04d}.md"
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def _badge(value: float) -> str:
    if value >= 0.99:
        return f'<span class="ok">{value:.1%}</span>'
    if value >= 0.95:
        return f'<span class="warn">{value:.1%}</span>'
    return f'<span class="bad">{value:.1%}</span>'


def render_preview(
    *,
    job_dir: Path,
    job: Job,
    plan: Plan,
    reports: list[WordReport],
    selected_count: int,
    spent_usd: float,
) -> Path:
    pages = _page_images(job_dir)
    lines: list[str] = [
        "<!doctype html>",
        '<html lang="it">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta http-equiv="Content-Security-Policy" '
        "content=\"default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'\">",
        "<title>Logos — anteprima</title>",
        "<style>",
        "body{font-family:system-ui,sans-serif;margin:2rem;background:#111;color:#eee;line-height:1.5}",
        "h1,h2,h3{line-height:1.2} h2{border-bottom:1px solid #333;padding-bottom:.3rem;margin-top:2rem}",
        ".meta{color:#aaa} .grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:1rem}",
        ".page{border:1px solid #333;border-radius:8px;padding:1rem;margin:1rem 0}",
        ".page img{max-width:100%;height:auto;border:1px solid #444;border-radius:4px}",
        "pre{white-space:pre-wrap;word-wrap:break-word;background:#181818;padding:.8rem;border-radius:6px;max-height:70vh;overflow:auto}",
        "table{border-collapse:collapse;width:100%;margin:.5rem 0} th,td{border:1px solid #333;padding:.35rem;text-align:left;vertical-align:top}",
        ".ok{color:#6ee7a8}.warn{color:#f4c56a}.bad{color:#ff8a8a} .tag{display:inline-block;background:#222;border:1px solid #444;border-radius:999px;padding:0 .5rem;margin-right:.3rem;font-size:.85rem}",
        "@media (max-width:900px){.grid{grid-template-columns:1fr}body{margin:1rem}}",
        "</style>",
        "</head><body>",
        f"<h1>Logos — {html.escape(job.subject or 'documento')}</h1>",
        f'<p class="meta">Sorgente: <code>{html.escape(Path(job.source_path).name)}</code> · '
        f"Modalità: {html.escape(plan.mode)} · Note: {len(plan.notes)} · "
        f"Link selezionati: {selected_count} · Costo registrato: ${spent_usd:.4f}</p>",
        '<p class="meta">Questa anteprima è locale. Il testo è mostrato come testo semplice, '
        "non come HTML: le istruzioni contenute nei documenti non vengono eseguite.</p>",
    ]
    if job.source_format.value == "pdf":
        lines.append(
            '<p class="warn">PDF: la trascrizione è generata da un modello vision. '
            "Le formule non sono verificate automaticamente: controlla ogni pagina segnalata.</p>"
        )
    lines.append("<h2>Note previste</h2><table><thead><tr><th>Nota</th><th>Cartella</th>"
                 "<th>Tipo</th><th>Blocchi</th></tr></thead><tbody>")
    for note in plan.notes:
        lines.append(
            "<tr>"
            f"<td>{html.escape(note.title)}</td>"
            f"<td>{html.escape(note.chapter)}</td>"
            f"<td>{html.escape(note.kind.value)}</td>"
            f"<td>{len(note.block_ids)}</td>"
            "</tr>"
        )
    lines.append("</tbody></table>")

    links = [link for link in plan.links if link.status == "selected"]
    lines.append("<h2>Link selezionati</h2>")
    if links:
        lines.append("<table><thead><tr><th>Da</th><th>Testo</th><th>A</th><th>Tipo</th></tr></thead><tbody>")
        notes = {note.id: note for note in plan.notes}
        for link in links:
            source_note = notes.get(link.source_note)
            lines.append(
                "<tr>"
                f"<td>{html.escape(source_note.title if source_note else link.source_note)}</td>"
                f"<td>{html.escape(link.anchor)}</td>"
                f"<td>{html.escape(link.target_link or link.target_note)}</td>"
                f"<td>{html.escape(link.kind.value)}</td>"
                "</tr>"
            )
        lines.append("</tbody></table>")
    else:
        lines.append("<p>Nessun link selezionato.</p>")

    rejected = [link for link in plan.links if link.status == "rejected"]
    if rejected:
        lines.append(f"<p class=\"meta\">{len(rejected)} proposte scartate dal limite o dal filtro.</p>")

    if pages:
        lines.append("<h2>Pagine e trascrizione</h2>")
        report_by_page = {report.page: report for report in reports}
        for page in sorted(pages):
            report = report_by_page.get(page)
            lines.append('<section class="page">')
            lines.append(f"<h3>Pagina {page}</h3>")
            if report:
                lines.append(
                    f'<p class="meta">Copertura parole: {_badge(report.coverage)} · '
                    f"Formule: {report.formula_count} · "
                    f"{'rivista' if report.reviewed else 'da rivedere'} · "
                    f"{'testo layer presente' if report.has_text_layer else 'solo immagine'}</p>"
                )
            lines.append('<div class="grid"><div>')
            for image in pages[page]:
                rel = image.relative_to(job_dir).as_posix()
                lines.append(
                    f'<figure><img src="{html.escape(rel)}" alt="pagina {page}">'
                    f"<figcaption class=\"meta\">{html.escape(image.name)}</figcaption></figure>"
                )
            lines.append("</div><div>")
            lines.append(f"<pre>{html.escape(_transcription(job_dir, page))}</pre>")
            lines.append("</div></div></section>")
    elif job.source_format.value != "pdf":
        lines.append("<h2>Testo convertito</h2>")
        source = (job_dir / "source.md").read_text(encoding="utf-8") if (job_dir / "source.md").exists() else ""
        lines.append(f"<pre>{html.escape(source)}</pre>")

    lines.append("</body></html>")
    path = job_dir / "preview.html"
    atomic_write_text(path, "\n".join(lines))
    return path

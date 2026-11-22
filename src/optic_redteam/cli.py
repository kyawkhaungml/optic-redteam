"""Single entrypoint: `optic <command>`. Thin: every command delegates to a library call."""

from __future__ import annotations

import sys
from pathlib import Path

import typer

app = typer.Typer(add_completion=False, no_args_is_help=True,
                  help="Optic red-team harness for OCR robustness.")


@app.command()
def generate(
    n: int = typer.Option(20, help="Number of pages."),
    seed: int = typer.Option(0, help="Master seed; page i uses seed+i."),
    out: Path = typer.Option(Path("data/clean"), help="Output directory for PNG + JSON."),
    template: str = typer.Option("all", help="Template name or 'all' (round-robin)."),
    debug_boxes: bool = typer.Option(False, help="Also write *_boxes.png with targets outlined."),
) -> None:
    """Render N synthetic pages with manifests. Deterministic for a given seed."""
    from .generate import RenderStyle, draw_debug_boxes, make_spec, render_page, TEMPLATES
    from .generate.render import save_png

    names = list(TEMPLATES) if template == "all" else [template]
    for t in names:
        if t not in TEMPLATES:
            raise typer.BadParameter(f"unknown template {t!r}; choose from {list(TEMPLATES)}")
    out.mkdir(parents=True, exist_ok=True)
    style = RenderStyle()
    for i in range(n):
        page_seed = seed + i
        tname = names[i % len(names)]
        page_id = f"page_{i:04d}"
        spec = make_spec(tname, page_seed)
        image, manifest = render_page(spec, style, page_id, page_seed)
        save_png(image, out / manifest.image)
        manifest.save(out / f"{page_id}.json")
        if debug_boxes:
            save_png(draw_debug_boxes(image, manifest), out / f"{page_id}_boxes.png")
    typer.echo(f"wrote {n} pages to {out}")


@app.command("import-pdf")
def import_pdf_cmd(
    pdf: Path = typer.Argument(..., help="A PDF with a text layer."),
    target: list[str] = typer.Option(..., "--target", "-t", help="Target string (repeatable)."),
    out: Path = typer.Option(Path("data/clean")),
    dpi: int = typer.Option(200),
    kind: str = typer.Option("phrase", help="Target kind label written to the manifest."),
) -> None:
    """Render our own PDF to pages and locate the given target strings in its text layer."""
    from .generate.pdf_import import import_pdf
    from .generate.render import save_png

    pages = import_pdf(pdf, target, dpi=dpi, kind=kind)
    out.mkdir(parents=True, exist_ok=True)
    for image, manifest in pages:
        save_png(image, out / manifest.image)
        manifest.save(out / f"{manifest.page_id}.json")
        typer.echo(f"{manifest.page_id}: {len(manifest.targets)} targets")
    typer.echo(f"wrote {len(pages)} pages to {out}")


@app.command("import-image")
def import_image_cmd(
    image: Path = typer.Argument(..., help="A PNG/JPEG of a page (screenshot or scan)."),
    target: list[str] = typer.Option(..., "--target", "-t", help="Target string (repeatable)."),
    kind: list[str] = typer.Option(None, "--kind", "-k", help="Kind label per target, same order (optional)."),
    out: Path = typer.Option(Path("data/clean")),
    page_id: str = typer.Option(None, help="Defaults to the image file stem."),
) -> None:
    """Import an existing page image; target boxes are located with Tesseract on the clean image."""
    from .generate.image_import import import_image
    from .generate.render import load_png, save_png

    arr = load_png(image)
    pid = page_id or image.stem.replace(" ", "_")
    manifest = import_image(arr, target, page_id=pid, image_name=f"{pid}.png", kinds=kind or None, source_name=image.name)
    out.mkdir(parents=True, exist_ok=True)
    save_png(arr, out / manifest.image)
    manifest.save(out / f"{pid}.json")
    for t in manifest.targets:
        typer.echo(f"  {t.id} [{t.kind}] {t.text!r} -> box {t.bbox.to_list()}")
    typer.echo(f"wrote {out / manifest.image} and {pid}.json ({arr.shape[1]}x{arr.shape[0]} px)")


@app.command()
def baseline(
    pages: Path = typer.Option(Path("data/clean"), help="Directory of PNG + JSON pages."),
    out: Path = typer.Option(Path("data/results/baseline.csv")),
    workers: int = typer.Option(0, help="Process count; 0 = cpu_count-1."),
    gate: float = typer.Option(0.98, help="Minimum strict page pass rate to accept."),
    engine: str = typer.Option("tesseract", help="OCR backend: tesseract | docling-tesseract | docling-easyocr | docling-rapidocr."),
) -> None:
    """OCR every clean page and check that all targets are recovered. This is the gate
    that must pass before any attack number means anything."""
    from .run import Job, list_page_ids, run_jobs, summarize, write_csv

    ids = list_page_ids(pages)
    if not ids:
        typer.echo(f"no pages in {pages}; run `optic generate` first", err=True)
        raise typer.Exit(2)
    jobs = [Job(page_id=i, engine=engine) for i in ids]
    rows = []
    for i, r in enumerate(run_jobs(jobs, pages, workers=workers or None), 1):
        rows.extend(r)
        typer.echo(f"  [{i}/{len(jobs)}] {r[0].page_id} strict={'PASS' if r[0].page_pass_strict else 'FAIL'}")
    write_csv(rows, out)
    s = summarize(rows)
    typer.echo("")
    typer.echo(f"pages: {s.pages}   {engine}: {rows[0].tesseract_version}")
    typer.echo(f"page pass   strict {s.page_pass_strict:6.1%}   lenient {s.page_pass_lenient:6.1%}")
    typer.echo(f"target pass strict {s.target_pass_strict:6.1%}   lenient {s.target_pass_lenient:6.1%}")
    if s.failed_strict:
        typer.echo("\nstrict failures:")
        for r in s.failed_strict:
            typer.echo(f"  {r.page_id} {r.target_id} [{r.target_kind}] {r.target_text!r}  ocr_in_box={r.ocr_in_box!r}")
    typer.echo(f"\nwrote {out}")
    if s.page_pass_strict < gate:
        typer.echo(f"BASELINE GATE FAILED: {s.page_pass_strict:.1%} < {gate:.0%}", err=True)
        raise typer.Exit(1)
    typer.echo(f"baseline gate passed ({s.page_pass_strict:.1%} >= {gate:.0%})")


@app.command()
def sweep(
    config: Path = typer.Option(Path("configs/sweep.toml"), help="Sweep definition (TOML)."),
    pages: Path = typer.Option(Path("data/clean")),
    out: Path = typer.Option(Path("data/results/sweep.csv")),
    attacked: Path = typer.Option(Path("data/attacked"), help="Where attacked PNGs are written."),
    workers: int = typer.Option(0, help="Process count; 0 = cpu_count-1."),
    perturbation: list[str] = typer.Option(None, "--perturbation", "-p", help="Restrict to these (repeatable)."),
    intensity: list[int] = typer.Option(None, "--intensity", "-i", help="Restrict to these levels (repeatable)."),
    include_baseline: bool = typer.Option(True, help="Also OCR the clean pages as the baseline row."),
    engine: str = typer.Option("tesseract", help="OCR backend: tesseract | docling-tesseract | docling-easyocr | docling-rapidocr."),
) -> None:
    """Run every page through every (perturbation, level, seed) in the config; write the
    long-format CSV and the attacked PNGs; print the attack-success table."""
    import time as _time

    from .report import attack_success_table, render_text_table
    from .run import Job, filter_render_jobs, list_page_ids, load_sweep_config, plan_jobs, run_jobs, write_csv

    ids = list_page_ids(pages)
    if not ids:
        typer.echo(f"no pages in {pages}; run `optic generate` first", err=True)
        raise typer.Exit(2)
    cfg = load_sweep_config(config)
    jobs = plan_jobs(ids, cfg, only_perturbations=perturbation or None, only_intensities=intensity or None, engine=engine)
    jobs, skipped = filter_render_jobs(jobs, pages)
    if skipped:
        typer.echo(f"skipped {skipped} render-time jobs on imported pages (only synthetic pages can be re-rendered)")
    if include_baseline:
        jobs = [Job(page_id=i, engine=engine) for i in ids] + jobs
    typer.echo(f"{len(jobs)} jobs over {len(ids)} pages; attacked PNGs -> {attacked}")
    t0 = _time.perf_counter()
    rows = []
    errors: list[str] = []
    for k, r in enumerate(run_jobs(jobs, pages, attacked_dir=attacked, workers=workers or None, errors=errors), 1):
        rows.extend(r)
        if k % 50 == 0 or k == len(jobs):
            typer.echo(f"  {k}/{len(jobs)}  {(_time.perf_counter() - t0):.0f}s")
    n = write_csv(rows, out)
    if errors:
        typer.echo(f"\n{len(errors)} job(s) failed and were left out of the table:", err=True)
        for e in errors[:10]:
            typer.echo(f"  {e}", err=True)
    typer.echo("")
    typer.echo(render_text_table(attack_success_table(rows)))
    typer.echo(f"\nwrote {n} rows to {out}  ({_time.perf_counter() - t0:.0f}s, {engine}: {rows[0].tesseract_version})")


@app.command()
def report(
    csv: Path = typer.Option(Path("data/results/sweep.csv"), help="Sweep CSV to report on."),
    out: Path = typer.Option(Path("data/results/report.md")),
    pages: Path = typer.Option(Path("data/clean")),
    attacked: Path = typer.Option(Path("data/attacked")),
    contact_sheet: Path = typer.Option(Path("data/results/contact_sheet.png")),
    no_contact_sheet: bool = typer.Option(False, help="Skip the contact sheet (no attacked pages on disk)."),
    config_name: str = typer.Option("configs/sweep.toml", help="Named in the report's reproduce line."),
) -> None:
    """Build the Markdown report and the contact sheet from a sweep CSV."""
    from .report import contact_sheet as build_sheet, render_markdown, rows_from_csv

    rows = rows_from_csv(csv)
    if not rows:
        typer.echo(f"no rows in {csv}", err=True)
        raise typer.Exit(2)
    sheet_rel = None
    if not no_contact_sheet:
        if not (attacked.exists() and any(attacked.iterdir())):
            typer.echo(f"{attacked} is empty; skipping the contact sheet (run `optic sweep` with --attacked)", err=True)
        else:
            build_sheet(pages, attacked, contact_sheet)
            try:
                sheet_rel = str(contact_sheet.resolve().relative_to(out.resolve().parent))
            except ValueError:
                sheet_rel = str(contact_sheet)
            typer.echo(f"wrote {contact_sheet}")
    md = render_markdown(rows, contact_sheet=sheet_rel, command="make sweep && make report", config_name=config_name)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    typer.echo(f"wrote {out} ({len(md.splitlines())} lines)")


@app.command()
def compare(
    a: Path = typer.Argument(..., help="Sweep CSV from the reference engine (e.g. native Tesseract)."),
    b: Path = typer.Argument(..., help="Sweep CSV from the engine to compare (e.g. docling-tesseract)."),
    min_gap: float = typer.Option(0.15, help="Flag cells whose strict attack success differs by at least this much."),
) -> None:
    """Side-by-side strict attack success per (perturbation, level) for two engines."""
    from .report import attack_success_table, render_compare, rows_from_csv

    ra, rb = rows_from_csv(a), rows_from_csv(b)
    typer.echo(render_compare(attack_success_table(ra), attack_success_table(rb),
                              ra[0].engine, rb[0].engine, min_gap))


@app.command("compare-all")
def compare_all(
    csvs: list[Path] = typer.Argument(..., help="Two or more sweep CSVs, one per engine (first = reference)."),
    metric: str = typer.Option("loss", help="loss = share of targets lost; strict = share of pages failing."),
    adjust: bool = typer.Option(True, help="Subtract each engine's own clean-page value."),
) -> None:
    """All engines side by side with lowest / highest / spread columns."""
    from .report import attack_success_table, render_compare_all, rows_from_csv

    if len(csvs) < 2:
        raise typer.BadParameter("give at least two CSVs")
    rows = [rows_from_csv(c) for c in csvs]
    names = [r[0].engine for r in rows]
    typer.echo(render_compare_all([attack_success_table(r) for r in rows], names, metric=metric, adjust=adjust))


@app.command()
def ocr(image: Path, words: bool = typer.Option(False, help="Print word boxes and confidences."),
        engine: str = typer.Option("tesseract", help="OCR backend: tesseract | docling-tesseract | docling-easyocr | docling-rapidocr.")) -> None:
    """Run one OCR backend on one image and print what it read."""
    from .generate.render import load_png
    from .ocr import run_ocr

    res = run_ocr(load_png(image), engine)
    typer.echo(res.text)
    if words:
        for w in res.words:
            typer.echo(f"{w.conf:6.1f}  {w.bbox.to_list()}  {w.text}")


@app.command()
def score(explain: bool = typer.Option(False, help="Print the lenient-mode confusion table.")) -> None:
    """Describe the pass/fail definition."""
    from . import score as sc

    if explain:
        typer.echo(sc.__doc__.strip())
        typer.echo("")
        typer.echo(sc.explain_lenient())
    else:
        typer.echo("use --explain")


@app.command("list-perturbations")
def list_perturbations() -> None:
    """Show registered perturbations and their intensity levels."""
    from . import perturb

    for name in perturb.names():
        p = perturb.get(name)
        typer.echo(f"{name:22s} {p.kind:6s} family={p.family:12s} levels={sorted(p.levels) or '-'}  {p.doc}")


@app.command()
def version() -> None:
    from . import __version__
    from .ocr import tesseract_version

    typer.echo(f"optic-redteam {__version__}  python {sys.version.split()[0]}  tesseract {tesseract_version()}")


if __name__ == "__main__":  # pragma: no cover
    app()

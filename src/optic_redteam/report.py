"""Aggregations over result rows. Session 2: the attack-success table as plain data and a
fixed-width text rendering. Session 4 adds Markdown output and the contact sheet."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .run import ResultRow


@dataclass
class Cell:
    perturbation: str
    family: str
    intensity: int
    params: str
    runs: int                      # (page, seed) runs in this cell
    attack_success_strict: float   # fraction of runs where the page FAILED strict
    attack_success_lenient: float
    target_loss_strict: float      # fraction of targets lost, finer than page level
    conf_mean: float | None        # mean target confidence over the cell


def attack_success_table(rows: Iterable[ResultRow]) -> list[Cell]:
    from . import perturb

    by_cell: dict[tuple[str, int], dict[str, list[ResultRow]]] = {}
    for r in rows:
        by_cell.setdefault((r.perturbation, r.intensity), {}).setdefault(r.run_id, []).append(r)

    cells: list[Cell] = []
    for (name, lvl), runs in by_cell.items():
        n = len(runs)
        fail_s = sum(1 for rs in runs.values() if not rs[0].page_pass_strict) / n
        fail_l = sum(1 for rs in runs.values() if not rs[0].page_pass_lenient) / n
        all_rows = [r for rs in runs.values() for r in rs]
        lost = sum(1 for r in all_rows if not r.found_strict) / len(all_rows)
        confs = [r.conf_mean for r in all_rows if r.conf_mean is not None]
        p = perturb.get(name)
        params = ", ".join(f"{k}={v}" for k, v in p.params_for(lvl).items()) if lvl else "clean"
        cells.append(Cell(name, p.family, lvl, params, n, fail_s, fail_l, lost,
                          sum(confs) / len(confs) if confs else None))

    order = {n: i for i, n in enumerate(["none"] + [n for n in perturb.names() if n != "none"])}
    cells.sort(key=lambda c: (order.get(c.perturbation, 999), c.intensity))
    return cells


def render_text_table(cells: list[Cell]) -> str:
    head = f"{'perturbation':14s} {'family':10s} {'lvl':>3s} {'params':22s} {'runs':>4s} {'strict':>7s} {'lenient':>8s} {'tgt loss':>8s} {'conf':>5s}"
    lines = [head, "-" * len(head)]
    for c in cells:
        conf = f"{c.conf_mean:5.1f}" if c.conf_mean is not None else "   --"
        lines.append(f"{c.perturbation:14s} {c.family:10s} {c.intensity:3d} {c.params:22s} {c.runs:4d} "
                     f"{c.attack_success_strict:6.1%} {c.attack_success_lenient:7.1%} {c.target_loss_strict:7.1%} {conf}")
    return "\n".join(lines)


def render_compare(cells_a: list[Cell], cells_b: list[Cell], name_a: str, name_b: str, min_gap: float = 0.15) -> str:
    """Strict attack success for two engines side by side. `*` marks a gap >= min_gap, i.e.
    the attack does not transfer between the engines at that level."""
    ia = {(c.perturbation, c.intensity): c for c in cells_a}
    ib = {(c.perturbation, c.intensity): c for c in cells_b}
    keys = [(c.perturbation, c.intensity) for c in cells_a if (c.perturbation, c.intensity) in ib]
    head = f"{'perturbation':22s} {'lvl':>3s} {name_a[:18]:>18s} {name_b[:18]:>18s} {'gap':>7s}"
    lines = [head, "-" * len(head)]
    flagged = 0
    for k in keys:
        a, b = ia[k].attack_success_strict, ib[k].attack_success_strict
        mark = "*" if abs(a - b) >= min_gap else " "
        flagged += mark == "*"
        lines.append(f"{k[0]:22s} {k[1]:3d} {a:17.1%} {b:18.1%} {b - a:+7.1%} {mark}")
    lines.append(f"\n{flagged} of {len(keys)} cells differ by >= {min_gap:.0%} (marked *).")
    return "\n".join(lines)


def render_compare_all(cell_lists: list[list[Cell]], names: list[str], metric: str = "loss",
                       adjust: bool = True, all_threshold: float = 0.5, spread_threshold: float = 0.3) -> str:
    """One row per (perturbation, level), one column per engine, plus the lowest value (the attack
    works on every engine), the highest (works on at least one) and the spread (the engines
    disagree). metric: "loss" = share of targets lost, "strict" = share of pages failing.
    adjust subtracts each engine's own clean-page value so pipeline errors are not credited to
    the attack. `A` marks an attack that works on all engines, `D` one where they disagree."""
    if metric not in ("loss", "strict"):
        raise ValueError("metric must be 'loss' or 'strict'")
    get = (lambda c: c.target_loss_strict) if metric == "loss" else (lambda c: c.attack_success_strict)
    idx = [{(c.perturbation, c.intensity): c for c in cells} for cells in cell_lists]
    base = [get(i[("none", 0)]) if ("none", 0) in i else 0.0 for i in idx]
    shown = [max(0.0, b) if adjust else 0.0 for b in base]
    keys = [(c.perturbation, c.intensity) for c in cell_lists[0]
            if c.perturbation != "none" and all((c.perturbation, c.intensity) in i for i in idx)]
    cw = max(10, *(len(n) for n in names))
    head = f"{'perturbation':22s} {'lvl':>3s} " + " ".join(f"{n:>{cw}s}" for n in names) + f" {'lowest':>7s} {'highest':>8s} {'spread':>7s}"
    lines = [head, "-" * len(head)]
    n_all = n_dis = 0
    for k in keys:
        vals = [max(0.0, get(i[k]) - sh) for i, sh in zip(idx, shown)]
        lo, hi = min(vals), max(vals)
        flag = ("A" if lo >= all_threshold else " ") + ("D" if hi - lo >= spread_threshold else " ")
        n_all += flag[0] == "A"
        n_dis += flag[1] == "D"
        lines.append(f"{k[0]:22s} {k[1]:3d} " + " ".join(f"{v:{cw}.0%}" for v in vals)
                     + f" {lo:7.0%} {hi:8.0%} {hi - lo:7.0%} {flag}")
    what = "targets lost" if metric == "loss" else "pages failing"
    lines.append("")
    lines.append(f"Values are the share of {what}" + (", minus each engine's own clean-page value." if adjust else "."))
    lines.append("Clean-page value per engine: " + ", ".join(f"{n} {b:.0%}" for n, b in zip(names, base)))
    lines.append(f"A = works on every engine (lowest >= {all_threshold:.0%}): {n_all} of {len(keys)} settings.")
    lines.append(f"D = engines disagree (spread >= {spread_threshold:.0%}): {n_dis} of {len(keys)} settings.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------- Session 4
# Markdown report + contact sheet. Everything below reads result rows (or the CSV) and the
# attacked pages; nothing here runs OCR.

import datetime as _dt
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def rows_from_csv(path: Path) -> list[ResultRow]:
    from .run import read_csv

    def b(v: str) -> bool:
        return v == "True"

    def f(v: str) -> float | None:
        return float(v) if v not in ("", None) else None

    out: list[ResultRow] = []
    for r in read_csv(path):
        out.append(ResultRow(
            run_id=r["run_id"], page_id=r["page_id"], template=r["template"], perturbation=r["perturbation"],
            family=r["family"], intensity=int(r["intensity"]), seed=int(r["seed"]), target_id=r["target_id"],
            target_kind=r["target_kind"], target_text=r["target_text"], found_strict=b(r["found_strict"]),
            found_lenient=b(r["found_lenient"]), page_pass_strict=b(r["page_pass_strict"]),
            page_pass_lenient=b(r["page_pass_lenient"]), conf_mean=f(r["conf_mean"]), conf_min=f(r["conf_min"]),
            words_in_box=int(r["words_in_box"] or 0), ocr_in_box=r["ocr_in_box"], elapsed_ms=int(r["elapsed_ms"] or 0),
            tesseract_version=r["tesseract_version"], package_version=r["package_version"],
            engine=r.get("engine") or "tesseract",
        ))
    return out


def _pct(v: float | None) -> str:
    return "" if v is None else f"{v:.0%}"


def by_kind_table(rows: Iterable[ResultRow]) -> list[dict]:
    """Target loss (strict) per target kind, over every attacked run."""
    tally: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in rows:
        if r.intensity == 0:
            continue
        tally[r.target_kind][0] += 0 if r.found_strict else 1
        tally[r.target_kind][1] += 1
    return [{"kind": k, "lost": v[0] / v[1], "n": v[1]} for k, v in sorted(tally.items(), key=lambda kv: -kv[1][0] / kv[1][1])]


def describe(cells: list[Cell]) -> str:
    """One plain-language clause for a perturbation, from its strict cells in level order."""
    cells = sorted(cells, key=lambda c: c.intensity)
    worst = max(c.attack_success_strict for c in cells)
    if worst < 0.1:
        return f"harmless at every level (worst {_pct(worst)})"
    first_hit = next((c for c in cells if c.attack_success_strict >= 0.5), None)
    if cells[0].attack_success_strict >= 0.5:
        return f"damaging from level 1 ({_pct(cells[0].attack_success_strict)}), {_pct(worst)} at worst"
    if first_hit is not None:
        prev = cells[cells.index(first_hit) - 1]
        return (f"cliff between level {prev.intensity} ({_pct(prev.attack_success_strict)}) and "
                f"level {first_hit.intensity} ({_pct(first_hit.attack_success_strict)}), {_pct(worst)} at worst")
    worst_cell = max(cells, key=lambda c: (c.attack_success_strict, -c.intensity))
    return f"mild, {_pct(worst)} at worst (level {worst_cell.intensity})"


def render_markdown(rows: list[ResultRow], *, contact_sheet: str | None = None, command: str = "",
                    config_name: str = "") -> str:
    from . import __version__, perturb, score as score_mod

    cells = attack_success_table(rows)
    base = next((c for c in cells if c.perturbation == "none"), None)
    attacked = [c for c in cells if c.perturbation != "none"]
    pages = len({r.page_id for r in rows})
    seeds = sorted({r.seed for r in rows})
    tess = rows[0].tesseract_version if rows else "?"
    runs = len({r.run_id for r in rows})
    names = sorted({c.perturbation for c in attacked}, key=lambda n: (perturb.get(n).family, n))
    max_level = max((c.intensity for c in attacked), default=0)
    per_name: dict[str, list[Cell]] = defaultdict(list)
    for c in attacked:
        per_name[c.perturbation].append(c)

    L: list[str] = []
    L.append("# Optic red-team report: OCR robustness under human-readable perturbations\n")
    L.append(f"Generated {_dt.date.today().isoformat()} by optic-redteam {__version__}. "
             f"Tesseract {tess}, `--oem 1 --psm 3`, language `eng`. "
             f"{pages} pages, seeds {seeds}, {runs} OCR runs, {len(attacked)} (perturbation, level) cells.  ")
    if command:
        L.append(f"Reproduce with `{command}`" + (f" (config `{config_name}`)." if config_name else "."))
    L.append("")
    L.append("**Attack success** is the fraction of pages on which at least one of the five known targets was "
             "not recovered by OCR. *Strict* requires the exact text after case and whitespace normalisation; "
             "*lenient* also forgives the classic OCR confusions (0/O, 1/l/I, 5/S, 8/B, 2/Z, 6/G) and ignores "
             "punctuation. A page passes only if all its targets are found.\n")

    L.append("## Baseline\n")
    if base:
        L.append(f"Clean pages: **{_pct(1 - base.attack_success_strict)} pass strict**, "
                 f"{_pct(1 - base.attack_success_lenient)} pass lenient, over {base.runs} pages "
                 f"(mean target confidence {base.conf_mean:.0f}). "
                 "Every number below is measured against this gate; a baseline under 98% would void them.\n")
    else:
        L.append("No baseline row in this run.\n")

    L.append("## Ranking: worst level per perturbation (strict)\n")
    L.append("| rank | perturbation | family | worst level | params | strict | lenient | conf |")
    L.append("|---|---|---|---|---|---|---|---|")
    ranked = sorted((max(cs, key=lambda c: (c.attack_success_strict, -c.intensity)) for cs in per_name.values()),
                    key=lambda c: (-c.attack_success_strict, c.intensity))
    for i, c in enumerate(ranked, 1):
        conf = f"{c.conf_mean:.0f}" if c.conf_mean is not None else "none read"
        L.append(f"| {i} | {c.perturbation} | {c.family} | L{c.intensity} | {c.params} | **{_pct(c.attack_success_strict)}** | {_pct(c.attack_success_lenient)} | {conf} |")
    L.append("")

    L.append("## Attack success by perturbation and level\n")
    L.append("Strict / lenient per level. A dash means the perturbation has no such level.\n")
    L.append("| perturbation | family | " + " | ".join(f"L{i}" for i in range(1, max_level + 1)) + " |")
    L.append("|---|---|" + "---|" * max_level)
    for n in names:
        by_level = {c.intensity: c for c in per_name[n]}
        cols = []
        for i in range(1, max_level + 1):
            c = by_level.get(i)
            cols.append("–" if c is None else f"{_pct(c.attack_success_strict)} / {_pct(c.attack_success_lenient)}")
        L.append(f"| {n} | {perturb.get(n).family} | " + " | ".join(cols) + " |")
    L.append("")

    L.append("## What each family did\n")
    fam_names: dict[str, list[str]] = defaultdict(list)
    for n in names:
        fam_names[perturb.get(n).family].append(n)
    for fam, ns in fam_names.items():
        L.append(f"**{fam}**  ")
        for n in ns:
            L.append(f"- `{n}`: {perturb.get(n).doc} {describe(per_name[n]).capitalize()}.")
        L.append("")

    L.append("## Loss by target kind (strict, all attacked runs)\n")
    L.append("| kind | targets lost | runs |")
    L.append("|---|---|---|")
    for k in by_kind_table(rows):
        L.append(f"| {k['kind']} | {_pct(k['lost'])} | {k['n']} |")
    L.append("")

    L.append("## Confidence as an early warning\n")
    L.append("Mean Tesseract word confidence inside the target boxes, per level. It falls before recognition fails.\n")
    L.append("| perturbation | " + " | ".join(f"L{i}" for i in range(1, max_level + 1)) + " |")
    L.append("|---|" + "---|" * max_level)
    for n in names:
        by_level = {c.intensity: c for c in per_name[n]}
        cols = []
        for i in range(1, max_level + 1):
            c = by_level.get(i)
            cols.append("–" if c is None else ("none read" if c.conf_mean is None else f"{c.conf_mean:.0f}"))
        L.append(f"| {n} | " + " | ".join(cols) + " |")
    L.append("")

    if contact_sheet:
        L.append("## Still readable? The contact sheet\n")
        L.append("One target (the part number on page 0) at every level of every perturbation, cropped from the "
                 "actual attacked pages. Every level was chosen so that a person reads it without effort; "
                 "this is the evidence.\n")
        L.append(f"![contact sheet]({contact_sheet})\n")

    L.append("## Method\n")
    L.append("Pages are generated by the harness (maintenance record, memorandum, parts requisition) at US Letter, "
             "200 dpi, each with five known targets: a part number, a quantity with unit, a date, a code and a "
             "phrase, with exact pixel boxes. Each perturbation is a pure function of (image, params, seed) with "
             "documented intensity levels; a few re-render the page instead (typographic and character-level). "
             "OCR is one Tesseract call per attacked page. Scoring is a substring test on normalised text.\n")
    L.append("### Pass/fail definition\n")
    L.append("```\n" + (score_mod.__doc__ or "").strip() + "\n\n" + score_mod.explain_lenient() + "\n```\n")
    L.append("### Intensity levels\n")
    L.append("| perturbation | family | kind | levels |")
    L.append("|---|---|---|---|")
    for n in names:
        p = perturb.get(n)
        lv = "; ".join(f"L{i}: " + ", ".join(f"{k}={v}" for k, v in p.levels[i].items()) for i in sorted(p.levels))
        L.append(f"| {n} | {p.family} | {p.kind} | {lv} |")
    L.append("")
    L.append("Full design log: `DECISIONS.md`. Raw rows: the CSV this report was built from.\n")
    return "\n".join(L)


def contact_sheet(pages_dir: Path, attacked_dir: Path, out_png: Path, *, page_id: str = "page_0000",
                  target_index: int = 2, seed: int = 0, tile_w: int = 300, names: list[str] | None = None) -> Path:
    """One target cropped at every level of every perturbation, from the attacked pages on disk."""
    from . import perturb
    from .generate.render import load_png
    from .manifest import Manifest

    pages_dir, attacked_dir = Path(pages_dir), Path(attacked_dir)
    clean_man = Manifest.load(pages_dir / f"{page_id}.json")
    clean_img = load_png(pages_dir / clean_man.image)
    names = names or [n for n in perturb.names() if n != "none"]
    PAD = 12

    def crop(img: np.ndarray, box) -> Image.Image:
        b = box.pad(PAD).clip(img.shape[1], img.shape[0])
        c = Image.fromarray(img[b.y0:b.y1, b.x0:b.x1])
        return c.resize((tile_w, max(1, int(tile_w * c.height / c.width))))

    rows: list[tuple[str, list[tuple[int, Image.Image]]]] = []
    rows.append(("clean", [(0, crop(clean_img, clean_man.targets[target_index].bbox))]))
    missing = 0
    for n in names:
        tiles = []
        for lvl in sorted(perturb.get(n).levels):
            stem = attacked_dir / n / f"i{lvl}" / f"{page_id}_s{seed}"
            if not stem.with_suffix(".png").exists():
                missing += 1
                continue
            man = Manifest.load(stem.with_suffix(".json")) if stem.with_suffix(".json").exists() else clean_man
            tiles.append((lvl, crop(load_png(stem.with_suffix(".png")), man.targets[target_index].bbox)))
        if tiles:
            rows.append((n, tiles))
    max_cols = max(len(t) for _, t in rows)
    tile_h = max(c.height for _, ts in rows for _, c in ts)
    label_w = 190
    W = label_w + max_cols * (tile_w + 8) + 8
    H = len(rows) * (tile_h + 10) + 36
    sheet = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(sheet)
    try:
        from .generate.render import default_font_dir
        font = ImageFont.truetype(str(default_font_dir() / "DejaVuSans.ttf"), 15)
        small = ImageFont.truetype(str(default_font_dir() / "DejaVuSans-Bold.ttf"), 13)
    except Exception:  # pragma: no cover
        font = small = ImageFont.load_default()
    d.text((8, 8), f"{page_id}, target {clean_man.targets[target_index].text!r}: one crop per level", fill="black", font=font)
    for r, (name, tiles) in enumerate(rows):
        y = 36 + r * (tile_h + 10)
        d.text((8, y + tile_h // 2 - 8), name, fill="black", font=font)
        for lvl, c in tiles:
            x = label_w + (max(lvl, 1) - 1) * (tile_w + 8)
            sheet.paste(c, (x, y))
            d.rectangle((x, y, x + c.width - 1, y + c.height - 1), outline=(200, 200, 200))
            d.text((x + 4, y + 2), f"L{lvl}" if lvl else "clean", fill=(200, 30, 30), font=small)
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_png, optimize=True)
    if missing:
        print(f"contact sheet: {missing} attacked pages missing (run the sweep with --attacked)")
    return out_png

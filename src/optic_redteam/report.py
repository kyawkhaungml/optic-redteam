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

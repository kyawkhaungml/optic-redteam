"""Sweep executor: (page, perturbation, intensity, seed) -> result rows.

One Job is one OCR call. Jobs are independent, so they run in a process pool. Results
are long-format rows, one per target, so every aggregation in report.py is a group-by.
"""

from __future__ import annotations

import csv
import os
import time
import tomllib
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Iterable, Iterator

from . import __version__, perturb
from .generate.render import load_png
from .manifest import Manifest, Target
from .ocr import run_ocr
from .score import score_page

CSV_FIELDS = [
    "run_id", "page_id", "template", "perturbation", "family", "intensity", "seed",
    "target_id", "target_kind", "target_text",
    "found_strict", "found_lenient", "page_pass_strict", "page_pass_lenient",
    "conf_mean", "conf_min", "words_in_box", "ocr_in_box",
    "elapsed_ms", "tesseract_version", "package_version", "engine",
]


@dataclass(frozen=True)
class Job:
    page_id: str
    perturbation: str = "none"
    intensity: int = 0
    seed: int = 0
    engine: str = "tesseract"

    @property
    def run_id(self) -> str:
        return f"{self.page_id}__{self.perturbation}__i{self.intensity}__s{self.seed}"


@dataclass
class ResultRow:
    run_id: str
    page_id: str
    template: str
    perturbation: str
    family: str
    intensity: int
    seed: int
    target_id: str
    target_kind: str
    target_text: str
    found_strict: bool
    found_lenient: bool
    page_pass_strict: bool
    page_pass_lenient: bool
    conf_mean: float | None
    conf_min: float | None
    words_in_box: int
    ocr_in_box: str
    elapsed_ms: int
    tesseract_version: str     # version string of the OCR stack (engine-specific)
    package_version: str
    engine: str = "tesseract"


def run_job(job: Job, pages_dir: Path, attacked_dir: Path | None = None) -> list[ResultRow]:
    """Load the clean page, perturb it, OCR it, score it. Pure apart from reading the page
    and optionally writing the attacked PNG for the contact sheet."""
    pages_dir = Path(pages_dir)
    manifest = Manifest.load(pages_dir / f"{job.page_id}.json")
    image = load_png(pages_dir / manifest.image)

    p = perturb.get(job.perturbation)
    params = p.params_for(job.intensity)
    t0 = time.perf_counter()
    if job.intensity and p.kind == "render":
        # re-render the page with the perturbed spec/style; boxes come out of the renderer
        if manifest.source.get("kind") != "synthetic":
            raise ValueError(f"{job.perturbation} is a render-time perturbation; page {job.page_id} "
                             f"was imported ({manifest.source.get('kind')}) and cannot be re-rendered")
        from .generate import RenderStyle, make_spec, render_page
        spec, style = p.apply(make_spec(manifest.source["template"], manifest.seed), RenderStyle(), params, job.seed)
        attacked, manifest = render_page(spec, style, manifest.page_id, manifest.seed, image_name=manifest.image)
        boxes = manifest.boxes
    else:
        attacked = p.apply(image, params, job.seed, manifest.boxes) if job.intensity else image
        boxes = p.transform_boxes(manifest.boxes, params, attacked.shape[:2], job.seed)
    if attacked_dir is not None and job.intensity:
        from .generate.render import save_png
        out = Path(attacked_dir) / job.perturbation / f"i{job.intensity}"
        out.mkdir(parents=True, exist_ok=True)
        stem = f"{job.page_id}_s{job.seed}"
        save_png(attacked, out / f"{stem}.png")
        # the boxes as they are on the attacked page (moved by geometry, re-rendered by
        # typographic perturbations), so the report can crop the right place
        attacked_manifest = Manifest(
            page_id=manifest.page_id, image=f"{stem}.png", width=attacked.shape[1], height=attacked.shape[0],
            dpi=manifest.dpi, seed=job.seed, source={**manifest.source, "perturbation": job.perturbation, "intensity": job.intensity},
            targets=[Target(id=t.id, text=t.text, kind=t.kind, bbox=b, tokens=[]) for t, b in zip(manifest.targets, boxes)],
        )
        attacked_manifest.save(out / f"{stem}.json")

    ocr = run_ocr(attacked, job.engine)
    score = score_page(ocr, manifest, boxes)
    elapsed = int((time.perf_counter() - t0) * 1000)

    rows: list[ResultRow] = []
    for ts in score.targets:
        rows.append(ResultRow(
            run_id=job.run_id, page_id=job.page_id, template=str(manifest.source.get("template", "")),
            perturbation=job.perturbation, family=p.family, intensity=job.intensity, seed=job.seed,
            target_id=ts.target_id, target_kind=ts.kind, target_text=ts.text,
            found_strict=ts.found_strict, found_lenient=ts.found_lenient,
            page_pass_strict=score.passed_strict, page_pass_lenient=score.passed_lenient,
            conf_mean=None if ts.conf_mean is None else round(ts.conf_mean, 2),
            conf_min=None if ts.conf_min is None else round(ts.conf_min, 2),
            words_in_box=ts.words_in_box, ocr_in_box=ts.ocr_in_box,
            elapsed_ms=elapsed, tesseract_version=ocr.version, package_version=__version__, engine=job.engine,
        ))
    return rows


def _run_job_tuple(args: tuple[Job, str, str | None]) -> tuple[list[ResultRow], str | None]:
    job, pages_dir, attacked_dir = args
    try:
        return run_job(job, Path(pages_dir), None if attacked_dir is None else Path(attacked_dir)), None
    except Exception as e:  # noqa: BLE001 - one bad job must not kill a 2,000-job sweep
        return [], f"{job.run_id}: {type(e).__name__}: {e}"


def run_jobs(jobs: Iterable[Job], pages_dir: Path, attacked_dir: Path | None = None,
             workers: int | None = None, progress=None, errors: list[str] | None = None) -> Iterator[list[ResultRow]]:
    """Run jobs in a process pool, yielding each job's rows as it finishes (ordered).
    A job that raises yields no rows; its message is appended to `errors` when given."""
    jobs = list(jobs)
    workers = workers or max(1, (os.cpu_count() or 2) - 1)
    args = [(j, str(pages_dir), None if attacked_dir is None else str(attacked_dir)) for j in jobs]

    def emit(result):
        rows, err = result
        if err is not None and errors is not None:
            errors.append(err)
        if progress:
            progress(rows)
        return rows

    if workers == 1:
        for a in args:
            yield emit(_run_job_tuple(a))
        return
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for result in pool.map(_run_job_tuple, args, chunksize=1):
            yield emit(result)


@dataclass
class SweepConfig:
    perturbations: list[str]
    intensities: list[int] | None      # None = every level the perturbation declares
    seeds: list[int]


def load_sweep_config(path: Path) -> SweepConfig:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))["sweep"]
    intens = data.get("intensities", "all")
    return SweepConfig(
        perturbations=list(data["perturbations"]),
        intensities=None if intens == "all" else [int(i) for i in intens],
        seeds=[int(s) for s in data.get("seeds", [0])],
    )


def plan_jobs(page_ids: Iterable[str], config: SweepConfig, *,
              only_perturbations: Iterable[str] | None = None,
              only_intensities: Iterable[int] | None = None,
              engine: str = "tesseract") -> list[Job]:
    """Cartesian product page x perturbation x level x seed, in a stable order."""
    keep_p = set(only_perturbations) if only_perturbations else None
    keep_i = set(only_intensities) if only_intensities else None
    jobs: list[Job] = []
    for name in config.perturbations:
        if keep_p and name not in keep_p:
            continue
        p = perturb.get(name)
        levels = sorted(p.levels) if config.intensities is None else [i for i in config.intensities if i in p.levels]
        for lvl in levels:
            if keep_i and lvl not in keep_i:
                continue
            for seed in config.seeds:
                for pid in page_ids:
                    jobs.append(Job(page_id=pid, perturbation=name, intensity=lvl, seed=seed, engine=engine))
    return jobs


def filter_render_jobs(jobs: list[Job], pages_dir: Path) -> tuple[list[Job], int]:
    """Drop render-time jobs for pages that were imported (not synthetic). Returns (kept, dropped)."""
    kinds: dict[str, str] = {}
    kept: list[Job] = []
    dropped = 0
    for j in jobs:
        p = perturb.get(j.perturbation)
        if p.kind != "render" or j.intensity == 0:
            kept.append(j)
            continue
        if j.page_id not in kinds:
            kinds[j.page_id] = str(Manifest.load(Path(pages_dir) / f"{j.page_id}.json").source.get("kind", ""))
        if kinds[j.page_id] == "synthetic":
            kept.append(j)
        else:
            dropped += 1
    return kept, dropped


def list_page_ids(pages_dir: Path) -> list[str]:
    return sorted(p.stem for p in Path(pages_dir).glob("*.json"))


def write_csv(rows: Iterable[ResultRow], path: Path) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        w.writeheader()
        for r in rows:
            d = asdict(r)
            w.writerow({k: ("" if d[k] is None else d[k]) for k in CSV_FIELDS})
            n += 1
    return n


def read_csv(path: Path) -> list[dict]:
    with Path(path).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@dataclass
class Summary:
    pages: int
    page_pass_strict: float
    page_pass_lenient: float
    target_pass_strict: float
    target_pass_lenient: float
    failed_strict: list[ResultRow]


def summarize(rows: list[ResultRow]) -> Summary:
    by_run: dict[str, list[ResultRow]] = {}
    for r in rows:
        by_run.setdefault(r.run_id, []).append(r)
    n = len(by_run)
    if n == 0:
        return Summary(0, 0.0, 0.0, 0.0, 0.0, [])
    pps = sum(1 for rs in by_run.values() if all(r.found_strict for r in rs)) / n
    ppl = sum(1 for rs in by_run.values() if all(r.found_lenient for r in rs)) / n
    tps = sum(r.found_strict for r in rows) / len(rows)
    tpl = sum(r.found_lenient for r in rows) / len(rows)
    return Summary(n, pps, ppl, tps, tpl, [r for r in rows if not r.found_strict])


_ = fields  # keep import for type tooling

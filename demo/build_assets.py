"""Export everything the walkthrough page needs from real harness output.

Reads data/clean/page_0000.*, data/attacked/<name>/i<L>/page_0000_s0.png and
data/results/sweep.csv; writes demo/assets/*.png textures and demo/assets/data.json.
Nothing in the video is typed by hand: if a number is on screen, it came from here.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "demo" / "assets"
PAGE = "page_0000"
SEED = 0
TEX_WIDTH = 1024

# every registered perturbation at every level becomes a texture (about 25 MB, gitignored)
def texture_plan() -> dict[str, list[int]]:
    sys.path.insert(0, str(ROOT / "src"))
    from optic_redteam import perturb
    return {n: sorted(perturb.get(n).levels) for n in perturb.names() if n != "none"}


def fail(msg: str) -> None:
    print(f"build_assets: {msg}", file=sys.stderr)
    sys.exit(1)


def export_texture(src: Path, name: str) -> str:
    img = Image.open(src).convert("RGB")
    h = round(img.height * TEX_WIDTH / img.width)
    img.resize((TEX_WIDTH, h), Image.LANCZOS).save(ASSETS / f"{name}.png", optimize=True)
    return f"assets/{name}.png"


def main() -> None:
    clean_png = ROOT / "data" / "clean" / f"{PAGE}.png"
    manifest_path = ROOT / "data" / "clean" / f"{PAGE}.json"
    sweep_csv = ROOT / "data" / "results" / "sweep.csv"
    attacked = ROOT / "data" / "attacked"
    for p in (clean_png, manifest_path, sweep_csv, attacked):
        if not p.exists():
            fail(f"{p} missing. Run `make sweep` first.")
    ASSETS.mkdir(parents=True, exist_ok=True)

    manifest = json.loads(manifest_path.read_text())
    W, H = manifest["width"], manifest["height"]
    targets = [{
        "id": t["id"], "kind": t["kind"], "text": t["text"],
        "box": [t["bbox"][0] / W, t["bbox"][1] / H, t["bbox"][2] / W, t["bbox"][3] / H],
    } for t in manifest["targets"]]

    textures = {"clean": export_texture(clean_png, "clean")}
    boxes: dict[str, list[list[float]]] = {}      # per texture: target boxes on that page, normalised
    for name, levels in texture_plan().items():
        for lvl in levels:
            src = attacked / name / f"i{lvl}" / f"{PAGE}_s{SEED}.png"
            if not src.exists():
                fail(f"{src} missing. Run `make sweep` first.")
            key = f"{name}_{lvl}"
            textures[key] = export_texture(src, key)
            mpath = src.with_suffix(".json")
            if mpath.exists():
                am = json.loads(mpath.read_text())
                aw, ah = am["width"], am["height"]
                boxes[key] = [[t["bbox"][0] / aw, t["bbox"][1] / ah, t["bbox"][2] / aw, t["bbox"][3] / ah] for t in am["targets"]]
    sheet_src = ROOT / "data" / "results" / "contact_sheet.png"
    if not sheet_src.exists():
        sheet_src = ROOT / "docs" / "contact_sheet.png"
    if sheet_src.exists():
        textures["contact_sheet"] = export_texture(sheet_src, "contact_sheet")

    rows = list(csv.DictReader(sweep_csv.open(encoding="utf-8")))

    # per-target readouts for the demo page, keyed "<perturbation>_<level>"
    readouts: dict[str, list[dict]] = {}
    for r in rows:
        if r["page_id"] != PAGE or int(r["seed"]) != SEED:
            continue
        key = f"{r['perturbation']}_{r['intensity']}"
        readouts.setdefault(key, []).append({
            "id": r["target_id"], "kind": r["target_kind"], "text": r["target_text"],
            "read": r["ocr_in_box"], "strict": r["found_strict"] == "True",
            "lenient": r["found_lenient"] == "True",
            "conf": float(r["conf_mean"]) if r["conf_mean"] else None,
        })

    # attack-success cells over all pages
    by_cell: dict[tuple[str, int], dict[str, list[dict]]] = {}
    for r in rows:
        by_cell.setdefault((r["perturbation"], int(r["intensity"])), {}).setdefault(r["run_id"], []).append(r)
    cells = []
    for (name, lvl), runs in sorted(by_cell.items()):
        n = len(runs)
        all_rows = [x for rs in runs.values() for x in rs]
        cells.append({
            "name": name, "family": all_rows[0]["family"], "level": lvl, "runs": n,
            "strict": sum(1 for rs in runs.values() if rs[0]["page_pass_strict"] != "True") / n,
            "lenient": sum(1 for rs in runs.values() if rs[0]["page_pass_lenient"] != "True") / n,
            "loss": sum(1 for x in all_rows if x["found_strict"] != "True") / len(all_rows),
        })
    # level parameters, for labels
    sys.path.insert(0, str(ROOT / "src"))
    from optic_redteam import perturb
    for c in cells:
        p = perturb.get(c["name"])
        c["params"] = ", ".join(f"{k}={v}" for k, v in p.params_for(c["level"]).items()) if c["level"] else "clean"
        c["doc"] = p.doc
    baseline = next(c for c in cells if c["name"] == "none")
    n_pages = len({r["page_id"] for r in rows})
    tess = rows[0]["tesseract_version"]

    data = {
        "page": {"id": PAGE, "template": manifest["source"]["template"], "width": W, "height": H},
        "targets": targets,
        "textures": textures,
        "boxes": boxes,
        "readouts": readouts,
        "cells": [c for c in cells if c["name"] != "none"],
        "baseline": {"pages": n_pages, "pass_strict": 1.0 - baseline["strict"], "tesseract": tess},
        "perturbations": [n for n in perturb.names() if n != "none"],
        "console": (ROOT / "docs" / "sweep_session2_console.txt").read_text(encoding="utf-8").rstrip("\n").split("\n"),
    }
    (ASSETS / "data.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"wrote {len(textures)} textures and data.json ({len(cells) - 1} cells, {len(readouts)} readouts) to {ASSETS}")


if __name__ == "__main__":
    main()

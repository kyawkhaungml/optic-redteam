"""Export real harness data for the concept video: one clean page and two attacked versions of it,
each OCR'd with the harness so the word boxes, confidences and verdicts shown on screen are real.

    .venv/bin/python concept/build_assets.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
ASSETS = Path(__file__).resolve().parent / "assets"
TEX_W = 1000

from optic_redteam.generate.render import load_png  # noqa: E402
from optic_redteam.manifest import Manifest  # noqa: E402
from optic_redteam.ocr import run_tesseract  # noqa: E402
from optic_redteam.score import score_page  # noqa: E402

PAGE = "page_0000"
CASES = {
    "clean": (ROOT / "data/clean" / f"{PAGE}.png", ROOT / "data/clean" / f"{PAGE}.json"),
    "fade": (ROOT / "data/attacked/targeted_illumination/i3" / f"{PAGE}_s0.png",
             ROOT / "data/attacked/targeted_illumination/i3" / f"{PAGE}_s0.json"),
    "strike": (ROOT / "data/attacked/strikethrough/i1" / f"{PAGE}_s0.png",
               ROOT / "data/attacked/strikethrough/i1" / f"{PAGE}_s0.json"),
}


def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    out: dict = {}
    for key, (png, mjson) in CASES.items():
        if not png.exists():
            sys.exit(f"missing {png}; run `make sweep` first")
        img = load_png(png)
        man = Manifest.load(mjson)
        H, W = img.shape[:2]
        ocr = run_tesseract(img)
        score = score_page(ocr, man)
        words = [{"t": w.text, "c": round(w.conf, 1),
                  "b": [w.bbox.x0 / W, w.bbox.y0 / H, w.bbox.x1 / W, w.bbox.y1 / H]}
                 for w in ocr.words if w.conf >= 0 and w.text.strip()]
        targets = [{"id": t.target_id, "kind": t.kind, "text": t.text,
                    "strict": t.found_strict, "lenient": t.found_lenient,
                    "read": t.ocr_in_box, "conf": None if t.conf_mean is None else round(t.conf_mean, 1),
                    "b": [m.bbox.x0 / W, m.bbox.y0 / H, m.bbox.x1 / W, m.bbox.y1 / H]}
                   for t, m in zip(score.targets, man.targets)]
        confs = [w["c"] for w in words]
        low = sum(1 for c in confs if c < 70) / max(1, len(confs))
        out[key] = {"image": f"assets/{key}.png", "w": W, "h": H, "words": words, "targets": targets,
                    "passed_strict": score.passed_strict, "passed_lenient": score.passed_lenient,
                    "n_words": len(words), "mean_conf": round(sum(confs) / max(1, len(confs)), 1),
                    "low_conf_frac": round(low, 3), "tesseract": ocr.version}
        im = Image.open(png).convert("RGB")
        im.resize((TEX_W, int(im.height * TEX_W / im.width)), Image.LANCZOS).save(ASSETS / f"{key}.png", optimize=True)
        print(f"{key:7s} words={len(words):3d} mean_conf={out[key]['mean_conf']:5.1f} low={low:.2f} "
              f"strict={'pass' if score.passed_strict else 'FAIL'}  "
              + " | ".join(f"{t['kind']}:{'ok' if t['strict'] else 'MISS'}" for t in targets))
    (ASSETS / "scan.json").write_text(json.dumps(out), encoding="utf-8")
    print("wrote", ASSETS / "scan.json")


if __name__ == "__main__":
    main()

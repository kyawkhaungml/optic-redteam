"""Character-level perturbations: individual glyphs change, the words stay readable.

`diacritics` and `punct_variants` are render-time and act on the target runs only, so the
rest of the page is an unchanged control and a lost target is attributable to the changed
characters. `broken_strokes` is image-level inside the target boxes. The manifest keeps the
original text (Run.text); only what is drawn (Run.display) changes.
"""

from __future__ import annotations

import numpy as np

from ..manifest import Box
from .base import ImagePerturbation, Params, RenderPerturbation, register, rng_for

# precomposed accented forms a reader looks straight through (DejaVu has them all)
ACCENTS: dict[str, str] = {
    "a": "áàâā", "e": "éèêē", "i": "íìîī", "o": "óòôō", "u": "úùûū",
    "c": "ćç", "n": "ńñ", "s": "śš", "z": "źž", "y": "ý",
}
# typographic variants of punctuation found in real documents
PUNCT: dict[str, str] = {
    "-": "‐‑−",   # hyphen, non-breaking hyphen, minus sign
    ".": "·",               # middle dot (DECISIONS D-13: never survives Tesseract)
    "'": "’",
}


def _target_runs(spec):
    from ..generate.spec import Paragraph, Table
    for b in spec.blocks:
        if isinstance(b, Paragraph):
            yield from (r for r in b.runs if r.target)
        elif isinstance(b, Table):
            yield from (c for row in b.rows for c in row if c.target)


def _swap_fraction(text: str, table: dict[str, str], fraction: float, rng: np.random.Generator) -> str:
    chars = list(text)
    eligible = [i for i, ch in enumerate(chars) if ch in table]
    n = int(round(fraction * len(eligible)))
    for i in rng.choice(eligible, size=n, replace=False) if n else []:
        options = table[chars[i]]
        chars[i] = options[int(rng.integers(0, len(options)))]
    return "".join(chars)


def diacritics(spec, style, params: Params, seed: int):
    rng = rng_for(seed, "diacritics")
    for run in _target_runs(spec):
        run.display = _swap_fraction(run.drawn, ACCENTS, float(params["fraction"]), rng)
    return spec, style


register(RenderPerturbation(
    name="diacritics", family="glyph", fn=diacritics,
    levels={1: {"fraction": 0.1}, 2: {"fraction": 0.2}, 3: {"fraction": 0.35}, 4: {"fraction": 0.5}},
    doc="A fraction of letters in the targets get an accent (á, ē, ñ); the reader skips over it.",
))


def punct_variants(spec, style, params: Params, seed: int):
    rng = rng_for(seed, "punct_variants")
    for run in _target_runs(spec):
        run.display = _swap_fraction(run.drawn, PUNCT, float(params["fraction"]), rng)
    return spec, style


register(RenderPerturbation(
    name="punct_variants", family="glyph", fn=punct_variants,
    levels={1: {"fraction": 0.34}, 2: {"fraction": 0.67}, 3: {"fraction": 1.0}},
    doc="Hyphens, periods and apostrophes in the targets become their typographic variants.",
))


def broken_strokes(image: np.ndarray, params: Params, seed: int, boxes: list[Box]) -> np.ndarray:
    """Inside each target box, every `gap`-th row of ink pixels is whited out: dotted strokes."""
    out = image.copy()
    h, w = image.shape[:2]
    gap = int(params["gap"])
    for b in boxes:
        bb = b.pad(4).clip(w, h)
        crop = out[bb.y0:bb.y1, bb.x0:bb.x1]
        ink = crop.mean(axis=2) < 128
        rows = np.zeros(crop.shape[0], dtype=bool)
        rows[::gap] = True
        crop[ink & rows[:, None]] = 255
    return out


register(ImagePerturbation(
    name="broken_strokes", family="glyph", fn=broken_strokes, needs_boxes=True,
    levels={1: {"gap": 4}, 2: {"gap": 3}, 3: {"gap": 2}},
    doc="Target strokes are broken into dashes: every gap-th pixel row of ink is removed.",
))

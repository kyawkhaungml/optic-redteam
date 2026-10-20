"""Import an existing page image (screenshot, scan) as a test page.

There is no text layer to search, so the target boxes come from Tesseract itself on the
clean image: the first run of consecutive OCR words whose text contains the target. A
target Tesseract cannot find on the clean image gets no box and the import fails loudly,
because such a page would fail the baseline gate anyway.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from ..manifest import Box, Manifest, Target, Token
from ..ocr import OcrResult, run_tesseract
from ..score import normalize_strict


def locate(ocr: OcrResult, text: str) -> tuple[Box, list[Token]] | None:
    want = normalize_strict(text)
    n_tok = max(1, len(want.split()))
    words = ocr.words
    for width in (n_tok, n_tok + 1, n_tok + 2):          # allow punctuation glued to neighbours
        for i in range(0, len(words) - width + 1):
            run = words[i:i + width]
            if len({(w.block, w.par, w.line) for w in run}) != 1:
                continue                                 # one line only (DECISIONS D-08)
            joined = normalize_strict(" ".join(w.text for w in run))
            if want in joined:
                box = run[0].bbox
                for w in run[1:]:
                    box = box.union(w.bbox)
                return box, [Token(w.text, w.bbox) for w in run]
    return None


def import_image(image: np.ndarray, targets: list[str], *, page_id: str, image_name: str,
                 kinds: list[str] | None = None, dpi: int = 0, source_name: str = "") -> Manifest:
    ocr = run_tesseract(image)
    found: list[Target] = []
    missing: list[str] = []
    for i, text in enumerate(targets):
        hit = locate(ocr, text)
        if hit is None:
            missing.append(text)
            continue
        box, tokens = hit
        found.append(Target(id=f"t{i}", text=text, kind=(kinds[i] if kinds and i < len(kinds) else "phrase"),
                            bbox=box, tokens=tokens))
    if missing:
        raise ValueError("Tesseract could not find these targets on the clean image, so they cannot be "
                         f"boxed (the page would fail the baseline anyway): {missing}")
    h, w = image.shape[:2]
    return Manifest(page_id=page_id, image=image_name, width=w, height=h, dpi=dpi, seed=0,
                    source={"kind": "image", "file": source_name}, targets=found)

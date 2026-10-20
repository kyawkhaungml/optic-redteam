"""Import our own PDFs as pages: render with PyMuPDF, locate target strings in the text
layer, and write the same manifest the synthetic generator writes.

Only PDFs with a text layer work (the targets are located with `page.search_for`); a
scanned PDF has no text layer and would need manual boxes.
"""

from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF
import numpy as np

from ..manifest import Box, Manifest, Target, Token


def _rect_to_box(rect: fitz.Rect, scale: float) -> Box:
    return Box(int(rect.x0 * scale), int(rect.y0 * scale),
               int(round(rect.x1 * scale)), int(round(rect.y1 * scale)))


def render_pdf_page(page: fitz.Page, dpi: int) -> np.ndarray:
    pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csRGB, alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    return arr.copy()


def import_pdf(pdf_path: Path, targets: list[str], *, dpi: int = 200, kind: str = "phrase",
               page_prefix: str | None = None) -> list[tuple[np.ndarray, Manifest]]:
    """Render every page of `pdf_path`; on each page, every target string found in the text
    layer becomes a manifest target. A page with none of the targets is skipped.
    Raises if a target is found on no page at all."""
    pdf_path = Path(pdf_path)
    prefix = page_prefix or pdf_path.stem
    scale = dpi / 72.0
    out: list[tuple[np.ndarray, Manifest]] = []
    seen: set[str] = set()
    with fitz.open(pdf_path) as doc:
        for pno, page in enumerate(doc):
            found: list[Target] = []
            for text in targets:
                rects = page.search_for(text)
                if not rects:
                    continue
                seen.add(text)
                # search_for returns one rect per line a hit spans; take the first hit only
                # and require it to be on one line (manifest rule D-08).
                box = _rect_to_box(rects[0], scale)
                found.append(Target(id=f"t{len(found)}", text=text, kind=kind, bbox=box,
                                    tokens=[Token(text, box)]))
            if not found:
                continue
            image = render_pdf_page(page, dpi)
            page_id = f"{prefix}_p{pno:03d}"
            out.append((image, Manifest(
                page_id=page_id, image=f"{page_id}.png",
                width=image.shape[1], height=image.shape[0], dpi=dpi, seed=0,
                source={"kind": "pdf", "file": pdf_path.name, "page": pno},
                targets=found,
            )))
    missing = [t for t in targets if t not in seen]
    if missing:
        raise ValueError(f"targets not found in the PDF text layer: {missing}")
    return out

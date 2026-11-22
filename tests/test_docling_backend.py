"""Docling backend: plumbing tests with a stand-in converter (no model download needed),
plus one real end-to-end test that skips when Docling or its models are unavailable."""

from types import SimpleNamespace as NS

import numpy as np
import pytest

from optic_redteam import ocr_docling
from optic_redteam.ocr import run_ocr
from optic_redteam.manifest import Box

docling_core = pytest.importorskip("docling_core")
from docling_core.types.doc import BoundingBox, CoordOrigin  # noqa: E402


class FakeConverter:
    """Mimics DocumentConverter.convert(): a document at half the image resolution with one
    text item (bottom-left origin, as Docling PDFs use) and one table cell."""

    def convert(self, path):
        item = NS(text="WO-2026-0413", prov=[NS(bbox=BoundingBox(l=10, t=90, r=60, b=80, coord_origin=CoordOrigin.BOTTOMLEFT))],
                  data=None)
        table = NS(text="", prov=[], data=NS(table_cells=[
            NS(text="45 N·m", bbox=BoundingBox(l=10, t=20, r=40, b=30, coord_origin=CoordOrigin.TOPLEFT))]))
        doc = NS(export_to_text=lambda: "WO-2026-0413\n45 N·m",
                 pages={1: NS(size=NS(width=100, height=100))},
                 iterate_items=lambda: iter([(item, 0), (table, 0)]))
        return NS(document=doc, pages=[])


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(ocr_docling, "_converter", lambda engine, tables: FakeConverter())


def test_text_and_boxes_are_mapped_to_pixels(fake):
    res = run_ocr(np.full((200, 200, 3), 255, np.uint8), "docling-tesseract")
    assert "WO-2026-0413" in res.text and res.engine == "docling-tesseract"
    by_text = {w.text: w.bbox for w in res.words}
    # bottom-left (y 80..90 of 100) -> top-left y 10..20 -> x2 scale -> 20..40
    assert by_text["WO-2026-0413"] == Box(20, 20, 120, 40)
    assert by_text["45 N·m"] == Box(20, 40, 80, 60)


def test_scoring_works_on_docling_output(fake):
    from optic_redteam.score import target_found
    res = run_ocr(np.full((200, 200, 3), 255, np.uint8), "docling-tesseract")
    assert target_found("WO-2026-0413", res.text) and not target_found("WO-2026-9999", res.text)


def test_unknown_engine_rejected():
    with pytest.raises(ValueError):
        run_ocr(np.zeros((10, 10, 3), np.uint8), "docling-nope")
    with pytest.raises(ValueError):
        run_ocr(np.zeros((10, 10, 3), np.uint8), "nope")


def test_real_docling_clean_page():
    pytest.importorskip("docling")
    from optic_redteam.generate import RenderStyle, make_spec, render_page
    from optic_redteam.ocr import tesseract_available
    from optic_redteam.score import score_page
    if not tesseract_available():
        pytest.skip("tesseract not installed")
    img, man = render_page(make_spec("memo", 0), RenderStyle(), "p0", 0)
    try:
        res = run_ocr(img, "docling-tesseract")
    except Exception as e:  # models not downloadable offline
        pytest.skip(f"docling pipeline unavailable here: {type(e).__name__}")
    assert score_page(res, man).passed_lenient

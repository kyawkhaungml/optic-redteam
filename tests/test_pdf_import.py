import fitz
import pytest

from optic_redteam.generate.pdf_import import import_pdf


@pytest.fixture
def small_pdf(tmp_path):
    path = tmp_path / "doc.pdf"
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((72, 100), "Fastener torque: 45 N-m", fontsize=12, fontname="helv")
    page.insert_text((72, 130), "Work order WO-2026-0413 closed.", fontsize=12, fontname="helv")
    page2 = doc.new_page(width=612, height=792)
    page2.insert_text((72, 100), "Nothing to see here.", fontsize=12, fontname="helv")
    doc.save(path)
    doc.close()
    return path


def test_import_pdf_locates_targets(small_pdf):
    pages = import_pdf(small_pdf, ["45 N-m", "WO-2026-0413"], dpi=200)
    assert len(pages) == 1                       # page 2 has no targets and is skipped
    image, man = pages[0]
    assert image.shape == (2200, 1700, 3) and image.dtype.name == "uint8"
    assert man.source["kind"] == "pdf" and man.width == 1700
    assert [t.text for t in man.targets] == ["45 N-m", "WO-2026-0413"]
    for t in man.targets:
        crop = image[t.bbox.y0:t.bbox.y1, t.bbox.x0:t.bbox.x1].mean(axis=2)
        assert (crop < 128).mean() > 0.03, t.text


def test_import_pdf_missing_target_raises(small_pdf):
    with pytest.raises(ValueError, match="not found"):
        import_pdf(small_pdf, ["45 N-m", "does not exist"])


def test_import_pdf_then_ocr(small_pdf):
    from optic_redteam.ocr import run_tesseract, tesseract_available
    from optic_redteam.score import score_page
    if not tesseract_available():
        pytest.skip("tesseract not on PATH")
    image, man = import_pdf(small_pdf, ["WO-2026-0413"])[0]
    assert score_page(run_tesseract(image), man).passed_strict

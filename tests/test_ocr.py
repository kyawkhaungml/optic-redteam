import pytest

from optic_redteam import perturb
from optic_redteam.ocr import run_tesseract, tesseract_available
from optic_redteam.score import score_page

needs_tesseract = pytest.mark.skipif(not tesseract_available(), reason="tesseract binary not on PATH")


@needs_tesseract
def test_clean_pages_pass_strict(rendered_pages):
    for img, man in rendered_pages:
        res = run_tesseract(img)
        assert res.version and res.words, "no words recognised"
        s = score_page(res, man)
        missing = [(t.text, t.ocr_in_box) for t in s.targets if not t.found_strict]
        assert s.passed_strict, f"{man.source['template']}: {missing}"
        for t in s.targets:
            assert t.words_in_box >= 1 and t.conf_mean is not None and t.conf_mean >= 0


@needs_tesseract
def test_ocr_is_deterministic(rendered_pages):
    img, _ = rendered_pages[0]
    a, b = run_tesseract(img), run_tesseract(img)
    assert a.text == b.text and [w.conf for w in a.words] == [w.conf for w in b.words]


def test_none_perturbation_is_identity(rendered_pages):
    img, man = rendered_pages[0]
    p = perturb.get("none")
    out = p.apply(img, p.params_for(0), seed=1)
    assert (out == img).all() and out is not img
    assert p.transform_boxes(man.boxes, {}, img.shape[:2], 1) == man.boxes

import pytest

from optic_redteam.generate.image_import import import_image, locate
from optic_redteam.manifest import Box
from optic_redteam.ocr import OcrResult, OcrWord, tesseract_available


def _w(text, x, line=1):
    return OcrWord(text, 90.0, Box(x, 10, x + 10 * len(text), 30), 1, 1, line)


def test_locate_joins_words_and_tolerates_punctuation():
    ocr = OcrResult(text="", words=[_w("call", 0), _w("(212)", 50), _w("854-4400.", 120), _w("now", 230)])
    box, tokens = locate(ocr, "(212) 854-4400")
    assert box == Box(50, 10, 210, 30) and [t.text for t in tokens] == ["(212)", "854-4400."]


def test_locate_requires_one_line():
    ocr = OcrResult(text="", words=[_w("Fall", 0, line=1), _w("1994", 0, line=2)])
    assert locate(ocr, "Fall 1994") is None


@pytest.mark.skipif(not tesseract_available(), reason="tesseract not on PATH")
def test_import_image_on_rendered_page(rendered_pages):
    img, man = rendered_pages[1]
    m = import_image(img, [t.text for t in man.targets], page_id="p", image_name="p.png",
                     kinds=[t.kind for t in man.targets])
    assert [t.text for t in m.targets] == [t.text for t in man.targets]
    for found, truth in zip(m.targets, man.targets):
        # located box overlaps the manifest box substantially
        ix = max(0, min(found.bbox.x1, truth.bbox.x1) - max(found.bbox.x0, truth.bbox.x0))
        assert ix > 0.8 * truth.bbox.width, (found.text, found.bbox, truth.bbox)
    with pytest.raises(ValueError, match="could not find"):
        import_image(img, ["this string is not on the page"], page_id="p", image_name="p.png")

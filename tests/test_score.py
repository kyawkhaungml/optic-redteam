from optic_redteam.manifest import Box, Manifest, Target
from optic_redteam.ocr import OcrResult, OcrWord
from optic_redteam.score import (normalize_lenient, normalize_strict, score_page, target_found)


def test_strict_normalisation():
    assert normalize_strict("  Fastener\n torque:   45 N·m ") == "fastener torque: 45 n·m"
    assert normalize_strict("ﬁle") == "file"          # NFKC ligature


def test_strict_substring_semantics():
    page = "Items serviced\nSteering tie rod 5913-12-290-6263 58 N·m\nReplaced"
    assert target_found("5913-12-290-6263", page)
    assert target_found("58 N·m", page)
    assert target_found("tie rod\n5913", page)            # line break == space
    assert not target_found("58 N · m", page)             # spurious spaces fail strict
    assert not target_found("5913-12-290-6268", page)     # one digit off fails
    assert not target_found("", page)


def test_lenient_confusions():
    assert normalize_lenient("WO-2O25-O413") == normalize_lenient("WO-2025-0413")
    assert normalize_lenient("l0 psi") == normalize_lenient("10 psi")
    assert normalize_lenient("58 N·m") == "58nm"
    assert normalize_lenient("rnodern") == normalize_lenient("modern")
    assert target_found("WO-2025-0413", "ref W0-2O25-O4l3 ok", mode="lenient")
    assert not target_found("WO-2025-0413", "ref W0-2O25-O4l3 ok", mode="strict")
    assert not target_found("WO-2025-0413", "ref WO-2025-0473 ok", mode="lenient")  # 1 vs 7 is not a confusion


def _manifest():
    return Manifest(page_id="p", image="p.png", width=100, height=100, dpi=200, seed=0, source={},
                    targets=[Target("t0", "45 N·m", "quantity", Box(10, 10, 50, 20)),
                             Target("t1", "WO-2025-0413", "code", Box(10, 30, 90, 40))])


def test_score_page_pass_and_confidence():
    ocr = OcrResult(text="torque 45 N·m\nref WO-2025-0413", words=[
        OcrWord("45", 96.0, Box(10, 10, 25, 20), 1, 1, 1),
        OcrWord("N·m", 88.0, Box(27, 10, 48, 20), 1, 1, 1),
        OcrWord("WO-2025-0413", 91.0, Box(10, 30, 90, 40), 1, 1, 2),
    ])
    s = score_page(ocr, _manifest())
    assert s.passed_strict and s.passed_lenient
    assert s.targets[0].words_in_box == 2 and s.targets[0].conf_min == 88.0 and s.targets[0].conf_mean == 92.0
    assert s.targets[1].ocr_in_box == "WO-2025-0413"


def test_score_page_fail_strict_pass_lenient():
    ocr = OcrResult(text="torque 45 N·m\nref W0-2O25-O413", words=[])
    s = score_page(ocr, _manifest())
    assert not s.passed_strict and s.passed_lenient
    assert s.targets[1].found_strict is False and s.targets[1].found_lenient is True
    assert s.targets[1].words_in_box == 0 and s.targets[1].conf_mean is None


def test_score_page_with_moved_boxes():
    ocr = OcrResult(text="45 N·m WO-2025-0413", words=[OcrWord("45", 90.0, Box(60, 60, 70, 70), 1, 1, 1)])
    moved = [Box(55, 55, 80, 80), Box(0, 0, 5, 5)]
    s = score_page(ocr, _manifest(), boxes=moved)
    assert s.targets[0].words_in_box == 1 and s.targets[1].words_in_box == 0

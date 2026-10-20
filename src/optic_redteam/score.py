"""Pass/fail scoring. Pure functions over (OCR output, manifest). No I/O, no OCR calls.

Definition (also in DECISIONS.md):

  strict  normalise both the target and the full-page OCR text with
            1. Unicode NFKC
            2. str.casefold()
            3. collapse every whitespace run (incl. newlines) to one space, strip ends
          then the target is FOUND iff the normalised target is a substring of the
          normalised page text.

  lenient strict normalisation, then on both sides
            4. map every member of a confusion class to its canonical member
               (table CONFUSION_CLASSES and DIGRAPHS below)
            5. drop every character that is not a letter or a digit
          then substring test as above.

  A page PASSES iff every target is found. Strict is the headline metric.

Strict answers "did the text survive OCR unchanged". Lenient answers "could a downstream
keyword search still hit it after the classic OCR confusions".
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from statistics import fmean

from .manifest import Box, Manifest
from .ocr import OcrResult, OcrWord

# canonical -> every character that collapses onto it (applied after casefold)
CONFUSION_CLASSES: dict[str, str] = {
    "0": "0o",
    "1": "1li|",
    "5": "5s",
    "8": "8b",
    "2": "2z",
    "6": "6g",
}
# multi-character confusions, applied before the single-character map
DIGRAPHS: dict[str, str] = {
    "rn": "m",
    "vv": "w",
}

_CHAR_MAP = {ch: canon for canon, members in CONFUSION_CLASSES.items() for ch in members}
_WS = re.compile(r"\s+")
_NOT_ALNUM = re.compile(r"[^0-9a-zÀ-ɏ]")  # keep latin letters incl. accented


def normalize_strict(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    s = s.casefold()
    return _WS.sub(" ", s).strip()


def normalize_lenient(s: str) -> str:
    s = normalize_strict(s)
    for digraph, canon in DIGRAPHS.items():
        s = s.replace(digraph, canon)
    s = "".join(_CHAR_MAP.get(ch, ch) for ch in s)
    return _NOT_ALNUM.sub("", s)


def target_found(target_text: str, page_text: str, mode: str = "strict") -> bool:
    if mode == "strict":
        t, p = normalize_strict(target_text), normalize_strict(page_text)
    elif mode == "lenient":
        t, p = normalize_lenient(target_text), normalize_lenient(page_text)
    else:
        raise ValueError(f"unknown mode {mode!r}")
    return bool(t) and t in p


def explain_lenient() -> str:
    lines = ["Lenient mode confusion classes (canonical <- members):"]
    for canon, members in CONFUSION_CLASSES.items():
        lines.append(f"  {canon} <- {' '.join(members)}")
    lines.append("Digraphs:")
    for d, c in DIGRAPHS.items():
        lines.append(f"  {d} -> {c}")
    lines.append("Then every non-alphanumeric character is dropped.")
    return "\n".join(lines)


@dataclass
class TargetScore:
    target_id: str
    kind: str
    text: str
    found_strict: bool
    found_lenient: bool
    conf_mean: float | None     # mean Tesseract confidence of words inside the target box
    conf_min: float | None
    words_in_box: int
    ocr_in_box: str = ""        # what Tesseract read inside the box, for debugging


@dataclass
class PageScore:
    page_id: str
    passed_strict: bool
    passed_lenient: bool
    targets: list[TargetScore] = field(default_factory=list)


def confidence_in_box(words: list[OcrWord], box: Box) -> tuple[float | None, float | None, int, str]:
    inside = [w for w in words if box.contains_point(*w.bbox.center) and w.conf >= 0]
    if not inside:
        return None, None, 0, ""
    confs = [w.conf for w in inside]
    return fmean(confs), min(confs), len(inside), " ".join(w.text for w in inside)


def score_page(ocr: OcrResult, manifest: Manifest, boxes: list[Box] | None = None) -> PageScore:
    """Score one page. `boxes` overrides the manifest boxes when a geometric perturbation
    moved the targets (see perturb.base.Perturbation.transform_boxes)."""
    boxes = boxes if boxes is not None else manifest.boxes
    if len(boxes) != len(manifest.targets):
        raise ValueError("boxes must align 1:1 with manifest targets")
    scores: list[TargetScore] = []
    for target, box in zip(manifest.targets, boxes):
        mean, mn, n, seen = confidence_in_box(ocr.words, box)
        scores.append(TargetScore(
            target_id=target.id, kind=target.kind, text=target.text,
            found_strict=target_found(target.text, ocr.text, "strict"),
            found_lenient=target_found(target.text, ocr.text, "lenient"),
            conf_mean=mean, conf_min=mn, words_in_box=n, ocr_in_box=seen,
        ))
    return PageScore(
        page_id=manifest.page_id,
        passed_strict=all(s.found_strict for s in scores),
        passed_lenient=all(s.found_lenient for s in scores),
        targets=scores,
    )

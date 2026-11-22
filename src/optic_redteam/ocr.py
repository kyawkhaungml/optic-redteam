"""Tesseract wrapper. One call in, text plus word boxes and confidences out.

Settings are pinned so results are reproducible:
  --oem 1   LSTM recognizer only (what Tesseract 5 pipelines use)
  --psm 3   fully automatic page segmentation (the default a document pipeline would run)
  OMP_THREAD_LIMIT=1  Tesseract's own threading off; the runner parallelises across pages.
The engine version is recorded in every result row.
"""

from __future__ import annotations

import csv
import io
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
import pytesseract
from PIL import Image

from .manifest import Box

os.environ.setdefault("OMP_THREAD_LIMIT", "1")

DEFAULT_LANG = "eng"
DEFAULT_PSM = 3
DEFAULT_OEM = 1


@dataclass
class OcrWord:
    text: str
    conf: float          # 0..100 as reported by Tesseract
    bbox: Box
    block: int
    par: int
    line: int


@dataclass
class OcrResult:
    text: str                    # full page text as a pipeline would consume it
    words: list[OcrWord] = field(default_factory=list)
    engine: str = "tesseract"
    version: str = ""
    lang: str = DEFAULT_LANG
    psm: int = DEFAULT_PSM
    oem: int = DEFAULT_OEM
    command: str = ""          # exact invocation, for the README

    def words_in(self, box: Box) -> list[OcrWord]:
        """Words whose box centre lies inside `box`."""
        return [w for w in self.words if box.contains_point(*w.bbox.center)]


def tesseract_available() -> bool:
    return shutil.which("tesseract") is not None


@lru_cache(maxsize=1)
def tesseract_version() -> str:
    try:
        v = str(pytesseract.get_tesseract_version())
    except Exception:  # pragma: no cover - environment dependent
        return "unavailable"
    return v


def _parse_tsv(tsv: str) -> list[OcrWord]:
    reader = csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE)
    words: list[OcrWord] = []
    for row in reader:
        if row.get("level") != "5":
            continue
        text = (row.get("text") or "").strip()
        if not text:
            continue
        try:
            conf = float(row["conf"])
        except (KeyError, ValueError):
            conf = -1.0
        left, top = int(row["left"]), int(row["top"])
        w, h = int(row["width"]), int(row["height"])
        words.append(OcrWord(
            text=text, conf=conf, bbox=Box(left, top, left + w, top + h),
            block=int(row["block_num"]), par=int(row["par_num"]), line=int(row["line_num"]),
        ))
    return words


def run_tesseract(image: np.ndarray, *, lang: str = DEFAULT_LANG, psm: int = DEFAULT_PSM,
                  oem: int = DEFAULT_OEM) -> OcrResult:
    """Run Tesseract once on an RGB uint8 array. Returns page text and word-level data.

    The binary is invoked directly so that one pass yields both the plain text (what a
    pipeline consumes) and the TSV (word boxes and confidences). pytesseract's multi-output
    helper cannot take --psm/--oem, and two separate pytesseract calls would double the cost.
    """
    if image.ndim == 2:
        pil = Image.fromarray(image, mode="L")
    else:
        pil = Image.fromarray(image, mode="RGB")
    exe = shutil.which("tesseract")
    if exe is None:
        raise RuntimeError("tesseract binary not found on PATH (brew install tesseract)")
    with tempfile.TemporaryDirectory(prefix="optic_ocr_") as tmp:
        src = os.path.join(tmp, "in.png")
        base = os.path.join(tmp, "out")
        pil.save(src, format="PNG")
        cmd = [exe, src, base, "-l", lang, "--psm", str(psm), "--oem", str(oem), "txt", "tsv"]
        proc = subprocess.run(cmd, capture_output=True, text=True, env=os.environ.copy())
        if proc.returncode != 0:
            raise RuntimeError(f"tesseract failed ({proc.returncode}): {proc.stderr.strip()}")
        txt = Path(base + ".txt").read_text(encoding="utf-8", errors="replace")
        tsv = Path(base + ".tsv").read_text(encoding="utf-8", errors="replace")
    return OcrResult(text=txt, words=_parse_tsv(tsv), version=tesseract_version(),
                     lang=lang, psm=psm, oem=oem,
                     command=" ".join(["tesseract", "<page.png>", "<out>"] + cmd[3:]))


_FF = re.compile(r"\f")


def strip_formfeeds(text: str) -> str:
    return _FF.sub("\n", text)


ENGINES = ("tesseract", "docling-tesseract", "docling-easyocr", "docling-rapidocr")


def run_ocr(image: np.ndarray, engine: str = "tesseract") -> OcrResult:
    """Dispatch to an OCR backend. The default keeps every existing caller unchanged."""
    if engine == "tesseract":
        return run_tesseract(image)
    if engine.startswith("docling-"):
        from .ocr_docling import run_docling
        return run_docling(image, engine=engine)
    raise ValueError(f"unknown engine {engine!r}; choose from {ENGINES}")

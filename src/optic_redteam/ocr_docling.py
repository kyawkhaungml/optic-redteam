"""Docling backend. Same contract as ocr.run_tesseract: RGB uint8 array in, OcrResult out.

Why this exists: a real RAG ingestion pipeline rarely calls Tesseract directly; it calls a
document converter such as Docling, which adds its own layout model, upscaling and reading
order on top of an OCR engine. Attacks that beat bare Tesseract may or may not beat that.

Engines (selected with `--engine`):
  docling-tesseract  Docling pipeline, Tesseract CLI as its OCR engine (same binary as the
                     native harness, so this is the apples-to-apples comparison)
  docling-easyocr    Docling pipeline, EasyOCR (needs `pip install easyocr`)
  docling-rapidocr   Docling pipeline, RapidOCR (ONNX, installed with docling)

Every variant sets force_full_page_ocr=True. Without it Docling reads a PDF's embedded text
layer and skips OCR, which would test the wrong thing: our attack targets pixels.

Page text is `export_to_text()`, i.e. what a pipeline would chunk and embed. Word boxes
come from the OCR cells when Docling exposes them (with confidence), otherwise from the
document items (no confidence). Box mapping is best-effort: if it fails, text scoring, which
is the headline metric, is unaffected and only the confidence columns go empty.

Docling downloads its layout (and table) models from Hugging Face on first use. On a machine
without access, pre-download them (`docling-tools models download`) and set
OPTIC_DOCLING_ARTIFACTS to that directory.
"""

from __future__ import annotations

import os
import tempfile
from functools import lru_cache
from importlib import metadata
from pathlib import Path

import numpy as np
from PIL import Image

from .manifest import Box
from .ocr import DEFAULT_LANG, DEFAULT_PSM, OcrResult, OcrWord, tesseract_version

DOCLING_ENGINES = ("docling-tesseract", "docling-easyocr", "docling-rapidocr")


def docling_version() -> str:
    try:
        return metadata.version("docling")
    except metadata.PackageNotFoundError:  # pragma: no cover - environment dependent
        return "unavailable"


def engine_version(engine: str) -> str:
    if engine == "docling-tesseract":
        return f"docling {docling_version()} / tesseract {tesseract_version()}"
    return f"docling {docling_version()} / {engine.split('-', 1)[1]}"


@lru_cache(maxsize=None)
def _converter(engine: str, tables: bool):
    """One DocumentConverter per (engine, tables) per process; models load once."""
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import (
        EasyOcrOptions, PdfPipelineOptions, RapidOcrOptions, TesseractCliOcrOptions,
    )
    from docling.document_converter import DocumentConverter, ImageFormatOption

    if engine == "docling-tesseract":
        ocr_opts = TesseractCliOcrOptions(force_full_page_ocr=True, lang=[DEFAULT_LANG], psm=DEFAULT_PSM)
    elif engine == "docling-easyocr":
        ocr_opts = EasyOcrOptions(force_full_page_ocr=True, lang=["en"])
    elif engine == "docling-rapidocr":
        ocr_opts = RapidOcrOptions(force_full_page_ocr=True)
    else:
        raise ValueError(f"unknown docling engine {engine!r}; choose from {DOCLING_ENGINES}")

    opts = PdfPipelineOptions()
    opts.do_ocr = True
    opts.ocr_options = ocr_opts
    opts.do_table_structure = tables
    art = os.environ.get("OPTIC_DOCLING_ARTIFACTS")
    if art:
        opts.artifacts_path = art
    return DocumentConverter(format_options={InputFormat.IMAGE: ImageFormatOption(pipeline_options=opts)})


def _to_top_left_box(bbox, page_h: float, sx: float, sy: float) -> Box | None:
    """Docling BoundingBox (any origin, page units) -> pixel Box, origin top-left."""
    try:
        tl = bbox.to_top_left_origin(page_h)
        return Box(int(round(tl.l * sx)), int(round(tl.t * sy)), int(round(tl.r * sx)), int(round(tl.b * sy)))
    except Exception:
        return None


def _words_from_document(doc, img_w: int, img_h: int) -> list[OcrWord]:
    """Word-ish boxes (one per text item / table cell). No confidence available here."""
    words: list[OcrWord] = []
    try:
        page = next(iter(doc.pages.values()))
        sx, sy = img_w / page.size.width, img_h / page.size.height
        page_h = page.size.height
    except Exception:
        return words
    n = 0
    for item, _ in doc.iterate_items():
        text = (getattr(item, "text", "") or "").strip()
        prov = getattr(item, "prov", None)
        if text and prov:
            box = _to_top_left_box(prov[0].bbox, page_h, sx, sy)
            if box:
                n += 1
                words.append(OcrWord(text=text, conf=-1.0, bbox=box, block=n, par=1, line=1))
        data = getattr(item, "data", None)
        for c in getattr(data, "table_cells", None) or []:
            ctext = (getattr(c, "text", "") or "").strip()
            if ctext and getattr(c, "bbox", None) is not None:
                box = _to_top_left_box(c.bbox, page_h, sx, sy)
                if box:
                    n += 1
                    words.append(OcrWord(text=ctext, conf=-1.0, bbox=box, block=n, par=1, line=1))
    return words


def _words_from_ocr_cells(result, img_w: int, img_h: int) -> list[OcrWord]:
    """OCR cells with confidence, if this Docling version keeps them on the page object."""
    words: list[OcrWord] = []
    try:
        page = result.pages[0]
        cells = getattr(page, "cells", None) or []
        size = page.size
        sx, sy = img_w / size.width, img_h / size.height
    except Exception:
        return words
    for i, c in enumerate(cells, 1):
        text = (getattr(c, "text", "") or "").strip()
        if not text or not getattr(c, "from_ocr", True):
            continue
        try:
            bb = c.rect.to_bounding_box()
            box = _to_top_left_box(bb, size.height, sx, sy)
            conf = getattr(c, "confidence", None)
            conf = -1.0 if conf is None else (conf * 100.0 if conf <= 1.0 else float(conf))
        except Exception:
            continue
        if box:
            words.append(OcrWord(text=text, conf=conf, bbox=box, block=i, par=1, line=1))
    return words


def run_docling(image: np.ndarray, *, engine: str = "docling-tesseract", tables: bool = True) -> OcrResult:
    """Convert one page image with Docling and return page text plus best-effort word boxes."""
    if engine not in DOCLING_ENGINES:
        raise ValueError(f"unknown docling engine {engine!r}; choose from {DOCLING_ENGINES}")
    pil = Image.fromarray(image, mode="L") if image.ndim == 2 else Image.fromarray(image, mode="RGB")
    conv = _converter(engine, tables)
    with tempfile.TemporaryDirectory(prefix="optic_docling_") as tmp:
        src = Path(tmp) / "page.png"
        pil.save(src, format="PNG")
        result = conv.convert(str(src))
    doc = result.document
    text = doc.export_to_text()
    h, w = image.shape[:2]
    words = _words_from_ocr_cells(result, w, h) or _words_from_document(doc, w, h)
    return OcrResult(text=text, words=words, engine=engine, version=engine_version(engine),
                     command=f"docling.DocumentConverter(IMAGE, force_full_page_ocr=True, "
                             f"ocr={engine.split('-', 1)[1]}, tables={tables})")

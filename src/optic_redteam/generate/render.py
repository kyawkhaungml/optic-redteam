"""Render a PageSpec to an RGB image and a Manifest. Pure: same inputs, same bytes.

Every word is positioned and drawn by this module, which is why we know the bounding box
of each target token exactly, with no need to recover boxes from a PDF afterwards.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..manifest import Box, Manifest, Target, Token
from .spec import Heading, PageSpec, Paragraph, Run, Spacer, Table


def default_font_dir() -> Path:
    env = os.environ.get("OPTIC_FONT_DIR")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "assets" / "fonts"
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError("assets/fonts not found; set OPTIC_FONT_DIR")


@dataclass(frozen=True)
class RenderStyle:
    """Everything about *how* a page is drawn. Session 3 typographic perturbations change this."""
    width: int = 1700            # US Letter at 200 dpi
    height: int = 2200
    dpi: int = 200
    margin: int = 200            # 1 inch
    font_px: int = 31            # 11 pt at 200 dpi
    heading_px: int = 44
    subheading_px: int = 36
    line_spacing: float = 1.45
    letter_spacing: int = 0      # extra px between glyphs (reserved for Session 3)
    word_spacing: float = 1.0    # multiplier on the font's space width in prose
    cell_word_spacing: float = 2.0   # same, inside table cells (DECISIONS D-14)
    underline_px: int = 0        # typographic perturbations (Session 3)
    underline_offset: int = 2    # px below the baseline
    strike_px: int = 0
    cell_pad: int = 18           # see DECISIONS D-13: text must sit clear of grid lines
    grid_px: int = 1
    font_regular: str = "DejaVuSans.ttf"
    font_bold: str = "DejaVuSans-Bold.ttf"
    text_color: tuple[int, int, int] = (0, 0, 0)
    grid_color: tuple[int, int, int] = (150, 150, 150)
    bg_color: tuple[int, int, int] = (255, 255, 255)

    def font_path(self, name: str) -> Path:
        p = Path(name)
        return p if p.is_absolute() else default_font_dir() / name


@dataclass
class _Fragment:
    text: str
    target_idx: int | None


_Word = list[_Fragment]


class _Layout:
    """Mutable drawing state. Private to render_page."""

    def __init__(self, spec: PageSpec, style: RenderStyle):
        self.spec = spec
        self.style = style
        self.img = Image.new("RGB", (style.width, style.height), style.bg_color)
        self.draw = ImageDraw.Draw(self.img)
        self.fonts = {
            "regular": ImageFont.truetype(str(style.font_path(style.font_regular)), style.font_px),
            "bold": ImageFont.truetype(str(style.font_path(style.font_bold)), style.font_px),
            "heading": ImageFont.truetype(str(style.font_path(style.font_bold)), style.heading_px),
            "subheading": ImageFont.truetype(str(style.font_path(style.font_bold)), style.subheading_px),
        }
        self.y = style.margin
        self._ws = style.word_spacing     # current word-spacing multiplier
        self.line_h = int(round(style.font_px * style.line_spacing))
        self.target_runs: list[Run] = []          # index == target_idx
        self.target_tokens: dict[int, list[Token]] = {}

    # -- text measurement ---------------------------------------------------------
    def _len(self, text: str, font: ImageFont.FreeTypeFont) -> float:
        return font.getlength(text) + self.style.letter_spacing * max(len(text) - 1, 0)

    def _space(self, font: ImageFont.FreeTypeFont) -> float:
        return font.getlength(" ") * self._ws

    def _words(self, runs: list[Run]) -> list[_Word]:
        """Split runs into words of fragments. A fragment never contains whitespace; a
        word boundary is any whitespace, including across run boundaries."""
        words: list[_Word] = []
        current: _Word = []
        for run in runs:
            tidx: int | None = None
            if run.target:
                tidx = len(self.target_runs)
                self.target_runs.append(run)
            for piece in re.split(r"(\s+)", run.drawn):
                if not piece:
                    continue
                if piece.isspace():
                    if current:
                        words.append(current)
                        current = []
                else:
                    current.append(_Fragment(piece, tidx))
        if current:
            words.append(current)
        return words

    def _word_width(self, word: _Word, font: ImageFont.FreeTypeFont) -> float:
        return sum(self._len(f.text, font) for f in word)

    # -- drawing ------------------------------------------------------------------
    def _draw_word(self, word: _Word, x: float, y: int, font: ImageFont.FreeTypeFont) -> float:
        for frag in word:
            if self.style.letter_spacing:
                cx = x
                for ch in frag.text:
                    self.draw.text((cx, y), ch, font=font, fill=self.style.text_color)
                    cx += font.getlength(ch) + self.style.letter_spacing
                bbox = self.draw.textbbox((x, y), frag.text, font=font)
                bbox = (bbox[0], bbox[1], int(round(cx - self.style.letter_spacing)), bbox[3])
            else:
                self.draw.text((x, y), frag.text, font=font, fill=self.style.text_color)
                bbox = self.draw.textbbox((x, y), frag.text, font=font)
            if frag.target_idx is not None:
                box = Box(*[int(round(v)) for v in bbox])
                self.target_tokens.setdefault(frag.target_idx, []).append(Token(frag.text, box))
            width = self._len(frag.text, font)
            if self.style.underline_px or self.style.strike_px:
                ascent, _descent = font.getmetrics()
                if self.style.underline_px:
                    yy = y + ascent + self.style.underline_offset
                    self.draw.line([(x, yy), (x + width, yy)], fill=self.style.text_color, width=self.style.underline_px)
                if self.style.strike_px:
                    yy = y + ascent - int(round(font.size * 0.3))
                    self.draw.line([(x, yy), (x + width, yy)], fill=self.style.text_color, width=self.style.strike_px)
            x += width
        return x

    def _draw_line(self, words: list[_Word], x: float, y: int, font: ImageFont.FreeTypeFont) -> float:
        """Draw words left-to-right on one line starting at x. Returns the end x."""
        space = self._space(font)
        for i, word in enumerate(words):
            if i:
                x += space
            x = self._draw_word(word, x, y, font)
        return x

    def _wrap(self, words: list[_Word], font: ImageFont.FreeTypeFont, max_width: float) -> list[list[_Word]]:
        """Greedy wrap that never splits a target across lines: the consecutive words of a
        target are placed as one unit."""
        lines: list[list[_Word]] = []
        line: list[_Word] = []
        x = 0.0
        space = self._space(font)
        i = 0
        while i < len(words):
            tidx = words[i][0].target_idx
            j = i + 1
            if tidx is not None:
                while j < len(words) and words[j][0].target_idx == tidx:
                    j += 1
            unit = words[i:j]
            unit_w = sum(self._word_width(w, font) for w in unit) + space * (len(unit) - 1)
            needed = (space if line else 0.0) + unit_w
            if line and x + needed > max_width:
                lines.append(line)
                line, x = [], 0.0
                needed = unit_w
            line.extend(unit)
            x += needed
            i = j
        if line:
            lines.append(line)
        return lines

    def _newline_if_needed(self, px: int) -> None:
        if self.y + px > self.style.height - self.style.margin:
            raise ValueError("page overflow: content does not fit on one page")

    # -- blocks -------------------------------------------------------------------
    def heading(self, b: Heading) -> None:
        font = self.fonts["heading"] if b.level == 1 else self.fonts["subheading"]
        h = int(round(font.size * 1.5))
        self._newline_if_needed(h)
        self.draw.text((self.style.margin, self.y), b.text, font=font, fill=self.style.text_color)
        self.y += h

    def paragraph(self, b: Paragraph) -> None:
        font = self.fonts["regular"]
        max_w = self.style.width - 2 * self.style.margin
        # explicit newlines in a run split into separate paragraphs (used by signature blocks)
        chunks: list[list[Run]] = [[]]
        for run in b.runs:
            parts = run.text.split("\n")
            dparts = run.display.split("\n") if run.display is not None else [None] * len(parts)
            if len(dparts) != len(parts):            # a display string with different line breaks
                dparts = [run.display] + [None] * (len(parts) - 1)
            for k, part in enumerate(parts):
                if k:
                    chunks.append([])
                chunks[-1].append(Run(part, run.target if k == 0 or len(parts) == 1 else None, display=dparts[k]))
        for runs in chunks:
            for line in self._wrap(self._words(runs), font, max_w):
                self._newline_if_needed(self.line_h)
                self._draw_line(line, self.style.margin, self.y, font)
                self.y += self.line_h
        self.y += self.line_h // 2

    def table(self, b: Table) -> None:
        reg, bold = self.fonts["regular"], self.fonts["bold"]
        pad, grid = self.style.cell_pad, self.style.grid_px
        self._ws = self.style.cell_word_spacing
        try:
            self._table_body(b, reg, bold, pad, grid)
        finally:
            self._ws = self.style.word_spacing

    def _table_body(self, b: Table, reg, bold, pad: int, grid: int) -> None:
        n_cols = max(len(r) for r in b.rows)
        cell_words = [[self._words([c]) for c in row] for row in b.rows]
        avail = self.style.width - 2 * self.style.margin

        def measure(ws: float) -> list[float]:
            self._ws = ws
            widths = [0.0] * n_cols
            for r_i, row in enumerate(cell_words):
                font = bold if (b.header and r_i == 0) else reg
                for c_i, words in enumerate(row):
                    w = sum(self._word_width(wd, font) for wd in words) + self._space(font) * max(len(words) - 1, 0)
                    widths[c_i] = max(widths[c_i], w + 2 * pad)
            return widths

        # a wide typeface or wide tracking (Session 3) can overflow: tighten the cell word
        # spacing, then the padding, before giving up, as a typesetter would
        widths = measure(self.style.cell_word_spacing)
        for ws, p in ((1.4, pad), (1.0, pad), (1.0, 8), (1.0, 4)):
            if sum(widths) <= avail:
                break
            pad = p
            widths = measure(ws)
        # still too wide (a wide face or tracking on a long row): set this table smaller,
        # as a typesetter would, down to 70% of the body size
        scale = 1.0
        while sum(widths) > avail and scale > 0.7:
            scale -= 0.05
            px = max(8, int(round(self.style.font_px * scale)))
            reg = ImageFont.truetype(str(self.style.font_path(self.style.font_regular)), px)
            bold = ImageFont.truetype(str(self.style.font_path(self.style.font_bold)), px)
            widths = measure(1.0)
        if sum(widths) > avail:
            raise ValueError(f"table too wide: {sum(widths):.0f}px > {avail}px")
        row_h = self.line_h + 2 * pad
        x_left = self.style.margin
        for r_i, row in enumerate(cell_words):
            self._newline_if_needed(row_h)
            font = bold if (b.header and r_i == 0) else reg
            x = x_left
            for c_i in range(n_cols):
                if grid > 0:
                    self.draw.rectangle((x, self.y, x + widths[c_i], self.y + row_h),
                                        outline=self.style.grid_color, width=grid)
                if c_i < len(row):
                    self._draw_line(row[c_i], x + pad, self.y + pad, font)
                x += widths[c_i]
            self.y += row_h
        self.y += self.line_h // 2

    def spacer(self, b: Spacer) -> None:
        self.y += b.px

    def run(self) -> None:
        for block in self.spec.blocks:
            if isinstance(block, Heading):
                self.heading(block)
            elif isinstance(block, Paragraph):
                self.paragraph(block)
            elif isinstance(block, Table):
                self.table(block)
            elif isinstance(block, Spacer):
                self.spacer(block)
            else:
                raise TypeError(f"unknown block {type(block).__name__}")


def render_page(spec: PageSpec, style: RenderStyle, page_id: str, seed: int,
                image_name: str | None = None) -> tuple[np.ndarray, Manifest]:
    """Render to (HxWx3 uint8 RGB array, Manifest). Deterministic for fixed inputs."""
    layout = _Layout(spec, style)
    layout.run()
    targets: list[Target] = []
    for idx, run in enumerate(layout.target_runs):
        tokens = layout.target_tokens.get(idx, [])
        if not tokens:
            raise ValueError(f"target {run.text!r} was never drawn")
        bbox = tokens[0].bbox
        for t in tokens[1:]:
            bbox = bbox.union(t.bbox)
        targets.append(Target(id=f"t{idx}", text=run.text, kind=run.target or "", bbox=bbox, tokens=tokens))
    manifest = Manifest(
        page_id=page_id,
        image=image_name or f"{page_id}.png",
        width=style.width, height=style.height, dpi=style.dpi, seed=seed,
        source={"kind": "synthetic", "template": spec.template,
                "font": Path(style.font_regular).stem, "font_px": style.font_px,
                "letter_spacing": style.letter_spacing},
        targets=targets,
    )
    return np.asarray(layout.img, dtype=np.uint8).copy(), manifest


def draw_debug_boxes(image: np.ndarray, manifest: Manifest) -> np.ndarray:
    """Return a copy with target boxes outlined in red and token boxes in blue."""
    img = Image.fromarray(image)
    d = ImageDraw.Draw(img)
    for t in manifest.targets:
        for k in t.tokens:
            d.rectangle(k.bbox.to_list(), outline=(60, 90, 255), width=1)
        d.rectangle(t.bbox.pad(3).to_list(), outline=(220, 30, 30), width=2)
        d.text((t.bbox.x0, t.bbox.y0 - 18), t.id, fill=(220, 30, 30))
    return np.asarray(img, dtype=np.uint8).copy()


def save_png(image: np.ndarray, path: Path) -> None:
    Image.fromarray(image).save(str(path), format="PNG", optimize=False)


def load_png(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.uint8).copy()


__all__ = ["RenderStyle", "render_page", "draw_debug_boxes", "save_png", "load_png", "replace"]

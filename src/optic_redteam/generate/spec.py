"""Content model for a synthetic page.

A PageSpec is plain data: an ordered list of blocks. Text lives in Runs, and a Run that
carries a `target` kind is a string the OCR must recover. Session 3's render-time
perturbations (glyph substitution, letter spacing, font swaps) edit this spec or the
RenderStyle, never the renderer, which keeps the renderer a pure function.

Rule: a target Run is always drawn as one contiguous run on a single line inside one
layout block (one table cell or part of one paragraph line). The renderer enforces this.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Union

TARGET_KINDS = ("part_number", "quantity", "date", "code", "phrase")


@dataclass
class Run:
    text: str                   # what a person reads; the manifest records this
    target: str | None = None   # one of TARGET_KINDS, or None for filler text
    display: str | None = None  # what is actually drawn, when a glyph perturbation differs from text

    @property
    def drawn(self) -> str:
        return self.display if self.display is not None else self.text


@dataclass
class Heading:
    text: str
    level: int = 1              # 1 = page title, 2 = section


@dataclass
class Paragraph:
    runs: list[Run]


@dataclass
class Table:
    rows: list[list[Run]]       # each cell is exactly one Run
    header: bool = True         # first row drawn bold


@dataclass
class Spacer:
    px: int = 20


Block = Union[Heading, Paragraph, Table, Spacer]


@dataclass
class PageSpec:
    template: str
    blocks: list[Block] = field(default_factory=list)

    def target_runs(self) -> list[Run]:
        out: list[Run] = []
        for b in self.blocks:
            if isinstance(b, Paragraph):
                out.extend(r for r in b.runs if r.target)
            elif isinstance(b, Table):
                out.extend(c for row in b.rows for c in row if c.target)
        return out

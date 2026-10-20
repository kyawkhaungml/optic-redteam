"""Page manifest: the ground truth for one page.

A manifest records every *target* (a string we expect OCR to recover) together with its
pixel bounding box. The scorer and the blue-team detector both consume this file, so the
schema is versioned and kept free of anything renderer-specific.

Coordinates are pixels, origin top-left, boxes are [x0, y0, x1, y1] with x1/y1 exclusive.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1


@dataclass(frozen=True)
class Box:
    x0: int
    y0: int
    x1: int
    y1: int

    @property
    def width(self) -> int:
        return self.x1 - self.x0

    @property
    def height(self) -> int:
        return self.y1 - self.y0

    @property
    def center(self) -> tuple[float, float]:
        return ((self.x0 + self.x1) / 2.0, (self.y0 + self.y1) / 2.0)

    def contains_point(self, x: float, y: float) -> bool:
        return self.x0 <= x < self.x1 and self.y0 <= y < self.y1

    def union(self, other: "Box") -> "Box":
        return Box(min(self.x0, other.x0), min(self.y0, other.y0),
                   max(self.x1, other.x1), max(self.y1, other.y1))

    def pad(self, px: int) -> "Box":
        return Box(self.x0 - px, self.y0 - px, self.x1 + px, self.y1 + px)

    def clip(self, width: int, height: int) -> "Box":
        return Box(max(0, self.x0), max(0, self.y0), min(width, self.x1), min(height, self.y1))

    def to_list(self) -> list[int]:
        return [self.x0, self.y0, self.x1, self.y1]

    @classmethod
    def from_list(cls, v: list[int]) -> "Box":
        x0, y0, x1, y1 = (int(round(c)) for c in v)
        return cls(x0, y0, x1, y1)


@dataclass
class Token:
    text: str
    bbox: Box


@dataclass
class Target:
    id: str
    text: str
    kind: str           # part_number | quantity | date | code | phrase
    bbox: Box
    tokens: list[Token] = field(default_factory=list)


@dataclass
class Manifest:
    page_id: str
    image: str           # file name of the PNG, relative to the manifest's directory
    width: int
    height: int
    dpi: int
    seed: int
    source: dict[str, Any]   # {"kind": "synthetic"|"pdf", "template": ..., "font": ..., ...}
    targets: list[Target]
    schema_version: int = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "page_id": self.page_id,
            "image": self.image,
            "width": self.width,
            "height": self.height,
            "dpi": self.dpi,
            "seed": self.seed,
            "source": self.source,
            "targets": [
                {
                    "id": t.id,
                    "text": t.text,
                    "kind": t.kind,
                    "bbox": t.bbox.to_list(),
                    "tokens": [{"text": k.text, "bbox": k.bbox.to_list()} for k in t.tokens],
                }
                for t in self.targets
            ],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Manifest":
        version = d.get("schema_version", 1)
        if version != SCHEMA_VERSION:
            raise ValueError(f"manifest schema {version} not supported (expected {SCHEMA_VERSION})")
        return cls(
            page_id=d["page_id"],
            image=d["image"],
            width=int(d["width"]),
            height=int(d["height"]),
            dpi=int(d["dpi"]),
            seed=int(d["seed"]),
            source=dict(d.get("source", {})),
            targets=[
                Target(
                    id=t["id"],
                    text=t["text"],
                    kind=t["kind"],
                    bbox=Box.from_list(t["bbox"]),
                    tokens=[Token(k["text"], Box.from_list(k["bbox"])) for k in t.get("tokens", [])],
                )
                for t in d["targets"]
            ],
            schema_version=version,
        )

    def save(self, path: Path) -> None:
        path = Path(path)
        path.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Manifest":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    @property
    def boxes(self) -> list[Box]:
        return [t.bbox for t in self.targets]

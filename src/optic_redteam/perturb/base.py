"""Perturbation interface and registry.

A perturbation is a pure function  apply(image, params, seed) -> image  on an RGB uint8
HxWx3 array, plus an optional pure  transform_boxes(boxes, params, shape, seed) -> boxes  that
geometric perturbations use to say where the targets moved. Everything else (identity
box transform, intensity -> params lookup) is shared here.

Intensity is an ordinal level (1..N) whose exact parameters are declared per perturbation
in `levels`, so the report can say "rotation, level 3" and DECISIONS.md can say what
level 3 means in degrees.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import copy
import zlib
from typing import Any, Callable, Protocol

import numpy as np

from ..manifest import Box

Params = dict[str, Any]
ApplyFn = Callable[[np.ndarray, Params, int], np.ndarray]
BoxFn = Callable[[list[Box], Params, tuple[int, int], int], list[Box]]


def identity_boxes(boxes: list[Box], params: Params, shape: tuple[int, int], seed: int) -> list[Box]:
    return list(boxes)


def affine_boxes(boxes: list[Box], M: np.ndarray, shape: tuple[int, int]) -> list[Box]:
    """Map each box's four corners through a 2x3 affine matrix (the same one passed to
    cv2.warpAffine) and return the axis-aligned bounding box, clipped to the page."""
    h, w = shape
    out: list[Box] = []
    for b in boxes:
        pts = np.array([[b.x0, b.y0], [b.x1, b.y0], [b.x0, b.y1], [b.x1, b.y1]], dtype=np.float64)
        mapped = pts @ M[:, :2].T + M[:, 2]
        x0, y0 = mapped.min(axis=0)
        x1, y1 = mapped.max(axis=0)
        out.append(Box(int(np.floor(x0)), int(np.floor(y0)), int(np.ceil(x1)), int(np.ceil(y1))).clip(w, h))
    return out


def clip_u8(arr: np.ndarray) -> np.ndarray:
    return np.clip(np.rint(arr), 0, 255).astype(np.uint8)


class Perturbation(Protocol):
    name: str
    family: str
    levels: dict[int, Params]

    def apply(self, image: np.ndarray, params: Params, seed: int) -> np.ndarray: ...
    def transform_boxes(self, boxes: list[Box], params: Params, shape: tuple[int, int], seed: int) -> list[Box]: ...


@dataclass
class ImagePerturbation:
    """Wraps a pure function on pixels as a registered perturbation.

    `fn(image, params, seed)`; set `needs_boxes=True` for `fn(image, params, seed, boxes)`
    (the targeted family), where `boxes` are the manifest's target boxes."""
    name: str
    family: str
    fn: Callable[..., np.ndarray]
    levels: dict[int, Params] = field(default_factory=dict)
    box_fn: BoxFn = identity_boxes
    doc: str = ""
    needs_boxes: bool = False
    kind: str = "image"

    def apply(self, image: np.ndarray, params: Params, seed: int, boxes: list[Box] | None = None) -> np.ndarray:
        _check_image(image)
        if self.needs_boxes:
            if boxes is None:
                raise ValueError(f"{self.name} needs the target boxes")
            out = self.fn(image, params, seed, boxes)
        else:
            out = self.fn(image, params, seed)
        _check_image(out)
        return out

    def transform_boxes(self, boxes: list[Box], params: Params, shape: tuple[int, int], seed: int) -> list[Box]:
        return self.box_fn(boxes, params, shape, seed)

    def params_for(self, intensity: int) -> Params:
        if intensity == 0:
            return {}
        if intensity not in self.levels:
            raise KeyError(f"{self.name}: no level {intensity}; have {sorted(self.levels)}")
        return dict(self.levels[intensity])


def _check_image(img: np.ndarray) -> None:
    if not (isinstance(img, np.ndarray) and img.dtype == np.uint8 and img.ndim == 3 and img.shape[2] == 3):
        raise TypeError(f"expected uint8 HxWx3 RGB array, got {getattr(img, 'dtype', None)} {getattr(img, 'shape', None)}")


@dataclass
class RenderPerturbation:
    """A perturbation applied before rendering: `fn(spec, style, params, seed) -> (spec, style)`.

    Only synthetic pages can be re-rendered, so the runner skips these on imported pages.
    The spec is deep-copied before `fn` sees it, so `fn` may edit it freely."""
    name: str
    family: str
    fn: Callable[..., tuple[Any, Any]]
    levels: dict[int, Params] = field(default_factory=dict)
    doc: str = ""
    kind: str = "render"
    needs_boxes: bool = False

    def apply(self, spec: Any, style: Any, params: Params, seed: int) -> tuple[Any, Any]:
        return self.fn(copy.deepcopy(spec), style, params, seed)

    def transform_boxes(self, boxes: list[Box], params: Params, shape: tuple[int, int], seed: int) -> list[Box]:
        return list(boxes)   # boxes come from the re-render, never from here

    def params_for(self, intensity: int) -> Params:
        if intensity == 0:
            return {}
        if intensity not in self.levels:
            raise KeyError(f"{self.name}: no level {intensity}; have {sorted(self.levels)}")
        return dict(self.levels[intensity])


AnyPerturbation = ImagePerturbation | RenderPerturbation
_REGISTRY: dict[str, AnyPerturbation] = {}


def register(p: AnyPerturbation) -> AnyPerturbation:
    if p.name in _REGISTRY:
        raise ValueError(f"perturbation {p.name!r} already registered")
    _REGISTRY[p.name] = p
    return p


def get(name: str) -> AnyPerturbation:
    try:
        return _REGISTRY[name]
    except KeyError:
        raise KeyError(f"unknown perturbation {name!r}; known: {sorted(_REGISTRY)}") from None


def names(kind: str | None = None) -> list[str]:
    return sorted(n for n, p in _REGISTRY.items() if kind is None or p.kind == kind)


def rng_for(seed: int, name: str) -> np.random.Generator:
    """Per-perturbation RNG so two perturbations with the same seed draw different noise.
    Python's hash() is salted per process, so a CRC of the name is used instead."""
    return np.random.default_rng([int(seed), zlib.crc32(name.encode("utf-8"))])

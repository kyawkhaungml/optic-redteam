"""Targeted perturbations: an existing image perturbation applied only inside the target
boxes (padded by a few pixels). Everything outside the boxes is pixel-identical to the
clean page, so these answer "does damage have to be page-wide to work?"
"""

from __future__ import annotations

import numpy as np

from ..manifest import Box
from .base import ImagePerturbation, Params, get, register

PAD = 6
BASES = ["blur", "noise", "salt_pepper", "brightness", "illumination"]


def make_targeted(base_name: str) -> ImagePerturbation:
    base = get(base_name)

    def fn(image: np.ndarray, params: Params, seed: int, boxes: list[Box]) -> np.ndarray:
        out = image.copy()
        h, w = image.shape[:2]
        for b in boxes:
            bb = b.pad(PAD).clip(w, h)
            if bb.width <= 0 or bb.height <= 0:
                continue
            crop = np.ascontiguousarray(image[bb.y0:bb.y1, bb.x0:bb.x1])
            out[bb.y0:bb.y1, bb.x0:bb.x1] = base.apply(crop, params, seed)
        return out

    return ImagePerturbation(
        name=f"targeted_{base_name}", family="targeted", fn=fn, needs_boxes=True,
        levels=dict(base.levels), doc=f"`{base_name}` applied only inside the target boxes (+{PAD} px).",
    )


for _name in BASES:
    register(make_targeted(_name))

"""Perturbation library. Importing this package registers every perturbation.

Families: baseline (`none`), geometric, degrade, lighting (Session 2);
typographic, overlay, glyph, targeted (Session 3).
"""

from __future__ import annotations

import numpy as np

from .base import ImagePerturbation, Params, RenderPerturbation, affine_boxes, get, names, register, rng_for

__all__ = ["ImagePerturbation", "Params", "RenderPerturbation", "affine_boxes", "get", "names", "register", "rng_for"]


def _identity(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    return image.copy()


register(ImagePerturbation(name="none", family="baseline", fn=_identity, levels={}, doc="Clean page, no change."))

from . import degrade, geometric, lighting  # noqa: E402,F401  (registration side effects)
from . import glyph, overlay, targeted, typographic  # noqa: E402,F401  (Session 3; targeted must follow its bases)

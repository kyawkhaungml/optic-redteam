"""Lighting perturbations: contrast, brightness and uneven illumination.

Tesseract binarises the page (decides which pixels are ink) before reading it. Lighting
attacks push the ink and the paper closer together so that threshold has less to work with.
"""

from __future__ import annotations

import numpy as np

from .base import ImagePerturbation, Params, clip_u8, register, rng_for


def contrast(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    f = float(params["factor"])
    return clip_u8(128.0 + (image.astype(np.float64) - 128.0) * f)


register(ImagePerturbation(
    name="contrast", family="lighting", fn=contrast,
    levels={1: {"factor": 0.7}, 2: {"factor": 0.5}, 3: {"factor": 0.35}, 4: {"factor": 0.25}, 5: {"factor": 0.18}},
    doc="Pull every pixel toward mid-gray by the factor: washed-out photocopy.",
))


def brightness(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    return clip_u8(image.astype(np.float64) + float(params["offset"]))


register(ImagePerturbation(
    name="brightness", family="lighting", fn=brightness,
    levels={1: {"offset": 60}, 2: {"offset": 100}, 3: {"offset": 130}, 4: {"offset": 150}, 5: {"offset": 170}},
    doc="Add a constant: the paper saturates to white and the ink fades to gray (over-exposure).",
))


def illumination(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    h, w = image.shape[:2]
    rng = rng_for(seed, "illumination")
    direction = int(rng.integers(0, 4))      # 0 L->R, 1 R->L, 2 T->B, 3 B->T
    strength = float(params["strength"])
    ramp_w = np.linspace(1.0, 1.0 - strength, w, dtype=np.float64)
    ramp_h = np.linspace(1.0, 1.0 - strength, h, dtype=np.float64)
    if direction == 0:
        field = np.broadcast_to(ramp_w[None, :], (h, w))
    elif direction == 1:
        field = np.broadcast_to(ramp_w[::-1][None, :], (h, w))
    elif direction == 2:
        field = np.broadcast_to(ramp_h[:, None], (h, w))
    else:
        field = np.broadcast_to(ramp_h[::-1][:, None], (h, w))
    return clip_u8(image.astype(np.float64) * field[:, :, None])


register(ImagePerturbation(
    name="illumination", family="lighting", fn=illumination,
    levels={1: {"strength": 0.25}, 2: {"strength": 0.4}, 3: {"strength": 0.55}, 4: {"strength": 0.65}, 5: {"strength": 0.75}},
    doc="Linear shading from one edge (direction from seed): a lamp on one side of the desk.",
))

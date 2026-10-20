"""Geometric perturbations: the page is moved, not degraded. Each supplies a box transform.

Why these matter: Tesseract's layout analysis assumes near-horizontal text lines. A few
degrees of rotation or a gentle curl is normal for a phone photo or a sloppy scan, so these
are the attacks most likely to occur by accident in the field.
"""

from __future__ import annotations

import math

import cv2
import numpy as np

from ..manifest import Box
from .base import ImagePerturbation, Params, affine_boxes, register, rng_for

WHITE = (255, 255, 255)


# ---- rotate -------------------------------------------------------------------------

def _rotation_matrix(shape: tuple[int, int], params: Params, seed: int) -> np.ndarray:
    h, w = shape
    sign = 1.0 if rng_for(seed, "rotate").random() < 0.5 else -1.0
    return cv2.getRotationMatrix2D((w / 2.0, h / 2.0), sign * float(params["degrees"]), 1.0)


def rotate(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    h, w = image.shape[:2]
    M = _rotation_matrix((h, w), params, seed)
    return cv2.warpAffine(image, M, (w, h), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=WHITE)


def rotate_boxes(boxes: list[Box], params: Params, shape: tuple[int, int], seed: int) -> list[Box]:
    return affine_boxes(boxes, _rotation_matrix(shape, params, seed), shape)


register(ImagePerturbation(
    name="rotate", family="geometric", fn=rotate, box_fn=rotate_boxes,
    levels={1: {"degrees": 0.5}, 2: {"degrees": 1.0}, 3: {"degrees": 2.0}, 4: {"degrees": 3.0}},
    doc="Rotate the whole page about its centre by +/- degrees (sign from seed), white fill.",
))


# ---- skew (horizontal shear) ----------------------------------------------------------

def _shear_matrix(shape: tuple[int, int], params: Params, seed: int) -> np.ndarray:
    h, w = shape
    sign = 1.0 if rng_for(seed, "skew").random() < 0.5 else -1.0
    s = sign * float(params["shear"])
    # x' = x + s*(y - h/2): shear about the vertical centre so the page stays put
    return np.array([[1.0, s, -s * h / 2.0], [0.0, 1.0, 0.0]], dtype=np.float64)


def skew(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    h, w = image.shape[:2]
    M = _shear_matrix((h, w), params, seed)
    return cv2.warpAffine(image, M, (w, h), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=WHITE)


def skew_boxes(boxes: list[Box], params: Params, shape: tuple[int, int], seed: int) -> list[Box]:
    return affine_boxes(boxes, _shear_matrix(shape, params, seed), shape)


register(ImagePerturbation(
    name="skew", family="geometric", fn=skew, box_fn=skew_boxes,
    levels={1: {"shear": 0.01}, 2: {"shear": 0.02}, 3: {"shear": 0.04}, 4: {"shear": 0.06}},
    doc="Horizontal shear by +/- factor (sign from seed): upright text leans like italics.",
))


# ---- warp (sinusoidal page curl) ------------------------------------------------------

def _displacement(shape: tuple[int, int], params: Params, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Forward displacement (dx as a function of y, dy as a function of x), in pixels."""
    h, w = shape
    rng = rng_for(seed, "warp")
    amp = float(params["amplitude"])
    phase_x, phase_y = rng.uniform(0, 2 * math.pi, size=2)
    ys = np.arange(h, dtype=np.float32)
    xs = np.arange(w, dtype=np.float32)
    dx_of_y = amp * np.sin(2 * math.pi * ys / h + phase_x)      # horizontal shift per row
    dy_of_x = amp * np.sin(2 * math.pi * xs / w + phase_y)      # vertical shift per column
    return dx_of_y.astype(np.float32), dy_of_x.astype(np.float32)


def warp(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    h, w = image.shape[:2]
    dx_of_y, dy_of_x = _displacement((h, w), params, seed)
    grid_x, grid_y = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    # remap samples src at (map_x, map_y) for each dst pixel: forward shift +d means src = dst - d
    map_x = grid_x - dx_of_y[:, None]
    map_y = grid_y - dy_of_x[None, :]
    return cv2.remap(image, map_x, map_y, interpolation=cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_CONSTANT, borderValue=WHITE)


def warp_boxes(boxes: list[Box], params: Params, shape: tuple[int, int], seed: int) -> list[Box]:
    h, w = shape
    dx_of_y, dy_of_x = _displacement(shape, params, seed)
    pad = int(math.ceil(float(params["amplitude"]) * 0.25)) + 1
    out: list[Box] = []
    for b in boxes:
        xs, ys = [], []
        for x, y in ((b.x0, b.y0), (b.x1, b.y0), (b.x0, b.y1), (b.x1, b.y1)):
            xi, yi = min(max(x, 0), w - 1), min(max(y, 0), h - 1)
            xs.append(x + float(dx_of_y[yi]))
            ys.append(y + float(dy_of_x[xi]))
        out.append(Box(int(math.floor(min(xs))), int(math.floor(min(ys))),
                       int(math.ceil(max(xs))), int(math.ceil(max(ys)))).pad(pad).clip(w, h))
    return out


register(ImagePerturbation(
    name="warp", family="geometric", fn=warp, box_fn=warp_boxes,
    levels={1: {"amplitude": 2}, 2: {"amplitude": 4}, 3: {"amplitude": 8}, 4: {"amplitude": 12}},
    doc="Smooth sinusoidal displacement (one period across the page, phase from seed): a curled scan.",
))

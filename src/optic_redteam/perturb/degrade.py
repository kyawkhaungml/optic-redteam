"""Degradation perturbations: the image quality drops, the geometry stays.

These imitate what copying, scanning, faxing and re-sharing do to a document. None of them
move the targets, so the box transform is the identity.
"""

from __future__ import annotations

import io

import cv2
import numpy as np
from PIL import Image

from .base import ImagePerturbation, Params, clip_u8, register, rng_for


def blur(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    return cv2.GaussianBlur(image, (0, 0), sigmaX=float(params["sigma"]), sigmaY=float(params["sigma"]))


register(ImagePerturbation(
    name="blur", family="degrade", fn=blur,
    levels={1: {"sigma": 1.0}, 2: {"sigma": 1.5}, 3: {"sigma": 2.0}, 4: {"sigma": 2.5}, 5: {"sigma": 3.0}},
    doc="Gaussian blur with the given sigma in pixels: an out-of-focus photo.",
))


def noise(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    rng = rng_for(seed, "noise")
    n = rng.normal(0.0, float(params["sigma"]), size=image.shape)
    return clip_u8(image.astype(np.float64) + n)


register(ImagePerturbation(
    name="noise", family="degrade", fn=noise,
    levels={1: {"sigma": 10}, 2: {"sigma": 20}, 3: {"sigma": 35}, 4: {"sigma": 50}, 5: {"sigma": 70}},
    doc="Additive Gaussian noise per pixel and channel (sigma in gray levels): sensor grain.",
))


def salt_pepper(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    rng = rng_for(seed, "salt_pepper")
    h, w = image.shape[:2]
    out = image.copy()
    hit = rng.random((h, w)) < float(params["fraction"])
    salt = rng.random((h, w)) < 0.5
    out[hit & salt] = 255
    out[hit & ~salt] = 0
    return out


register(ImagePerturbation(
    name="salt_pepper", family="degrade", fn=salt_pepper,
    levels={1: {"fraction": 0.005}, 2: {"fraction": 0.01}, 3: {"fraction": 0.02},
            4: {"fraction": 0.04}, 5: {"fraction": 0.08}},
    doc="A fraction of pixels forced to pure black or white: dust and dropouts on a fax or copier.",
))


def jpeg(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    buf = io.BytesIO()
    Image.fromarray(image).save(buf, format="JPEG", quality=int(params["quality"]), subsampling=2)
    buf.seek(0)
    return np.asarray(Image.open(buf).convert("RGB"), dtype=np.uint8).copy()


register(ImagePerturbation(
    name="jpeg", family="degrade", fn=jpeg,
    levels={1: {"quality": 50}, 2: {"quality": 30}, 3: {"quality": 20}, 4: {"quality": 12}, 5: {"quality": 8}},
    doc="JPEG encode and decode at the given quality: block artefacts and ringing around glyphs.",
))


def downscale(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    h, w = image.shape[:2]
    s = float(params["scale"])
    small = cv2.resize(image, (max(1, round(w * s)), max(1, round(h * s))), interpolation=cv2.INTER_AREA)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


register(ImagePerturbation(
    name="downscale", family="degrade", fn=downscale,
    levels={1: {"scale": 0.75}, 2: {"scale": 0.6}, 3: {"scale": 0.5}, 4: {"scale": 0.4}, 5: {"scale": 0.33}},
    doc="Shrink by the factor and scale back up: a low-resolution capture, strokes lose detail.",
))

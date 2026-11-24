"""Color and camera perturbations: tint, color depth and under-exposure.

Tesseract turns the page into gray (luminance) before deciding which pixels are ink. These
attacks change the page in ways a person barely notices but that move ink and paper closer
together in that gray image: colored light or paper (tint), a capture saved with too few
colors (color_depth), and a dark phone photo (underexposure). Over-exposure is already
covered by `brightness`.
"""

from __future__ import annotations

import numpy as np

from .base import ImagePerturbation, Params, clip_u8, register, rng_for

# Casts a page picks up from colored paper or colored light (RGB, 0..255). Their luminance
# ranges from about 110 (blue) to about 190 (amber), so the paper turns from white to a mid tone.
TINTS: dict[str, tuple[int, int, int]] = {
    "red": (255, 70, 60),
    "green": (70, 200, 80),
    "blue": (70, 110, 255),
    "amber": (255, 175, 40),
}
_TINT_ORDER = ("red", "green", "blue", "amber")


def tint_color(seed: int) -> str:
    """The cast a given seed picks, so reports and tests can name it."""
    return _TINT_ORDER[int(rng_for(seed, "tint").integers(0, len(_TINT_ORDER)))]


def tint(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    color = np.array(TINTS[tint_color(seed)], dtype=np.float64) / 255.0
    amount = float(params["amount"])
    ink = float(params.get("ink", 0.0))
    v = image.astype(np.float64) / 255.0
    v = ink + (1.0 - ink) * v                        # faded ink: black lifts toward the paper
    gain = (1.0 - amount) + amount * color          # multiply blend: everything takes the color
    return clip_u8(v * 255.0 * gain[None, None, :])


register(ImagePerturbation(
    name="tint", family="color", fn=tint,
    levels={1: {"amount": 0.5, "ink": 0.1}, 2: {"amount": 0.7, "ink": 0.2}, 3: {"amount": 0.85, "ink": 0.3},
            4: {"amount": 1.0, "ink": 0.35}, 5: {"amount": 1.0, "ink": 0.45}},
    doc="Colored paper or colored light (red, green, blue or amber, from seed) on faded ink: both take the color, so in gray the ink and paper move closer together.",
))

# 4x4 Bayer matrix: the threshold pattern used by ordered dithering (fax machines, GIF export).
_BAYER4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], dtype=np.float64)


def _dither_thresholds(shape: tuple[int, int], cell: int, seed: int) -> np.ndarray:
    m = (np.kron(_BAYER4, np.ones((cell, cell))) + 0.5) / 16.0       # cell > 1 = coarser dots
    rng = rng_for(seed, "color_depth")
    dy, dx = (int(v) for v in rng.integers(0, m.shape[0], size=2))   # pattern phase from seed
    h, w = shape
    reps = (h // m.shape[0] + 2, w // m.shape[1] + 2)
    return np.tile(m, reps)[dy:dy + h, dx:dx + w]


def color_depth(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    """Off-white paper saved with `bits` per channel, optionally with ordered dithering."""
    levels = 2 ** int(params["bits"]) - 1
    v = image.astype(np.float64) / 255.0 * float(params["paper"])   # real paper is never pure white
    if params.get("dither"):
        t = _dither_thresholds(image.shape[:2], int(params.get("cell", 1)), seed)[:, :, None]
    else:
        t = 0.5
    q = np.floor(v * levels + t) / levels
    return clip_u8(q * 255.0)


register(ImagePerturbation(
    name="color_depth", family="color", fn=color_depth,
    levels={
        1: {"bits": 2, "dither": False, "paper": 0.8},
        2: {"bits": 2, "dither": True, "paper": 0.8},
        3: {"bits": 1, "dither": True, "paper": 0.8},
        4: {"bits": 1, "dither": True, "paper": 0.7},
        5: {"bits": 1, "dither": True, "cell": 2, "paper": 0.8},
    },
    doc="A slightly gray page saved with too few colors (bits per channel), with ordered dithering from L2: a cheap fax or GIF export.",
))


def _to_linear(v: np.ndarray) -> np.ndarray:
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)


def _to_srgb(v: np.ndarray) -> np.ndarray:
    v = np.clip(v, 0.0, 1.0)
    return np.where(v <= 0.0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - 0.055)


def underexposure(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    """A dark camera photo: light is cut by `stops` in linear light, then sensor noise is added."""
    lin = _to_linear(image.astype(np.float64) / 255.0) * 2.0 ** (-float(params["stops"]))
    out = _to_srgb(lin) * 255.0
    noise = rng_for(seed, "underexposure").normal(0.0, float(params["noise"]), size=image.shape[:2])
    return clip_u8(out + noise[:, :, None])                         # same noise on all channels (luminance)


register(ImagePerturbation(
    name="underexposure", family="lighting", fn=underexposure,
    levels={
        1: {"stops": 1.0, "noise": 2.0},
        2: {"stops": 1.5, "noise": 3.0},
        3: {"stops": 2.0, "noise": 4.0},
        4: {"stops": 2.5, "noise": 5.0},
        5: {"stops": 3.0, "noise": 6.0},
    },
    doc="A dark phone photo: exposure cut by 1 to 3 stops in linear light plus a little sensor noise. Over-exposure is `brightness`.",
))

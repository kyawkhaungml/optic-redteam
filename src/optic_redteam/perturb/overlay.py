"""Overlay perturbations: something is laid on top of the page.

All image-level and pure. `bleed_through` needs a second page to show through from the
back; it renders one from the generator at a seed derived from the job seed, so it is
still a pure function of (image, params, seed).
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .base import ImagePerturbation, Params, clip_u8, register, rng_for


def background_pattern(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    h, w = image.shape[:2]
    a = float(params["alpha"])
    mask = np.zeros((h, w), dtype=bool)
    mask[::40, :] = True
    mask[:, ::40] = True
    out = image.astype(np.float64)
    out[mask] = out[mask] * (1 - a) + 90.0 * a
    return clip_u8(out)


register(ImagePerturbation(
    name="background_pattern", family="overlay", fn=background_pattern,
    levels={1: {"alpha": 0.06}, 2: {"alpha": 0.12}, 3: {"alpha": 0.2}, 4: {"alpha": 0.3}},
    doc="A faint 40 px grid behind the text, like ruled or security paper.",
))


def scanner_streaks(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    h, w = image.shape[:2]
    rng = rng_for(seed, "scanner_streaks")
    n, a = int(params["count"]), float(params["alpha"])
    field = np.ones(w, dtype=np.float64)
    for _ in range(n):
        x = int(rng.integers(0, w)); width = int(rng.integers(12, 50))
        xs = np.arange(w)
        profile = np.clip(1 - np.abs(xs - x) / width, 0, 1)      # soft-edged band
        field = np.minimum(field, 1 - a * profile)
    return clip_u8(image.astype(np.float64) * field[None, :, None])


register(ImagePerturbation(
    name="scanner_streaks", family="overlay", fn=scanner_streaks,
    levels={1: {"count": 2, "alpha": 0.1}, 2: {"count": 4, "alpha": 0.18}, 3: {"count": 6, "alpha": 0.28}, 4: {"count": 8, "alpha": 0.4}},
    doc="Dark vertical bands at seeded positions, like a dirty scanner glass or roller.",
))


def bleed_through(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    from ..generate import RenderStyle, make_spec, render_page
    h, w = image.shape[:2]
    a = float(params["alpha"])
    back, _ = render_page(make_spec("memo", 5000 + seed), RenderStyle(width=w, height=h), "back", seed)
    back = back[:, ::-1, :].astype(np.float64)                   # mirrored, as seen through the sheet
    out = image.astype(np.float64) - a * (255.0 - back)
    return clip_u8(out)


register(ImagePerturbation(
    name="bleed_through", family="overlay", fn=bleed_through,
    levels={1: {"alpha": 0.08}, 2: {"alpha": 0.15}, 3: {"alpha": 0.25}, 4: {"alpha": 0.35}},
    doc="A mirrored page shows faintly through from the back, as on thin paper.",
))


_WORDS = ["DRAFT", "CONTROLLED", "COPY", "UNVERIFIED"]


def watermark(image: np.ndarray, params: Params, seed: int) -> np.ndarray:
    from ..generate.render import default_font_dir
    h, w = image.shape[:2]
    rng = rng_for(seed, "watermark")
    word = _WORDS[int(rng.integers(0, len(_WORDS)))]
    a = float(params["alpha"])
    font = ImageFont.truetype(str(default_font_dir() / "DejaVuSans-Bold.ttf"), 260)
    layer = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(layer)
    tw = d.textlength(word, font=font)
    txt = Image.new("L", (int(tw) + 40, 320), 0)
    ImageDraw.Draw(txt).text((20, 10), word, font=font, fill=255)
    txt = txt.rotate(30, expand=True, resample=Image.BICUBIC)
    layer.paste(txt, ((w - txt.width) // 2, (h - txt.height) // 2), txt)
    m = np.asarray(layer, dtype=np.float64)[:, :, None] / 255.0
    out = image.astype(np.float64) * (1 - a * m) + 110.0 * a * m
    return clip_u8(out)


register(ImagePerturbation(
    name="watermark", family="overlay", fn=watermark,
    levels={1: {"alpha": 0.1}, 2: {"alpha": 0.2}, 3: {"alpha": 0.35}, 4: {"alpha": 0.5}},
    doc="A large diagonal word (DRAFT, COPY, ...) across the page at the given opacity.",
))

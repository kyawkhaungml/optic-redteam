"""Typographic perturbations: the page is set differently before it is drawn.

These are render-time: they edit the RenderStyle, the page is re-rendered, and the boxes
come out of the renderer. They apply to the whole page because a document is set in one
font. Only synthetic pages can take them.
"""

from __future__ import annotations

from dataclasses import replace

from .base import Params, RenderPerturbation, register


def font_swap(spec, style, params: Params, seed: int):
    return spec, replace(style, font_regular=params["font"], font_bold=params["bold"])


register(RenderPerturbation(
    name="font_swap", family="typographic", fn=font_swap,
    levels={1: {"font": "DejaVuSerif.ttf", "bold": "DejaVuSerif-Bold.ttf"},
            2: {"font": "DejaVuSansMono.ttf", "bold": "DejaVuSansMono-Bold.ttf"},
            3: {"font": "DejaVuSansCondensed.ttf", "bold": "DejaVuSans-Bold.ttf"}},
    doc="Set the page in another typeface: serif, monospace, condensed.",
))

register(RenderPerturbation(
    name="italic", family="typographic", fn=font_swap,
    levels={1: {"font": "DejaVuSans-Oblique.ttf", "bold": "DejaVuSans-Bold.ttf"},
            2: {"font": "DejaVuSerif-Italic.ttf", "bold": "DejaVuSerif-Bold.ttf"}},
    doc="Body text in an oblique or italic face.",
))


def letter_spacing(spec, style, params: Params, seed: int):
    return spec, replace(style, letter_spacing=int(params["px"]))


register(RenderPerturbation(
    name="letter_spacing", family="typographic", fn=letter_spacing,
    levels={1: {"px": 1}, 2: {"px": 2}, 3: {"px": 3}, 4: {"px": 4}, 5: {"px": 6}},   # 8 px overflows the widest table
    doc="Extra pixels between every pair of glyphs (tracking).",
))


def underline(spec, style, params: Params, seed: int):
    return spec, replace(style, underline_px=int(params["px"]), underline_offset=int(params["offset"]))


register(RenderPerturbation(
    name="underline", family="typographic", fn=underline,
    levels={1: {"px": 1, "offset": 3}, 2: {"px": 2, "offset": 2}, 3: {"px": 3, "offset": 1}},
    doc="A rule under every word; higher levels are thicker and closer to the descenders.",
))


def strikethrough(spec, style, params: Params, seed: int):
    return spec, replace(style, strike_px=int(params["px"]))


register(RenderPerturbation(
    name="strikethrough", family="typographic", fn=strikethrough,
    levels={1: {"px": 1}, 2: {"px": 2}, 3: {"px": 3}},
    doc="A rule through the x-height of every word.",
))

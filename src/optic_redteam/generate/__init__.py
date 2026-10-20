"""Synthetic page generation: content spec -> rendered PNG + manifest."""

from .render import RenderStyle, render_page, draw_debug_boxes
from .spec import Heading, PageSpec, Paragraph, Run, Spacer, Table
from .templates import TEMPLATES, make_spec

__all__ = [
    "Heading", "PageSpec", "Paragraph", "Run", "Spacer", "Table",
    "RenderStyle", "render_page", "draw_debug_boxes", "TEMPLATES", "make_spec",
]

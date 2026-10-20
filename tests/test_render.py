import numpy as np
import pytest

from optic_redteam.generate import RenderStyle, TEMPLATES, make_spec, render_page
from optic_redteam.generate.spec import TARGET_KINDS


@pytest.mark.parametrize("template", list(TEMPLATES))
def test_render_is_deterministic(template):
    style = RenderStyle()
    a, ma = render_page(make_spec(template, 7), style, "p", 7)
    b, mb = render_page(make_spec(template, 7), style, "p", 7)
    assert np.array_equal(a, b)
    assert ma == mb


def test_different_seeds_differ():
    style = RenderStyle()
    a, _ = render_page(make_spec("memo", 1), style, "p", 1)
    b, _ = render_page(make_spec("memo", 2), style, "p", 2)
    assert not np.array_equal(a, b)


def test_image_shape_and_dtype(rendered_pages):
    for img, man in rendered_pages:
        assert img.dtype == np.uint8 and img.shape == (man.height, man.width, 3)


def test_one_target_per_kind(rendered_pages):
    for _, man in rendered_pages:
        assert sorted(t.kind for t in man.targets) == sorted(TARGET_KINDS)
        assert [t.id for t in man.targets] == [f"t{i}" for i in range(5)]


def test_target_boxes_contain_ink_and_are_on_one_line(rendered_pages):
    for img, man in rendered_pages:
        gray = img.mean(axis=2)
        for t in man.targets:
            b = t.bbox
            assert 0 < b.x0 < b.x1 <= man.width and 0 < b.y0 < b.y1 <= man.height
            crop = gray[b.y0:b.y1, b.x0:b.x1]
            ink = (crop < 128).mean()
            assert ink > 0.05, (t.text, ink)
            # all tokens share one baseline band: box height is about one line, not two
            assert b.height < RenderStyle().font_px * 1.5, (t.text, b.height)
            assert " ".join(k.text for k in t.tokens) == t.text


def test_tokens_inside_target_box(rendered_pages):
    for _, man in rendered_pages:
        for t in man.targets:
            for k in t.tokens:
                assert t.bbox.x0 <= k.bbox.x0 and k.bbox.x1 <= t.bbox.x1
                assert t.bbox.y0 <= k.bbox.y0 and k.bbox.y1 <= t.bbox.y1


def test_wrap_keeps_multiword_target_together():
    """Force a narrow page and check a 4-word phrase never splits."""
    from optic_redteam.generate.spec import PageSpec, Paragraph, Run
    style = RenderStyle(width=900, margin=100)
    runs = [Run("x " * 20), Run("alpha bravo charlie delta", target="phrase"), Run(" y " * 10)]
    spec = PageSpec(template="t", blocks=[Paragraph(runs)])
    for seed in range(1):
        _, man = render_page(spec, style, "p", seed)
        t = man.targets[0]
        ys = {k.bbox.y0 for k in t.tokens}
        assert max(ys) - min(ys) < 8, "target tokens are on different lines"

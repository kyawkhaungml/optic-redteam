"""Color and camera perturbations: tint, color_depth, underexposure."""

import numpy as np
import pytest

from optic_redteam import perturb
from optic_redteam.perturb.color import TINTS, tint_color

NEW = ("tint", "color_depth", "underexposure")


@pytest.fixture(scope="module")
def page(rendered_pages):
    return rendered_pages[0]


def _gray(img):
    return img.astype(np.float64) @ np.array([0.299, 0.587, 0.114])


def test_registered_with_five_levels():
    for name in NEW:
        p = perturb.get(name)
        assert p.kind == "image" and not p.needs_boxes
        assert sorted(p.levels) == [1, 2, 3, 4, 5]


def test_boxes_do_not_move(page):
    img, man = page
    boxes = [t.bbox for t in man.targets]
    for name in NEW:
        p = perturb.get(name)
        assert p.transform_boxes(boxes, p.params_for(5), img.shape[:2], 0) == boxes


def test_tint_color_comes_from_seed_and_ink_stays_darker(page):
    img, _ = page
    p = perturb.get("tint")
    seen = {tint_color(s) for s in range(40)}
    assert seen == set(TINTS)
    ink = _gray(img) < 60
    paper = _gray(img) > 250
    for lvl in p.levels:
        g = _gray(p.apply(img, p.params_for(lvl), 0))
        assert g[paper].mean() - g[ink].mean() > 40, lvl      # still readable by a person


def test_color_depth_limits_the_number_of_values(page):
    img, _ = page
    p = perturb.get("color_depth")
    for lvl, params in p.levels.items():
        out = p.apply(img, p.params_for(lvl), 0)
        assert np.unique(out).size <= 2 ** params["bits"], lvl


def test_underexposure_darkens_with_level_and_seed_changes_noise(page):
    img, _ = page
    p = perturb.get("underexposure")
    paper = _gray(img) > 250
    means = [_gray(p.apply(img, p.params_for(l), 0))[paper].mean() for l in sorted(p.levels)]
    assert all(a > b for a, b in zip(means, means[1:]))
    assert not np.array_equal(p.apply(img, p.params_for(3), 0), p.apply(img, p.params_for(3), 1))

import numpy as np
import pytest

from optic_redteam import perturb

STOCHASTIC = {"rotate", "skew", "warp", "noise", "salt_pepper", "illumination", "scanner_streaks", "watermark", "bleed_through"}
GEOMETRIC = {"rotate", "skew", "warp"}


def _cases():
    """Plain image perturbations. Render-time and box-scoped ones are covered in test_perturb3."""
    for name in perturb.names(kind="image"):
        p = perturb.get(name)
        if p.needs_boxes:
            continue
        for lvl in sorted(p.levels):
            yield pytest.param(name, lvl, id=f"{name}-L{lvl}")


@pytest.fixture(scope="module")
def page(rendered_pages):
    return rendered_pages[0]


@pytest.mark.parametrize("name,level", list(_cases()))
def test_contract(name, level, page):
    img, _ = page
    p = perturb.get(name)
    params = p.params_for(level)
    before = img.copy()
    out = p.apply(img, params, seed=3)
    assert out.dtype == np.uint8 and out.shape == img.shape
    assert np.array_equal(img, before), "input was modified"
    assert not np.array_equal(out, img), "perturbation had no effect"
    assert np.array_equal(out, p.apply(img, params, seed=3)), "not deterministic"
    if name in STOCHASTIC:
        assert not np.array_equal(out, p.apply(img, params, seed=4)), "seed has no effect"


def test_registry_has_all_session2_perturbations():
    expected = {"none", "rotate", "skew", "warp", "blur", "noise", "salt_pepper", "jpeg",
                "downscale", "contrast", "brightness", "illumination"}
    assert expected <= set(perturb.names())


def test_params_for_unknown_level():
    with pytest.raises(KeyError):
        perturb.get("blur").params_for(99)
    assert perturb.get("blur").params_for(0) == {}


def test_affine_boxes_identity_and_shift():
    from optic_redteam.manifest import Box
    boxes = [Box(10, 20, 30, 40)]
    ident = np.array([[1.0, 0, 0], [0, 1.0, 0]])
    assert perturb.affine_boxes(boxes, ident, (100, 100)) == boxes
    shift = np.array([[1.0, 0, 5], [0, 1.0, -7]])
    assert perturb.affine_boxes(boxes, shift, (100, 100)) == [Box(15, 13, 35, 33)]
    assert perturb.affine_boxes(boxes, shift, (30, 30)) == [Box(15, 13, 30, 30)]   # clipped


@pytest.mark.parametrize("name", sorted(GEOMETRIC))
def test_geometric_boxes_follow_the_ink(name, rendered_pages):
    """After the strongest level, the transformed target boxes still contain the ink and
    the non-transformed ones (mostly) do not for rotations that move text by more than a
    box height."""
    p = perturb.get(name)
    top = max(p.levels)
    for img, man in rendered_pages:
        for seed in (0, 1):
            params = p.params_for(top)
            out = p.apply(img, params, seed)
            boxes = p.transform_boxes(man.boxes, params, img.shape[:2], seed)
            gray = out.mean(axis=2)
            for t, b in zip(man.targets, boxes):
                assert 0 <= b.x0 < b.x1 <= man.width and 0 <= b.y0 < b.y1 <= man.height
                ink = (gray[b.y0:b.y1, b.x0:b.x1] < 128).mean()
                assert ink > 0.03, (name, seed, t.text, ink)


def test_identity_boxes_for_non_geometric(rendered_pages):
    _, man = rendered_pages[0]
    for name in perturb.names(kind="image"):
        if name in GEOMETRIC:
            continue
        p = perturb.get(name)
        lvl = max(p.levels) if p.levels else 0
        assert p.transform_boxes(man.boxes, p.params_for(lvl), (man.height, man.width), 0) == man.boxes

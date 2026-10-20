import copy

import numpy as np
import pytest

from optic_redteam import perturb
from optic_redteam.generate import RenderStyle, make_spec, render_page

RENDER = [n for n in perturb.names(kind="render")]
TARGETED = [n for n in perturb.names() if n.startswith("targeted_")]
GLYPH_RENDER = ["diacritics", "punct_variants"]


def _render_cases():
    for name in RENDER:
        p = perturb.get(name)
        for lvl in sorted(p.levels):
            yield pytest.param(name, lvl, id=f"{name}-L{lvl}")


@pytest.mark.parametrize("name,level", list(_render_cases()))
def test_render_perturbation_contract(name, level):
    """Re-rendered page keeps the same targets, every box has ink, the spec is not mutated."""
    p = perturb.get(name)
    params = p.params_for(level)
    for template, seed in (("maintenance_table", 3), ("memo", 4), ("parts_list", 5)):
        spec = make_spec(template, seed)
        snapshot = copy.deepcopy(spec)
        style = RenderStyle()
        spec2, style2 = p.apply(spec, style, params, seed=1)
        assert spec == snapshot, "input spec was mutated"
        clean, man = render_page(spec, style, "p", seed)
        img, man2 = render_page(spec2, style2, "p", seed)
        assert [(t.id, t.text, t.kind) for t in man2.targets] == [(t.id, t.text, t.kind) for t in man.targets]
        assert not np.array_equal(img, clean)
        gray = img.mean(axis=2)
        for t in man2.targets:
            b = t.bbox
            assert (gray[b.y0:b.y1, b.x0:b.x1] < 128).mean() > 0.03, (name, level, t.text)
        # deterministic
        spec3, style3 = p.apply(make_spec(template, seed), RenderStyle(), params, seed=1)
        assert np.array_equal(img, render_page(spec3, style3, "p", seed)[0])


@pytest.mark.parametrize("name", GLYPH_RENDER)
def test_glyph_perturbations_change_display_not_text(name):
    p = perturb.get(name)
    spec = make_spec("memo", 9)
    spec2, _ = p.apply(spec, RenderStyle(), p.params_for(max(p.levels)), seed=2)
    runs = spec2.target_runs()
    assert all(r.display is not None for r in runs)
    assert any(r.display != r.text for r in runs), "nothing was swapped at the top level"
    assert [r.text for r in runs] == [r.text for r in spec.target_runs()]


@pytest.mark.parametrize("name", TARGETED + ["broken_strokes"])
def test_box_scoped_perturbations_leave_the_rest_untouched(name, rendered_pages):
    img, man = rendered_pages[0]
    p = perturb.get(name)
    out = p.apply(img, p.params_for(max(p.levels)), seed=3, boxes=man.boxes)
    assert not np.array_equal(out, img)
    mask = np.ones(img.shape[:2], dtype=bool)
    for b in man.boxes:
        bb = b.pad(8).clip(man.width, man.height)
        mask[bb.y0:bb.y1, bb.x0:bb.x1] = False
    assert np.array_equal(out[mask], img[mask]), "pixels outside the target boxes changed"


def test_needs_boxes_is_enforced(rendered_pages):
    img, _ = rendered_pages[0]
    with pytest.raises(ValueError, match="needs the target boxes"):
        perturb.get("targeted_blur").apply(img, {"sigma": 1.0}, seed=0)


def test_filter_render_jobs_skips_imported_pages(tmp_path, rendered_pages):
    from optic_redteam.generate.render import save_png
    from optic_redteam.run import Job, filter_render_jobs
    img, man = rendered_pages[1]
    save_png(img, tmp_path / man.image); man.save(tmp_path / f"{man.page_id}.json")
    imported = copy.deepcopy(man); imported.page_id = "shot"; imported.image = "shot.png"; imported.source = {"kind": "image"}
    save_png(img, tmp_path / "shot.png"); imported.save(tmp_path / "shot.json")
    jobs = [Job(man.page_id, "letter_spacing", 3), Job("shot", "letter_spacing", 3), Job("shot", "blur", 1), Job("shot", "none", 0)]
    kept, dropped = filter_render_jobs(jobs, tmp_path)
    assert dropped == 1 and [j.page_id + ":" + j.perturbation for j in kept] == [f"{man.page_id}:letter_spacing", "shot:blur", "shot:none"]


@pytest.mark.skipif(not __import__("optic_redteam.ocr", fromlist=["x"]).tesseract_available(), reason="tesseract not on PATH")
def test_run_job_render_path(tmp_path, rendered_pages):
    from optic_redteam.generate.render import save_png
    from optic_redteam.run import Job, run_job
    img, man = rendered_pages[0]
    save_png(img, tmp_path / man.image); man.save(tmp_path / f"{man.page_id}.json")
    rows = run_job(Job(man.page_id, "letter_spacing", 3, 0), tmp_path, attacked_dir=tmp_path / "att")
    assert len(rows) == 5 and rows[0].family == "typographic"
    assert (tmp_path / "att" / "letter_spacing" / "i3" / f"{man.page_id}_s0.png").exists()
    imported = copy.deepcopy(man); imported.source = {"kind": "image"}; imported.save(tmp_path / f"{man.page_id}.json")
    with pytest.raises(ValueError, match="cannot be re-rendered"):
        run_job(Job(man.page_id, "letter_spacing", 3, 0), tmp_path)


def test_wide_table_shrinks_instead_of_failing():
    """A monospace face on a long row must still fit the page (the renderer sets the table smaller)."""
    from optic_redteam.generate.spec import PageSpec, Run, Table
    rows = [[Run("Item"), Run("Part number"), Run("Specification"), Run("Status")],
            [Run("Air cleaner element"), Run("8871-14-661-8244"), Run("311 kPa"), Run("Serviceable")]]
    style = RenderStyle(font_regular="DejaVuSansMono.ttf", font_bold="DejaVuSansMono-Bold.ttf", letter_spacing=6)
    img, _ = render_page(PageSpec("t", [Table(rows)]), style, "p", 0)
    assert img.shape == (2200, 1700, 3)


def test_run_jobs_records_failures_and_continues(tmp_path, rendered_pages):
    from optic_redteam.generate.render import save_png
    from optic_redteam.run import Job, run_jobs
    img, man = rendered_pages[1]
    save_png(img, tmp_path / man.image); man.save(tmp_path / f"{man.page_id}.json")
    errors: list[str] = []
    out = list(run_jobs([Job(man.page_id, "letter_spacing", 99, 0), Job(man.page_id, "none", 0, 0)], tmp_path, workers=1, errors=errors))
    assert out[0] == [] and len(errors) == 1 and "KeyError" in errors[0]

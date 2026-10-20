from pathlib import Path

import pytest

from optic_redteam.run import Job, SweepConfig, load_sweep_config, plan_jobs


def test_load_sweep_config(tmp_path):
    p = tmp_path / "s.toml"
    p.write_text('[sweep]\nperturbations = ["blur", "rotate"]\nintensities = [1, 3]\nseeds = [0, 1]\n')
    cfg = load_sweep_config(p)
    assert cfg == SweepConfig(["blur", "rotate"], [1, 3], [0, 1])
    p.write_text('[sweep]\nperturbations = ["blur"]\nintensities = "all"\n')
    assert load_sweep_config(p) == SweepConfig(["blur"], None, [0])


def test_plan_jobs_shape_and_order():
    cfg = SweepConfig(["blur", "rotate"], None, [0, 1])
    jobs = plan_jobs(["page_0000", "page_0001"], cfg)
    # blur has 5 levels, rotate 4: (5 + 4) levels x 2 seeds x 2 pages
    assert len(jobs) == 9 * 2 * 2
    assert jobs[0] == Job("page_0000", "blur", 1, 0)
    assert jobs[1] == Job("page_0001", "blur", 1, 0)
    assert all(j.perturbation == "blur" for j in jobs[:20]) and all(j.perturbation == "rotate" for j in jobs[20:])
    assert plan_jobs(["p"], cfg, only_perturbations=["rotate"], only_intensities=[2]) == [
        Job("p", "rotate", 2, 0), Job("p", "rotate", 2, 1)]
    assert plan_jobs(["p"], SweepConfig(["rotate"], [1, 5], [0])) == [Job("p", "rotate", 1, 0)]  # level 5 absent


def test_run_jobs_writes_attacked_png(tmp_path, rendered_pages):
    from optic_redteam.generate.render import save_png
    from optic_redteam.ocr import tesseract_available
    from optic_redteam.run import run_jobs
    if not tesseract_available():
        pytest.skip("tesseract not on PATH")
    img, man = rendered_pages[1]
    pages = tmp_path / "clean"; pages.mkdir()
    save_png(img, pages / man.image); man.save(pages / f"{man.page_id}.json")
    attacked = tmp_path / "attacked"
    jobs = [Job(man.page_id, "jpeg", 1, 0), Job(man.page_id, "rotate", 1, 7)]
    out = list(run_jobs(jobs, pages, attacked_dir=attacked, workers=1))
    assert [len(rows) for rows in out] == [5, 5]
    assert out[0][0].perturbation == "jpeg" and out[0][0].intensity == 1 and out[0][0].family == "degrade"
    assert (attacked / "jpeg" / "i1" / f"{man.page_id}_s0.png").exists()
    assert (attacked / "rotate" / "i1" / f"{man.page_id}_s7.png").exists()


def test_attack_success_table_groups_cells():
    from optic_redteam.report import attack_success_table
    from optic_redteam.run import ResultRow

    def row(run, name, lvl, found, page_pass):
        return ResultRow(run, "p", "memo", name, "x", lvl, 0, "t0", "code", "X", found, found,
                         page_pass, page_pass, 90.0, 90.0, 1, "X", 1, "5", "0")

    rows = [row("a", "blur", 1, True, True), row("b", "blur", 1, False, False),
            row("c", "none", 0, True, True)]
    cells = attack_success_table(rows)
    assert [(c.perturbation, c.intensity, c.runs) for c in cells] == [("none", 0, 1), ("blur", 1, 2)]
    assert cells[1].attack_success_strict == 0.5 and cells[1].target_loss_strict == 0.5
    assert cells[1].params == "sigma=1.0" and cells[0].params == "clean"

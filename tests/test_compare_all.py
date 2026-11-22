from optic_redteam.report import Cell, render_compare_all


def cell(name, lvl, loss, strict=0.0):
    return Cell(name, "x", lvl, "", 20, strict, strict, loss, None)


def test_three_engines_flags_and_baseline_adjustment():
    a = [cell("none", 0, 0.01), cell("blur", 4, 0.07), cell("strike", 2, 0.73)]
    b = [cell("none", 0, 0.05), cell("blur", 4, 1.00), cell("strike", 2, 0.74)]
    c = [cell("none", 0, 0.05), cell("blur", 4, 0.20), cell("strike", 2, 0.80)]
    out = render_compare_all([a, b, c], ["tess", "doc", "rapid"])
    blur = next(l for l in out.splitlines() if l.startswith("blur"))
    strike = next(l for l in out.splitlines() if l.startswith("strike"))
    assert "D" in blur and "A" not in blur.split()[-1]      # engines disagree, not all >= 50%
    assert strike.rstrip().endswith("A")                     # works on every engine
    assert "69%" in strike                                   # 0.74 - 0.05 clean baseline for doc
    assert "Clean-page value per engine: tess 1%, doc 5%, rapid 5%" in out

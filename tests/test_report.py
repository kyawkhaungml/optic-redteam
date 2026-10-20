from pathlib import Path

from optic_redteam.report import by_kind_table, describe, render_markdown, rows_from_csv
from optic_redteam.report import attack_success_table
from optic_redteam.run import ResultRow, write_csv


def _row(run, page, name, fam, lvl, kind, found, page_pass, conf=90.0):
    return ResultRow(run, page, "memo", name, fam, lvl, 0, "t0", kind, "X", found, found or True,
                     page_pass, True, conf, conf, 1, "X", 1, "5.5.3", "0.1.0")


def _rows():
    rows = [_row(f"b{i}", f"p{i}", "none", "baseline", 0, "code", True, True) for i in range(4)]
    for i in range(4):
        rows.append(_row(f"a{i}", f"p{i}", "blur", "degrade", 1, "code", True, True))
        rows.append(_row(f"c{i}", f"p{i}", "blur", "degrade", 3, "phrase", i < 1, i < 1, conf=60.0))
        rows.append(_row(f"d{i}", f"p{i}", "skew", "geometric", 1, "date", True, True))
    return rows


def test_describe_sentences():
    cells = attack_success_table(_rows())
    blur = [c for c in cells if c.perturbation == "blur"]
    assert describe(blur).startswith("cliff between level 1 (0%) and level 3 (75%)")
    skew = [c for c in cells if c.perturbation == "skew"]
    assert describe(skew).startswith("harmless")


def test_by_kind():
    kinds = by_kind_table(_rows())
    assert kinds[0]["kind"] == "phrase" and kinds[0]["lost"] == 0.75


def test_render_markdown_has_sections_and_numbers():
    md = render_markdown(_rows(), contact_sheet="sheet.png", command="make sweep")
    for h in ("# Optic red-team report", "## Baseline", "## Ranking", "## Attack success by perturbation",
              "## What each family did", "## Loss by target kind", "## Confidence", "## Still readable", "## Method"):
        assert h in md, h
    assert "**100% pass strict**" in md
    assert "| 1 | blur | degrade | L3 |" in md
    assert "![contact sheet](sheet.png)" in md


def test_rows_roundtrip_csv(tmp_path):
    rows = _rows()
    write_csv(rows, tmp_path / "r.csv")
    back = rows_from_csv(tmp_path / "r.csv")
    assert back == rows

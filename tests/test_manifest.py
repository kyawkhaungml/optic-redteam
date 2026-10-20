import json

from optic_redteam.manifest import Box, Manifest, Target, Token


def test_box_geometry():
    b = Box(10, 20, 30, 50)
    assert (b.width, b.height) == (20, 30)
    assert b.contains_point(10, 20) and not b.contains_point(30, 50)
    assert b.union(Box(0, 0, 5, 5)) == Box(0, 0, 30, 50)
    assert b.pad(2) == Box(8, 18, 32, 52)
    assert Box.from_list([1.4, 2.6, 3, 4]) == Box(1, 3, 3, 4)


def test_manifest_roundtrip(tmp_path):
    m = Manifest(
        page_id="p", image="p.png", width=10, height=20, dpi=200, seed=3,
        source={"kind": "synthetic", "template": "memo"},
        targets=[Target("t0", "45 N·m", "quantity", Box(1, 2, 3, 4),
                        [Token("45", Box(1, 2, 2, 4)), Token("N·m", Box(2, 2, 3, 4))])],
    )
    path = tmp_path / "p.json"
    m.save(path)
    loaded = Manifest.load(path)
    assert loaded == m
    assert json.loads(path.read_text())["targets"][0]["text"] == "45 N·m"   # not escaped


def test_manifest_rejects_other_schema():
    import pytest
    with pytest.raises(ValueError):
        Manifest.from_dict({"schema_version": 99, "page_id": "x", "image": "x", "width": 1,
                            "height": 1, "dpi": 1, "seed": 0, "targets": []})

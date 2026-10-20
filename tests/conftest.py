import pytest

from optic_redteam.generate import RenderStyle, make_spec, render_page


@pytest.fixture(scope="session")
def rendered_pages():
    """One page per template, rendered once per test session."""
    style = RenderStyle()
    out = []
    for i, template in enumerate(("maintenance_table", "memo", "parts_list")):
        img, man = render_page(make_spec(template, 100 + i), style, f"page_{i:04d}", 100 + i)
        out.append((img, man))
    return out

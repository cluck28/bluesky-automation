import re
from pathlib import Path

CSS = (Path(__file__).parent.parent / "src/static/css/mobile.css").read_text()


def _rule(selector, css=CSS):
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    assert m, f"no rule for {selector}"
    return m.group(1)


def _desktop_blocks():
    # Bodies of every @media (min-width: 992px) block.
    out, i = [], 0
    while (i := CSS.find("@media (min-width: 992px)", i)) != -1:
        start = CSS.index("{", i) + 1
        depth, j = 1, start
        while depth:
            depth += {"{": 1, "}": -1}.get(CSS[j], 0)
            j += 1
        out.append(CSS[start : j - 1])
        i = j
    return "\n".join(out)


def test_chart_box_can_shrink_on_resize():
    # Chart.js pins a pixel height on the canvas; without this the
    # aspect-ratio box never shrinks when the window narrows.
    assert "min-height: 0" in _rule(".m-chart")


def test_schedule_card_is_a_row_on_desktop():
    # Desktop keeps the old compact row (image left, 200px tall).
    desktop = _desktop_blocks()
    assert "flex-direction: row" in _rule(".m-qcard", desktop)
    assert "height: 200px" in _rule(".m-qcard-img", desktop)

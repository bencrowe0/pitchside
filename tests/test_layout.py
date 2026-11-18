"""Layout helpers from Ben's third round (16 Nov): subtitle wrapping, scatter labels, circle spreading, saved choices,
and a compile check of every page (a broken string in report.py once took the whole match report down)."""
import py_compile
import re
from pathlib import Path

import numpy as np

from pitchside.app import labels as L
from pitchside.app import prefs
from pitchside.app.pitch import PX_PER_M, spread, wrap

APP = Path(__file__).resolve().parents[1] / "src" / "pitchside" / "app"


def test_every_page_compiles():
    for f in sorted((APP / "views").glob("*.py")) + sorted(APP.glob("*.py")):
        py_compile.compile(str(f), doraise=True)


def test_wrap_never_splits_a_tag_or_an_open_span():
    sub = ("Rolling 5-minute xThreat of completed passes: <span style='color:#33BBEE'>Brisbane FC</span> above, "
           "<span style='color:#EE7733'>Adelaide United</span> below | ⚽ goals")
    lines = wrap(sub, 40)
    assert len(lines) > 1
    for ln in lines:
        assert ln.count("<") == ln.count(">")
        assert ln.count("<span") == ln.count("</span>")
    assert re.sub(r"<[^>]+>", "", " ".join(lines)).replace(" | ", " ").count("Brisbane FC") == 1


def test_wrap_breaks_long_segments():
    lines = wrap("The 12 completed passes that added the most xThreat (SkillCorner's estimate of how much a pass "
                 "raised the chance of a goal soon after) | 36% of the total", 60)
    assert all(len(ln) <= 60 for ln in lines)
    assert "soon after)" in " ".join(lines)


def _boxes(xs, ys, texts, pos, xr, yr, w=390, h=380, font=12, point=6, gap=7):
    px = (np.asarray(xs) - xr[0]) / (xr[1] - xr[0]) * w
    py = (np.asarray(ys) - yr[0]) / (yr[1] - yr[0]) * h
    return [L._box(a, b, t, p, font, gap + point - 6) for a, b, t, p in zip(px, py, texts, pos) if p]


def test_scatter_labels_never_overlap():
    rng = np.random.default_rng(1)
    xs, ys = rng.normal(size=60), rng.normal(size=60)
    texts = [f"Player {i}" for i in range(60)]
    xr, yr = L.axis_range(xs), L.axis_range(ys)
    pos = L.place(xs, ys, texts, xr, yr, priority=L.outlying(xs, ys))
    boxes = _boxes(xs, ys, texts, pos, xr, yr)
    assert 5 < len(boxes) < 60   # some labelled, the crowded middle left to hover
    for i, a in enumerate(boxes):
        assert not any(L._hit(a, b) for b in boxes[i + 1:])


def test_axis_range_ignores_intervals_and_nan():
    assert L.axis_range([1, 2, np.nan, 3], pad=0) == [1.0, 3.0]
    assert L.axis_range([np.nan]) is None


def test_spread_separates_circles():
    x, y = np.array([0.0, 1.0, 1.5, 20.0]), np.array([0.0, 0.5, -0.5, 0.0])
    nx, ny = spread(x, y, 30)
    need = 30 / PX_PER_M
    for i in range(4):
        for j in range(i + 1, 4):
            assert np.hypot(nx[i] - nx[j], ny[i] - ny[j]) >= need - 1e-6
    assert abs(nx[3] - 20.0) < 1e-9   # a player with room isn't moved


def test_zone_grid_draws_its_rectangles():
    """update_layout(shapes=...) merged by position and silently dropped the zones (shot map, entry zones)."""
    from pitchside.app.pitch import Pitch
    p = Pitch(105, 68, half=True, vertical=True, x_from=22.5)
    z = p.grid([40, 45, 45.5], [0, 3, 2], None, colour="#33BBEE", statistic="count",
               edges=([22.5, 36, 41.5, 47, 52.5], [-34, -20.16, -9.16, 9.16, 20.16, 34]))
    filled = [s for s in p.fig.layout.shapes if s.fillcolor and s.fillcolor.startswith("rgba(51,187,238")]
    assert len(filled) == int((z.value > 0).sum()) == 2
    assert len(p.fig.layout.shapes) == 13 + 2


def test_prefs_snapshot_keeps_plain_report_choices_only():
    session = {"pl_player_cup": 5, "rp_view_cup": "Shots", "pl_compare_cup__sel": [1, 2], "nav__url_player": 5,
               "ch_net_1": {"selection": {}}, "pl_matches__ed_x": {"a": 1}, "tm_x__all": True, "other": 1,
               "f_date": object()}
    snap = prefs.snapshot(session)
    # the match report's section isn't kept: it opens on Overview every session (Ben, 18 Nov)
    assert snap == {"pl_player_cup": 5, "pl_compare_cup__sel": [1, 2]}


def test_note_html_bolds_names_and_splits_lists():
    from pitchside.app.report_ui import note_html
    h = note_html("Top links: #27 B. Halloran ↔ #26 J. O'Shea 11; #6 J. Caletti ↔ #21 A. Burke-Gilroy 10")
    assert "<span class='ps-lead'>Top links</span>" in h
    assert h.count("class='ps-line'") == 2          # one item per line (Ben, 16 Nov)
    assert "<b class='ps-name'>#26 J. O'Shea</b>" in h and "<b class='ps-name'>#21 A. Burke-Gilroy</b>" in h
    assert "<script" not in note_html("<script>x</script>")
    t = note_html("Vs league median, per match: Possession % 50.9 ▲ median 49.0, #6/13; PPDA 7.2 ▼ median 6.1")
    assert t.count("<tr>") == 2 and "class='ps-up'" in t and "class='ps-down'" in t and "#6/13" in t


def test_vs_group_marks_better_and_worse_with_flipped_lower_is_better():
    import pandas as pd
    from pitchside.football import stats as S
    from pitchside.football import takeaways as TK
    me = pd.Series({"pressures": 28.4, "losses": 7.6})
    g = pd.DataFrame({"pressures": [20.0, 21, 22], "losses": [5.0, 6, 7]})
    (line,) = TK.vs_group(me, pd.Series({"pressures": 72, "losses": 4}), g, ["pressures", "losses"], S.METRIC,
                          "strikers")
    assert line.startswith("Vs strikers median, per 90: ")
    assert "Pressing engagements 28.4 ▲ median 21.0, 72nd pct" in line
    assert "Possession losses 7.60 ▼" in line   # more losses than the median is worse
    # about level only within a quarter of the group's spread: 79.9 vs 83.3 with a spread of 4 is worse, not level
    g2 = pd.DataFrame({"pass_pct": [79.0, 83.3, 87.0]})
    (l2,) = TK.vs_group(pd.Series({"pass_pct": 79.9}), None, g2, ["pass_pct"], S.METRIC)
    assert "79.9% ▼" in l2
    (l3,) = TK.vs_group(pd.Series({"pass_pct": 83.0}), None, g2, ["pass_pct"], S.METRIC)
    assert "83.0% ≈" in l3
    assert TK.ordinal(11) == "11th" and TK.ordinal(22) == "22nd" and TK.ordinal(3) == "3rd"


def test_wrap_hover_keeps_lines_short():
    from pitchside.app.pitch import wrap_hover
    out = wrap_hover("<b>Passing</b><br>" + "word " * 40)
    assert all(len(ln) <= 60 for ln in out.split("<br>")[1:])


def test_axis_range_stretch_is_capped():
    assert L.axis_range([0, 10], pad=0, extra=[-100, 2]) == [-3.0, 10.0]
    assert L.axis_range([0, 10], pad=0, extra=[-1, 11]) == [-1.2, 11.2]


def test_no_module_defines_a_top_level_name_twice():
    """A second `def` of the same name silently replaces the first (16 Nov: `pitch.hover_lines`; 18 Nov: a new
    `takeaways._where` broke the Playback takeaways). Every module under src/ defines each top-level function or class
    once."""
    import ast
    from collections import Counter

    from conftest import ROOT
    dup = {}
    for f in (ROOT / "src" / "pitchside").rglob("*.py"):
        names = [n.name for n in ast.parse(f.read_text(encoding="utf-8")).body
                 if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
        twice = [k for k, v in Counter(names).items() if v > 1]
        if twice:
            dup[str(f.relative_to(ROOT))] = twice
    assert not dup, dup


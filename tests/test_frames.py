"""Frame contracts (football/frames.py) and the plotly pitch kit (app/pitch.py)."""
import ast
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pitchside.app import pitch as PK
from pitchside.football import frames as FR

MID = 1886347
SRC = Path(__file__).resolve().parents[1] / "src" / "pitchside"


@pytest.fixture(scope="module")
def db(cup):
    return cup[1]


def test_check_adds_optional_and_rejects_missing():
    f = pd.DataFrame({c: [1] for c in FR.CONTRACTS["shots"][0]})
    out = FR.check(f, "shots")
    assert "xg" in out and out.xg.isna().all()
    with pytest.raises(ValueError):
        FR.check(pd.DataFrame({"x": [1]}), "shots")


def test_label():
    assert FR.label(9, "A. Name") == "#9 A. Name"
    assert FR.label(None, "A. Name") == "A. Name"


def test_builders_meet_contracts_and_carry_numbers(db):
    from pitchside.football import report as R
    m = R.info(db, MID)
    for name, f in [("shots", FR.shots(db, MID)), ("passes", FR.passes(db, MID)), ("carries", FR.carries(db, MID)),
                    ("engagements", FR.engagements(db, MID)), ("shape", FR.shape(db, MID, m.home_id))]:
        FR.check(f, name)
        assert f.number.notna().mean() > 0.95, name
    nodes, links, _ = FR.network(db, MID, m.home_id)
    assert nodes.number.notna().all() and (links.n == links.n_ab + links.n_ba).all()


def test_shot_outcomes_cover_every_shot(db):
    s = FR.shots(db, MID)
    assert set(s.outcome) <= set(FR.OUTCOMES) and s.outcome.notna().all()
    g = FR.goals(db, MID)
    credited_to_shots = g.event_id.isin(s.event_id) & ~g.own_goal
    assert (s.outcome == "goal").sum() == credited_to_shots.sum() >= 1


def test_pitch_traces_with_nan_rows_and_hover():
    p = PK.Pitch()
    df = pd.DataFrame({"player_id": [1, 2], "number": [9, None], "player": ["A", "B"], "x": [1.0, np.nan],
                       "y": [0.0, 2.0]})
    p.players(df, PK.HOME, hover=["a", "b"])
    p.arrows([0, np.nan], [0, 1], [5, 2], [5, 2], PK.PASS, hover=["x", "y"])
    p.grid([1, 2, np.nan], [1, 2, 3], [0.1, 0.2, 0.3])
    fig = p.finish("t")
    hovered = [t for t in fig.data if t.hoverinfo != "skip"]
    assert hovered and all(t.hovertext is not None for t in hovered)
    assert any(t.customdata is not None and t.customdata[0][0] == "player" for t in fig.data)


def test_vertical_half_pitch_ranges():
    p = PK.Pitch(105, 68, half=True, vertical=True)
    (x0, x1), (y0, y1) = p.fig.layout.xaxis.range, p.fig.layout.yaxis.range
    assert x1 - x0 < 80 and y0 < 0 < y1 and y1 > 50


def test_charts_never_query_a_database():
    """R8: chart modules draw frames; they don't import the report/data layer or touch a db."""
    for mod in ("app/pitch.py", "app/match_charts.py"):
        path = SRC / mod
        if not path.exists():
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
        assert "report" not in names and not any(m.endswith("football.report") for m in mods), mod
        assert ".df(" not in path.read_text(encoding="utf-8"), mod


def test_goal_labels_never_overlap():
    """R4: two goals a minute apart, and a third close by, get separate label rows clear of the data."""
    from pitchside.app.match_charts import place_labels
    items = [{"x": 30.0, "y": 0.5, "dir": 1, "text": "#9 A. Striker 30'"},
             {"x": 31.0, "y": 0.5, "dir": 1, "text": "#10 B. Playmaker 31'"},
             {"x": 33.0, "y": 0.6, "dir": 1, "text": "#7 C. Winger 33'"}]
    out = place_labels(items, x_per_char=1.0, height=0.1, clear=lambda a, b, d: 0.8)
    boxes = [(o["x"], o["x1"], o["ly"]) for o in out]
    for i, (a0, a1, ay) in enumerate(boxes):
        assert ay >= 0.8                      # beyond the tallest data under the label
        for b0, b1, by in boxes[i + 1:]:
            assert a1 <= b0 or b1 <= a0 or abs(ay - by) >= 0.1 - 1e-9

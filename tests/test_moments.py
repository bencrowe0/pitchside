"""Ways into Playback, step 1 (17 Nov): event points on the report charts carry their moment, so a click offers "Play
this moment". The guard here builds every event chart from real frames and fails if an event trace lacks it."""
import numpy as np
import pandas as pd
import pytest

from pitchside.app import match_charts as MC
from pitchside.football import frames as FR
from pitchside.football import report as R
from pitchside.football import window as W

MID = 1874553


def test_moments_add_the_event_when_the_match_is_known():
    df = pd.DataFrame({"player_id": [7, np.nan, 9], "event_id": ["8_1", "8_2", None]})
    assert MC.moments(df) == [["player", 7], ["none", 0], ["player", 9]]                   # no match: click-through only
    assert MC.moments(df, 5) == [["player", 7, "event", 5, "8_1"], ["none", 0, "event", 5, "8_2"], ["player", 9]]
    df["match_id"] = [3, 4, 4]
    assert MC.moments(df)[:2] == [["player", 7, "event", 3, "8_1"], ["none", 0, "event", 4, "8_2"]]


def _event_traces(fig):
    """Traces that carry click-through customdata rows (a list per point)."""
    for t in fig.data:
        cd = t.customdata
        if cd is not None and len(cd) and isinstance(cd[0], (list, tuple, np.ndarray)) \
                and len(cd[0]) >= 2 and cd[0][0] in ("player", "none"):
            yield t


def _check(fig, what, db, mid):
    traces = list(_event_traces(fig))
    assert traces, f"{what}: no clickable event traces"
    for t in traces:
        for cd in t.customdata:
            assert len(cd) == 5 and cd[2] in ("event", "frame") and int(cd[3]) == mid, (what, list(cd))
            assert "click to play this moment" in "".join(t.hovertext or []), what
    # every event the chart points at is one Playback can play
    eids = {cd[4] for t in traces for cd in t.customdata if cd[2] == "event"}
    for e in list(eids)[:25]:
        assert W.event_moment(db, mid, e) is not None, (what, e)


def test_every_match_report_event_chart_carries_the_moment(cup):
    """Shots, goals on game control and xThreat flow, most threatening passes, entries (passes and carries) and
    engagements, as the match report draws them (with match_id), for both teams."""
    _, db = cup
    m = R.info(db, MID)
    col = {m.home_id: "#33BBEE", m.away_id: "#EE7733"}
    t, g = R.timeline(db, MID), FR.goals(db, MID)
    _check(MC.game_control(t, g, m.home_id, m.away_id, m.home, m.away, col, match_id=MID), "game control", db, MID)
    _check(MC.xthreat_flow(t, g, m.home_id, m.away_id, m.home, m.away, col, FR.shots(db, MID), match_id=MID),
           "xThreat flow", db, MID)
    P, C, E, S = FR.passes(db, MID), FR.carries(db, MID), FR.engagements(db, MID), FR.shots(db, MID)
    for tid in (m.home_id, m.away_id):
        _check(MC.shots(S[S.team_id == tid], col[tid], "t", m.length, m.width, match_id=MID), "shots", db, MID)
        _check(MC.threat_passes(P[P.team_id == tid], col[tid], "t", m.length, m.width, match_id=MID), "threat", db, MID)
        _check(MC.entries(P[P.team_id == tid], C[C.team_id == tid], col[tid], "t", m.length, m.width, match_id=MID),
               "entries", db, MID)
        _check(MC.engagements(E[E.team_id == tid], col[tid], "t", m.length, m.width, match_id=MID), "engagements",
               db, MID)


def test_player_report_maps_carry_each_rows_match(cup):
    """The player report's events span his matches; each row's own match_id goes into its moment."""
    _, db = cup
    pid = int(FR.shots(db, MID).player_id.iloc[0])
    A = FR.player_actions(db, pid)
    for fig, what in ((MC.pass_map(A["passes"], "#33BBEE", "t", 105, 68), "pass map"),
                      (MC.runs_map(A["runs"], "t", 105, 68), "runs")):
        traces = list(_event_traces(fig))
        assert traces, what
        rows = [cd for t in traces for cd in t.customdata]
        assert all(len(cd) == 5 and cd[2] == "event" for cd in rows), what
        mids = set(A["passes" if what == "pass map" else "runs"].match_id)
        assert {int(cd[3]) for cd in rows} <= {int(x) for x in mids}, what


def test_event_moment_agrees_with_skillcorners_own_coordinates(cup):
    """A run's arrow is SkillCorner's tracking-frame start and end; a line-breaking pass's arrow is the same as its
    strip marker's (both turned from the attacking frame); frames sit inside the event's half."""
    _, db = cup
    ev = db.df(f"""SELECT event_id, frame_start, frame_end, start_x, start_y, end_x, end_y FROM events
                   WHERE match_id = {MID} AND type = 'off_ball_run' ORDER BY frame_start LIMIT 20""")
    for r in ev.itertuples():
        em = W.event_moment(db, MID, r.event_id)
        assert em["a"] == pytest.approx([r.start_x, r.start_y, r.end_x, r.end_y], abs=0.01)
        assert (em["start"], em["end"], em["f"]) == (r.frame_start, r.frame_end, r.frame_start)
        h = W.halves(db, MID)[em["period"]]
        assert h.first <= em["start"] <= em["f1"] <= h.last
    lb = W.markers(db, MID, 1)
    lb = lb[lb.t == "line_break"].head(10)
    for r in lb.itertuples():
        em = W.event_moment(db, MID, r.event_id)
        assert em["a"] == pytest.approx([r.x0, r.y0, r.x1, r.y1], abs=0.01) and em["f"] == r.f
        assert "line-breaking pass" in em["label"]
    assert W.event_moment(db, MID, "no-such-event") is None


def test_every_event_frame_says_its_match(cup):
    """Pages that pool several matches (the team report) draw these frames without a match argument, so each row
    must carry its own `match_id` and `event_id` for "Play this moment" (17 Nov: the team report's passes didn't)."""
    _, db = cup
    for build in (FR.passes, FR.carries, FR.engagements, FR.shots):
        f = build(db, MID)
        assert len(f) and (f.match_id == MID).all() and f.event_id.notna().all(), build.__name__
    pooled = pd.concat([FR.passes(db, MID)])
    fig = MC.threat_passes(pooled, "#33BBEE", "t", 105, 68)          # no match_id argument, as the team page draws it
    assert all(len(cd) == 5 for t in _event_traces(fig) for cd in t.customdata)

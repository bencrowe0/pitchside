"""The event finder in Playback (PLAN.md phase 2, ways in, step 2): the per-match event index, its filters, the
playlist it puts on the strip, and picking a row."""
import json

import pandas as pd
import pytest

from pitchside import player as P
from pitchside import style
from pitchside.football import frames as FR
from pitchside.football import report as R
from pitchside.football import window as W

MID = 1874553


def test_the_index_holds_every_event_as_a_moment(cup):
    """Every match: the contract holds, every event (passing options aside) is in once, has a type, sits inside its
    half, and plays exactly as "Play this moment" would (one definition, `window._moment`)."""
    src, db = cup
    for mid in src.match_ids():
        idx = W.event_index(db, mid)
        FR.check(idx, "event_index")
        n = db.df(f"SELECT count(*) AS n FROM events WHERE match_id = {mid} AND type <> 'passing_option'").n.iloc[0]
        assert len(idx) == n and idx.event_id.is_unique, mid
        assert (idx.types.map(len) > 0).all(), mid
        assert list(idx.start) == sorted(idx.start), mid
        hv = W.halves(db, mid)
        for r in idx.itertuples():
            h = hv[r.period]
            assert h.first <= r.start <= r.f <= r.f1 <= h.last, (mid, r.event_id)
        for r in idx.sample(min(25, len(idx)), random_state=mid % 1000).itertuples():
            em = W.event_moment(db, mid, r.event_id)
            assert {k: em[k] for k in ("start", "end", "f", "f1", "a", "team", "label", "period")} == \
                   {k: getattr(r, k) for k in ("start", "end", "f", "f1", "a", "team", "label", "period")}


def test_the_index_agrees_with_the_strip_and_the_reports(cup):
    """Runs in behind = the strip's run markers; goals = the goals found with a shot; entries = report.py's."""
    src, db = cup
    for mid in src.match_ids():
        idx = W.event_index(db, mid)
        has = lambda t: idx[idx.types.map(lambda ts: t in ts)]   # noqa: E731
        strip = W.strip_data(db, mid)["markers"]
        assert sorted(has("run in behind").label) == sorted(m["label"] for m in strip if m["t"] == "run_behind"), mid
        g = R.goals(db, mid)
        assert set(has("goal").event_id) == set(g.event_id[~g.own_goal].dropna()) & set(R.shots(db, mid).event_id)
        assert set(has("own goal").event_id) == set(g.event_id[g.own_goal].dropna()), mid
        p, c = R.passes(db, mid), R.carries(db, mid)
        assert set(has("pass into the box").event_id) == set(p.event_id[p.into_box]), mid
        assert set(has("carry into the final third").event_id) == set(c.event_id[c.into_final_third]), mid
        assert set(has("shot").event_id) == set(R.shots(db, mid).event_id), mid


def test_filters_combine_and_an_empty_filter_lets_all_through(cup):
    _, db = cup
    idx = W.event_index(db, MID)
    assert len(W.filter_index(idx)) == len(idx)
    m = R.info(db, MID)
    runs = W.filter_index(idx, types=["run in behind"], teams=[m.home], periods=[2])
    assert len(runs) and (runs.team_name == m.home).all() and (runs.period == 2).all()
    assert runs.types.map(lambda ts: "run in behind" in ts).all()
    either = W.filter_index(idx, types=["shot", "regain"])
    assert len(either) == len(W.filter_index(idx, types=["shot"])) + len(W.filter_index(idx, types=["regain"])) \
        - len(idx[idx.types.map(lambda ts: "shot" in ts and "regain" in ts)])
    who = int(runs.player_id.iloc[0])
    his = W.filter_index(idx, players=[who])
    assert (his.player_id == who).all() and len(his) >= (runs.player_id == who).sum()
    # every type offered is one some event has, in the finder's order
    ts = W.finder_types(idx)
    assert ts[:3] == ["goal", "shot", "pass"] and "run in behind" in ts and ts[-1].startswith("engagement")


def test_the_playlist_is_a_valid_strip_and_small_enough(cup):
    """A playlist marker leads in from its start and stops at its end (as "Play this moment"); the payload carrying
    the biggest list there is (every pass of the match) still passes `check_payload` and stays under 1 MB."""
    src, db = cup
    idx = W.event_index(db, MID)
    pl = W.playlist(W.filter_index(idx, types=["pass"]))
    assert [x["f"] for x in pl] == sorted(x["f"] for x in pl)
    r = idx.set_index("label")
    for x in pl[:50]:
        row = r.loc[x["label"]]
        row = row.iloc[0] if isinstance(row, pd.DataFrame) else row
        assert (x["s"], x["e"], x["f"], x["f1"], x["p"]) == (row.start, row.end, row.f, row.f1, row.period)
    assert len(W.playlist(idx)) == min(len(idx), W.PLAYLIST_MAX)
    h = W.halves(db, MID)[2]
    p = W.payload(db, MID, 2, h.first, version="t", seek={"frame": h.first, "token": 1}, opts=dict(P.DEFAULT_OPTS),
                  style=style.player_style(), extra_markers=pl)
    P.check_payload(p)
    assert sum(m["t"] == "finder" for m in p["strip"]["markers"]) == len(pl)
    assert len(json.dumps(p)) < 1_000_000
    # the cached strip itself is untouched
    assert not any(m["t"] == "finder" for m in W.strip_data(db, MID)["markers"])


def test_a_playlist_marker_outside_its_half_is_refused(cup):
    _, db = cup
    idx = W.event_index(db, MID)
    pl = W.playlist(W.filter_index(idx, types=["shot"], periods=[1]))
    pl[0] = {**pl[0], "e": W.halves(db, MID)[2].first + 10}
    h = W.halves(db, MID)[1]
    p = W.payload(db, MID, 1, h.first, version="t", seek=None, opts=dict(P.DEFAULT_OPTS),
                  style=style.player_style(), extra_markers=pl)
    with pytest.raises(ValueError, match="outside its half"):
        P.check_payload(p)


def test_a_picked_row_is_acted_on_once(monkeypatch):
    """The results table keeps its selection across reruns; each pick plays once, a new pick plays, and clearing
    the pick lets the same row play again."""
    from pitchside.app import playback_ui as PB
    state = {}
    monkeypatch.setattr(PB.st, "session_state", state)
    K = PB.keys("cup")
    sub = pd.DataFrame({"event_id": ["a", "b", "c"]})
    ch = {"types": ["shot"], "teams": [], "players": [], "periods": []}
    key = PB._table_key(K, ch)
    assert PB.picked(K, sub, ch) is None
    state[key] = {"selection": {"rows": [1], "columns": []}}
    assert PB.picked(K, sub, ch) == "b"
    assert PB.picked(K, sub, ch) is None              # the same selection on the next rerun
    state[key] = {"selection": {"rows": [2], "columns": []}}
    assert PB.picked(K, sub, ch) == "c"
    state[key] = {"selection": {"rows": [], "columns": []}}
    assert PB.picked(K, sub, ch) is None
    state[key] = {"selection": {"rows": [2], "columns": []}}
    assert PB.picked(K, sub, ch) == "c"
    assert PB._table_key(K, {**ch, "types": ["pass"]}) != key   # a new filter, a new table (nothing picked)


def test_a_possession_is_described_whole(cup):
    """17 Nov, Ben: "carry into the box" listed passes and shots. SkillCorner flags the carry on a possession that
    then ends in a pass or shot, so the finder says "carry, then pass", the detail says where he carried it, and the
    moment draws the carry leg (start to release, SkillCorner's tracking-frame columns) before the pass or shot."""
    _, db = cup
    idx = W.event_index(db, MID)
    box = W.filter_index(idx, types=["carry into the box"])
    assert len(box) == 15
    ev = db.df(f"SELECT event_id, start_x, start_y, end_x, end_y, end_type FROM events WHERE match_id = {MID}") \
        .set_index("event_id")
    for r in box.itertuples():
        e = ev.loc[r.event_id]
        assert "carried into the box" in r.detail and "carried into the final third" not in r.detail, r.detail
        if e.end_type in ("pass", "shot"):
            assert ", then " in r.what and r.what.startswith(("carry", "regain, carry")), r.what
            assert r.c == pytest.approx([e.start_x, e.start_y, e.end_x, e.end_y], abs=0.01)
            assert r.a is None or r.a[:2] == pytest.approx([e.end_x, e.end_y], abs=0.01)   # the pass leaves where it ended
        else:
            assert r.c is None and r.what.startswith(("carry", "regain"))
    em = W.event_moment(db, MID, box.event_id.iloc[0])
    assert em["c"] == box.c.iloc[0] and em["what"] == box.what.iloc[0]
    # a pass with no carry has no carry leg
    plain = W.filter_index(idx, types=["pass"])
    plain = plain[~plain.types.map(lambda ts: "carry" in ts or "regain" in ts)]
    assert plain.c.isna().all() and (plain.what.isin(["pass", "line-breaking pass"])).all()

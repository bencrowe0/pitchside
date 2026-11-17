"""Playback data (football/window.py) on the real Cup data: halves, chunks, the match strip and the payload."""
import json
import statistics
import time

import numpy as np
import pytest

from pitchside import player as P
from pitchside import style
from pitchside.football import report as R
from pitchside.football import window as W

MID = 1874553


def test_every_half_is_consecutive_with_an_exact_clock(cup):
    """The timing rule counts frames as time; `halves` raises if a half isn't consecutive or its clock strays."""
    src, db = cup
    for mid in src.match_ids():
        hv = W.halves(db, mid)
        assert set(hv) == {1, 2}, mid
        for h in hv.values():
            assert h.chunk_range(h.n_chunks - 1)[1] == h.last and h.chunk_range(0)[0] == h.first
            assert h.chunk_of(h.first) == 0 and h.chunk_of(h.last) == h.n_chunks - 1
    h1, h2 = W.halves(db, MID)[1], W.halves(db, MID)[2]
    clock = db.df(f"SELECT frame, clock_s FROM frames WHERE match_id = {MID} AND frame IN (10, 609, 28990, 29000, 60300)")
    for f, c in zip(clock.frame, clock.clock_s):     # SkillCorner's own match clock agrees
        h = h1 if f <= h1.last else h2
        assert h.clock(int(f)) == f"{int(c) // 60}:{int(c) % 60:02d}"


def test_a_chunk_keeps_every_frame_and_says_seen_or_estimated(cup):
    _, db = cup
    h = W.halves(db, MID)[1]
    k = h.chunk_of(1800)                              # 1769-1908 is a broadcast cut in match 1874553
    c = json.loads(W.chunk_json(db, MID, 1, k))
    f0, f1 = h.chunk_range(k)
    assert (c["f0"], c["n"]) == (f0, f1 - f0 + 1)
    empty = set(db.df(f"SELECT frame FROM frames WHERE match_id = {MID} AND is_empty AND frame BETWEEN {f0} AND {f1}")
                .frame)
    assert empty, "the chunk should hold part of the 1769-1908 cut"
    for i in range(c["n"]):
        assert (c["x"][i] is None) == (f0 + i in empty)
        if c["x"][i] is None:
            continue
        for j, s in enumerate(c["seen"][i]):
            assert s in (0, 1, None)
            if s == 1:
                assert c["unseen"][i][j] == 0
            if c["unseen"][i][j] is None:
                assert s in (0, None)                 # unknown time unseen only for an estimated (or absent) player
    P.check_chunk(c, {"first": h.first, "last": h.last, "chunk_len": h.chunk_len,
                      "players": W.players(db, MID, 1).to_dict("records")})


def test_attacking_frame_events_turn_back_into_the_tracking_frame(cup):
    """Markers use report.py's attacking-frame coordinates turned back with the team's direction; SkillCorner's
    tracking-frame event columns must agree."""
    _, db = cup
    m = R.info(db, MID)
    for period in (1, 2):
        h = W.halves(db, MID)[period]
        p = R.passes(db, MID)
        p = p[p.period == period]
        trk = db.df(f"SELECT event_id, end_x, end_y FROM events WHERE match_id = {MID}").set_index("event_id")
        d = np.where(p.team_id == m.home_id, h.home_dir, -h.home_dir)
        x, y = W.to_tracking(p.x0.to_numpy(), p.y0.to_numpy(), d)
        assert np.nanmax(np.abs(x - trk.loc[p.event_id].end_x.to_numpy())) < 0.01
        assert np.nanmax(np.abs(y - trk.loc[p.event_id].end_y.to_numpy())) < 0.01


def test_the_strip_covers_the_match_and_markers_sit_in_their_half(cup):
    src, db = cup
    for mid in src.match_ids():
        s = W.strip_data(db, mid)
        hv = W.halves(db, mid)
        assert [h["period"] for h in s["halves"]] == sorted(hv)
        for h in hv.values():
            runs = [r for r in s["runs"] if h.first <= r[0] <= h.last]
            assert runs[0][0] == h.first and runs[-1][1] == h.last
            assert all(b[0] == a[1] + 1 for a, b in zip(runs, runs[1:]))
        fs = [m["f"] for m in s["markers"]]
        assert fs == sorted(fs)
        assert all(hv[m["p"]].first <= m["f"] <= hv[m["p"]].last for m in s["markers"])
        assert len(json.dumps(s)) < 100_000, mid       # both halves (PLAN.md: under 50 KB a half)
        # every goal found is on the strip (17 Nov: Ben counted 3 of Brisbane v Adelaide's 5 on a one-half strip)
        goals = R.goals(db, mid)
        assert sum(m["t"] == "goal" for m in s["markers"]) == len(goals), mid
    kinds = {m["t"] for m in W.strip_data(db, MID)["markers"]}
    assert {"goal", "shot", "line_break", "run_behind", "regain"} <= kinds
    assert sum(m["t"] == "goal" for m in W.strip_data(db, MID)["markers"]) == 5


def test_ball_rows_carry_whether_the_camera_saw_it(cup):
    """The ball's seen flag in the chunks matches `ball_detected` frame by frame (an estimated ball is drawn hollow)."""
    _, db = cup
    h = W.halves(db, MID)[1]
    k = h.chunk_of(2600)
    c = json.loads(W.chunk_json(db, MID, 1, k))
    f0, f1 = h.chunk_range(k)
    det = db.df(f"SELECT frame, ball_x, ball_detected FROM frames WHERE match_id = {MID} AND frame BETWEEN {f0} AND {f1} "
                "ORDER BY frame")
    assert len(det) == c["n"]
    for row, x, d in zip(c["ball"], det.ball_x, det.ball_detected):
        assert (row is None) == (x != x)              # NaN position -> no row
        if row is not None:
            assert row[3] == int(bool(d))
    assert {r[3] for r in c["ball"] if r is not None} == {0, 1}, "pick a chunk with both seen and estimated ball"


def test_payload_is_valid_small_and_quick(cup):
    """Three chunks under 600 KB; a chunk built from cold in under 100 ms (median over ten; PLAN.md targets)."""
    src, db = cup
    for mid in src.match_ids()[:3]:
        for period, h in W.halves(db, mid).items():
            for around in (h.first, (h.first + h.last) // 2, h.last):
                p = W.payload(db, mid, period, around, version="t", seek={"frame": around, "token": 1},
                              opts=dict(P.DEFAULT_OPTS), style=style.player_style())
                P.check_payload(p)
                assert len(json.dumps(p)) < 600_000, (mid, period, around)
    # each chunk's cost is the fastest of three cold builds: the build itself, not whatever else the machine is doing
    # (17 Nov: one run inside the full suite measured 0.4 s chunks that build in 40-70 ms on their own)
    times = []
    for k in range(10, 20):
        best = float("inf")
        for _ in range(3):
            W.chunk_json.cache_clear()
            t0 = time.perf_counter()
            W.chunk_json(db, MID, 2, k)
            best = min(best, time.perf_counter() - t0)
        times.append(best)
    assert statistics.median(times) < 0.1, times


def test_chunks_around_stay_inside_the_half(cup):
    _, db = cup
    h = W.halves(db, MID)[1]
    assert W.chunks_around(h, h.first) == [0, 1]
    assert W.chunks_around(h, h.last) == [h.n_chunks - 2, h.n_chunks - 1]
    assert W.chunks_around(h, h.first + 5 * h.chunk_len) == [4, 5, 6]
    with pytest.raises(ValueError):
        h.chunk_range(h.n_chunks)

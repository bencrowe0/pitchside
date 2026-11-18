"""Phase 3 round C: facing. Real where the source has it (the body pose `facing` view), else estimated by the rule
"movement above 2 m/s, else face the ball" (Cup idea L), with its miss calibrated on the pose matches by speed band and
whether the ball is behind (`football/facing.py`); the player draws both (`player.js`)."""
import json

import numpy as np
import pytest

from pitchside import player as P
from pitchside import style
from pitchside.football import facing as F
from pitchside.football import window as W

POSE = (1925299, 1996435)


def test_the_rule_faces_the_run_when_moving_and_the_ball_when_slow():
    x, y = np.zeros(4), np.zeros(4)
    vx, vy = np.array([3.0, 0.5, 0.0, 0.0]), np.array([3.0, 0.0, 0.0, 0.0])
    a = F.rule(x, y, vx, vy, np.array([0.0, -10.0, 0.0, np.nan]), np.array([10.0, 0.0, -5.0, np.nan]))
    assert a[0] == pytest.approx(45)            # over 2 m/s: the run
    assert a[1] == pytest.approx(180)           # slow: towards the ball
    assert a[2] == pytest.approx(-90)           # still: towards the ball
    assert np.isnan(a[3])                       # still, ball unknown: no estimate
    assert F.FAST == 2.0 and F.ang(np.array([190.0, -190.0, 180.0]))[:2] == pytest.approx([-170, 170])


def test_buckets_are_speed_band_by_ball_behind():
    speed = np.array([0.5, 1.5, 3.0, 5.0, 5.0, 3.0])
    behind = np.array([False, False, False, False, True, True])
    assert F.bucket(speed, behind).tolist() == [0, 2, 4, 6, 7, 5]
    # ball behind = more than 120° from the run; a still player's ball is never "behind"
    b = F.ball_behind(np.zeros(3), np.zeros(3), np.array([1.0, 1.0, 0.0]), np.zeros(3),
                      np.array([-10.0, 10.0, -10.0]), np.zeros(3))
    assert b.tolist() == [True, False, False]


def test_the_player_shares_the_rules_constants():
    """player/ can't import football/: its copies are checked here."""
    assert (P.FACING_FAST, P.FACING_BANDS, P.FACING_BEHIND) == (F.FAST, F.BANDS, F.BEHIND)


def test_the_miss_table_is_calibrated_across_matches(cup):
    """Bar (plan, 18 Nov): the 80% arcs hold 75-85% of pose facings on the match they weren't built from, both ways;
    on the matches they were built from, 80% by construction."""
    _, db = cup
    t = F.miss_table(db)
    assert len(t) == 2 * (len(F.BANDS) + 1) and (t.n > 1000).all() and (t.sigma == t.p80 / F.Z80).all()
    for a, b in (POSE, POSE[::-1]):
        ta, mb = F.miss_table(db, mids=(a,)), F.misses(db, (b,))
        w = ta.set_index("bucket").p80.reindex(mb.bucket).to_numpy()
        cover = float(np.mean(mb.miss.abs().to_numpy() <= w))
        assert 0.75 <= cover <= 0.85, (a, b, cover)
    m = F.misses(db, POSE)
    w = t.set_index("bucket").p80.reindex(m.bucket).to_numpy()
    assert np.mean(m.miss.abs().to_numpy() <= w) == pytest.approx(0.8, abs=0.01)
    pl = F.table_payload(t)
    assert len(pl) == len(t) and all(len(r) == 2 for r in pl)


def test_facing_encodes_to_two_characters_within_a_step():
    v = np.array([0.0, 0.04, 89.95, 180.0, -90.0, 359.99, 359.5, np.nan])
    s = F.encode_row(v)
    assert len(s) == 2 * len(v) and s.endswith(F.UNKNOWN) and s.count(F.UNKNOWN) == 1
    back = F.decode_row(s)
    assert back[-1] is None
    assert np.abs(F.ang(np.array(back[:-1]) - v[:-1])).max() <= F.STEP_DEG / 2 + 1e-9      # the nearest step


def test_the_largest_payload_with_facing_stays_under_its_cap(cup):
    """Every half of both pose matches: the largest three neighbouring chunks (what a payload carries) under 600 KB.
    With facing as JSON numbers the worst was 611 KB (1925299, first half; 18 Nov)."""
    _, db = cup
    for mid in POSE:
        for period, h in W.halves(db, mid).items():
            s = [len(W.chunk_json(db, mid, period, k)) for k in range(h.n_chunks)]
            assert max(sum(s[i:i + 3]) for i in range(max(1, len(s) - 2))) < 600_000, (mid, period)


def test_chunks_carry_real_facing_on_the_pose_matches_only(cup):
    src, db = cup
    mid = POSE[0]
    h = W.halves(db, mid)[1]
    k = h.chunk_of(h.first + 6000)
    c = json.loads(W.chunk_json(db, mid, 1, k))
    f0, f1 = h.chunk_range(k)
    want = db.df(f"SELECT frame, player_id, facing_deg FROM facing WHERE match_id = {mid} AND frame BETWEEN {f0} AND {f1}")
    pl = W.players(db, mid, 1)
    got = {}
    for i, row in enumerate(c["face"]):
        for q, v in enumerate(F.decode_row(row) if row else []):
            if v is not None:
                got[(f0 + i, int(pl.player_id.iloc[c["p"][q]]))] = v
    assert len(got) == len(want) > 0
    assert all(abs(F.ang(np.array([got[(int(r.frame), int(r.player_id))] - r.facing_deg]))[0]) <= F.STEP_DEG
               for r in want.itertuples())                  # within a step (0.09°)
    other = next(m for m in src.match_ids() if m not in POSE)
    assert "face" not in json.loads(W.chunk_json(db, other, 1, 0))


def test_the_payload_carries_the_table_and_stays_under_its_cap(cup):
    _, db = cup
    for mid in POSE:
        for period, h in W.halves(db, mid).items():
            p = W.payload(db, mid, period, h.first + (h.last - h.first) // 2, version="t", seek=None,
                          opts=dict(P.DEFAULT_OPTS), style=style.player_style())
            P.check_payload(p)
            assert p["facing"] is not None and len(p["facing"]) == 8
            assert sum(len(c["data"]) for c in p["chunks"]) < 600_000, (mid, period)


def test_vision_follows_the_published_field_of_view():
    """Wide Open Gazes' field of view: inside the wedge, distance and angle off the facing fade it, more so at speed;
    nothing behind; the facing's uncertainty widens it. The player stands on a row centre (y 0.5), so that row is his
    facing line (θ = 0)."""
    L, Wd = 105.0, 68.0
    g = F.vision_grid(0.0, 0.5, 0.0, 0.0, 0.0, 0.0, 60, L, Wd)
    from pitchside.football.geometry import grid_centres
    xs, ys, _, _ = grid_centres(L, Wd)               # 105 m: column centres on whole metres; rows on .5
    r0 = int(np.argmin(np.abs(ys - 0.5)))
    ahead = g[r0, xs > 0]
    assert g.max() == pytest.approx(1) and (np.diff(ahead) < 0).all()            # fades with distance ahead
    assert (g[:, xs < -1] == 0).all()                                          # nothing behind (120° wedge)
    c30, c1 = int(np.argmin(np.abs(xs - 30))), int(np.argmin(np.abs(xs - 1)))
    assert (xs[c30], xs[c1]) == (30, 1)
    want = np.exp(-0.1 * (30 / 75) ** 2) / np.exp(-0.1 * (1 / 75) ** 2)           # c_r = 0.1 standing still
    assert g[r0, c30] / g[r0, c1] == pytest.approx(want, rel=1e-9)
    fast = F.vision_grid(0.0, 0.5, 0.0, 8.0, 0.0, 0.0, 60, L, Wd)
    assert fast[r0, c30] < g[r0, c30]                                          # at speed it fades sooner
    off = int(np.argmin(np.abs(ys - 15.5)))                                   # 15 m off the line at 30 m: ~26°
    wide = F.vision_grid(0.0, 0.5, 0.0, 0.0, 30.0, 40.0, 60, L, Wd)
    assert wide[off, c30] > g[off, c30] and (wide[:, xs < -1] > 0).any()       # uncertainty widens it
    assert (F.vision_grid(0.0, 0.5, 0.0, 0.0, 0.0, 0.0, 90, L, Wd)[:, xs < -1] == 0).all()   # ±90: still none behind


def test_the_player_shares_the_vision_settings():
    assert P.FOV_HALVES == F.FOV_HALVES and P.DEFAULT_OPTS["fov"] == 60
    assert P.clean_opts({"fov": 90})["fov"] == 90 and P.clean_opts({"fov": 45})["fov"] == 60


def test_javascript_facing_and_vision_equal_python():
    """The player's rule, buckets, encoding and vision field against facing.py on made-up inputs."""
    from test_player import _node
    pts = [[0.0, 0.0, 3.0, 3.0, 10.0, 0.0], [5.0, 2.0, 0.5, 0.0, -10.0, 0.0], [1.0, 1.0, 0.0, 0.0, 1.0, -4.0],
           [0.0, 0.0, 1.0, 0.0, -10.0, 0.0], [0.0, 0.0, 0.0, 0.0, None, None]]
    row = F.encode_row([0.0, 45.5, 359.99, np.nan, -120.25])
    r = _node("""
const pts = %s;
console.log(JSON.stringify({
  rule: pts.map((p) => m.ruleFacing(...p)),
  behind: pts.map((p) => m.ballBehind(...p)),
  bucket: [[0.5, false], [1, false], [1.5, true], [3, false], [5, true]].map(([s, b]) => m.facingBucket(s, b)),
  face: [0, 1, 2, 3, 4].map((q) => m.decodeFace(%s, q)),
  vis: [...m.visionGrid(3.2, -7.5, 33.3, 4.2, 12.5, 30.1, 60, 105, 68).g],
  vis90: [...m.visionGrid(-20, 10, -150, 0.3, 0, 0, 90, 104.4, 68).g],
  target: [m.visionTarget(new Map([[1, {x: 0, y: 0}], [2, {x: 9, y: 0}]]), 1, [10, 0]),
           m.visionTarget(new Map([[1, {x: 0, y: 0}], [2, {x: 9, y: 0}]]), 7, [10, 0]),
           m.visionTarget(new Map([[1, {x: 0, y: 0}]]), null, null)],
}));
""" % (json.dumps(pts), json.dumps(row)))
    a = np.array(pts, dtype=float)
    want = F.rule(*a.T)
    got = np.array([np.nan if v is None else v for v in r["rule"]])
    assert np.allclose(got, want, equal_nan=True, rtol=0, atol=1e-9)
    assert r["behind"] == F.ball_behind(*a.T).tolist()
    assert r["bucket"] == F.bucket([0.5, 1, 1.5, 3, 5], [False, False, True, False, True]).tolist()
    assert r["face"][3] is None and np.allclose([v for v in r["face"] if v is not None],
                                                [v for v in F.decode_row(row) if v is not None], atol=1e-12)
    assert np.abs(np.array(r["vis"]) - F.vision_grid(3.2, -7.5, 33.3, 4.2, 12.5, 30.1, 60, 105, 68).ravel()).max() < 1e-12
    assert np.abs(np.array(r["vis90"]) - F.vision_grid(-20, 10, -150, 0.3, 0, 0, 90, 104.4, 68).ravel()).max() < 1e-12
    assert r["target"] == [1, 2, None]          # the clicked player, else nearest the ball, else none


def test_javascript_facing_on_real_frames_equals_python(cup):
    """Bar (plan, 18 Nov): on real frames of a pose match the player's facing is the measured one where body pose has
    it (within a step) and the rule elsewhere, equal to facing.py to 1e-9° given the same velocity and ball; each
    estimate carries its bucket's spread from the payload's table."""
    from test_player import _node
    _, db = cup
    mid = POSE[1]
    h = W.halves(db, mid)[1]
    p = W.payload(db, mid, 1, h.first + 9000, version="t", seek=None, opts=dict(P.DEFAULT_OPTS),
                  style=style.player_style())
    ks = [c["k"] for c in p["chunks"]]
    lo, hi = h.chunk_range(min(ks))[0] + 3, h.chunk_range(max(ks))[1] - 3
    frames = list(range(lo, hi, (hi - lo) // 20))[:20]
    r = _node("""
const d = %s, frames = %s;
const store = m.mergeChunks(new Map(), d.chunks);
console.log(JSON.stringify(frames.map((f) => {
  const fc = m.facingFrame(store, d, f), A = m.rowAt(store, f, d.first, d.chunk_len), b = A.c.ball[A.i];
  return { ball: b, rows: [...fc].map(([j, q]) => [j, q.deg, q.est, q.p80, q.sigma, q.x, q.y,
                                                  ...(m.velocityAt(store, d, f, j) || [0, 0])]) };
})));
""" % (json.dumps(p), json.dumps(frames)))
    real = db.df(f"SELECT frame, player_id, facing_deg FROM facing WHERE match_id = {mid} "
                 f"AND frame BETWEEN {lo} AND {hi}").set_index(["frame", "player_id"]).facing_deg
    n_real = n_est = 0
    for f, res in zip(frames, r):
        b = res["ball"]
        for j, deg, est, p80, sigma, x, y, vx, vy in res["rows"]:
            pid = p["players"][j]["id"]
            if not est:
                n_real += 1
                assert abs(F.ang(np.array([deg - real.loc[(f, pid)]]))[0]) <= F.STEP_DEG / 2 + 1e-9
                continue
            n_est += 1
            want = F.rule(x, y, vx, vy, b[0] if b else np.nan, b[1] if b else np.nan)
            assert (deg is None and np.isnan(want)) or abs(deg - float(want)) <= 1e-9, (f, j)
            bk = int(F.bucket([np.hypot(vx, vy)], F.ball_behind(x, y, vx, vy, b[0], b[1]) if b else [False])[0])
            assert [p80, sigma] == p["facing"][bk]
    assert n_real > 100 and n_est > 50, (n_real, n_est)     # 18 Nov: 341 measured, 99 estimated

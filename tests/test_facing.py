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

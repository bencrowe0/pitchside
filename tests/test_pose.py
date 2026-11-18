"""Phase 3 round C: the skeleton beside the pitch. The clicked player's body pose streams with the positions by chunk
(`football/pose.py`), read where the source has it (`pose_frames`, `pose_joints` views over the cleaned files, never
copied into the cache), so the player can draw it moving."""
import json

import numpy as np
import pytest

from pitchside import player as P
from pitchside import style
from pitchside.core.sources import Capability
from pitchside.football import pose as PO
from pitchside.football import window as W

POSE = (1925299, 1996435)


def test_bones_join_known_joints():
    assert len(PO.JOINTS) == 29 and len(set(PO.JOINTS)) == 29
    assert all(a in PO.JOINTS and b in PO.JOINTS and a != b for a, b in PO.BONES)
    assert {j for b in PO.BONES for j in b} == set(PO.JOINTS)          # every joint is on the skeleton


def test_a_pose_frame_encodes_to_the_centimetre():
    rng = np.random.default_rng(5)
    x, y, z = rng.uniform(8.5, 11.5, 29), rng.uniform(-5.5, -2.5, 29), rng.uniform(0, 2, 29)   # a body round (10, -4)
    x[PO.JOINTS.index("midHip")], y[PO.JOINTS.index("midHip")] = 10.0, -4.0
    x[3] = np.nan                                                     # one joint unknown
    s = PO.encode_frame(x, y, z)
    assert len(s) == 29 * 3 * 2
    back = PO.decode_frame(s)
    h = PO.JOINTS.index("midHip")
    want = np.c_[x - x[h], y - y[h], z]
    ok = np.isfinite(want)
    assert np.isnan(back[3, 0]) and np.abs(back[ok] - want[ok]).max() <= 0.005 + 1e-9
    far = x.copy(); far[0] = x[h] + 25.0                             # beyond ±20.47 m: unknown, never wrapped
    assert PO.decode_frame(PO.encode_frame(far, y, z))[0, 0] != PO.decode_frame(PO.encode_frame(far, y, z))[0, 0]
    x[h] = np.nan
    assert PO.encode_frame(x, y, z) is None                          # no hips: no frame


def test_the_source_offers_pose_on_its_two_matches(cup):
    src, db = cup
    assert Capability.POSE in src.capabilities and PO.pose_matches(db) == frozenset(POSE)
    assert {"pose_frames", "pose_joints"} <= set(src.views())


def test_a_chunks_pose_is_the_players_joints(cup):
    """Whole tracking frames carry the pose frame that falls on them (5 a second), equal to the joints to the cm."""
    _, db = cup
    mid = POSE[1]
    h = W.halves(db, mid)[1]
    k = h.chunk_of(14042)
    f0, f1 = h.chunk_range(k)
    pid = int(db.df(f"""SELECT player_id, count(*) n FROM positions WHERE match_id = {mid} AND detected
                        AND frame BETWEEN {f0} AND {f1} GROUP BY 1 ORDER BY 2 DESC LIMIT 1""").player_id.iloc[0])
    t = json.loads(PO.track(db, mid, f0, f1, pid))
    assert t["f0"] == f0 and t["n"] == f1 - f0 + 1 == len(t["rows"])
    cols = ", ".join(f"pj.{j}_{a}" for j in PO.JOINTS for a in ("x", "y", "z"))
    d = db.df(f"""SELECT pf.tracking_frame AS f, {cols} FROM pose_joints pj
                  JOIN pose_frames pf ON pf.match_id = pj.match_id AND pf.frame = pj.frame
                  WHERE pj.match_id = {mid} AND pj.player_id = {pid} AND pf.tracking_frame BETWEEN {f0} AND {f1}
                  AND pf.tracking_frame = round(pf.tracking_frame) AND pj.midHip_x IS NOT NULL""")
    assert len(d) > 50 and sum(r is not None for r in t["rows"]) == len(d)
    h_ = PO.JOINTS.index("midHip")
    for r in d.itertuples(index=False):
        v = np.array(r[1:], float).reshape(29, 3)
        want = np.c_[v[:, 0] - v[h_, 0], v[:, 1] - v[h_, 1], v[:, 2]]
        got = PO.decode_frame(t["rows"][int(r.f) - f0])
        ok = np.isfinite(want)
        assert np.abs(got[ok] - want[ok]).max() <= 0.005 + 1e-6


def test_no_pose_where_there_is_none(cup):
    src, db = cup
    other = next(m for m in src.match_ids() if m not in POSE)
    assert PO.chunks(db, other, [(0, 0, 10)], 1) is None
    assert PO.chunks(db, POSE[0], [(0, 0, 10)], None) == {"player": None, "chunks": []}   # the panel's hint


def _pose_size(f0: int, n: int, m: int) -> int:
    """The length of `pose.track`'s JSON for n frames from f0 with m frames of pose: each pose row is 174 characters in
    quotes, each other row `null`, rows comma-separated (checked against real tracks below)."""
    return len(f'{{"f0":{f0},"n":{n},"rows":[') + m * 176 + (n - m) * 4 + (n - 1) + 2


@pytest.mark.slow
def test_payloads_with_pose_stay_under_their_cap(cup):
    """Bar (Ben, 18 Nov: "Raise cap to 650 KB"): every three-chunk window of every pose half, with the player who has
    most pose frames in it, under CAP_WITH_POSE; and the payload passes the player's checks. Sizes from counts
    (`_pose_size`), which equal real tracks on sampled chunks."""
    _, db = cup
    for mid in POSE:
        pf = db.df(f"""SELECT CAST(pf.tracking_frame AS BIGINT) f, pj.player_id p FROM pose_joints pj
                       JOIN pose_frames pf ON pf.match_id = pj.match_id AND pf.frame = pj.frame
                       WHERE pj.match_id = {mid} AND pf.tracking_frame = round(pf.tracking_frame)
                       AND pj.midHip_x IS NOT NULL""")
        for period, h in W.halves(db, mid).items():
            sizes = [len(W.chunk_json(db, mid, period, k)) for k in range(h.n_chunks)]
            ranges = [h.chunk_range(k) for k in range(h.n_chunks)]
            counts = [pf[(pf.f >= a) & (pf.f <= b)].p.value_counts() for a, b in ranges]
            for k in (0, h.n_chunks // 2, h.n_chunks - 1):            # the size formula is the real thing
                if len(counts[k]):
                    a, b = ranges[k]
                    pid = int(counts[k].index[0])
                    assert len(PO.track(db, mid, a, b, pid)) == _pose_size(a, b - a + 1, int(counts[k].iloc[0]))
            for i in range(max(1, h.n_chunks - 2)):
                ks = range(i, min(i + 3, h.n_chunks))
                players = set().union(*(counts[k].index for k in ks))
                if not players:
                    continue
                pose = max(sum(_pose_size(ranges[k][0], ranges[k][1] - ranges[k][0] + 1, int(counts[k].get(q, 0)))
                               for k in ks) for q in players)
                assert sum(sizes[k] for k in ks) + pose < W.CAP_WITH_POSE, (mid, period, i)
    mid = POSE[1]
    pid = int(db.df(f"SELECT player_id FROM positions WHERE match_id = {mid} AND frame = 14042 AND detected "
                    "LIMIT 1").player_id.iloc[0])
    p = W.payload(db, mid, 1, 14042, version="t", seek=None, opts=dict(P.DEFAULT_OPTS), style=style.player_style(),
                  pose_player=pid)
    P.check_payload(p)
    assert p["pose"]["player"] == pid and len(p["pose"]["chunks"]) == len(p["chunks"])
    with pytest.raises(ValueError, match="pose"):
        P.check_payload({**p, "pose": {"player": -1, "chunks": []}})


def test_javascript_pose_equals_python():
    """The player's joints and bones are pose.py's; its decoding equals decode_frame; poseAt interpolates between the
    stored frames (every other frame) and gives up beyond them."""
    from test_player import _node
    rng = np.random.default_rng(9)
    a = PO.encode_frame(rng.uniform(9, 11, 29), rng.uniform(-5, -3, 29), rng.uniform(-0.02, 2, 29))
    b = PO.encode_frame(rng.uniform(9, 11, 29), rng.uniform(-5, -3, 29), rng.uniform(-0.02, 2, 29))
    r = _node("""
const a = %s, b = %s;
const d = { first: 100, chunk_len: 10 };
const store = new Map([[0, { f0: 100, n: 10, rows: [a, null, b, null, null, null, null, null, null, null] }]]);
const late = new Map([[0, { f0: 100, n: 10, rows: [null, null, b, null, null, null, null, null, null, null] }]]);
console.log(JSON.stringify({
  joints: m.JOINTS, bones: m.BONES, a: [...m.decodePose(a)].map((v) => (Number.isNaN(v) ? null : v)),
  mid: [...m.poseAt(store, d, 101)], at0: [...m.poseAt(store, d, 100)], late: m.poseAt(store, d, 105.5),
  justAfter: m.poseAt(store, d, 103) && [...m.poseAt(store, d, 103)],
  firstAhead: m.poseAt(late, d, 100) && [...m.poseAt(late, d, 100)],
}));
""" % (json.dumps(a), json.dumps(b)))
    assert r["joints"] == PO.JOINTS and [tuple(x) for x in r["bones"]] == PO.BONES
    A, B = PO.decode_frame(a), PO.decode_frame(b)
    assert np.allclose(np.array(r["a"], float), A.ravel(), atol=1e-12, equal_nan=True)
    assert np.allclose(r["mid"], ((A + B) / 2).ravel(), atol=1e-12)            # halfway between frames 100 and 102
    assert np.allclose(r["at0"], A.ravel(), atol=1e-12)
    assert np.allclose(r["justAfter"], B.ravel(), atol=1e-12)                  # one frame after the last one: kept
    assert r["late"] is None                                                   # 3.5 frames on: nothing to show
    assert np.allclose(r["firstAhead"], B.ravel(), atol=1e-12)    # paused 2 frames before a run's first pose (kick-off)


def test_the_panel_opens_on_the_player_nearest_the_ball(cup):
    """Ben, 18 Nov: "have the body pose panel open by default": before a click, the seen player nearest the ball (the
    first frame with both, up to a minute on); none on a match without pose."""
    src, db = cup
    mid = POSE[1]
    pid = PO.default_player(db, mid, 14042)
    d = db.df(f"""SELECT p.player_id, (p.x - f.ball_x) ^ 2 + (p.y - f.ball_y) ^ 2 AS d2 FROM positions p
                  JOIN frames f USING (match_id, frame) WHERE p.match_id = {mid} AND p.frame = 14042 AND p.detected
                  ORDER BY d2 LIMIT 1""")
    assert pid == int(d.player_id.iloc[0])
    other = next(m for m in src.match_ids() if m not in POSE)
    assert PO.default_player(db, other, 14042) is None
    p = PO.chunks(db, mid, [(0, 10, 309)], pid, auto=True)
    assert p["player"] == pid and p["auto"] is True

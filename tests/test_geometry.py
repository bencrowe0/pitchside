"""Phase 3 round A geometry (football/geometry.py) and the payload extras the layers draw from: each player's line in
his team's shape (formation_detect.player_lines), goalkeepers, and the measures the player and Python both compute."""
import numpy as np
import pytest

from pitchside import player as P
from pitchside import style
from pitchside.football import formation_detect as FD
from pitchside.football import geometry as G
from pitchside.football import positions as PS
from pitchside.football import report as R
from pitchside.football import window as W

MID = 1874553


# -- pure geometry -----------------------------------------------------------------------------------------------------
def test_hull_is_anticlockwise_and_skips_inner_and_collinear_points():
    x = np.array([0, 4, 4, 0, 2, 2])
    y = np.array([0, 0, 4, 4, 2, 0])          # a square, its centre, and a point on its bottom edge
    h = G.hull(x, y)
    assert sorted(h) == [0, 1, 2, 3] and G.area(x[h], y[h]) == pytest.approx(16)
    assert G.area(x[h], y[h]) > 0              # anticlockwise: positive area
    assert G.hull(np.array([0, 1]), np.array([0, 1])) == []          # fewer than three points: no outline
    assert G.hull(np.array([0, 1, 2]), np.array([0, 1, 2])) == []    # all on one line: no outline


def test_back_line_two_definitions():
    # attacking +x: the four with the lowest x are the deepest
    x = np.array([-30, -28, -29, -31, -10, -12, 0, 2, 5, 10.0])
    y = np.arange(10, dtype=float)
    lines = np.array([1, 1, 1, 2, 2, 2, 3, 3, 3, 4])
    idx, h = G.back_line(x, y, 1, how="deepest")
    assert sorted(idx) == [0, 1, 2, 3] and h == pytest.approx(-29.5)
    idx, h = G.back_line(x, y, 1, lines=lines, how="roles")
    assert sorted(idx) == [0, 1, 2] and h == pytest.approx(-29)
    # attacking -x: the same team turned round reads the same in its attacking frame
    idx, h2 = G.back_line(-x, -y, -1, how="deepest")
    assert sorted(idx) == [0, 1, 2, 3] and h2 == pytest.approx(-29.5)
    assert G.back_line(x[:3], y[:3], 1, how="deepest") == ([], None)            # fewer than four outfielders
    assert G.back_line(x, y, 1, lines=np.full(10, None), how="roles") == ([], None)
    with pytest.raises(ValueError):
        G.back_line(x, y, 1, how="widest")


def test_block_size_is_in_the_attacking_frame():
    x = np.array([-30, -10, 5.0])
    y = np.array([-20, 0, 15.0])
    assert G.block(x, y, 1) == pytest.approx((35, 35))
    assert G.block(-x, -y, -1) == pytest.approx((35, 35))
    assert G.block(np.array([1.0]), np.array([1.0]), 1) == (None, None)


# -- each player's line, from the Formations reading --------------------------------------------------------------------
def test_player_lines_follow_the_formations_reading(cup):
    """Every Cup match and team: a player whose role is one of the ten the shape keeps is in that role's line, as
    `read_shape` cuts it (the Formations pitches); anyone else (a substitute in another role) is in the line of the
    kept role whose spot is nearest his own average spot in that context. Goalkeepers have no line."""
    src, db = cup
    gks = set(db.df("SELECT player_id FROM lineups WHERE is_goalkeeper").player_id)
    for mid in src.match_ids():
        m = R.info(db, mid)
        for tid in (m.home_id, m.away_id):
            pl = FD.player_lines(db, tid, mid)
            sh, _, keep = FD.role_shapes(db, tid, (mid,))
            roles = dict(zip(*FD.match_roles(db, tid, (mid,))[["player_id", "role"]].T.values))
            s = PS.shape_sums(db)
            s = s[(s.match_id == mid) & (s.team_id == tid)]
            outfield = set(db.df(f"SELECT DISTINCT player_id FROM positions WHERE match_id = {mid} "
                                 f"AND team_id = {tid}").player_id) - gks
            assert set(pl.player_id) == outfield, (mid, tid)
            for key, col, in_poss in (("In possession", "line_in", True), ("Out of possession", "line_out", False)):
                rs, mm = FD.read_shape(sh[sh.key == key])
                if mm["formation"] is None:
                    assert pl[col].isna().all()
                    continue
                line_of = {r.role: int(r.slot[0]) for r in rs.itertuples()}
                spots = rs.set_index("role")[["x", "y"]]
                for r in pl.itertuples():
                    if roles.get(r.player_id) in keep:
                        want = line_of[roles[r.player_id]]
                    else:
                        g = s[(s.player_id == r.player_id) & (s.in_poss == in_poss)]
                        if not g.n.sum():
                            assert np.isnan(getattr(r, col)), (mid, r.player_id)
                            continue
                        px, py = g.ax.sum() / g.n.sum(), g.ay.sum() / g.n.sum()
                        want = line_of[((spots.x - px) ** 2 + (spots.y - py) ** 2).idxmin()]
                    assert getattr(r, col) == want, (mid, tid, key, r.player_id)


def test_the_payload_carries_goalkeepers_and_lines_and_stays_under_its_cap(cup):
    _, db = cup
    for period in (1, 2):
        h = W.halves(db, MID)[period]
        p = W.payload(db, MID, period, h.first + 9000, version="t", seek=None, opts=dict(P.DEFAULT_OPTS),
                      style=style.player_style())
        P.check_payload(p)
        gk = [x for x in p["players"] if x["gk"]]
        assert len({x["team"] for x in gk}) == 2
        assert all(x["line_in"] is None and x["line_out"] is None for x in gk)
        assert all(x["line_in"] in (1, 2, 3, 4, 5) for x in p["players"] if not x["gk"])
        assert sum(len(c["data"]) for c in p["chunks"]) < 600_000
    bad = dict(p, players=[dict(p["players"][0], line_in=9)] + p["players"][1:])
    with pytest.raises(ValueError, match="line"):
        P.check_payload(bad)


def test_the_player_allows_as_many_lines_as_any_formation_has():
    """player/ can't import football/ (it's a generic component), so its MAX_LINES is checked against the formations."""
    assert P.MAX_LINES == max(len(f.split("-")) for f in FD.FORMATIONS)

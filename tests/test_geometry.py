"""Phase 3 round A geometry (football/geometry.py) and the payload extras the layers draw from: each player's line in
his team's shape (formation_detect.player_lines), goalkeepers, and the measures the player and Python both compute."""
import json

import numpy as np
import pandas as pd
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


# -- space control (round B) -------------------------------------------------------------------------------------------
LEN, WID = 105.0, 68.0


def _poly_area(c):
    return abs(G.area(c[:, 0], c[:, 1])) if len(c) >= 3 else 0.0


def test_voronoi_cells_cover_the_pitch_exactly_once():
    rng = np.random.default_rng(1)
    x, y = rng.uniform(-50, 50, 22), rng.uniform(-32, 32, 22)
    x[0], y[0] = 54.0, 0.0                     # off the pitch (qc_off_pitch): his cell is what's left of it
    cells = G.voronoi_cells(x, y, LEN, WID)
    assert len(cells) == 22
    areas = [_poly_area(c) for c in cells]
    assert sum(areas) == pytest.approx(LEN * WID, abs=1e-6)
    for c in cells:                            # inside the pitch, anticlockwise
        if len(c):
            assert (np.abs(c[:, 0]) <= LEN / 2 + 1e-9).all() and (np.abs(c[:, 1]) <= WID / 2 + 1e-9).all()
            assert G.area(c[:, 0], c[:, 1]) > 0
    # every point of a fine grid lies in the cell of its nearest player, and in no other
    gx, gy = np.meshgrid(np.linspace(-52, 52, 40), np.linspace(-33.5, 33.5, 25))
    from matplotlib.path import Path
    inside = np.array([Path(c).contains_points(np.c_[gx.ravel(), gy.ravel()]) if len(c) >= 3
                       else np.zeros(gx.size, bool) for c in cells])
    nearest = np.argmin((gx.ravel()[None] - x[:, None]) ** 2 + (gy.ravel()[None] - y[:, None]) ** 2, axis=0)
    assert (inside.sum(axis=0) == 1).all() and (inside.argmax(axis=0) == nearest).all()


def test_voronoi_two_players_split_on_the_bisector():
    cells = G.voronoi_cells(np.array([-10.0, 10.0]), np.array([0.0, 0.0]), LEN, WID)
    assert _poly_area(cells[0]) == pytest.approx(LEN / 2 * WID) and _poly_area(cells[1]) == pytest.approx(LEN / 2 * WID)
    assert cells[0][:, 0].max() == pytest.approx(0) and cells[1][:, 0].min() == pytest.approx(0)
    one = G.voronoi_cells(np.array([3.0]), np.array([4.0]), LEN, WID)          # alone: the whole pitch
    assert _poly_area(one[0]) == pytest.approx(LEN * WID)


def test_influence_matches_a_gaussian_built_independently():
    """Each player's influence is the bivariate normal of Fernández & Bornn's formulas 20-21 as databallpy builds it
    (covariance = rotation . S . S . rotation^-1, centre 0.5 s ahead), scaled to peak 1 on the grid: compared with
    scipy's multivariate normal on a covariance built that way, for still, slow, fast and over-cap players."""
    from scipy.stats import multivariate_normal
    xs, ys, _, _ = G.grid_centres(LEN, WID)
    X, Y = np.meshgrid(xs, ys)
    for x, y, vx, vy, d in ((0, 0, 0, 0, 0), (-20, 5, 3, -1, 12), (30, -20, -7, 4, 40), (10, 10, 12, 9, 5)):
        R = min(4 + d ** 3 / 972, 10)
        r = min(np.hypot(vx, vy), 13) ** 2 / 13 ** 2
        S = np.diag([R + R * r, max(R - R * r, 0.001)])
        a = np.arctan2(vy, vx)
        rot = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
        cov = rot @ S @ S @ np.linalg.inv(rot)
        if np.linalg.det(cov) < 1e-6:               # a 13+ m/s run: almost a line; skip scipy's singular check
            continue
        want = multivariate_normal([x + 0.5 * vx, y + 0.5 * vy], cov).pdf(np.dstack([X, Y]))
        got = G.player_influence(x, y, vx, vy, d, xs, ys)
        assert np.allclose(got, want / want.max(), atol=1e-9), (x, y, vx, vy)
    assert G.influence_radius(0) == 4 and G.influence_radius(9) == pytest.approx(4 + 729 / 972)
    assert G.influence_radius(30) == 10 and G.influence_radius(None) == 10


def test_influence_is_one_half_between_mirror_players():
    xs, ys, nx, ny = G.grid_centres(LEN, WID)
    assert (nx, ny) == (105, 68) and xs[0] == pytest.approx(-52) and ys[0] == pytest.approx(33.5)
    # two still players mirrored across x = 0, the ball on that line: even there, each side his
    g = G.influence_grid([-10.0, 10.0], [0.0, 0.0], [0, 0], [0, 0], [True, False], (0.0, 20.0), LEN, WID)
    assert g.shape == (68, 105)
    col = int(np.argmin(np.abs(xs)))
    assert np.allclose(g[:, col], 0.5) and (g[:, xs < 0] >= 0.5).all() and (g[:, xs > 0] <= 0.5).all()
    # at his spot: his peak 1 less the other's tail 20 m away (radius 10 m, both 22.4 m from the ball): e^-2
    c34 = g[:, int(np.argmin(np.abs(xs + 10)))]
    assert c34[np.argmin(np.abs(ys))] == pytest.approx(1 / (1 + np.exp(-(1 - np.exp(-2)))), abs=1e-3)
    # a run moves his influence ahead of him: 0.5 s at 6 m/s is 3 m
    run = G.influence_grid([0.0], [0.0], [6.0], [0.0], [True], (0.0, 0.0), LEN, WID)
    r, c = np.unravel_index(np.argmax(run), run.shape)
    assert xs[c] == pytest.approx(3, abs=0.5) and ys[r] == pytest.approx(0, abs=0.5)
    # a pitch that isn't a whole number of metres still tiles exactly
    xs2, _, nx2, _ = G.grid_centres(104.4, 68)
    assert nx2 == 104 and xs2[-1] + 104.4 / 104 / 2 == pytest.approx(52.2)


def test_smooth_is_one_half_on_the_bisector_and_softens_with_distance():
    """Smooth mode (Ben, 18 Nov: "as granular as it was before, just with better smoothing"): dA^4 / (dH^4 + dA^4) on a
    0.5 m grid: 0.5 on the bisector, the same Voronoi split near the players, closer to even far from both."""
    xs, ys, nx, ny = G.grid_centres(LEN, WID, G.SMOOTH_STEP)
    assert (nx, ny) == (210, 136)
    g = G.smooth_grid([-10.0, 10.0], [0.0, 0.0], [True, False], LEN, WID, power=4)
    assert g.shape == (136, 210)
    left, right = xs < 0, xs > 0
    assert np.allclose(g[:, left] + g[:, right][:, ::-1], 1)          # mirror players: mirror shares
    assert (g[:, left] > 0.5).all() and (g[:, right] < 0.5).all()      # the bisector splits it, as a Voronoi
    r0 = int(np.argmin(np.abs(ys - 0.25)))
    c = int(np.argmin(np.abs(xs + 5.25)))                              # 4.75 m from home, 15.25 m from away
    dh2, da2 = (xs[c] + 10) ** 2 + ys[r0] ** 2, (xs[c] - 10) ** 2 + ys[r0] ** 2
    assert g[r0, c] == pytest.approx(da2 ** 2 / (dh2 ** 2 + da2 ** 2))
    # softer with distance: the same 5 m step off the bisector counts for less 30 m away than beside the players
    near_ = g[r0, int(np.argmin(np.abs(xs + 5.25)))]
    far_ = g[int(np.argmin(np.abs(ys - 30.25))), int(np.argmin(np.abs(xs + 5.25)))]
    assert near_ > far_ > 0.5
    # smoothing (Ben, 18 Nov): the power k; a lower k is softer at the same spot; k = 2 the default (Ben: "most")
    soft_ = [G.smooth_grid([-10.0, 10.0], [0.0, 0.0], [True, False], LEN, WID, power=k)[r0, c] for k in G.SMOOTH_POWERS]
    assert soft_ == sorted(soft_) and soft_[G.SMOOTH_POWERS.index(4)] == pytest.approx(g[r0, c])
    assert soft_[0] == pytest.approx(da2 / (dh2 + da2))                 # k = 2: plain squared distances
    assert G.SMOOTH_POWER == 2 and (G.smooth_grid([-10.0, 10.0], [0.0, 0.0], [True, False], LEN, WID)[r0, c]
                                    == pytest.approx(soft_[0]))
    assert (G.smooth_grid([1.0], [1.0], [True], LEN, WID) == 1).all()   # a team with no one present controls nothing
    assert (G.smooth_grid([1.0], [1.0], [False], LEN, WID) == 0).all()


def test_space_shares_sum_to_one_and_read_each_teams_attacking_half():
    # home all on the left (attacking +x), away mirrored on the right: each controls its own half only
    hx, hy = np.array([-40.0, -20, -30]), np.array([-10.0, 10, 0])
    x, y, home = np.r_[hx, -hx], np.r_[hy, hy], np.r_[[True] * 3, [False] * 3]
    zeros = np.zeros(6)
    for mode in ("smooth", "influence", "voronoi"):
        s = G.space_shares(x, y, home, LEN, WID, home_dir=1, mode=mode, vx=zeros, vy=zeros, ball=(0.0, 0.0))
        assert s["pitch"][0] + s["pitch"][1] == pytest.approx(1)
        assert s["pitch"][0] == pytest.approx(0.5, abs=1e-9)
        assert s["attack_half"][0] < 0.5 and s["attack_half"][1] < 0.5   # neither holds the other's half
    s = G.space_shares(x, y, home, LEN, WID, home_dir=1, mode="voronoi")
    assert s["attack_half"] == pytest.approx([0, 0], abs=1e-9)
    # turned round (home attacks -x): home's attacking half is now the one it stands in
    s = G.space_shares(x, y, home, LEN, WID, home_dir=-1, mode="voronoi")
    assert s["attack_half"] == pytest.approx([1, 1], abs=1e-9)
    with pytest.raises(ValueError):
        G.space_shares(x, y, home, LEN, WID, home_dir=1, mode="pitch control")


def test_voronoi_agrees_with_mplsoccer_on_real_frames(cup):
    """Bar (plan, 18 Nov): per-player cell area equal to mplsoccer's Voronoi to 0.01 m² on 20 real frames. Only frames
    with everyone on the pitch: mplsoccer reflects the points across the touchlines, which assumes they're inside
    (0.7% of Cup positions aren't; a player at y 34.21 gave a 1.7 m² gap). Off-pitch players are covered by
    `test_voronoi_cells_cover_the_pitch_exactly_once`."""
    from mplsoccer import Pitch
    src, db = cup
    for k, mid in enumerate(src.match_ids()[:4]):
        L, Wd = db.df(f"SELECT pitch_length, pitch_width FROM matches WHERE match_id = {mid}").iloc[0].astype(float)
        fr = db.df(f"SELECT frame FROM positions WHERE match_id = {mid} GROUP BY frame "
                   f"HAVING max(abs(x)) <= {L / 2} AND max(abs(y)) <= {Wd / 2} ORDER BY frame")
        frames = np.random.default_rng(mid % 997).choice(fr.frame.to_numpy(), 5, replace=False)
        pitch = Pitch(pitch_type="skillcorner", pitch_length=L, pitch_width=Wd)
        for f in frames:
            pos = db.df(f"SELECT x, y FROM positions WHERE match_id = {mid} AND frame = {int(f)} ORDER BY player_id")
            x, y = pos.x.to_numpy(), pos.y.to_numpy()
            ours = sorted(round(_poly_area(c), 2) for c in G.voronoi_cells(x, y, L, Wd))
            t1, t2 = pitch.voronoi(x, y, np.arange(len(x)) % 2 == 0)
            theirs = sorted(round(_poly_area(np.asarray(c)), 2) for c in list(t1) + list(t2))
            assert np.allclose(ours, theirs, atol=0.01), (mid, f)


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


def test_lines_cost_is_match_lines_cost_for_its_own_reading(cup):
    """`lines_cost` (a given cut into lines) and `match_lines` (the best cut) score the same way: on every Cup match
    shape the best reading's lines cost exactly its cost."""
    src, db = cup
    n = 0
    for mid in src.match_ids():
        m = R.info(db, mid)
        for tid in (m.home_id, m.away_id):
            sh, _, _ = FD.role_shapes(db, tid, (mid,))
            for key in ("In possession", "Out of possession"):
                d = sh[sh.key == key]
                if len(d) != 10:
                    continue
                r = FD.match_lines(d.x, d.y)
                assert FD.lines_cost(d.x, d.y, [int(s[0]) for s in r["slots"]]) == pytest.approx(r["cost"], abs=1e-12)
                n += 1
    assert n == 80
    assert FD.lines_cost([0] * 10, range(10), [1] * 6 + [2] * 4) == float("inf")      # no line holds six


def test_lines_are_re_read_after_substitutions_only_when_the_shape_changed(cup):
    """Ben, 18 Nov: "re-read after subs". Every Cup team-match and context: spell 0 is the match's shape
    (`player_lines`, as the Formations pitches); in a later spell players who stayed keep their line and newcomers take
    the lines of the players who left ('kept', or 'short' when the spell is under MIN_SHAPE_FRAMES in that context),
    unless the spell's own reading costs SPELL_SWITCH less than those lines, which then gives every line ('re-read')."""
    from collections import Counter
    src, db = cup
    hows = Counter()
    s_all = PS.shape_sums(db)
    for mid in src.match_ids():
        m = R.info(db, mid)
        cuts = PS.spell_cuts(db, mid)
        for tid in (m.home_id, m.away_id):
            sp, ln = FD.spell_lines(db, tid, mid)
            c = cuts.get(tid, np.array([], dtype=np.int64))
            assert set(ln.spell) <= set(range(len(c) + 1))
            assert list(sp[sp.spell > 0].f0.astype(int)) == list(c) * 2
            base = FD.player_lines(db, tid, mid).set_index("player_id")
            s = s_all[(s_all.match_id == mid) & (s_all.team_id == tid)]
            for key, col, ip in (("In possession", "line_in", True), ("Out of possession", "line_out", False)):
                k = sp[sp.key == key].set_index("spell")
                prev, pool = None, Counter()
                for spell, g in ln.groupby("spell"):
                    cur = {int(p): (None if pd.isna(v) else int(v)) for p, v in zip(g.player_id, g[col])}
                    how = k.at[spell, "how"]
                    hows[how] += 1
                    if spell == 0:
                        assert how == "match"
                        assert all(cur[p] == (None if pd.isna(base.at[p, col]) else int(base.at[p, col])) for p in cur)
                    else:
                        t = s[(s.spell == spell) & (s.in_poss == ip)].groupby("player_id")[["ax", "ay", "n"]].sum()
                        t = t[t.n > 0]
                        readable = len(cur) == 10 and len(t) == 10 and int(t.n.max()) >= FD.MIN_SHAPE_FRAMES
                        if readable:
                            who = sorted(cur)
                            x, y = (t.ax / t.n).loc[who], (t.ay / t.n).loc[who]
                            best = FD.match_lines(x, y)
                        if how == "re-read":
                            assert readable and [cur[p] for p in who] == [int(sl[0]) for sl in best["slots"]]
                            assert k.at[spell, "formation"] == best["formation"]
                            pool = Counter()                    # a new shape: earlier leavers' lines are gone
                        else:
                            assert how == ("kept" if readable else "short"), (mid, tid, key, spell)
                            stay = [p for p in cur if p in prev]
                            assert all(cur[p] == prev[p] for p in stay)
                            new = Counter(cur[p] for p in cur if p not in prev)     # one leaver's line each
                            pool += Counter(prev[p] for p in prev if p not in cur)  # left, not yet replaced
                            assert not (new - pool - Counter({None: len(cur)})), (mid, tid, key, spell)
                            pool -= new
                            if readable and all(v is not None for v in cur.values()):
                                assert best["cost"] >= FD.lines_cost(x, y, [cur[p] for p in who]) * \
                                    (1 - FD.SPELL_SWITCH) - 1e-12
                    prev = cur
    assert all(hows[h] for h in ("match", "kept", "short", "re-read")), hows


def test_brisbanes_back_three_after_their_substitutions(cup):
    """The case Ben found (18 Nov): Brisbane, match 1874553, without the ball after #7 and #10 came on (spell 2). The
    match shape (4-2-3-1) left #8 alone in his line; re-read, the three centre-backs are the back line and #8 sits in
    midfield with the wing-backs #3 and #17."""
    _, db = cup
    lu = db.df("SELECT player_id, number FROM lineups WHERE match_id = 1874553 AND team_id = 1802")
    num = dict(zip(lu.player_id, lu.number))
    sp, ln = FD.spell_lines(db, 1802, 1874553)
    g = ln[ln.spell == 2]
    lines = {k: sorted(num[p] for p in d.player_id) for k, d in g.groupby("line_out")}
    assert sp[(sp.key == "Out of possession") & (sp.spell == 2)].how.iloc[0] == "re-read"
    assert lines[1] == [4, 15, 21]
    assert {3, 8, 17} <= set(lines[2])


def test_the_match_report_lists_the_shape_after_each_change(cup):
    """Formations section, one match: a row per spell with play (a spell without any, between a half-time leaver and
    his replacement, folds into the next row), its clock, who came on and off, and both shapes as `spell_lines` read
    them, marked where they were kept rather than re-read."""
    from pitchside.app import formation_ui as FU
    src, db = cup
    lu = db.df("SELECT player_id, number, short_name FROM lineups")
    names = {int(r.player_id): f"#{r.number}" for r in lu.itertuples()}
    t = FU.spell_changes(db, 1802, 1874553, names)
    assert list(t.From) == ["kick-off", "54:37", "68:18", "81:27"]
    assert t.Change.iloc[1] == "on: #17 / off: #6"
    assert list(t["Without the ball"]) == ["4-2-3-1", "5-4-1", "3-4-3", "5-4-1"]
    assert t["With the ball"].iloc[1] == "2-4-4 (kept: too short to read)"
    for mid in src.match_ids():
        m = R.info(db, mid)
        for tid in (m.home_id, m.away_id):
            sp, _ = FD.spell_lines(db, tid, mid)
            g = sp.groupby("spell").frames.sum()
            t = FU.spell_changes(db, tid, mid, names)
            assert len(t) == 1 + int((g.iloc[1:-1] > 0).sum()) + (len(g) > 1), (mid, tid)
            assert not t.Change.iloc[1:].eq("").any()


def test_match_windows_are_the_players_windows_and_moves_follow_them(cup):
    """`match_windows` (all of a match's players at once) gives each player's `player_windows` for that match, and the
    payload's `moves` mark exactly where his settled role leaves or returns to his match role."""
    _, db = cup
    mw = PS.match_windows(db, MID)
    for pid in mw.player_id.unique()[:6]:
        w, _ = PS.player_windows(db, int(pid))
        w = w[w.match_id == MID].reset_index(drop=True)
        assert w.equals(mw[mw.player_id == pid].drop(columns="player_id").reset_index(drop=True)[w.columns]), pid
    pl = W.players(db, MID, 2).set_index("player_id")
    moved = 0
    for pid, g in mw.sort_values("window").groupby("player_id"):
        mv = pl.at[pid, "moves"] if pid in pl.index else []
        state = [r.role if r.role != r.match_role else None for r in g.itertuples()]
        starts = [[int(r.f0), st, round(float(r.start_min), 2)] for i, (r, st) in enumerate(zip(g.itertuples(), state))
                  if st != (state[i - 1] if i else None)]
        if pid in pl.index:
            assert mv == starts, pid
            moved += any(e[1] for e in mv)
    assert moved >= 1


def test_the_payload_carries_goalkeepers_and_lines_and_stays_under_its_cap(cup):
    _, db = cup
    for period in (1, 2):
        h = W.halves(db, MID)[period]
        p = W.payload(db, MID, period, h.first + 9000, version="t", seek=None, opts=dict(P.DEFAULT_OPTS),
                      style=style.player_style())
        P.check_payload(p)
        gk = [x for x in p["players"] if x["gk"]]
        assert len({x["team"] for x in gk}) == 2
        assert all(set(x["line_in"]) == set(x["line_out"]) == {None} for x in gk)
        assert all(set(x["line_in"]) <= {None, 1, 2, 3, 4, 5} and set(x["line_in"]) != {None}
                   for x in p["players"] if not x["gk"])
        assert all(len(x["line_in"]) == len(p["spells"][x["team"]]) + 1 for x in p["players"])
        assert sum(len(c["data"]) for c in p["chunks"]) < 600_000
    pl0 = p["players"][0]
    for bad_pl, bad_p in ((dict(pl0, line_in=[9] * len(pl0["line_in"])), {}), (dict(pl0, line_in=[1]), {}),
                          (pl0, {"spells": [[5, 3], []]}), (dict(pl0, moves=[[5, "LB", 1.0], [3, None, 2.0]]), {})):
        bad = dict(p, players=[bad_pl] + p["players"][1:], **bad_p)
        with pytest.raises(ValueError, match="line|spells|moves"):
            P.check_payload(bad)


def test_the_player_allows_as_many_lines_as_any_formation_has():
    """player/ can't import football/ (it's a generic component), so its MAX_LINES is checked against the formations."""
    assert P.MAX_LINES == max(len(f.split("-")) for f in FD.FORMATIONS)


# -- the player's JavaScript, against this side ---------------------------------------------------------------------------
def test_javascript_space_control_on_made_up_frames():
    """Round B: player.js's Voronoi covers the pitch once and equals geometry.py's; its influence model equals
    geometry.py's (shape, radius, grid) on random players with the ball and without; "seen only" with anyone hidden
    makes the layer incomplete; team colours fade to clear where it's even."""
    import json

    from test_player import _node
    rng = np.random.default_rng(3)
    x, y = rng.uniform(-50, 50, 22).round(2), rng.uniform(-32, 32, 22).round(2)
    vx, vy = rng.uniform(-8, 8, 22).round(2), rng.uniform(-8, 8, 22).round(2)
    vx[0], vy[0] = 14.0, 3.0                       # over the 13 m/s cap
    vx[1] = vy[1] = 0.0                            # still
    x[0] = 54.0                                    # off the pitch
    home = [bool(i < 11) for i in range(22)]
    pts = [{"x": float(x[i]), "y": float(y[i]), "vx": float(vx[i]), "vy": float(vy[i]), "home": home[i]}
           for i in range(22)]
    r = _node("""
const x = %s, y = %s, pts = %s;
const P = [{team: 0}, {team: 1}, {team: 0, gk: true}];
const o0 = { space: 'smooth', soft: 2, project: false, even: 'white', band: 0, flip: true };
console.log(JSON.stringify({
  cells: m.voronoiCells(x, y, 105, 68),
  grid: [...m.influenceGrid(pts, [3.5, -7.25], 105, 68).g],
  smooth: [...m.smoothGrid(pts, 105, 68).g],
  smoothK: Object.fromEntries([2, 3, 4, 6, 8].map((k) => [k, [...m.smoothGrid(pts, 105, 68, k).g]])),
  keys: [m.spaceKey('a', 10, o0), m.spaceKey('a', 10, { ...o0, flip: false }), m.spaceKey('a', 11, o0),
         m.spaceKey('b', 10, o0), m.spaceKey('a', 10, { ...o0, soft: 4 }), m.spaceKey('a', 10, { ...o0, band: 0.1 }),
         m.spaceKey('a', 10, { ...o0, even: 'black' }), m.spaceKey('a', 10, { ...o0, space: 'voronoi' }),
         m.spaceKey('a', 10, { ...o0, project: true })],
  ramp: [[0.5, 0.1], [0.58, 0.1], [0.6, 0.1], [0.8, 0.1], [1, 0.1], [0.25, 0], [0, 0.2]].map(([v, b]) => m.spaceRamp(v, b)),
  black: m.spaceRGBA(0.5, ['#33BBEE', '#EE7733'], '#000000'),
  banded: m.spaceRGBA(0.55, ['#33BBEE', '#EE7733'], '#C8D0DC', 0.1),
  smoothEdge: [...m.smoothGrid(pts.map((q) => ({ ...q, home: true })), 105, 68).g].every((v) => v === 1),
  noball: [...m.influenceGrid(pts, null, 105, 68).g],
  radii: [0, 9, 30, null].map(m.influenceRadius),
  centres: m.gridCentres(104.5, 68),
  seen: m.spacePlayers([{j: 0, seen: 1}, {j: 1, seen: 0}, {j: 2, seen: 0}], P, true).hidden,
  all: m.spacePlayers([{j: 0, seen: 1}, {j: 1, seen: 0}], P, false).hidden,
  teams: [1, 0.75, 0.5, 0].map((v) => m.spaceRGBA(v, ['#33BBEE', '#EE7733'], '#C8D0DC')),
}));
""" % (json.dumps(x.tolist()), json.dumps(y.tolist()), json.dumps(pts)))
    ours = G.voronoi_cells(x, y, LEN, WID)
    js = [np.array(c, float).reshape(-1, 2) for c in r["cells"]]
    assert sum(_poly_area(c) for c in js) == pytest.approx(LEN * WID, abs=1e-6)
    assert [_poly_area(c) for c in js] == pytest.approx([_poly_area(c) for c in ours], abs=1e-9)
    g = G.influence_grid(x, y, vx, vy, home, (3.5, -7.25), LEN, WID)
    assert np.abs(np.array(r["grid"]) - g.ravel()).max() < 1e-12
    g0 = G.influence_grid(x, y, vx, vy, home, None, LEN, WID)
    assert np.abs(np.array(r["noball"]) - g0.ravel()).max() < 1e-12
    gs = G.smooth_grid(x, y, home, LEN, WID)
    assert gs.size == len(r["smooth"]) and np.abs(np.array(r["smooth"]) - gs.ravel()).max() < 1e-12
    assert r["smoothEdge"]                       # one team alone: all its
    for k in G.SMOOTH_POWERS:                    # every smoothing setting, each power's own branch (pow_half)
        assert np.abs(np.array(r["smoothK"][str(k)]) - G.smooth_grid(x, y, home, LEN, WID, power=k).ravel()).max() \
            < 1e-12, k
    # the cached surface is rebuilt for a new frame, half or space setting, and not for the flip (drawing turns it)
    keys = r["keys"]
    assert keys[0] == keys[1] and len(set(keys[1:])) == len(keys) - 1
    # the even band: shares within it are fully even, the colour ramps from its edge to full at 0 / 1
    assert r["ramp"] == pytest.approx([0, 0, 0, 0.5, 1, 0.5, 1])           # 0.8 with a 0.1 band: (0.3 - 0.1) / 0.4
    assert r["black"] == [0, 0, 0, 0.5] and r["banded"] == [0xC8, 0xD0, 0xDC, 0.5]
    assert r["radii"] == pytest.approx([G.influence_radius(d) for d in (0, 9, 30, None)])
    xs, ys, nx, ny = G.grid_centres(104.5, 68)     # a half metre: both sides take 105 columns
    assert (r["centres"]["nx"], r["centres"]["ny"]) == (nx, ny) == (105, 68)
    assert np.allclose(r["centres"]["xs"], xs) and np.allclose(r["centres"]["ys"], ys)
    assert r["seen"] == [1, 1] and r["all"] == [0, 0]   # the keeper counts: space needs everyone
    home_c, three_q, even, away_c = r["teams"]
    assert home_c == [0x33, 0xBB, 0xEE, 0.5] and away_c == [0xEE, 0x77, 0x33, 0.5]   # one alpha everywhere
    assert even == [0xC8, 0xD0, 0xDC, 0.5]                                          # pale neutral where it's even
    assert three_q[:3] == [round(n + (c - n) * 0.5) for n, c in zip((0xC8, 0xD0, 0xDC), (0x33, 0xBB, 0xEE))]


def test_javascript_geometry_on_made_up_frames():
    from test_player import _node
    r = _node("""
const P = [{team: 0, gk: true}, {team: 0, line_in: [1, 3], line_out: [2, 2]}, {team: 0, line_in: [1, 3], line_out: [1, 2]},
           {team: 1, line_in: [1], line_out: [1]}, {team: 0, line_in: [2, null], line_out: [null, 1]}];
const F = [{j: 0, x: 0, y: 0}, {j: 1, x: 0, y: 5}, {j: 2, x: 0, y: -5}, {j: 3, x: 0, y: 0}, {j: 4, x: 0, y: 0, seen: false}];
const X = [-30, -28, -29, -31, -10, -12, 0, 2, 5, 10], Y = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9];
console.log(JSON.stringify({
  sq: m.hull([0, 4, 4, 0, 2, 2], [0, 0, 4, 4, 2, 0]), two: m.hull([0, 1], [0, 1]), line: m.hull([0, 1, 2], [0, 1, 2]),
  deep: m.backLine(X, Y, 1, null, 'deepest'),
  roles: m.backLine(X, Y, 1, [1, 1, 1, 2, 2, 2, 3, 3, 3, 4], 'roles'),
  turned: m.backLine(X.map((x) => -x), Y, -1, null, 'deepest'),
  few: m.backLine([1, 2, 3], [0, 0, 0], 1, null, 'deepest'),
  lines: m.teamLines(P, F, 0, true, 1, 0).map((l) => l.map((p) => p.j)),
  linesOut: m.teamLines(P, F, 0, false, -1, 0).map((l) => l.map((p) => p.j)),
  later: m.teamLines(P, F, 0, true, 1, 1).map((l) => l.map((p) => p.j)),
  laterOut: m.teamLines(P, F, 0, false, 1, 1).map((l) => l.map((p) => p.j)),
  spells: [0, 9, 10, 11, 19, 20, 99].map((f) => m.spellAt([10, 20], f)),
  noCuts: m.spellAt([], 5),
  moves: [5, 10, 15, 20, 25].map((f) => m.moveAt([[10, 'LWB', 55.2], [20, null, 70.0]], f)),
  segs: m.teamLines(P, F, 0, true, 1, 0).map((l) => m.lineSegments(l).map(([a, b]) => [a.x, a.y, b.x, b.y, !!b.seen])),
  bar: m.LONE_BAR,
  score: m.scoreAt([{t: 'goal', f: 5, team: 1}, {t: 'shot', f: 6, team: 0}, {t: 'goal', f: 9, team: 0},
                    {t: 'finder', f: 3, team: 0}], 8),
}));
""")
    assert sorted(r["sq"]) == [0, 1, 2, 3] and r["two"] == [] and r["line"] == []
    assert sorted(r["deep"]["idx"]) == [0, 1, 2, 3] and r["deep"]["h"] == pytest.approx(-29.5)
    assert r["roles"]["idx"] == [0, 1, 2] and r["roles"]["h"] == pytest.approx(-29)
    assert sorted(r["turned"]["idx"]) == [0, 1, 2, 3] and r["turned"]["h"] == pytest.approx(-29.5)
    assert r["few"] == {"idx": [], "h": None}
    assert r["lines"] == [[2, 1], [4]]          # keeper left out; line 1 right (low y) to left; then line 2
    assert r["linesOut"] == [[2], [1]]          # without the ball the other shape; attacking -x, right is high y
    assert r["later"] == [[2, 1]] and r["laterOut"] == [[4], [2, 1]]     # spell 1's lines; j4 off in spell 1 in poss
    assert r["spells"] == [0, 0, 1, 1, 1, 2, 2] and r["noCuts"] == 0   # a cut frame starts its spell
    assert r["moves"] == [None, [10, "LWB", 55.2], [10, "LWB", 55.2], None, None]
    # a line joins its players in order; a player alone in his line gets a bar across the pitch through him, dashed
    # like him when he's estimated (Ben, 18 Nov: a lone holding midfielder showed no line at all)
    assert r["segs"] == [[[0, -5, 0, 5, False]], [[0, -r["bar"], 0, r["bar"], False]]] and 2 <= r["bar"] <= 6
    assert r["score"] == [0, 1]                 # goals only (not shots or the finder's list), up to the frame


def _frame_sets(db, mid, period, n, seed):
    """A payload around a frame chosen by `seed`, and `n` frames with 20+ players inside its three chunks."""
    h = W.halves(db, mid)[period]
    around = h.first + (seed * 997) % max(1, h.last - h.first)
    p = W.payload(db, mid, period, around, version="t", seek=None, opts=dict(P.DEFAULT_OPTS),
                  style=style.player_style())
    ks = [c["k"] for c in p["chunks"]]
    lo, hi = h.chunk_range(min(ks))[0] + 3, h.chunk_range(max(ks))[1] - 3
    counts = db.df(f"SELECT frame, count(*) AS c FROM positions WHERE match_id = {mid} AND frame BETWEEN {lo} AND {hi} "
                   "GROUP BY frame HAVING count(*) >= 20 ORDER BY frame")
    rng = np.random.default_rng(seed)
    return p, sorted(int(f) for f in rng.choice(counts.frame.to_numpy(), size=min(n, len(counts)), replace=False))


def test_javascript_and_python_draw_the_same_geometry(cup):
    """Bar (plan, 17 Nov): on 50 frames from 5 matches, the hull corners and both back lines (members, and height to
    1 cm) agree between player.js and geometry.py; positions read from the chunks are the database's to the cm; and
    the velocity the player draws is the cleaned vx/vy (median gap ≤ 0.3 m/s)."""
    import json

    from test_player import _node

    from pitchside.football import frames as FR
    src, db = cup
    gaps, space_gaps, n_frames = [], [], 0
    for n_match, mid in enumerate(src.match_ids()[:5]):
        period = 1 + n_match % 2
        p, frames = _frame_sets(db, mid, period, 10, seed=mid % 1000)
        h = W.halves(db, mid)[period]
        index = {pl["id"]: j for j, pl in enumerate(p["players"])}
        r = _node("""
const d = %s, frames = %s;
const store = m.mergeChunks(new Map(), d.chunks);
console.log(JSON.stringify(frames.map((f) => {
  const pos = m.positionsAt(store, d, f);
  const res = { pos: [...pos].map(([j, q]) => [j, q.x, q.y]), teams: [] };
  for (const team of [0, 1]) {
    const dir = team === 0 ? d.home_dir : -d.home_dir;
    const o = [...pos].filter(([j]) => d.players[j].team === team && !d.players[j].gk);
    const xs = o.map(([, q]) => q.x), ys = o.map(([, q]) => q.y), js = o.map(([j]) => j);
    const lines = js.map((j) => m.lineOf(d.players[j], false, m.spellAt(d.spells[team], f)));
    res.teams.push({ js, hull: m.hull(xs, ys), deepest: m.backLine(xs, ys, dir, lines, 'deepest'),
                     roles: m.backLine(xs, ys, dir, lines, 'roles'),
                     vel: js.map((j) => m.velocityAt(store, d, f, j)) });
  }
  // round B: space control from everyone present (keepers too), in the order of pos
  const all = [...pos], xs = all.map(([, q]) => q.x), ys = all.map(([, q]) => q.y);
  res.cells = m.voronoiCells(xs, ys, d.length, d.width);
  // the influence model's inputs as the player builds them: its velocities, the frame's ball
  res.vel = all.map(([j]) => m.velocityAt(store, d, f, j) || [0, 0]);
  const A_ = m.rowAt(store, f, d.first, d.chunk_len), b = A_ && A_.c.ball[A_.i];
  res.ball = b ? [b[0], b[1]] : null;
  res.smooth = [...m.smoothGrid(all.map(([j, q]) => ({ x: q.x, y: q.y, home: d.players[j].team === 0 })),
                                d.length, d.width).g];
  res.grid = [...m.influenceGrid(all.map(([j, q], i) => ({ x: q.x, y: q.y, vx: res.vel[i][0], vy: res.vel[i][1],
    home: d.players[j].team === 0 })), res.ball, d.length, d.width).g];
  return res;
})));
""" % (json.dumps(p), json.dumps(frames)))
        for f, res in zip(frames, r):
            n_frames += 1
            pos, _ = FR.window(db, mid, f, f)
            pos = pos.assign(j=pos.player_id.map(index)).dropna(subset=["j"])
            pos = pos.assign(j=pos.j.astype(int)).sort_values("j")
            assert list(pos.j) == [x[0] for x in res["pos"]], (mid, f)
            assert np.allclose(pos[["x", "y"]].to_numpy(), [x[1:] for x in res["pos"]], atol=0.006)
            vel = db.df(f"SELECT player_id, vx, vy, detected FROM positions WHERE match_id = {mid} AND frame = {f}")
            vel = vel.set_index("player_id")
            for team, t in zip((0, 1), res["teams"]):
                d = h.team_dir(team)
                o = pos.set_index("j").loc[t["js"]]
                assert G.hull(o.x, o.y) == t["hull"], (mid, f, team)
                sp = int(PS.spell_at(np.array(p["spells"][team], dtype=np.int64), f))
                lines = [p["players"][j]["line_out"][sp] for j in t["js"]]
                for how in ("deepest", "roles"):
                    idx, ht = G.back_line(o.x, o.y, d, lines=lines, how=how)
                    assert idx == t[how]["idx"], (mid, f, team, how)
                    assert (ht is None and t[how]["h"] is None) or abs(ht - t[how]["h"]) < 0.01, (mid, f, how)
                for j, v in zip(t["js"], t["vel"]):
                    pid = p["players"][j]["id"]
                    if v is not None and bool(vel.at[pid, "detected"]):
                        gaps.append(float(np.hypot(v[0] - vel.at[pid, "vx"], v[1] - vel.at[pid, "vy"])))
            # round B bar (18 Nov): per-player cell area to 0.01 m², grid to 1e-9, from the positions the player read
            js_pos = np.array([q[1:] for q in res["pos"]], float)
            team_of = np.array([p["players"][q[0]]["team"] for q in res["pos"]])
            cells = G.voronoi_cells(js_pos[:, 0], js_pos[:, 1], p["length"], p["width"])
            ours = [_poly_area(c) for c in cells]
            theirs = [_poly_area(np.array(c, float).reshape(-1, 2)) for c in res["cells"]]
            assert np.allclose(ours, theirs, atol=0.01), (mid, f)
            assert sum(ours) == pytest.approx(p["length"] * p["width"], abs=1e-6)
            v = np.array(res["vel"], float)
            assert res["ball"] is not None, (mid, f)
            g = G.influence_grid(js_pos[:, 0], js_pos[:, 1], v[:, 0], v[:, 1], team_of == 0, res["ball"],
                                 p["length"], p["width"])
            space_gaps.append(float(np.abs(g.ravel() - np.array(res["grid"])).max()))
            gs = G.smooth_grid(js_pos[:, 0], js_pos[:, 1], team_of == 0, p["length"], p["width"])
            space_gaps.append(float(np.abs(gs.ravel() - np.array(res["smooth"])).max()))
    assert n_frames == 50
    assert max(space_gaps) <= 1e-9, max(space_gaps)
    assert len(gaps) > 500 and float(np.median(gaps)) <= 0.3, (len(gaps), np.median(gaps))


def test_javascript_score_ends_at_the_goals_found(cup):
    """The scoreboard counts the strip's goal markers: after the last frame that's every goal `report.goals` found,
    by team, for every Cup match (a goal marked twice, or a shot counted as a goal, would show here)."""
    import json

    from test_player import _node
    src, db = cup
    strips = {str(mid): {"markers": W.strip_data(db, mid)["markers"]} for mid in src.match_ids()}
    r = _node("""
const s = %s;
console.log(JSON.stringify(Object.fromEntries(Object.entries(s).map(([k, v]) => [k, m.scoreAt(v.markers, 1e12)]))));
""" % json.dumps(strips))
    for mid in src.match_ids():
        m = R.info(db, mid)
        g = R.goals(db, mid)
        assert r[str(mid)] == [int((g.team_id == m.home_id).sum()), int((g.team_id == m.away_id).sum())], mid


def test_javascript_keeps_estimated_positions_honest():
    """"Seen only" hides estimated players, and a team with anyone hidden draws no team layers (it says
    "incomplete"); the halo is the stated assumption (1 m per second unseen, capped, dashed when unknown); every layer
    has a legend line saying what it shows."""
    from test_player import _node
    r = _node("""
const P = [{team: 0, gk: true}, {team: 0}, {team: 0}, {team: 1}];
const F = [{j: 0, seen: 0}, {j: 1, seen: 1}, {j: 2, seen: 0}, {j: 3, seen: 0}];
const opts = {trail: 3, ghost: 2, bl: 'roles'};
console.log(JSON.stringify({
  all: m.teamOutfield(F, P, 0, false), only: m.teamOutfield(F, P, 0, true), away: m.teamOutfield(F, P, 1, true),
  halo: [0, 3.5, 10, 45, null].map(m.haloRadius), max: m.HALO_MAX,
  notes: Object.fromEntries(m.LAYER_KEYS.map((k) => [k, typeof m.LAYER_NOTES[k] === 'function'
                                                         ? m.LAYER_NOTES[k](opts) : null])),
}));
""")
    assert [p["j"] for p in r["all"]["out"]] == [1, 2] and r["all"]["hidden"] == 0      # keeper never in team layers
    assert r["only"]["hidden"] == 1 and r["away"]["hidden"] == 1
    assert r["halo"] == [{"r": 0, "dashed": False}, {"r": 3.5, "dashed": False}, {"r": 10, "dashed": False},
                         {"r": r["max"], "dashed": False}, {"r": r["max"], "dashed": True}]
    assert all(isinstance(t, str) and len(t) > 20 for t in r["notes"].values()), r["notes"]
    assert "Penn, Donnelly & Bhatt 2025" in r["notes"]["halo"] and "assumption" in r["notes"]["halo"]
    assert "3 s" in r["notes"]["trails"] and "back line of the team's shape" in r["notes"]["backline"]


# -- takeaways follow the layers (R6) ------------------------------------------------------------------------------------
def test_takeaways_give_the_drawn_back_line_and_block(cup):
    """With the back line or block outline on, the paused frame's takeaways give what is drawn: `layer_facts` measures
    each team as the player does (same positions, outfield players, lines by who has the ball, geometry.py), and the
    text carries those numbers; with the layers off the takeaways are as before."""
    from pitchside.football import frames as FR
    from pitchside.football import takeaways as TK
    _, db = cup
    h = W.halves(db, MID)[2]
    m = R.info(db, MID)
    fr = db.df(f"SELECT frame FROM frames WHERE match_id = {MID} AND frame BETWEEN {h.first} AND {h.last} "
               "AND NOT is_empty AND possession_team_id IS NOT NULL ORDER BY frame LIMIT 1 OFFSET 4000").frame.iloc[0]
    fr = int(fr)
    pl = W.players(db, MID, 2).set_index("player_id")
    pos, frs = FR.window(db, MID, fr, fr)
    poss = int(frs.possession_team_id.iloc[0])
    for bl in ("deepest", "roles"):
        facts = W.layer_facts(db, MID, fr, bl, False)
        for team, tid, t in zip((0, 1), (m.home_id, m.away_id), facts):
            o = pos[(pos.team_id == tid) & ~pos.player_id.map(pl.gk).astype(bool)].sort_values("player_id")
            col = "line_in" if poss == tid else "line_out"
            sp = int(PS.spell_at(np.array(W.spells(db, MID)[team], dtype=np.int64), fr))
            idx, ht = G.back_line(o.x, o.y, h.team_dir(team), lines=[v[sp] for v in o.player_id.map(pl[col])], how=bl)
            assert t["back_line"] == pytest.approx(ht) and t["back_n"] == len(idx)
            assert (t["length"], t["width"]) == pytest.approx(G.block(o.x, o.y, h.team_dir(team)))
            assert t["has_ball"] == (poss == tid)
        f = W.moment(db, MID, fr)
        text = TK.moment(f, facts, ["backline", "hull"], bl)
        back = next(x for x in text if x.startswith("Back line as drawn"))
        for t in facts:
            assert f"{abs(t['back_line']):.1f} m" in back
        block = next(x for x in text if x.startswith("Block: "))
        assert all(f"{t['length']:.0f} m deep, {t['width']:.0f} m wide" in block for t in facts)
        assert len(text) <= TK.MAX
    assert TK.moment(f) == TK.moment_base(f) == TK.moment(f, None, ["trails"], "deepest")
    # seen only: a team with anyone out of view isn't measured, and says so
    est = 43759            # 17 Nov, seen in the browser: every outfield player estimated at this frame (69:35)
    hidden = W.layer_facts(db, MID, est, "deepest", True)
    assert all(t["hidden"] == t["outfield"] > 0 for t in hidden)
    assert all(t["back_line"] is None and t["length"] is None for t in hidden)
    text = TK.moment(W.moment(db, MID, est), hidden, ["backline"], "deepest")
    assert all((f"{t['hidden']} of {t['outfield']} not seen" in " ".join(text)) for t in hidden if t["hidden"])


def test_takeaways_give_the_drawn_space_control(cup):
    """Round B: with space control on, the takeaways give each team's share of the pitch and of the half it attacks,
    equal to geometry.space_shares on the frame's positions (everyone, keepers too), the cleaned velocities and the
    frame's ball (the Voronoi 0.5 s ahead when projected); with "seen only" and anyone out of view, the layer isn't
    drawn and the line says so."""
    from pitchside.football import frames as FR
    from pitchside.football import takeaways as TK
    _, db = cup
    h = W.halves(db, MID)[2]
    m = R.info(db, MID)
    fr = int(db.df(f"SELECT frame FROM frames WHERE match_id = {MID} AND frame BETWEEN {h.first} AND {h.last} "
                   "AND NOT is_empty ORDER BY frame LIMIT 1 OFFSET 4000").frame.iloc[0])
    pos, frs = FR.window(db, MID, fr, fr)
    pos = pos[pos.player_id.isin(W.players(db, MID, 2).player_id)].sort_values("player_id")
    vel = db.df(f"SELECT player_id, vx, vy FROM positions WHERE match_id = {MID} AND frame = {fr}").set_index("player_id")
    vx, vy = pos.player_id.map(vel.vx).to_numpy(float), pos.player_id.map(vel.vy).to_numpy(float)
    ball = (float(frs.ball_x.iloc[0]), float(frs.ball_y.iloc[0]))
    L, Wd = m.length, m.width
    f = W.moment(db, MID, fr)
    home = (pos.team_id == m.home_id).to_numpy()
    for mode, project in (("smooth", False), ("smooth", True), ("voronoi", False), ("voronoi", True),
                          ("influence", False)):
        sp = W.space_facts(db, MID, fr, mode, project, False)
        x, y = pos.x.to_numpy(float), pos.y.to_numpy(float)
        if project:
            x, y = x + 0.5 * vx, y + 0.5 * vy
        want = G.space_shares(x, y, home, L, Wd, h.team_dir(0), mode, vx=vx, vy=vy, ball=ball)
        assert sp["shares"]["pitch"] == pytest.approx(want["pitch"])
        assert sp["shares"]["attack_half"] == pytest.approx(want["attack_half"])
        text = TK.moment(f, None, ["space"], "deepest", space=sp)
        line = next(x for x in text if x.startswith("Space as drawn"))
        assert {"voronoi": "Voronoi", "smooth": "smooth", "influence": "influence"}[mode] in line
        for team, name in ((0, m.home), (1, m.away)):
            assert f"{name} {want['pitch'][team]:.0%} of the pitch" in line
            assert f"{want['attack_half'][team]:.0%} of {m.away if team == 0 else m.home}’s half" in line
        assert len(text) <= TK.MAX
    assert TK.moment(f, None, ["space"], "deepest", space=None) == TK.moment_base(f)
    for k in (2, 8):                                 # Ben's smoothing setting changes the shares the takeaway gives
        sp = W.space_facts(db, MID, fr, "smooth", False, False, power=k)
        want = G.space_shares(pos.x.to_numpy(float), pos.y.to_numpy(float), home, L, Wd, h.team_dir(0), "smooth",
                              power=k)
        assert sp["shares"]["attack_half"] == pytest.approx(want["attack_half"])
    est = 43759                                     # every outfield player estimated (69:35)
    sp = W.space_facts(db, MID, est, "influence", False, True)
    assert sp["hidden"] > 0 and sp["shares"] is None
    text = TK.moment(W.moment(db, MID, est), None, ["space"], "deepest", space=sp)
    assert any(x.startswith("Space control not drawn") and f"{sp['hidden']} not seen" in x for x in text)


# -- round C2: the typical-shape ghost -------------------------------------------------------------------------------
GHOST_CASES = [("build_up", False, 0.0), ("chaotic", True, -52.5), ("direct", False, 17.49), (None, False, 17.51),
               (None, True, 60.0), (None, True, None), ("transition", None, 10.0), ("low_block", None, None)]


def test_ghost_keys_are_the_shapes_own_keys():
    """The ghost keys a frame the way `formation_detect._keyed` filed the shapes: the same six phases, the same ball
    zones read as thirds (geometry.py keeps its own copies so it needn't import the shapes)."""
    assert G.GHOST_PHASES == FD.PHASE_KEY
    assert G.GHOST_ZONES == PS.N_ZONES and list(G.GHOST_THIRDS) == [FD.ZONE3[z] for z in range(PS.N_ZONES)]
    L = 105.0
    assert [G.ghost_key(p, b, x, L) for p, b, x in GHOST_CASES] == [
        "Build-up", "In: ball in own third", "Out: ball in middle third", "Out: ball in final third",
        "In: ball in final third", "In possession", None, "Low block"]    # the phase wins; off the pitch: last zone
    assert all(G.ghost_key(None, b, x, L) in FD.KEY_ORDER for b in (True, False) for x in (-50, 0, 50, None))
    spots = {"RB": (-30.0, -25.0), "CF": (None, None)}
    assert G.departures([30.0, 1.0, 0.0], [25.0, 1.0, 0.0], ["RB", "CF", "GK"], spots, -1) == [0.0, None, None]


def test_javascript_ghost_rules_on_made_up_frames():
    from test_player import _node
    r = _node("const cases = %s;\nconsole.log(JSON.stringify({keys: cases.map(([p, b, x]) => m.ghostKey(p, b, x, 105)), "
              "phases: m.GHOST_PHASES, dep: m.departures([30, 1, 0], [25, 1, 0], ['RB', 'CF', 'GK'], "
              "new Map([['RB', [-30, -25]]]), -1)}));" % json.dumps(GHOST_CASES))
    assert r["keys"] == [G.ghost_key(p, b, x, 105.0) for p, b, x in GHOST_CASES]
    assert r["phases"] == G.GHOST_PHASES and r["dep"] == [0.0, None, None]


def test_usual_spots_follow_the_repeat_rule(cup):
    """The ghost shows a team's own spots in a key only where its odd and even matches agree more closely than it
    differs from the league (recomputed here from `role_shapes`); the own spots are its mean shape (`role_shapes`
    over all its matches), the league's the frame-weighted mean of every team's; a one-match team gets the league's."""
    _, db = cup
    teams = sorted(int(t) for t in db.df("SELECT DISTINCT team_id FROM lineups").team_id)
    mids = {t: tuple(sorted(int(m) for m in db.df(f"SELECT DISTINCT match_id FROM lineups WHERE team_id = {t}")
                            .match_id)) for t in teams}
    full = {t: FD.role_shapes(db, t, mids[t])[0] for t in teams}
    allr = pd.concat(full.values(), ignore_index=True)
    league = {k: (np.average(g.x, weights=g.n), np.average(g.y, weights=g.n)) for k, g in allr.groupby(["key", "role"])}
    n_own = n_keys = 0
    for t in teams:
        u = FD.usual_spots(db, t)
        sh = full[t].set_index(["key", "role"])
        assert u["roles"] == FD.role_shapes(db, t, mids[t])[2]
        for key, v in u["keys"].items():
            n_keys += 1
            if len(mids[t]) < 2:
                assert not v["own"], (t, key)
            if v["odd_even"] is not None:
                assert v["own"] == (v["odd_even"] < v["vs_league"])
                halves = [FD.role_shapes(db, t, mids[t][i::2])[0].set_index(["key", "role"]).loc[key] for i in (0, 1)]
                common = halves[0].index.intersection(halves[1].index)
                gap = np.hypot(halves[0].loc[common].x - halves[1].loc[common].x,
                               halves[0].loc[common].y - halves[1].loc[common].y).mean()
                assert v["odd_even"] == pytest.approx(float(gap))
            n_own += v["own"]
            for r, x, y in zip(u["roles"], v["x"], v["y"]):
                want = (sh.at[(key, r), "x"], sh.at[(key, r), "y"]) if v["own"] else league.get((key, r))
                if x is None:
                    assert want is None, (t, key, r)
                else:
                    assert (x, y) == pytest.approx(want, abs=1e-9), (t, key, r)
    # measured 18 Nov: 21 of 168 team-keys of teams with 2+ matches repeat (the rule is strict; the league fills in)
    assert n_keys >= 160 and 10 <= n_own <= 40, (n_keys, n_own)


def test_javascript_and_python_agree_on_the_usual_shape(cup):
    """On 50 frames from 5 matches: the key each team's ghost shows, whether it's the team's own, and its biggest
    departure (player and metres, to 1 cm: the chunks round positions to the cm) are the same in player.js and in
    `window.ghost_facts`, which the takeaway reads."""
    from test_player import _node

    from pitchside.football import frames as FR
    src, db = cup
    n_frames = n_keyed = 0
    for n_match, mid in enumerate(src.match_ids()[5:10]):
        period = 1 + n_match % 2
        p, frames = _frame_sets(db, mid, period, 10, seed=mid % 1000 + 7)
        assert p["usual"] is not None
        assert all(isinstance(json.loads(c["data"])["ph"], list) for c in p["chunks"])
        r = _node("""
const d = %s, frames = %s;
const store = m.mergeChunks(new Map(), d.chunks);
console.log(JSON.stringify(frames.map((f) => [0, 1].map((team) => {
  const g = m.ghostAt(store, d, f, team), pos = [...m.positionsAt(store, d, f)];
  if (!g.spots) return { key: g.key, own: g.own, worst: null };
  const o = pos.filter(([j]) => d.players[j].team === team && !d.players[j].gk);
  const dist = m.departures(o.map(([, q]) => q.x), o.map(([, q]) => q.y), o.map(([j]) => d.players[j].match_role),
                            g.spots, g.dir);
  let worst = null;
  dist.forEach((v, i) => { if (v !== null && (worst === null || v > worst[1])) worst = [d.players[o[i][0]].id, v]; });
  return { key: g.key, own: g.own, worst };
}))));
""" % (json.dumps(p), json.dumps(frames)))
        lu = FR.lineup(db, mid)
        label = dict(zip(lu.player_id, lu.label))
        for f, res in zip(frames, r):
            n_frames += 1
            py = W.ghost_facts(db, mid, f, False)
            for team in (0, 1):
                js, pt = res[team], py[team]
                assert js["key"] == pt["key"], (mid, f, team)
                if pt["own"] is None:
                    assert js["own"] is None and js["worst"] is None, (mid, f, team)
                    continue
                n_keyed += 1
                assert js["own"] == pt["own"], (mid, f, team)
                if pt["worst"] is None:
                    assert js["worst"] is None
                else:
                    assert label[js["worst"][0]] == pt["worst"]["label"], (mid, f, team)
                    assert abs(js["worst"][1] - pt["worst"]["metres"]) < 0.01, (mid, f, team)
    # 78 of 100 team-frames had a usual shape (18 Nov); in the rest nobody had the ball
    assert n_frames == 50 and n_keyed >= 60, (n_frames, n_keyed)


def test_takeaways_give_the_biggest_departure_from_the_usual_shape(cup):
    from pitchside.football import takeaways as TK
    _, db = cup
    f = 44600
    usual = W.ghost_facts(db, MID, f, False)
    out = TK.moment(W.moment(db, MID, f), None, ["usual"], usual=usual)
    line = next(x for x in out if x.startswith("Furthest from the usual shape"))
    for t in usual:
        assert t["name"] in line and f"{t['worst']['metres']:.1f} m" in line and t["worst"]["label"] in line
    est = 43759                                     # every outfield player estimated (69:35)
    hidden = W.ghost_facts(db, MID, est, True)
    assert all(t["hidden"] for t in hidden)
    assert "not drawn" in TK.moment(W.moment(db, MID, est), None, ["usual"], usual=hidden)[1]

"""Positions from tracking (after Hadi Sotudeh's position maps) and formations detected from tracking: the pure
geometry, and checks on the real Cup data (skipped without it)."""
import numpy as np
import pandas as pd
import pytest

from pitchside.football import formation_detect as FD
from pitchside.football import positions as PS


@pytest.fixture(scope="module")
def db(cup):
    return cup[1]


def test_grid_rows_are_weighted_and_lanes_equal():
    # rows: edges 0, .125, .375, .625, .875, 1 (weights 0.5, 1, 1, 1, 0.5); lanes: fifths, right (low y) first
    assert list(PS.grid_cells(np.array([0.0, 0.2, 0.5, 0.8, 1.0]), np.full(5, 0.5))) == ["CB", "DM", "CM", "AM", "CF"]
    assert list(PS.grid_cells(np.full(5, 0.0), np.array([0.0, 0.3, 0.5, 0.7, 1.0]))) == \
        ["RB", "RCB", "CB", "LCB", "LB"]


def test_hellinger_bounds():
    p = np.array([[1.0, 0.0], [0.5, 0.5]])
    d = PS.hellinger(p, p)
    assert np.allclose(np.diag(d), 0) and np.isclose(PS.hellinger(np.array([[1.0, 0]]), np.array([[0, 1.0]]))[0, 0], 1)


def test_match_shape_finds_a_textbook_442():
    t = FD.template_points("4-4-2")
    rng = np.random.default_rng(0)
    xy = t + rng.normal(0, 0.03, t.shape)
    m = FD.match_shape(xy[:, 0] * 40, xy[:, 1] * 60)     # any units
    assert m["formation"] == "4-4-2" and sorted(m["slots"]) == sorted(FD.slot_names("4-4-2"))
    assert FD.slot_labels("4-4-2")["1R"] == "RB" and FD.slot_labels("3-4-3")["1C"] == "CB"


def test_every_formation_has_ten_spots():
    assert all(len(FD.template_points(f)) == 10 for f in FD.FORMATIONS)


def test_cell_counts_cover_every_in_play_frame(db):
    c = PS.cell_counts(db)
    # one row per outfield player per in-play frame: 10 per team per frame (red cards aside)
    frames = int(db.scalar("SELECT count(*) FROM frames WHERE possession_team_id IS NOT NULL"))
    per_team_frame = c.n.sum() / (2 * frames)
    assert 9.7 <= per_team_frame <= 10.0   # 9.80 on 16 Nov: red cards, the odd frame without a smoothed spot
    assert set(c.cell) <= set(PS.CELLS)


def test_out_of_sample_agreement_matches_the_check(db):
    r = PS.out_of_sample_check(db)["all"]
    assert r["n"] > 500 and 0.65 <= r["exact"] <= 0.8 and r["position"] >= r["exact"]


def test_detected_formations_are_complete(db):
    tid = int(db.df("SELECT team_id FROM lineups GROUP BY 1 ORDER BY count(DISTINCT match_id) DESC LIMIT 1")
              .team_id[0])
    st, pl = FD.detected(db, tid)
    assert len(st) and st.formation.isin(FD.FORMATIONS).all()
    per = pl.groupby(["match_id", "key"]).size()
    assert (per == 10).all()                              # every stretch: ten players, each in one spot
    s = FD.summary(st)
    assert np.allclose(s.groupby("key").share.sum(), 1)
    sh, who = FD.average_shape(pl, s.key.iloc[0], s.formation.iloc[0])
    assert len(sh) == 10 and sh.label.notna().all()


def test_wide_players_in_the_midfield_line_are_wing_backs():
    # 2-3-2-3 in build-up: the line in front of the two centre-backs has its outer players wide -> wing-backs
    slots = FD.slot_names("2-3-2-3")
    ry = [0.35, 0.65, 0.0, 0.5, 1.0, 0.4, 0.6, 0.1, 0.5, 0.9]
    names = FD.cell_names(ry, slots, "2-3-2-3")
    assert names[2:5] == ["RWB", "DM", "LWB"] and names[:2] == ["RCB", "LCB"]


def test_a_holding_pair_is_left_and_right():
    # 4-2-3-1: the pair in front of the back four is RDM/LDM even when both stand near the middle (Ben, 16 Nov)
    slots = FD.slot_names("4-2-3-1")
    ry = [0.0, 0.3, 0.6, 1.0, 0.45, 0.58, 0.05, 0.5, 0.95, 0.5]
    names = FD.cell_names(ry, slots, "4-2-3-1")
    assert names[4:6] == ["RDM", "LDM"] and names[:4] == ["RB", "RCB", "LCB", "LB"]


def test_roles_persist_across_contexts(db):
    tid = 1802
    mids = tuple(int(m) for m in db.df(f"SELECT DISTINCT match_id FROM lineups WHERE team_id = {tid}").match_id)
    shapes, who, keep = FD.role_shapes(db, tid, mids)
    assert len(keep) == 10
    for key in ("Build-up", "Create", "Finish", "Low block", "Medium block", "High block"):
        sh = shapes[shapes.key == key]
        assert set(sh.role) == set(keep), key            # the same ten roles on every pitch
        read, m = FD.read_shape(sh)
        assert m["formation"] in FD.FORMATIONS and read.label.notna().all()


def test_progressions_count_forward_moves(db):
    inst = FD.instances(db)
    ti = inst[inst.team_id == 1802]
    for side, order in (("in", FD.IN_ORDER), ("out", FD.OUT_ORDER)):
        nodes, links, paths = FD.progressions(ti, side)
        rank = {p: i for i, p in enumerate(order)}
        assert (links.from_phase.map(rank) < links.to_phase.map(rank)).all()
        # every path of k phases contributes k-1 links
        assert links.n.sum() == sum((len(p) - 1) * n for p, n in zip(paths.path, paths.n))


def test_match_phase_shapes_feed_the_pitches(db):
    # the "most common" shape of a phase is a per-match reading, and the pitch built from those matches reads it too
    tid = 1802
    mids = tuple(int(m) for m in db.df(f"SELECT DISTINCT match_id FROM lineups WHERE team_id = {tid}").match_id)
    mps = FD.match_phase_shapes(db, tid, mids)
    assert set(mps.match_id) == set(mids)
    top = FD.ranked_shapes(mps, "Medium block").iloc[0]
    if top.n_matches == 1:                                # one match: its own reading is the pitch's reading
        sh, _, _ = FD.role_shapes(db, tid, top.matches)
        assert FD.read_shape(sh[sh.key == "Medium block"])[1]["formation"] == top.formation


def test_player_windows_cover_his_matches(db):
    pid = int(db.df("SELECT player_id FROM lineups WHERE short_name LIKE '%Halloran%' LIMIT 1").player_id[0])
    w, f = PS.player_windows(db, pid)
    assert len(w) and (w.end_min >= w.start_min).all() and f.role.notna().mean() > 0.8
    played = PS.positions_played(w)
    assert abs(played.share.sum() - 1) < 1e-9
    assert {"RW", "LW"} <= set(played.role)               # both wings (Sotudeh's talk names him)


def test_lines_are_read_from_the_drawn_spots():
    # two centre-backs, four in a line 10 m higher, four more 15 m higher: what you see is a 2-4-4 (Ben, 16 Nov)
    x = [-17, -17, -6, -4, -4, -6, 10, 12, 12, 10]
    y = [-8, 8, -28, -8, 8, 28, -25, -6, 6, 25]
    m = FD.match_lines(x, y)
    assert m["formation"] == "2-4-4" and sorted(m["slots"])[:2] == ["1L", "1R"]

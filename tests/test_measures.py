"""Phase 4: each team's shape over a match (football/measures.py) and what is built on it: the Timeline, the
Formations strip's "four deepest" back line."""
import numpy as np
import pandas as pd
import pytest

from pitchside.football import measures as M
from pitchside.football import positions as PS
from pitchside.football import report as R
from pitchside.football import window as W

MID = 1874553


def test_two_samples_a_second():
    assert M.step(10) == 5 and M.step(25) == 12 and M.step(1) == 1


def _frames_after_subs(db, mid, rng, n):
    """`n` sampled frames of match `mid`: half from the first spell, half after the first substitution."""
    t = M.team_measures(db, mid)
    late = t[t.spell > 0].frame.unique()
    early = t[t.spell == 0].frame.unique()
    pick = list(rng.choice(early, n // 2, replace=False)) + list(rng.choice(late, n - n // 2, replace=False))
    return [int(f) for f in pick]


def test_the_timeline_is_what_playback_draws(cup):
    """R1: at a sampled frame the measures equal Playback's layer facts (same positions, players, lines, functions),
    both back-line definitions, in both halves and after substitutions; bar 1e-9 m."""
    _, db = cup
    rng = np.random.default_rng(4)
    mids = sorted(int(m) for m in db.source.match_ids())[:5]
    checked, periods, spells = 0, set(), set()
    for mid in mids:
        t = M.team_measures(db, mid).set_index(["frame", "team_id"])
        m = R.info(db, mid)
        for fr in _frames_after_subs(db, mid, rng, 10):
            for bl, col in (("deepest", "back_deepest"), ("roles", "back_roles")):
                facts = W.layer_facts(db, mid, fr, bl, False)
                for tid, f in zip((m.home_id, m.away_id), facts):
                    row = t.loc[(fr, tid)]
                    assert f["outfield"] == row.outfield
                    want = np.nan if f["back_line"] is None else f["back_line"]
                    assert row[col] == pytest.approx(want, abs=1e-9, nan_ok=True)
                    assert row.length == pytest.approx(f["length"], abs=1e-9)
                    assert row.width == pytest.approx(f["width"], abs=1e-9)
                    periods.add(int(row.period))
                    spells.add(int(row.spell) > 0)
            checked += 1
    assert checked == 50 and periods == {1, 2} and spells == {False, True}


def test_measures_are_in_each_teams_attacking_frame(cup):
    """R4: heights are metres from halfway towards the team's own goal side negative, in both halves: the back line
    without the ball sits in its own half (negative) in each half, and doesn't flip sign at half-time."""
    _, db = cup
    t = M.team_measures(db, MID)
    out = t[~t.in_poss]
    for (tid, period), d in out.groupby(["team_id", "period"]):
        assert d.back_deepest.median() < -5, (tid, period)
    assert set(t.period) == {1, 2}


def test_only_in_play_sampled_frames_are_measured(cup):
    """R3: cuts and stoppages are missing rows, never zeros; samples are every `step` frames from each half's
    start; a measure that can't be read is NaN, not 0."""
    _, db = cup
    t = M.team_measures(db, MID)
    halves = W.halves(db, MID)
    for p, h in halves.items():
        f = t[t.period == p].frame
        assert ((f - h.first) % M.step(h.fps) == 0).all()
    empty = db.df(f"SELECT frame FROM frames WHERE match_id = {MID} AND is_empty").frame
    assert not set(t.frame) & set(empty)
    assert (t.outfield >= 1).all() and t.seen.between(0, 1).all()
    assert t.back_deepest[t.outfield < 4].isna().all()
    assert list(t.columns) == M.COLS


def test_measures_follow_the_spells(cup):
    """The spell of every row is the frame's spell for that team (positions.spell_at on the match's cuts)."""
    _, db = cup
    t = M.team_measures(db, MID)
    cuts = PS.spell_cuts(db, MID)
    for tid, d in t.groupby("team_id"):
        c = cuts.get(int(tid), np.array([], dtype=np.int64))
        assert (d.spell.to_numpy() == PS.spell_at(c, d.frame.to_numpy())).all()


def test_the_summary_averages_the_timelines_samples(cup):
    """R2, four deepest: the strip's figure for a team and key is the mean of the Timeline's samples there, exactly;
    over several matches every sample weighs alike."""
    from pitchside.football import formation_detect as FD
    _, db = cup
    m = R.info(db, MID)
    for tid in (m.home_id, m.away_id):
        t = FD._keyed(M.team_measures(db, MID))
        t = t[t.team_id == tid]
        tl = M.team_lines(db, tid, (MID,)).set_index("key")
        for key, d in t.groupby("key"):
            assert tl.at[key, "back_line"] == pytest.approx(d.back_deepest.mean(), abs=1e-9)
            assert tl.at[key, "samples"] == len(d)
        mids = W._team_mids(db, tid)
        allm = pd.concat([FD._keyed(M.team_measures(db, mm)) for mm in mids])
        allm = allm[(allm.team_id == tid) & (allm.key == "Out of possession")]
        lg = M.league_lines(db)
        row = lg[(lg.team_id == tid) & (lg.key == "Out of possession")]
        assert row.back_line.iloc[0] == pytest.approx(allm.back_deepest.mean(), abs=1e-9)


def _roles_vs_strip(db):
    from pitchside.football import formation_detect as FD
    s = M.summary(db)
    s = s[s.samples * 5 >= FD.MIN_SHAPE_FRAMES]        # samples are every 5th frame: the strip's 2-minute floor
    rows = []
    for (mid, tid), d in s.groupby(["match_id", "team_id"]):
        rl = FD.role_lines(FD.role_shapes(db, int(tid), (int(mid),))[0]).set_index("key").back_line
        mean = M.means(d, ["key"]).set_index("key").back_roles
        for key in FD.OUT_KEYS[:4]:
            if key in rl.index and key in mean.index and pd.notna(mean[key]):
                rows.append(abs(mean[key] - rl[key]))
    return np.array(rows)


def test_the_roles_back_line_stays_near_the_formations_strip(cup):
    """Regression guard on the measured gap (task 1, 18 Nov: median 0.39 m, max 4.71 m over 153 match x key cells):
    the Timeline's roles back line follows each player's line in the whole out-of-possession shape and its spell,
    the strip reads a shape per phase. If this moves, a definition changed."""
    _, db = cup
    d = _roles_vs_strip(db)
    assert len(d) >= 140 and np.median(d) <= 0.5 and d.max() <= 5.0


@pytest.mark.xfail(strict=True, reason="R2 roles bar fails (18 Nov: 56% within 0.5 m, max 4.7 m, mostly high "
                   "block); with Ben at C3. strict: tells us if it starts passing")
def test_r2_roles_bar(cup):
    _, db = cup
    d = _roles_vs_strip(db)
    assert (d <= 0.5).mean() >= 0.9 and d.max() <= 1.5


class _H:
    def __init__(self, first, last, clock0, fps=10.0):
        self.first, self.last, self.clock0, self.fps = first, last, clock0, fps


def _rows(frames, team, clock, value, seen=1.0, in_poss=False, period=1):
    return pd.DataFrame({"frame": frames, "period": period, "clock_s": clock, "team_id": team, "in_poss": in_poss,
                         "phase": "medium_block", "zone": 2, "spell": 0, "back_deepest": value, "back_roles": value,
                         "back_roles_n": 4, "length": 30.0, "width": 40.0, "outfield": 10, "seen": seen})


def test_bins_leave_gaps_and_mark_estimated_stretches():
    """R3 on made-up samples: a bin under MIN_BIN_SAMPLES is not drawn; a mostly-estimated bin is hollow; samples
    with the ball are left out unless asked for; the second half sits after the first half's added time."""
    halves = {1: _H(0, 28_799, 0.0), 2: _H(30_000, 57_999, 2700.0)}     # first half 48 min long
    full = _rows(np.arange(0, 600, 5), 1, np.arange(0, 600, 5) / 10, -20.0)                  # 0-60 s: 120 samples
    thin = _rows(np.arange(600, 650, 5), 1, 60 + np.arange(0, 50, 5) / 10, -10.0)            # 60-65 s: 10 samples
    est = _rows(np.arange(1200, 1800, 5), 1, 120 + np.arange(0, 600, 5) / 10, -30.0, seen=0.2)
    ball = _rows(np.arange(0, 600, 5), 1, np.arange(0, 600, 5) / 10, 5.0, in_poss=True)
    second = _rows(np.arange(30_000, 30_600, 5), 1, 2700 + np.arange(0, 600, 5) / 10, -25.0, period=2)
    t = pd.concat([full, thin, est, ball, second], ignore_index=True)
    b = M.bins(t, "back_deepest", halves, 60).set_index(["period", "bin"])
    assert b.loc[(1, 0)].value == -20 and b.loc[(1, 0)].drawn and not b.loc[(1, 0)].hollow
    assert not b.loc[(1, 1)].drawn and b.loc[(1, 1)].samples == 10
    assert b.loc[(1, 2)].hollow and b.loc[(1, 2)].drawn
    assert b.loc[(1, 0)].frame == 0 and b.loc[(1, 2)].frame == 1200
    assert b.loc[(2, 45)].x == pytest.approx(48 + 0.5)            # after the 48-minute first half, not on top of it
    allb = M.bins(t, "back_deepest", halves, 60, with_ball=True).set_index(["period", "bin"])
    assert allb.loc[(1, 0)].value == pytest.approx((-20 * 120 + 5 * 120) / 240)
    assert M.frame_x(halves, 30_000) == pytest.approx(48) and M.frame_x(halves, 29_000) is None


def test_the_timeline_chart_breaks_at_gaps_and_points_play_from_their_frame(cup):
    """R3 and R5 on a real match: undrawn bins become breaks in the line (None), every point carries its bin's first
    frame as a "from" moment, and goals and substitutions are on the chart."""
    from pitchside.app import match_charts as MC
    from pitchside.football import frames as FR
    _, db = cup
    m = R.info(db, MID)
    halves = W.halves(db, MID)
    pts = FR.timeline(db, MID, "back_roles", 60, False)
    goals = FR.goals(db, MID).copy()
    goals["x"] = [M.frame_x(halves, int(f)) if pd.notna(f) else np.nan for f in goals.frame]
    ch = FR.changes(db, MID)
    assert len(ch) >= 1 and ch.text.str.contains("change").all()
    fig = MC.timeline(pts, goals, ch, M.axis(halves), m.home_id, m.away_id, m.home, m.away,
                      {m.home_id: "#00BBFF", m.away_id: "#EE7733"}, "t", "s", "m", match_id=MID)
    lines = [tr for tr in fig.data if tr.mode == "lines+markers" and tr.name in (m.home, m.away)]
    dashed = [tr for tr in fig.data if tr.mode == "lines" and tr.line.dash == "dash" and tr.x[0] is not None]
    assert len(lines) == 2 and len(dashed) == 2
    for tr, tid, dash in zip(lines, (m.home_id, m.away_id), dashed):
        drawn = pts[(pts.team_id == tid) & pts.drawn]
        cds = [c for c in tr.customdata if c is not None]
        assert len(cds) == len(drawn) and {tuple(c[:4]) for c in cds} == {("none", 0, "from", MID)}
        assert sorted(c[4] for c in cds) == sorted(drawn.frame.astype(int))
        # every stretch of the line joins consecutive drawn bins of one half, and nothing else (18 Nov: an undrawn bin
        # between two drawn ones was joined over)
        key = {int(r.frame): (int(r.period), int(r.bin)) for r in drawn.itertuples()}
        seq = [None if c is None else key[int(c[4])] for c in tr.customdata]
        for a, b in zip(seq, seq[1:]):
            if a is not None and b is not None:
                assert b == (a[0], a[1] + 1), (a, b)
        assert sum(x is None for x in tr.x) >= 1
        # Ben, 18 Nov: every break is crossed by a dashed link from the last point before it to the first after it
        breaks = [(tr.x[i - 1], tr.x[i + 1]) for i, x in enumerate(tr.x) if x is None]
        links = [(dash.x[i], dash.x[i + 1]) for i in range(0, len(dash.x), 3)]
        assert breaks == links
    goal_marks = [tr for tr in fig.data if tr.text == ("⚽",)]
    assert len(goal_marks) == goals.x.notna().sum()
    # each goal on a disc in the scoring team's colour, the score after it
    g = goals.dropna(subset=["x"]).sort_values("x")
    colour = {m.home_id: "#00BBFF", m.away_id: "#EE7733"}
    assert [tr.marker.color for tr in goal_marks] == [colour[int(t)] for t in g.team_id]
    h = (g.team_id == m.home_id).cumsum()
    a = (g.team_id == m.away_id).cumsum()
    scores = [ann.text for ann in fig.layout.annotations if ann.text.startswith("<b>")]
    assert scores == [f"<b>{x}-{y}</b>" for x, y in zip(h, a)]
    # the legend explains the shading and the dotted lines; no two x-axis labels touch
    names = {tr.name for tr in fig.data if tr.name}
    assert {f"{m.home} had the ball (shading)", "substitution"} <= names
    ticks = list(fig.layout.xaxis.tickvals)
    assert all(b - a >= 6 for a, b in zip(ticks, ticks[1:]))



def test_timeline_takeaways_give_the_drawn_means_and_the_league(cup):
    """R6: 2-4 items with numbers: each team's mean of what the chart averages, the half-time change, and each team
    against the league's team-matches with a rank."""
    from pitchside.football import takeaways as TK
    _, db = cup
    m = R.info(db, MID)
    t = M.team_measures(db, MID)
    teams = {m.home_id: m.home, m.away_id: m.away}
    lg = M.league_matches(db)
    for measure in ("back_roles", "back_deepest", "width"):
        out = TK.timeline(t, measure, teams, lg, MID)
        assert 2 <= len(out) <= TK.MAX and all(any(ch.isdigit() for ch in s) for s in out)
        d = M.sample(t)
        for tid, nm in teams.items():
            assert f"{abs(d[d.team_id == tid][measure].mean()):.1f} m" in out[0] and nm in out[0]
        assert out[-1].startswith("Vs league median") and f"/{len(lg.dropna(subset=[measure]))}," in out[-1]
        mine = lg[(lg.match_id == MID) & (lg.team_id == m.home_id)][measure].iloc[0]
        assert mine == pytest.approx(d[d.team_id == m.home_id][measure].mean(), abs=1e-9)
    assert TK.timeline(t.iloc[:0], "width", teams, lg, MID) == []


def test_without_the_ball_means_defending(cup):
    """The Timeline's "without the ball": the other team has it and SkillCorner's phase says this team is defending.
    18 Nov: by possession alone a team's own dead-ball corners counted, and bins reached +34 m."""
    _, db = cup
    t = M.team_measures(db, MID)
    s = M.sample(t)
    assert (~s.in_poss).all() and s.phase.isin(M.DEFENDING).all()
    assert len(s) < (~t.in_poss).sum() and M.sample(t, True) is t
    b = M.bins(t, "back_roles", W.halves(db, MID), 60)
    assert b[b.drawn].value.max() < 15            # a defending back line a minute long doesn't sit 15 m upfield


def test_the_deepest_strip_uses_the_strips_keys(cup):
    """R8: the four-deepest figures come under the same context keys as the role-based strip, one per team and key."""
    from pitchside.football import formation_detect as FD
    _, db = cup
    lg = M.league_lines(db)
    assert set(lg.key) <= set(FD.KEY_ORDER) and not lg.duplicated(["team_id", "key"]).any()
    assert set(FD.league_role_lines(db).team_id) == set(lg.team_id)


def test_conceded_entries_match_the_match_reports_entries(cup):
    """R9: the entries a team concedes in a match are exactly the other team's completed entries there (passes and
    carries into the final third or box, as the entry charts count them), in the attacker's frame; lanes cover every
    entry and the takeaways' shares add up to 100%."""
    from pitchside.football import frames as FR
    from pitchside.football import takeaways as TK
    _, db = cup
    conc = FR.conceded_entries(db)
    m = R.info(db, MID)
    ps, cs = FR.passes(db, MID), FR.carries(db, MID)
    for att, dfn in ((m.home_id, m.away_id), (m.away_id, m.home_id)):
        p = ps[(ps.team_id == att) & (ps.into_final_third.fillna(False) | ps.into_box.fillna(False)) & ps.complete]
        c = cs[(cs.team_id == att) & (cs.into_final_third.fillna(False) | cs.into_box.fillna(False))]
        got = conc[(conc.match_id == MID) & (conc.team_id == dfn)]
        assert len(got) == len(p) + len(c)
        assert sorted(got.y1.round(6)) == sorted(pd.concat([p.y1, c.y1]).round(6))
    assert conc.lane.isin(FR.LANES).all()
    assert (conc.x1 > 0).mean() > 0.95                          # arrivals are in the attacker's final third (+x)
    assert FR.lanes(pd.Series([25.0, 10.0, 0.0, -10.0, -25.0])).tolist() == list(FR.LANES)
    out = TK.channels(conc, m.home_id, m.home, 1)
    shares = [int(s.split("% (")[0].rsplit(" ", 1)[1]) for s in out[1].split(": ", 1)[1].split("; ")]
    assert abs(sum(shares) - 100) <= 2 and len(out) == 3 and "#" in out[2]


def test_disk_cached_derived_tables_equal_a_fresh_build(cup):
    """Phase 4 round 1 caching: match windows and spell lines kept on disk (`R.disk`) come back equal to a fresh
    build, the spells' player lists as lists."""
    from pitchside.football import formation_detect as FD
    _, db = cup
    m = R.info(db, MID)
    w, fresh = PS.match_windows(db, MID), PS._match_windows(db, MID)
    pd.testing.assert_frame_equal(w.reset_index(drop=True), fresh.reset_index(drop=True), check_dtype=False)
    for tid in (m.home_id, m.away_id):
        (sp, ln), (sp2, ln2) = FD.spell_lines(db, tid, MID), FD._spell_lines(db, tid, MID)
        assert [list(v) for v in sp.on] == [list(v) for v in sp2.on] and all(isinstance(v, list) for v in sp.off)
        pd.testing.assert_frame_equal(sp.drop(columns=["on", "off"]), sp2.drop(columns=["on", "off"]),
                                      check_dtype=False)
        pd.testing.assert_frame_equal(ln, ln2, check_dtype=False)


def test_league_role_lines_on_disk_equal_a_fresh_build(cup):
    """Round 1 caching: the Formations strips' league, kept on disk, equals a fresh build."""
    from pitchside.football import formation_detect as FD
    _, db = cup
    pd.testing.assert_frame_equal(FD.league_role_lines(db).reset_index(drop=True),
                                  FD._league_role_lines(db).reset_index(drop=True), check_dtype=False)

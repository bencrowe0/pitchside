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

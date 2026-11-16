"""Player and team stats against the real Cup data (skipped on machines without it), plus pure checks of the
interval and percentile maths."""
import math

import numpy as np
import pandas as pd
import pytest

from pitchside.football import report as R
from pitchside.football import stats as S


@pytest.fixture(scope="module")
def db(cup):
    return cup[1]


def test_poisson_interval_covers_the_rate():
    lo, hi = S._poisson(10, 90)
    assert lo < 10 < hi and math.isclose(lo, 5.43, abs_tol=0.05) and math.isclose(hi, 16.96, abs_tol=0.05)
    assert S._poisson(0, 90)[0] == 0


def test_wilson_interval():
    lo, hi = S._wilson(80, 100)
    assert 72 < lo < 80 < hi < 87


def test_percentile_direction_and_ties():
    v = np.array([1, 2, 3, 4])
    assert S._pct(v, 4, 1) == 87.5 and S._pct(v, 4, -1) == 12.5 and S._pct(v, 0, 1) == 0


def test_player_match_reconciles_with_team_totals(db):
    pm, tm = S.player_match(db), S.team_match(db)
    chk = pm.groupby(["match_id", "team_id"])[["passes_completed", "shots"]].sum().reset_index() \
        .merge(tm[["match_id", "team_id", "passes", "shots_for"]], on=["match_id", "team_id"])
    assert len(chk) == 40
    assert (chk.shots == chk.shots_for).all()
    assert (chk.passes_completed == chk.passes).mean() >= 0.95  # passes by players missing from the lineups


def test_minutes_are_plausible(db):
    pm = S.player_match(db)
    assert pm.minutes.max() < 125 and pm.minutes.min() >= 0
    full = pm.groupby(["match_id", "team_id"]).minutes.sum()
    assert full.between(850, 1350).all()  # 11 players x ~95 min, plus subs' minutes


def test_players_per90_and_intervals(db):
    P = S.players(db)
    row = P.sort_values("minutes").iloc[-1]
    assert row.minutes > 500
    for m in S.PLAYER_METRICS:
        if m.kind in ("count", "share") and not np.isnan(row[m.key]):
            assert row[m.key + "_lo"] <= row[m.key] <= row[m.key + "_hi"], m.key


def test_noisy_flags_follow_the_threshold(db):
    P = S.players(db)
    g = S.comparison_group(P, "Midfield", 180)
    low = P[(P.role_group == "Midfield") & (P.minutes < 90)].head(3)
    pc = S.percentiles(low, g, min_minutes=180)
    assert pc.filter(like="_noisy").all(axis=None)


def test_similarity_is_symmetric_and_excludes_self(db):
    P = S.players(db)
    g = S.comparison_group(P, "Midfield", 180).reset_index(drop=True)
    a, b = int(g.player_id.iloc[0]), int(g.player_id.iloc[1])
    sa, sb = S.similar(g, a, n=len(g)), S.similar(g, b, n=len(g))
    assert a not in set(sa.player_id)
    assert math.isclose(float(sa[sa.player_id == b].similarity.iloc[0]),
                        float(sb[sb.player_id == a].similarity.iloc[0]), abs_tol=1e-9)


def test_team_tables(db):
    t = S.teams(db)
    assert len(t) == 13 and t.matches.sum() == 40
    one = t[t.matches == 1]
    assert one.possession_lo.isna().all()  # no interval from one match
    r = S.team_ranks(t)
    assert r.possession_rank.min() == 1 and r.ppda_noisy[t.matches == 1].all()


def test_average_shape_moves_up_in_possession(db):
    m = R.info(db, 1886347)
    s = R.average_shape(db, 1886347, m.home_id)
    piv = s[s.role_acronym != "GK"].pivot_table(index="player_id", columns="state", values="x")
    assert (piv["in"] > piv["out"]).mean() > 0.8


def test_player_events_match_raw_attacking_frame(db):
    e = R.player_events(db, 14736)
    raw = db.df("SELECT event_id, match_id, x_end FROM events WHERE player_id = 14736 "
                "AND type = 'player_possession'")
    j = e[e.type == "player_possession"].merge(raw, on=["event_id", "match_id"])
    assert len(j) > 100 and (j.xe - j.x_end).abs().max() < 1e-6


@pytest.mark.slow
def test_pizza_and_team_maps_render(db):
    from pitchside.football import player_fig as PF
    from pitchside.football import report_fig as F
    P = S.players(db)
    g = S.comparison_group(P, "Midfield", 180)
    row = P[P.player_id == 14736].iloc[0]
    pct = S.percentiles(P[P.player_id == 14736], g).iloc[0]
    assert PF.pizza_png(row, pct, [S.METRIC[k] for k in PF.PIZZA_KEYS], len(g), "midfielders")[:4] == b"\x89PNG"
    for k in PF.TEAM_MAPS:
        assert PF.team_png(k, db, 4177, F.HOME, "Auckland")[:4] == b"\x89PNG"
    for k in F.PLAYER_PANELS:
        assert F.player_png(k, db, 14736, (1886347,), F.HOME, "LV")[:4] == b"\x89PNG"
    assert isinstance(pd.DataFrame(), pd.DataFrame)


def test_comparison_groups_are_compatible_and_filtered(db):
    """R6: a winger may be compared with wingers, attackers, midfielders, but never centre-backs; members() keeps
    only players whose main position is in the group and who have the minutes."""
    assert "Centre-backs" not in S.group_options("LW")
    assert S.group_options("LW")[0] == "Wingers" and "Attackers" in S.group_options("LW")
    assert S.group_options("LM")[0] == "Central midfielders"   # SkillCorner's LM is a central midfielder
    P = S.players(db, 0)
    g = S.members(P, "Wingers", 180)
    assert len(g) and set(g.position) == {"Winger"} and (g.minutes >= 180).all()
    assert not S.members(P, "All outfield players", 0).position.eq("Other").any()


def test_every_role_scored_with_position_tag(db):
    P = S.players(db, 0)
    g = S.members(P, "All outfield players", 180)
    rs = S.role_scores_all(S.percentiles(g, g))
    assert all(r.endswith(")") for r in S.ALL_ROLES) and set(S.ALL_ROLES) <= set(rs.columns)
    assert rs[list(S.ALL_ROLES)].notna().all().all()


def test_player_actions_frames(db):
    from pitchside.football import frames as FR
    P = S.players(db, 0)
    pid = int(P[P.position.eq("Winger")].sort_values("minutes").player_id.iloc[-1])
    A = FR.player_actions(db, pid)
    assert len(A["passes"]) and A["passes"][["x0", "y0", "x1", "y1"]].notna().all().all()
    assert A["passes"].number.notna().all()


def test_metric_reliability_and_role_weights(cup):
    """Reliability-weighted role scores (16 Nov): every metric gets a reliability in [floor, 1]; role weights scale
    by it; ties within ROLE_TIE are flagged by the chart."""
    from pitchside.football import stats as S
    _, db = cup
    rel = S.metric_reliability(S.player_match(db))
    assert set(rel) == {m.key for m in S.PLAYER_METRICS}
    assert all(S.RELIABILITY_FLOOR <= v <= 1 for v in rel.values())
    assert rel["hsr"] > rel["runs_behind"]   # running repeats; runs in behind barely do at 3-4 matches a half
    w = S.role_weights("Runner in behind (CF)", rel)
    assert w["runs_behind"] < S.ALL_ROLES["Runner in behind (CF)"]["runs_behind"]


def test_player_actions_carry_line_breaks(cup):
    from pitchside.football import frames as FR
    from pitchside.football import stats as S
    _, db = cup
    P = S.players(db, 0)
    pid = int(P.sort_values("minutes").player_id.iloc[-1])
    p = FR.player_actions(db, pid)["passes"]
    row = P[P.player_id == pid].iloc[0]
    # completed line-breaking passes on his map = the line-breaks metric (per 90 x minutes / 90)
    assert int((p.line_break & p.complete).sum()) == round(row.line_breaks * row.minutes / 90)

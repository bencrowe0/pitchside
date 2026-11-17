"""Player and team numbers across matches: per-match tables, per-90 aggregation, percentiles against a comparison
group, uncertainty, role scores and similarity. No Streamlit, no drawing.

Built on the same SkillCorner dynamic events and tracking as `report.py`, so the same caveats apply (no xG, estimated
positions in tracking measures, passes only where a possession was recorded).

**Honesty about sample size** (analysis checklist §3, "signal or noise"). The Cup data has 20 matches; most players
have under 180 minutes and a role group holds 11-27 players with 180+. So every per-90 value carries a 90% interval:
- counts (passes, runs, pressures...): exact Poisson interval on the count, scaled to per 90;
- shares (completion %, runs received %...): Wilson interval on the proportion;
- continuous sums (distance, xThreat): mean of per-match per-90 values with a t interval (needs 2+ matches).
Each interval is mapped onto the comparison group's distribution, giving a percentile range. A value is flagged
**noisy** when that range is wider than `NOISY_RANGE` percentile points, or the player is under the minutes threshold:
the chart then marks it rather than presenting the percentile as a measured fact.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats as sps

from . import report as R

STATS_VERSION = "1"   # bump when a per-match column changes, so the disk cache rebuilds
NOISY_RANGE = 50.0    # percentile points
CI = 0.90
SPRINT_MS = 7.0       # 25.2 km/h
REGAINS = ", ".join(f"'{s}'" for s in R.REGAIN_STARTS)


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    group: str
    kind: str            # "count" (per 90), "share" (num/den, %), "sum" (continuous, per 90), "max"
    num: str
    den: str | None = None
    better: int = 1      # +1 higher is better, -1 lower is better
    note: str = ""


PLAYER_METRICS: list[Metric] = [
    # Passing
    Metric("passes", "Passes", "Passing", "count", "passes_completed", note="Completed passes per 90."),
    Metric("pass_pct", "Pass completion %", "Passing", "share", "passes_completed", "passes"),
    Metric("pass_oe", "Completion vs expected", "Passing", "sum", "pass_over_expected",
           note="Completed passes minus SkillCorner's expected completions (xpass), per 90."),
    # Progression
    Metric("final_third", "Passes into final third", "Progression", "count", "passes_final_third"),
    Metric("line_breaks", "Line-breaking passes", "Progression", "count", "line_breaks",
           note="Completed passes that broke any opponent line."),
    Metric("carries", "Carries", "Progression", "count", "carries", note="Possessions SkillCorner marks as carries."),
    # Chance creation
    Metric("xthreat", "xThreat from passes", "Chance creation", "sum", "xthreat_passes",
           note="SkillCorner xThreat of completed passes (value of the target option)."),
    Metric("box_passes", "Passes into the box", "Chance creation", "count", "passes_box"),
    Metric("crosses", "Crosses", "Chance creation", "count", "crosses"),
    Metric("shots", "Shots", "Chance creation", "count", "shots", note="No xG in this data."),
    # Off-ball movement
    Metric("runs", "Off-ball runs", "Movement", "count", "runs"),
    Metric("runs_behind", "Runs in behind", "Movement", "count", "runs_behind"),
    Metric("dangerous_runs", "Dangerous runs", "Movement", "count", "dangerous_runs",
           note="Runs SkillCorner rates dangerous."),
    Metric("options", "Passing options offered", "Movement", "count", "options"),
    Metric("received_pct", "Options received %", "Movement", "share", "options_received", "options"),
    # Defending
    Metric("pressures", "Pressing engagements", "Defending", "count", "engagements"),
    Metric("counter_press", "Counter-press engagements", "Defending", "count", "counter_press"),
    Metric("eng_regains", "Engagement regains", "Defending", "count", "engagement_regains",
           note="Engagements ending in a direct or indirect regain."),
    Metric("regains", "Ball recoveries", "Defending", "count", "regains",
           note="Possessions won by a recovery or interception."),
    Metric("high_regains", "High regains", "Defending", "count", "high_regains"),
    # Ball security
    Metric("losses", "Possession losses", "Ball security", "count", "losses", better=-1),
    # Physical
    Metric("distance", "Distance (km)", "Physical", "sum", "distance_km"),
    Metric("hsr", "High-speed running (m)", "Physical", "sum", "hsr_m", note="Over 19.8 km/h."),
    Metric("sprint", "Sprinting (m)", "Physical", "sum", "sprint_m", note="Over 25.2 km/h."),
    Metric("top_speed", "Top speed (km/h)", "Physical", "max", "top_speed_kmh",
           note="Fastest seen frame, flagged speed jumps excluded."),
]
METRIC = {m.key: m for m in PLAYER_METRICS}
GROUP_NOTES = {
    "Passing": "How much he passes and how reliably: completed passes, completion %, and completions above "
               "SkillCorner's expected completion for the options he chose.",
    "Progression": "Moving the ball up the pitch: passes into the final third, line-breaking passes, carries.",
    "Chance creation": "Getting the ball near goal: xThreat of his completed passes, passes into the box, crosses, "
                       "shots (no xG in this data).",
    "Movement": "Off-ball work: runs (all, in behind, rated dangerous), passing options he offered and how often "
                "he received the ball when he was an option.",
    "Defending": "On-ball engagements (pressure, pressing, counter-press), engagements that won the ball back, "
                 "ball recoveries and interceptions, and those within 40 m of the opponent's goal.",
    "Ball security": "Possessions that ended with the ball lost (lower is better).",
    "Physical": "Distance, high-speed running (over 19.8 km/h), sprinting (over 25.2 km/h), top speed; tracking "
                "includes estimated positions off camera.",
}

# Positions from SkillCorner role acronyms. SkillCorner's LM/RM are the left/right *central* midfielders (average
# |y| 2-6 m in the Cup data, 16 Nov 2026), so they sit with central midfield, not with wingers.
POSITION_OF = {"CB": "Centre-back", "LCB": "Centre-back", "RCB": "Centre-back",
               "LB": "Full-back", "RB": "Full-back", "LWB": "Wing-back", "RWB": "Wing-back",
               "DM": "Defensive midfield", "LDM": "Defensive midfield", "RDM": "Defensive midfield",
               "LM": "Central midfield", "RM": "Central midfield", "AM": "Attacking midfield",
               "LW": "Winger", "RW": "Winger", "LF": "Striker", "RF": "Striker", "CF": "Striker"}
# Comparison groups -> positions in them (None = all outfield)
GROUPS: dict[str, list[str] | None] = {
    "Centre-backs": ["Centre-back"],
    "Full-backs and wing-backs": ["Full-back", "Wing-back"],
    "Defenders": ["Centre-back", "Full-back", "Wing-back"],
    "Defensive midfielders": ["Defensive midfield"],
    "Central midfielders": ["Defensive midfield", "Central midfield"],
    "All midfielders": ["Defensive midfield", "Central midfield", "Attacking midfield"],
    "Attacking midfielders": ["Attacking midfield"],
    "Wingers": ["Winger"],
    "Wide players": ["Winger", "Full-back", "Wing-back"],
    "Strikers": ["Striker"],
    "Attackers": ["Attacking midfield", "Winger", "Striker"],
    "All outfield players": None,
}
# Position -> the groups it may be compared with, own group first
COMPATIBLE: dict[str, list[str]] = {
    "Centre-back": ["Centre-backs", "Defenders", "Defensive midfielders", "All outfield players"],
    "Full-back": ["Full-backs and wing-backs", "Defenders", "Wide players", "All outfield players"],
    "Wing-back": ["Full-backs and wing-backs", "Wide players", "Wingers", "Defenders", "All outfield players"],
    "Defensive midfield": ["Defensive midfielders", "Central midfielders", "All midfielders", "Centre-backs",
                           "All outfield players"],
    "Central midfield": ["Central midfielders", "All midfielders", "Attacking midfielders", "All outfield players"],
    "Attacking midfield": ["Attacking midfielders", "All midfielders", "Attackers", "Wingers",
                           "All outfield players"],
    "Winger": ["Wingers", "Attackers", "Attacking midfielders", "All midfielders", "Wide players",
               "All outfield players"],
    "Striker": ["Strikers", "Attackers", "Wingers", "All outfield players"],
}

# Role scores: a weighted mean of percentiles. Weights are Claude's first draft (13 Nov 2026), not fitted or agreed:
# edit them here. Each role applies to one SkillCorner role group.
ROLES: dict[str, dict[str, dict[str, float]]] = {
    "Central Defender": {
        "Ball-playing CB": {"passes": 1, "pass_oe": 1, "line_breaks": 2, "final_third": 1, "losses": 1},
        "Front-foot CB": {"pressures": 1, "eng_regains": 2, "regains": 2, "high_regains": 1},
    },
    "Full Back": {
        "Attacking FB": {"crosses": 2, "box_passes": 1, "runs": 1, "runs_behind": 1, "hsr": 1},
        "Inverted FB": {"passes": 2, "pass_pct": 1, "line_breaks": 2, "carries": 1},
        "Defensive FB": {"pressures": 1, "eng_regains": 2, "regains": 2, "losses": 1},
    },
    "Midfield": {
        "Deep playmaker": {"passes": 2, "pass_oe": 1, "line_breaks": 2, "final_third": 2, "losses": 1},
        "Box-to-box": {"distance": 1, "hsr": 1, "runs": 1, "pressures": 1, "regains": 1, "final_third": 1},
        "Ball winner": {"pressures": 2, "counter_press": 1, "eng_regains": 2, "regains": 2},
        "Advanced creator": {"xthreat": 2, "box_passes": 2, "line_breaks": 1, "shots": 1},
    },
    "Wide Attacker": {
        "Winger": {"crosses": 2, "box_passes": 1, "carries": 1, "sprint": 1, "runs": 1},
        "Inside forward": {"shots": 2, "runs_behind": 2, "dangerous_runs": 2, "xthreat": 1},
        "Pressing wide forward": {"pressures": 2, "counter_press": 1, "high_regains": 2, "hsr": 1},
    },
    "Center Forward": {
        "Target / link": {"passes": 1, "options": 2, "received_pct": 2, "pass_pct": 1},
        "Runner in behind": {"runs_behind": 2, "dangerous_runs": 2, "sprint": 1, "shots": 1},
        "Pressing forward": {"pressures": 2, "counter_press": 1, "high_regains": 2},
    },
}

TEAM_METRICS: list[tuple[str, str, int, str]] = [
    # key, label, better, note
    ("possession", "Possession %", 1, "Share of frames with a team in possession."),
    ("field_tilt", "Field tilt %", 1, "Share of possession time in the opponent's final third."),
    ("passes", "Passes completed", 1, ""),
    ("pass_pct", "Pass completion %", 1, ""),
    ("final_third", "Passes into final third", 1, "Completed."),
    ("box_passes", "Passes into box", 1, "Completed."),
    ("line_breaks", "Line-breaking passes", 1, "Completed."),
    ("xthreat_for", "xThreat for", 1, "SkillCorner xThreat of completed passes."),
    ("xthreat_against", "xThreat against", -1, ""),
    ("shots_for", "Shots", 1, "No xG in this data."),
    ("shots_against", "Shots against", -1, ""),
    ("goals_for", "Goals", 1, "Official score."),
    ("goals_against", "Goals against", -1, ""),
    ("runs_behind", "Runs in behind", 1, ""),
    ("ppda", "PPDA (engagements)", -1, "Opponent passes in their own 60% per engagement there; lower = more press."),
    ("high_regains", "High regains", 1, "Regains within 40 m of goal."),
    ("counter_press_regains", "Counter-press regains", 1, ""),
    ("distance_km", "Distance (km)", 1, ""),
    ("hsr_km", "High-speed running (km)", 1, ""),
]
TEAM_METRIC_GROUP = {
    "possession": "In possession", "field_tilt": "In possession", "passes": "In possession",
    "pass_pct": "In possession", "final_third": "In possession", "line_breaks": "In possession",
    "box_passes": "Chance creation", "xthreat_for": "Chance creation", "shots_for": "Chance creation",
    "runs_behind": "Chance creation", "xthreat_against": "Out of possession", "shots_against": "Out of possession",
    "ppda": "Out of possession", "high_regains": "Out of possession", "counter_press_regains": "Out of possession",
    "goals_for": "Results", "goals_against": "Results", "distance_km": "Physical", "hsr_km": "Physical",
}


# -- per-match tables -----------------------------------------------------------------------------------------------
def _cached(db, name: str, build) -> pd.DataFrame:
    path = db.source.cache.build(f"stats/{name}_v{STATS_VERSION}", lambda tmp: build().to_parquet(tmp, index=False))
    return pd.read_parquet(path)


def player_match(db) -> pd.DataFrame:
    """One row per player per match they played: minutes, role, event counts and tracking measures."""
    return _cached(db, "player_match", lambda: _player_match(db))


def _player_match(db) -> pd.DataFrame:
    box = f"x >= m.pitch_length / 2 - {R.BOX_DEPTH} AND abs(y) <= {R.BOX_HALF_WIDTH}"
    inbox = lambda x, y: box.replace("x >=", f"{x} >=").replace("abs(y)", f"abs({y})")  # noqa: E731
    third = "m.pitch_length / 6"
    ev = db.df(f"""
        WITH p AS (
            SELECT e.*, coalesce(e.player_targeted_x_reception, e.player_targeted_x_pass) AS x1,
                   coalesce(e.player_targeted_y_reception, e.player_targeted_y_pass) AS y1, m.pitch_length
            FROM events e JOIN matches m USING (match_id))
        SELECT match_id, player_id,
            count(*) FILTER (WHERE type = 'player_possession') AS touches,
            count(*) FILTER (WHERE type = 'player_possession' AND end_type = 'pass') AS passes,
            count(*) FILTER (WHERE end_type = 'pass' AND pass_outcome = 'successful') AS passes_completed,
            sum(CASE WHEN end_type = 'pass' THEN (pass_outcome = 'successful')::INT
                     - player_targeted_xpass_completion END) AS pass_over_expected,
            count(*) FILTER (WHERE end_type = 'pass' AND pass_outcome = 'successful' AND x_end < pitch_length / 6
                             AND x1 >= pitch_length / 6) AS passes_final_third,
            count(*) FILTER (WHERE end_type = 'pass' AND pass_outcome = 'successful'
                             AND NOT (x_end >= pitch_length / 2 - {R.BOX_DEPTH} AND abs(y_end) <= {R.BOX_HALF_WIDTH})
                             AND x1 >= pitch_length / 2 - {R.BOX_DEPTH} AND abs(y1) <= {R.BOX_HALF_WIDTH})
                AS passes_box,
            count(*) FILTER (WHERE end_type = 'pass' AND abs(y_end) > {R.BOX_HALF_WIDTH} AND x_end >= pitch_length / 6
                             AND x1 >= pitch_length / 2 - {R.BOX_DEPTH} AND abs(y1) <= {R.BOX_HALF_WIDTH}) AS crosses,
            count(*) FILTER (WHERE end_type = 'pass' AND pass_outcome = 'successful'
                             AND (first_line_break OR second_last_line_break OR last_line_break)) AS line_breaks,
            coalesce(sum(player_targeted_xthreat) FILTER (WHERE end_type = 'pass' AND pass_outcome = 'successful'), 0)
                AS xthreat_passes,
            count(*) FILTER (WHERE type = 'player_possession' AND carry) AS carries,
            count(*) FILTER (WHERE type = 'player_possession' AND end_type = 'shot') AS shots,
            count(*) FILTER (WHERE type = 'player_possession' AND end_type = 'possession_loss') AS losses,
            count(*) FILTER (WHERE type = 'player_possession' AND start_type IN ({REGAINS})) AS regains,
            count(*) FILTER (WHERE type = 'player_possession' AND start_type IN ({REGAINS})
                             AND x_start >= pitch_length / 2 - {R.HIGH_REGAIN_M}) AS high_regains,
            count(*) FILTER (WHERE type = 'off_ball_run') AS runs,
            count(*) FILTER (WHERE type = 'off_ball_run' AND subtype = 'behind') AS runs_behind,
            count(*) FILTER (WHERE type = 'off_ball_run' AND dangerous) AS dangerous_runs,
            count(*) FILTER (WHERE type = 'off_ball_run' AND targeted) AS runs_targeted,
            count(*) FILTER (WHERE type = 'off_ball_run' AND received) AS runs_received,
            count(*) FILTER (WHERE type = 'passing_option') AS options,
            count(*) FILTER (WHERE type = 'passing_option' AND received) AS options_received,
            count(*) FILTER (WHERE type = 'on_ball_engagement') AS engagements,
            count(*) FILTER (WHERE type = 'on_ball_engagement' AND subtype = 'counter_press') AS counter_press,
            count(*) FILTER (WHERE type = 'on_ball_engagement' AND end_type LIKE '%regain') AS engagement_regains
        FROM p WHERE player_id IS NOT NULL GROUP BY 1, 2""")
    trk = db.df(f"""
        SELECT p.match_id, p.player_id, sum(p.speed) / any_value(m.fps) / 1000 AS distance_km,
               coalesce(sum(p.speed) FILTER (WHERE p.speed > {R.HSR_MS}), 0) / any_value(m.fps) AS hsr_m,
               coalesce(sum(p.speed) FILTER (WHERE p.speed > {SPRINT_MS}), 0) / any_value(m.fps) AS sprint_m,
               3.6 * max(p.speed) FILTER (WHERE p.detected AND NOT coalesce(p.qc_speed_jump, false)
                                          AND NOT coalesce(p.qc_speed_high, false)) AS top_speed_kmh,
               avg(p.detected::INT) AS seen_share
        FROM positions p JOIN matches m USING (match_id) WHERE p.speed IS NOT NULL GROUP BY 1, 2""")
    lu = db.df("""
        SELECT l.match_id, l.player_id, l.team_id, l.name, l.short_name, l.number, l.role, l.role_acronym,
               l.role_group, (l.end_frame - l.start_frame + 1) / m.fps / 60.0 AS minutes, m.date, m.label,
               CASE WHEN l.team_id = m.home_team_id THEN m.away_team_id ELSE m.home_team_id END AS opponent_id
        FROM lineups l JOIN matches m USING (match_id) WHERE l.start_frame IS NOT NULL""")
    goals = []
    for mid in lu.match_id.unique():
        g = R.goals(db, int(mid))
        g = g[g.credited & ~g.own_goal]
        goals.append(g.groupby("player_id").size().rename("goals").reset_index().assign(match_id=int(mid)))
    goals = pd.concat(goals) if goals else pd.DataFrame(columns=["player_id", "goals", "match_id"])
    goals["player_id"] = goals.player_id.astype("int64")
    out = lu.merge(ev, on=["match_id", "player_id"], how="left").merge(trk, on=["match_id", "player_id"], how="left") \
        .merge(goals, on=["match_id", "player_id"], how="left")
    counts = [c for c in ev.columns if c not in ("match_id", "player_id")] + ["goals"]
    out[counts] = out[counts].fillna(0)
    return out


def team_match(db) -> pd.DataFrame:
    """One row per team per match: the match report's numbers as numbers, with the opponent's for 'against'."""
    return _cached(db, "team_match", lambda: _team_match(db))


def _team_match(db) -> pd.DataFrame:
    rows = []
    for mid in db.df("SELECT match_id FROM matches ORDER BY date").match_id:
        mid = int(mid)
        m = R.info(db, mid)
        pos = R.possession(db, mid).set_index("team_id")
        p = R.passes(db, mid)
        s = R.shots(db, mid)
        e = R.engagements(db, mid)
        r = R.regains(db, mid)
        ph = R.physical(db, mid).set_index("team_id")
        runs = db.df(f"""SELECT team_id, count(*) n FROM events WHERE match_id = {mid} AND type = 'off_ball_run'
                         AND subtype = 'behind' GROUP BY 1""").set_index("team_id").n
        half = m.length / 2
        own60 = -half + R.PPDA_SHARE * m.length
        for t in (m.home_id, m.away_id):
            o = m.other(t)
            mine, theirs = p[p.team_id == t], p[p.team_id == o]
            eng = int(((e.team_id == t) & (e.x > -own60)).sum())
            gf = m.home_score if t == m.home_id else m.away_score
            ga = m.away_score if t == m.home_id else m.home_score
            rows.append({
                "match_id": mid, "date": m.date, "label": m.label, "team_id": t, "team": m.name(t), "opponent_id": o,
                "opponent": m.name(o), "home": t == m.home_id, "goals_for": gf, "goals_against": ga,
                "result": None if gf is None else ("W" if gf > ga else "D" if gf == ga else "L"),
                "possession": 100 * pos.frames.get(t, 0) / pos.frames.sum(),
                "field_tilt": 100 * pos.frames_final_third.get(t, 0) / max(pos.frames_final_third.sum(), 1),
                "passes": int(mine.complete.sum()), "pass_pct": 100 * mine.complete.mean(),
                "final_third": int((mine.complete & mine.into_final_third).sum()),
                "box_passes": int((mine.complete & mine.into_box).sum()),
                "line_breaks": int((mine.complete & (mine.first_line_break | mine.second_last_line_break
                                                     | mine.last_line_break)).sum()),
                "xthreat_for": float(mine[mine.complete].xthreat.sum()),
                "xthreat_against": float(theirs[theirs.complete].xthreat.sum()),
                "shots_for": int((s.team_id == t).sum()), "shots_against": int((s.team_id == o).sum()),
                "runs_behind": int(runs.get(t, 0)),
                "ppda": int((theirs.x0 < own60).sum()) / eng if eng else np.nan,
                "high_regains": int(((r.team_id == t) & (r.x >= half - R.HIGH_REGAIN_M)).sum()),
                "counter_press_regains": int(((e.team_id == t) & (e.subtype == "counter_press")
                                              & (e.outcome == "regain")).sum()),
                "distance_km": float(ph.distance_km.get(t, np.nan)), "hsr_km": float(ph.hsr_km.get(t, np.nan)),
                "seen_share": float(ph.seen_share.get(t, np.nan)),
            })
    return pd.DataFrame(rows)


# -- player aggregation, percentiles, intervals ---------------------------------------------------------------------
def _poisson(c, minutes):
    lo = 0.0 if c == 0 else sps.chi2.ppf((1 - CI) / 2, 2 * c) / 2
    hi = sps.chi2.ppf(1 - (1 - CI) / 2, 2 * (c + 1)) / 2
    return lo * 90 / minutes, hi * 90 / minutes


def _wilson(k, n):
    if n == 0:
        return np.nan, np.nan
    z = sps.norm.ppf(1 - (1 - CI) / 2)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return 100 * (c - h), 100 * (c + h)


def players(db, min_minutes: float = 0) -> pd.DataFrame:
    """One row per player over all their matches: totals, per-90 values and 90% intervals for every metric.

    Role group and team are the ones the player had for most minutes. Players with fewer than `min_minutes` are
    dropped (pass 0 to keep everyone and filter later)."""
    return aggregate(player_match(db), min_minutes)


def aggregate(pm: pd.DataFrame, min_minutes: float = 0) -> pd.DataFrame:
    """`players` from any player-match rows (e.g. a subset of matches, for the role-score reliability check)."""
    pm = pm[pm.role_group.ne("Other") | pm.role.ne("Substitute")]
    rows = []
    for pid, g in pm.groupby("player_id"):
        mins = g.minutes.sum()
        if mins < max(min_minutes, 1):
            continue
        main = g.groupby("role_group").minutes.sum().idxmax()
        team = g.groupby("team_id").minutes.sum().idxmax()
        main_role = g.groupby("role_acronym").minutes.sum().idxmax()
        row = {"player_id": int(pid), "name": g.name.iloc[0], "short_name": g.short_name.iloc[0],
               "team_id": int(team), "role_group": main, "main_role": main_role,
               "position": POSITION_OF.get(main_role, "Other"),
               "number": int(g.number.mode().iloc[0]) if g.number.notna().any() else None,
               "roles": ", ".join(g.groupby("role_acronym").minutes.sum().sort_values(ascending=False).index),
               "matches": len(g), "minutes": mins, "seen_share": np.average(g.seen_share.fillna(0), weights=g.minutes),
               "goals": int(g.goals.sum())}
        for m in PLAYER_METRICS:
            if m.kind == "count":
                c = float(g[m.num].sum())
                row[m.key] = c * 90 / mins
                row[m.key + "_lo"], row[m.key + "_hi"] = _poisson(c, mins)
            elif m.kind == "share":
                k, n = float(g[m.num].sum()), float(g[m.den].sum())
                row[m.key] = 100 * k / n if n else np.nan
                row[m.key + "_lo"], row[m.key + "_hi"] = _wilson(k, n)
                row[m.key + "_n"] = n
            elif m.kind == "sum":
                total = float(g[m.num].sum())
                row[m.key] = total * 90 / mins
                per = (g[m.num] * 90 / g.minutes.clip(lower=1)).to_numpy()
                w = g.minutes.to_numpy()
                if len(per) >= 2:
                    sd = np.sqrt(np.cov(per, aweights=w)) if w.sum() else np.nan
                    t = sps.t.ppf(1 - (1 - CI) / 2, len(per) - 1)
                    half = t * sd / math.sqrt(len(per))
                    row[m.key + "_lo"], row[m.key + "_hi"] = row[m.key] - half, row[m.key] + half
                else:
                    row[m.key + "_lo"] = row[m.key + "_hi"] = np.nan
            elif m.kind == "max":
                row[m.key] = float(g[m.num].max())
                row[m.key + "_lo"] = row[m.key + "_hi"] = np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def _pct(values: np.ndarray, x: float, better: int) -> float:
    """Percentile of x within values (share at or below, mid-rank for ties), flipped when lower is better."""
    if np.isnan(x) or len(values) == 0:
        return np.nan
    below = np.sum(values < x) + 0.5 * np.sum(values == x)
    p = 100 * below / len(values)
    return p if better > 0 else 100 - p


def percentiles(table: pd.DataFrame, group: pd.DataFrame, metrics=None, min_minutes: float = 180) -> pd.DataFrame:
    """For each player in `table`: percentile of every metric within `group` (the comparison group), the percentile
    range of its interval, and a noisy flag."""
    metrics = metrics or PLAYER_METRICS
    cols = {}   # built as a dict and joined once: adding ~100 columns one by one fragmented the frame (slow)
    for m in metrics:
        vals = group[m.key].dropna().to_numpy()
        cols[m.key] = table[m.key].map(lambda x, v=vals, b=m.better: _pct(v, x, b)).astype(float)
        lo = table[m.key + "_lo"].map(lambda x, v=vals, b=m.better: _pct(v, x, b)).astype(float)
        hi = table[m.key + "_hi"].map(lambda x, v=vals, b=m.better: _pct(v, x, b)).astype(float)
        cols[m.key + "_plo"], cols[m.key + "_phi"] = np.fmin(lo, hi), np.fmax(lo, hi)
        width = cols[m.key + "_phi"] - cols[m.key + "_plo"]
        no_interval = width.isna() & (m.kind != "max")
        cols[m.key + "_noisy"] = no_interval | (width > NOISY_RANGE) | (table.minutes < min_minutes)
    return pd.concat([table[["player_id", "short_name", "minutes"]], pd.DataFrame(cols, index=table.index)], axis=1)


def comparison_group(table: pd.DataFrame, role_group: str | None, min_minutes: float) -> pd.DataFrame:
    g = table[table.minutes >= min_minutes]
    return g[g.role_group == role_group] if role_group else g


def group_options(main_role: str) -> list[str]:
    """The comparison groups that make sense for a player whose main role is `main_role` (first = his own)."""
    return COMPATIBLE.get(POSITION_OF.get(main_role, "Other"), ["All outfield players"])


def members(table: pd.DataFrame, group: str, min_minutes: float) -> pd.DataFrame:
    """Players in comparison group `group` (by their main position over all their matches) with enough minutes."""
    pos = GROUPS.get(group)
    g = table[table.minutes >= min_minutes]
    g = g[g.position.ne("Other")]
    return g if pos is None else g[g.position.isin(pos)]


def group_summary(prow: pd.Series, metrics=None) -> pd.DataFrame:
    """Per metric group: mean percentile, range (min-max of its metrics' percentiles) and a balance label."""
    metrics = metrics or PLAYER_METRICS
    rows = []
    for grp in dict.fromkeys(m.group for m in metrics):
        ps = [prow[m.key] for m in metrics if m.group == grp and not np.isnan(prow[m.key])]
        if not ps:
            continue
        rng = max(ps) - min(ps)
        rows.append({"group": grp, "avg": float(np.mean(ps)), "lo": min(ps), "hi": max(ps), "range": rng,
                     "balance": "Uneven" if rng > 50 else "Balanced" if len(ps) > 1 else "",
                     "noisy": sum(bool(prow[m.key + "_noisy"]) for m in metrics if m.group == grp)})
    return pd.DataFrame(rows)


ROLE_POS = {"Central Defender": "CB", "Full Back": "FB", "Midfield": "MF", "Wide Attacker": "W",
            "Center Forward": "CF"}
ALL_ROLES: dict[str, dict[str, float]] = {f"{role} ({ROLE_POS[g]})": w for g, roles in ROLES.items()
                                          for role, w in roles.items()}
ROLE_GROUP_OF = {f"{role} ({ROLE_POS[g]})": g for g, roles in ROLES.items() for role in roles}
# Role groups that make sense for a position (Ben, 16 Nov: a striker is scored on forward roles only)
ROLE_GROUPS_FOR = {"Centre-back": ["Central Defender"], "Full-back": ["Full Back"],
                   "Wing-back": ["Full Back", "Wide Attacker"], "Defensive midfield": ["Midfield"],
                   "Central midfield": ["Midfield"], "Attacking midfield": ["Midfield", "Wide Attacker"],
                   "Winger": ["Wide Attacker"], "Striker": ["Center Forward"]}
POSITION_SHARE = 0.15   # a position counts once he played at least this share of his minutes there


def positions_played(minutes_by_role: dict[str, float], share: float = POSITION_SHARE) -> list[str]:
    """Positions (POSITION_OF names) with at least `share` of his minutes, most minutes first. Takes minutes by
    SkillCorner role acronym."""
    by: dict[str, float] = {}
    for acr, m in minutes_by_role.items():
        pos = POSITION_OF.get(acr)
        if pos:
            by[pos] = by.get(pos, 0.0) + float(m)
    total = sum(by.values())
    return [p for p, m in sorted(by.items(), key=lambda kv: -kv[1]) if total and m / total >= share]


def roles_for(positions: list[str]) -> list[str]:
    """The ALL_ROLES labels whose position group suits any of `positions` (every role when none is known)."""
    groups = {g for p in positions for g in ROLE_GROUPS_FOR.get(p, [])}
    return [r for r in ALL_ROLES if ROLE_GROUP_OF[r] in groups] or list(ALL_ROLES)


# Two role scores closer than this aren't clearly different here: between alternate halves of each player's
# matches, the gap between two of his roles moved by ~19 points (median), i.e. a full-sample SD of ~16 (16 Nov).
ROLE_TIE = 16.0
RELIABILITY_FLOOR = 0.1   # a metric that doesn't repeat at all still keeps a sliver of its role weight


def metric_reliability(pm: pd.DataFrame, min_half: float = 90) -> dict[str, float]:
    """How well each metric repeats for the same player, in this data: split every player's matches into alternate
    halves (by date), z-score each half within position, correlate the halves over all players with `min_half`
    minutes in both, and step the half-sample correlation up to the full sample (Spearman-Brown, 2r / (1 + r)).
    Clipped to [RELIABILITY_FLOOR, 1].

    Why (16 Nov, Ben: "ensure role scoring is effective"): role scores built on equal weights agreed on the best-fit
    role in only 33-75% of players between alternate matches, because some inputs barely repeat at 3-4 matches a
    half (runs in behind r = 0.04, passes into the box 0.07, completion vs expected 0.13, against 0.55-0.65 for
    runs, carries and high-speed running). Role weights are multiplied by these, so noise can't decide a role."""
    pm = pm.sort_values("date").copy()
    pm["half"] = pm.groupby("player_id").cumcount() % 2
    a = aggregate(pm[pm.half == 0]).set_index("player_id")
    b = aggregate(pm[pm.half == 1]).set_index("player_id")
    ids = a.index[a.minutes >= min_half].intersection(b.index[b.minutes >= min_half])
    pos = a.loc[ids, "position"]
    out = {}
    for m in PLAYER_METRICS:
        za, zb = [], []
        for ps in pos.unique():
            ii = pos.index[pos == ps]
            if len(ii) < 5 or ps == "Other":
                continue
            x, y = a.loc[ii, m.key].astype(float), b.loc[ii, m.key].astype(float)
            if x.std() and y.std():
                za += list((x - x.mean()) / x.std())
                zb += list((y - y.mean()) / y.std())
        za, zb = np.asarray(za), np.asarray(zb)
        ok = np.isfinite(za) & np.isfinite(zb)
        r = float(np.corrcoef(za[ok], zb[ok])[0, 1]) if ok.sum() >= 10 else np.nan
        full = 2 * r / (1 + r) if np.isfinite(r) and r > -1 else np.nan
        out[m.key] = float(np.clip(full, RELIABILITY_FLOOR, 1.0)) if np.isfinite(full) else 1.0
    return out


def role_weights(role: str, reliability: dict[str, float] | None = None) -> dict[str, float]:
    """The role's weights times each metric's reliability (the plain weights when none is given)."""
    return {k: w * ((reliability or {}).get(k, 1.0)) for k, w in ALL_ROLES[role].items()}


def role_scores_all(pct: pd.DataFrame, reliability: dict[str, float] | None = None) -> pd.DataFrame:
    """Every role of every position (labelled 'Role (POS)') for every player in `pct`, with ranks within `pct`:
    the mean of his percentiles on the role's metrics, weighted by role weight x reliability."""
    cols = {}
    for role in ALL_ROLES:
        w = pd.Series(role_weights(role, reliability), dtype=float)
        cols[role] = (pct[list(w.index)] * w).sum(axis=1, min_count=1) / w.sum()
        cols[role + "_rank"] = cols[role].rank(ascending=False, method="min")
    return pd.concat([pct[["player_id", "short_name"]], pd.DataFrame(cols, index=pct.index)], axis=1)


def role_category(role: str) -> str:
    """The metric group carrying most of a role's weight (for colouring)."""
    w = ALL_ROLES[role]
    by: dict[str, float] = {}
    for k, v in w.items():
        by[METRIC[k].group] = by.get(METRIC[k].group, 0) + v
    return max(by, key=by.get)


def role_scores(pct: pd.DataFrame, role_group: str) -> pd.DataFrame:
    """Weighted mean percentile for each role of the group, for every player in `pct`, with ranks."""
    roles = ROLES.get(role_group, {})
    out = pct[["player_id", "short_name"]].copy()
    for role, weights in roles.items():
        w = pd.Series(weights, dtype=float)
        out[role] = (pct[list(w.index)] * w).sum(axis=1, min_count=1) / w.sum()
    for role in roles:
        out[role + "_rank"] = out[role].rank(ascending=False, method="min")
    return out


def similar(table: pd.DataFrame, player_id: int, metrics=None, n: int = 5) -> pd.DataFrame:
    """Most similar players in `table` by cosine similarity of z-scored per-90 metrics, scaled 0-100."""
    metrics = metrics or [m for m in PLAYER_METRICS if m.kind != "max"]
    keys = [m.key for m in metrics]
    X = table[keys].astype(float)
    X = (X - X.mean()) / X.std(ddof=0).replace(0, np.nan)
    X = X.fillna(0).to_numpy()
    idx = table.index.get_indexer([table.index[table.player_id == player_id][0]])[0]
    a = X[idx]
    norms = np.linalg.norm(X, axis=1) * (np.linalg.norm(a) or 1)
    sim = (X @ a) / np.where(norms == 0, 1, norms)
    out = table[["player_id", "short_name", "team_id", "roles", "minutes"]].copy()
    out["similarity"] = 50 * (sim + 1)
    return out[out.player_id != player_id].sort_values("similarity", ascending=False).head(n)


# -- teams ------------------------------------------------------------------------------------------------------------
def teams(db) -> pd.DataFrame:
    """One row per team: per-match means of every team metric, with 90% t intervals (NaN with one match)."""
    tm = team_match(db)
    rows = []
    for tid, g in tm.groupby("team_id"):
        row = {"team_id": int(tid), "team": g.team.iloc[0], "matches": len(g),
               "record": f"{(g.result == 'W').sum()}W {(g.result == 'D').sum()}D {(g.result == 'L').sum()}L"}
        for key, *_ in TEAM_METRICS:
            v = g[key].astype(float).dropna().to_numpy()
            row[key] = float(v.mean()) if len(v) else np.nan
            if len(v) >= 2:
                half = sps.t.ppf(1 - (1 - CI) / 2, len(v) - 1) * v.std(ddof=1) / math.sqrt(len(v))
                row[key + "_lo"], row[key + "_hi"] = row[key] - half, row[key] + half
            else:
                row[key + "_lo"] = row[key + "_hi"] = np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def team_ranks(t: pd.DataFrame) -> pd.DataFrame:
    """Rank of each team on each metric (1 = best), and whether its interval overlaps the league median."""
    out = t[["team_id", "team", "matches"]].copy()
    for key, _, better, _ in TEAM_METRICS:
        out[key + "_rank"] = t[key].rank(ascending=better < 0, method="min")
        med = t[key].median()
        out[key + "_noisy"] = t[key + "_lo"].isna() | ((t[key + "_lo"] <= med) & (t[key + "_hi"] >= med))
    return out


# -- positions from tracking (football/positions.py, after Hadi Sotudeh's position maps) ---------------------------
POSITION_SOURCES = ["SkillCorner label", "Tracking"]


def with_tracking(table: pd.DataFrame, per_player: pd.DataFrame, per_match: pd.DataFrame) -> pd.DataFrame:
    """Adds the tracking-based roles: `trk_role` (whole matches), `trk_role_in`, `trk_role_out`, `trk_confidence`,
    `trk_position` (POSITION_OF of trk_role) and `trk_roles` (minutes by role, each match's role from tracking).

    `per_player`: `positions.player_assignments`; `per_match`: `positions.assigned(db)[0]` (has `minutes`)."""
    out = table.copy()
    pa = per_player.set_index(["player_id", "state"])
    for col, st in (("trk_role", "all"), ("trk_role_in", "in"), ("trk_role_out", "out")):
        out[col] = [pa.best.get((p, st)) if (p, st) in pa.index else None for p in out.player_id]
    out["trk_confidence"] = [pa.confidence.get((p, "all"), "") if (p, "all") in pa.index else ""
                             for p in out.player_id]
    out["trk_position"] = out.trk_role.map(POSITION_OF).fillna("Other")
    pm = per_match[(per_match.state == "all") & per_match.best.notna()]
    mins = pm.groupby(["player_id", "best"]).minutes.sum()
    out["trk_roles"] = [", ".join(mins.loc[p].sort_values(ascending=False).index) if p in mins.index else ""
                        for p in out.player_id]
    return out


def use_positions(table: pd.DataFrame, source: str) -> pd.DataFrame:
    """The player table with `position` and `main_role` taken from `source` ('SkillCorner label' or 'Tracking'): every
    comparison group and role list then follows it. Players without a tracking role keep the label's."""
    if source != "Tracking" or "trk_role" not in table:
        return table
    t = table.copy()
    has = t.trk_role.notna()
    t.loc[has, "main_role"] = t.loc[has, "trk_role"]
    t.loc[has, "position"] = t.loc[has, "trk_position"]
    return t


def tracked_minutes_by_role(per_match: pd.DataFrame, player_id: int) -> dict[str, float]:
    """Minutes per tracking-assigned role (one per match) for `positions_played`."""
    pm = per_match[(per_match.state == "all") & (per_match.player_id == player_id) & per_match.best.notna()]
    return pm.groupby("best").minutes.sum().to_dict()


# -- time without the ball by SkillCorner phase (Ben, 16 Nov: counter-press or regroup?) ----------------------------
OUT_PHASES = ["high_block", "medium_block", "low_block", "defending_transition", "defending_quick_break",
              "defending_direct", "defending_set_play", "chaotic"]


def team_block_shares(db) -> pd.DataFrame:
    """Per team: the share of its out-of-possession time (frames inside a SkillCorner phase where the other team has
    the ball) in each defending phase, %, plus the frames. High block and defending transition together are the
    pressing end; medium and low block the regrouping end."""
    return _cached(db, "block_shares", lambda: _team_block_shares(db))


def _team_block_shares(db) -> pd.DataFrame:
    d = db.df("""
        WITH f AS (SELECT match_id, phase_team_in_possession_id AS pt, phase_out_of_possession AS ph
                   FROM frames WHERE phase_out_of_possession IS NOT NULL),
             t AS (SELECT match_id, home_team_id AS team_id FROM matches
                   UNION ALL SELECT match_id, away_team_id FROM matches)
        SELECT t.team_id, f.ph, count(*) AS n FROM f JOIN t ON t.match_id = f.match_id AND t.team_id <> f.pt
        GROUP BY 1, 2""")
    w = d.pivot_table(index="team_id", columns="ph", values="n", fill_value=0).reindex(columns=OUT_PHASES,
                                                                                         fill_value=0)
    out = (w.div(w.sum(axis=1), axis=0) * 100)
    out["frames"] = w.sum(axis=1)
    return out.reset_index()

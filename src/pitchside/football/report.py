"""Match report: the numbers and pitch layers for one match, as plain tables (no Streamlit, no drawing).

Every function takes a `Database` (anything with `.df(sql)`) and a match id. Coordinates are returned in each team's
**attacking frame**: metres from the centre spot, the team attacking towards +x (its opponent's goal at
x = +pitch_length/2), the pitch rotated 180 degrees for periods where it attacks the other way.

Needs SkillCorner's dynamic events (player possessions, passing options, off-ball runs, on-ball engagements) and their
columns; `supported(db)` says whether a source has them. Tracking supplies possession share, field tilt, distance,
and the average positions of the pass network.

Definitions are written next to each number (`summary()` returns them) so the page and the figure say what was
counted. Known gaps:
- SkillCorner's open data has no xG: shots are counted from possessions that end in a shot, unweighted.
- Goals come from the running score on every event, not from the goal-interruption labels: the labels matched the
  official score in 16 of 20 Cup matches, the running score in 19 (13 Nov 2026; match 1899585's events stop before
  its last goal). `goal_check()` reports both. Two Cup goals have no possession ending in a goal interruption (shown
  without a scorer) and one came from a pass (on the timeline, not the shot map).
- Pass events exist only where a player possession was recorded, so some passes are missing.
- Tracking averages include SkillCorner's estimated positions; the seen share is reported with them.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass

import numpy as np
import pandas as pd

VERSION = "5"              # bump when a definition or the figure changes, so cached reports are redrawn
BOX_DEPTH = 16.5
BOX_HALF_WIDTH = 20.16
HIGH_REGAIN_M = 40.0      # a regain within this distance of the opponent's goal line
HSR_MS = 5.5               # high-speed running threshold, m/s (19.8 km/h)
PPDA_SHARE = 0.6           # opponent passes in their own 60% of the pitch
REGAIN_STARTS = ("recovery", "pass_interception", "throw_in_interception", "free_kick_interception",
                 "goal_kick_interception", "corner_interception")
REQUIRED_EVENT_COLUMNS = {"end_type", "pass_outcome", "player_targeted_id", "player_targeted_x_reception",
                          "player_targeted_xthreat", "game_interruption_after", "start_type", "x_start", "x_end",
                          "first_line_break", "last_line_break", "minute_start"}


def _copy(out):
    if isinstance(out, pd.DataFrame):
        return out.copy()
    if isinstance(out, tuple):
        return tuple(_copy(o) for o in out)
    if isinstance(out, dict):
        return {k: _copy(v) for k, v in out.items()}
    return out


def _memo(fn):
    """Remember results per (database, match, ...): one figure asks for the same passes, goals and match info many
    times. Keyed by the Database object, which is per data fingerprint, so re-cleaned data never reuses them. Callers
    get copies, so filtering or adding columns can't change the remembered table."""
    cached = functools.lru_cache(maxsize=256)(fn)

    @functools.wraps(fn)
    def wrap(*args, **kwargs):
        return _copy(cached(*args, **kwargs))
    wrap.cache_clear = cached.cache_clear
    return wrap


def disk(db, name: str, build) -> pd.DataFrame:
    """A derived table kept on disk under the source's cache (`.cache/<source>/<fingerprint>/<name>.parquet`), built
    once by `build()`: in-process memos are lost on every server restart, so the first visit to a match after one
    recomputed everything (18 Nov: Playback 2.5-5.4 s, Timeline 3.6-8.8 s cold). `name` must carry a version that is
    bumped whenever the code behind `build` changes what it returns; the fingerprint covers the data."""
    path = db.source.cache.build(name, lambda tmp: build().to_parquet(tmp, index=False))
    return pd.read_parquet(path)


def supported(db) -> bool:
    if not db.has_view("events"):
        return False
    cols = set(db.columns("events").column_name)
    return REQUIRED_EVENT_COLUMNS <= cols


@dataclass
class MatchInfo:
    match_id: int
    label: str
    date: pd.Timestamp
    home_id: int
    away_id: int
    home: str
    away: str
    home_score: int | None
    away_score: int | None
    length: float
    width: float
    fps: int

    def name(self, team_id: int) -> str:
        return self.home if team_id == self.home_id else self.away

    def other(self, team_id: int) -> int:
        return self.away_id if team_id == self.home_id else self.home_id


@_memo
def info(db, mid: int) -> MatchInfo:
    r = db.df(f"SELECT * FROM matches WHERE match_id = {int(mid)}").iloc[0]
    score = lambda v: None if pd.isna(v) else int(v)  # noqa: E731
    return MatchInfo(int(mid), r.label, r.date, int(r.home_team_id), int(r.away_team_id), r.home_team, r.away_team,
                     score(r.home_score), score(r.away_score), float(r.pitch_length), float(r.pitch_width), int(r.fps))


def _dirs(mid: int) -> str:
    """CTE `dirs(team_id, period, d)`: d = +1 when the team attacks towards +x in that period, else -1."""
    side = "CASE {c} WHEN 'left_to_right' THEN 1 WHEN 'right_to_left' THEN -1 END"
    return f"""dirs AS (
        SELECT home_team_id AS team_id, 1 AS period, {side.format(c='home_side_1')} AS d FROM matches WHERE match_id = {mid}
        UNION ALL SELECT home_team_id, 2, {side.format(c='home_side_2')} FROM matches WHERE match_id = {mid}
        UNION ALL SELECT away_team_id, 1, -{side.format(c='home_side_1')} FROM matches WHERE match_id = {mid}
        UNION ALL SELECT away_team_id, 2, -{side.format(c='home_side_2')} FROM matches WHERE match_id = {mid})"""


# -- event tables ---------------------------------------------------------------------------------------------------
@_memo
def passes(db, mid: int) -> pd.DataFrame:
    """Every pass (a player possession ending in a pass), in the passer's attacking frame.

    Origin: where the possession ended. Destination: the reception point for completed passes, else the targeted
    player's position at the moment of the pass. SkillCorner's raw event coordinates are already in the attacking
    frame (tested against tracking)."""
    m = info(db, mid)
    half = m.length / 2
    df = db.df(f"""
        SELECT event_id, period, minute_start AS minute, frame_end AS frame, team_id, player_id,
               player_targeted_id::BIGINT AS target_id, pass_outcome AS outcome,
               x_end AS x0, y_end AS y0,
               coalesce(player_targeted_x_reception, player_targeted_x_pass) AS x1,
               coalesce(player_targeted_y_reception, player_targeted_y_pass) AS y1,
               player_targeted_xthreat AS xthreat, coalesce(first_line_break, false) AS first_line_break,
               coalesce(second_last_line_break, false) AS second_last_line_break,
               coalesce(last_line_break, false) AS last_line_break
        FROM events WHERE match_id = {int(mid)} AND type = 'player_possession' AND end_type = 'pass'
        ORDER BY frame_end""")
    third = half - m.length / 3
    in_box = lambda x, y: (x >= half - BOX_DEPTH) & (y.abs() <= BOX_HALF_WIDTH)  # noqa: E731
    df["complete"] = df.outcome.eq("successful")
    df["into_final_third"] = (df.x0 < third) & (df.x1 >= third)
    df["in_final_third"] = df.x0 >= third
    df["into_box"] = ~in_box(df.x0, df.y0) & in_box(df.x1, df.y1)
    df["cross"] = df.into_box & (df.y0.abs() > BOX_HALF_WIDTH) & (df.x0 >= third)
    return df


@_memo
def shots(db, mid: int) -> pd.DataFrame:
    """Possessions ending in a shot, at the shooter's last position, with `goal` set where `goals()` credits it."""
    df = db.df(f"""
        SELECT e.event_id, e.period, e.minute_start AS minute, e.frame_end AS frame, e.team_id, e.player_id,
               l.short_name AS player, e.x_end AS x, e.y_end AS y, e.game_interruption_after AS after
        FROM events e LEFT JOIN lineups l ON l.match_id = e.match_id AND l.player_id = e.player_id
        WHERE e.match_id = {int(mid)} AND e.type = 'player_possession' AND e.end_type = 'shot'
        ORDER BY e.frame_end""")
    g = goals(db, mid)
    df["goal"] = df.event_id.isin(g.event_id[~g.own_goal])
    return df


@_memo
def carries(db, mid: int) -> pd.DataFrame:
    """Possessions SkillCorner marks as carries, start to end, in the carrier's attacking frame (raw event
    coordinates are already in it), with whether they entered the final third or the box."""
    m = info(db, mid)
    half = m.length / 2
    third = half - m.length / 3
    df = db.df(f"""
        SELECT event_id, period, minute_start AS minute, frame_start AS frame, team_id, player_id,
               x_start AS x0, y_start AS y0, x_end AS x1, y_end AS y1
        FROM events WHERE match_id = {int(mid)} AND type = 'player_possession' AND coalesce(carry, false)
          AND x_start IS NOT NULL AND x_end IS NOT NULL
        ORDER BY frame_start""")
    in_box = lambda x, y: (x >= half - BOX_DEPTH) & (y.abs() <= BOX_HALF_WIDTH)  # noqa: E731
    df["into_final_third"] = (df.x0 < third) & (df.x1 >= third)
    df["into_box"] = ~in_box(df.x0, df.y0) & in_box(df.x1, df.y1)
    return df


@_memo
def goals(db, mid: int) -> pd.DataFrame:
    """Goals found in the events, from the running score every event carries (`team_score`, `opponent_team_score`).

    Each rise in a team's score is one goal. It's credited to the last player possession before the rise that ended
    with a goal interruption: by that possession's player when the possession was the scoring team's, an own goal when
    it was the other team's, and "unknown" when no such possession exists. The goal-interruption labels alone aren't
    used to pick the team: one Cup goal (match 2016236, 19') is labelled `goal_against` on the scorer's own shot.
    Goals after the last event (one Cup match) aren't found; `goal_check()` compares with the official score."""
    m = info(db, mid)
    ev = db.df(f"""
        SELECT e.event_id, e.type, e.frame_start, e.frame_end, e.minute_start AS minute, e.period, e.team_id,
               e.player_id, l.short_name AS player, e.end_type, e.game_interruption_after AS after,
               CASE WHEN e.team_id = {m.home_id} THEN e.team_score ELSE e.opponent_team_score END AS hs,
               CASE WHEN e.team_id = {m.home_id} THEN e.opponent_team_score ELSE e.team_score END AS aws
        FROM events e LEFT JOIN lineups l ON l.match_id = e.match_id AND l.player_id = e.player_id
        WHERE e.match_id = {int(mid)} AND e.team_score IS NOT NULL
        ORDER BY e.frame_start, e.event_id""")
    cols = ["minute", "period", "frame", "team_id", "player", "player_id", "event_id", "own_goal", "credited"]
    if ev.empty:
        return pd.DataFrame(columns=cols)
    ev[["hs", "aws"]] = ev[["hs", "aws"]].cummax()  # a score never goes down
    marks = ev[(ev.type == "player_possession") & ev.after.isin(["goal_for", "goal_against"])]
    changed = (ev.hs.diff().fillna(ev.hs) != 0) | (ev.aws.diff().fillna(ev.aws) != 0)
    rows, prev_h, prev_a, prev_frame = [], 0, 0, -1
    for _, r in ev[changed].iterrows():  # only the rows where the score moves
        for team, n in ((m.home_id, int(r.hs) - prev_h), (m.away_id, int(r.aws) - prev_a)):
            for _ in range(max(n, 0)):
                cand = marks[(marks.frame_end <= r.frame_start) & (marks.frame_end > prev_frame)]
                if len(cand):
                    c = cand.iloc[-1]
                    marks = marks.drop(c.name)
                    own = int(c.team_id) != team
                    rows.append({"minute": int(c.minute), "period": int(c.period), "frame": int(c.frame_end),
                                 "team_id": team, "player": None if own else c.player,
                                 "player_id": None if own else c.player_id, "event_id": c.event_id,
                                 "own_goal": own, "credited": True})
                else:
                    rows.append({"minute": int(r.minute), "period": int(r.period), "frame": int(r.frame_start),
                                 "team_id": team, "player": None, "player_id": None, "event_id": None,
                                 "own_goal": False, "credited": False})
        if int(r.hs) != prev_h or int(r.aws) != prev_a:
            prev_frame = int(r.frame_start)
        prev_h, prev_a = int(r.hs), int(r.aws)
    return pd.DataFrame(rows, columns=cols)


def goal_check(db, mid: int) -> dict:
    m = info(db, mid)
    g = goals(db, mid)
    found = {m.home_id: int((g.team_id == m.home_id).sum()), m.away_id: int((g.team_id == m.away_id).sum())}
    official = {m.home_id: m.home_score, m.away_id: m.away_score}
    return {"found": found, "official": official, "match": found == official}


@_memo
def engagements(db, mid: int) -> pd.DataFrame:
    """On-ball engagements (pressure, pressing, counter-press...) in the engaging team's attacking frame, with an
    outcome group: regain (direct or indirect), disruption, foul, or none."""
    return db.df(f"""
        WITH {_dirs(int(mid))}
        SELECT e.event_id, e.period, e.minute_start AS minute, e.team_id, e.player_id, e.subtype,
               e.start_x * d.d AS x, e.start_y * d.d AS y,
               CASE WHEN e.end_type LIKE '%regain' THEN 'regain' WHEN e.end_type LIKE '%disruption' THEN 'disruption'
                    WHEN e.end_type = 'foul_committed' THEN 'foul' ELSE 'none' END AS outcome
        FROM events e JOIN dirs d ON d.team_id = e.team_id AND d.period = e.period
        WHERE e.match_id = {int(mid)} AND e.type = 'on_ball_engagement'""")


@_memo
def regains(db, mid: int) -> pd.DataFrame:
    """Possessions won from open play (recoveries and interceptions), where they started, attacking frame."""
    starts = ", ".join(f"'{s}'" for s in REGAIN_STARTS)
    return db.df(f"""
        SELECT event_id, period, minute_start AS minute, team_id, player_id, start_type, x_start AS x, y_start AS y
        FROM events WHERE match_id = {int(mid)} AND type = 'player_possession' AND start_type IN ({starts})""")


# -- tracking -------------------------------------------------------------------------------------------------------
@_memo
def possession(db, mid: int) -> pd.DataFrame:
    """Per team: frames in possession, and those with the ball in the opponent's final third (field tilt)."""
    m = info(db, mid)
    third = m.length / 2 - m.length / 3
    return db.df(f"""
        WITH {_dirs(int(mid))}
        SELECT f.possession_team_id AS team_id, count(*) AS frames,
               count(*) FILTER (WHERE f.ball_x * d.d >= {third}) AS frames_final_third
        FROM frames f JOIN dirs d ON d.team_id = f.possession_team_id AND d.period = f.period
        WHERE f.match_id = {int(mid)} AND f.possession_team_id IS NOT NULL
        GROUP BY 1""")


@_memo
def physical(db, mid: int) -> pd.DataFrame:
    """Per team: distance covered and high-speed running (km), from the cleaned speed (m/s, one row per player per
    frame), and the share of those rows where the player was seen rather than estimated."""
    m = info(db, mid)
    return db.df(f"""
        SELECT team_id, sum(speed) / {m.fps} / 1000 AS distance_km,
               sum(speed) FILTER (WHERE speed > {HSR_MS}) / {m.fps} / 1000 AS hsr_km,
               avg(detected::INT) AS seen_share
        FROM positions WHERE match_id = {int(mid)} AND team_id IS NOT NULL AND speed IS NOT NULL
        GROUP BY 1""")


def network_window(db, mid: int, team_id: int) -> tuple[int, int, list[int]]:
    """The team's longest spell with an unchanged eleven (between kick-off, substitutions, players leaving and the
    end), and the players on the pitch for all of it. Usually kick-off to the first substitution; an early injury
    change moves it later, so the network isn't drawn from a few minutes."""
    lu = db.df(f"""SELECT player_id, start_frame, end_frame FROM lineups
                   WHERE match_id = {int(mid)} AND team_id = {int(team_id)} AND start_frame IS NOT NULL""")
    first = int(lu.start_frame.min())
    last = int(db.df(f"SELECT max(frame) AS f FROM frames WHERE match_id = {int(mid)}").f.iloc[0])
    cuts = {first, last} | {int(f) for f in lu.start_frame if f > first} | \
        {int(f) + 1 for f in lu.end_frame.dropna() if f < last - 1}
    cuts = sorted(c for c in cuts if first <= c <= last)
    a, b = max(zip(cuts, cuts[1:]), key=lambda ab: ab[1] - ab[0])
    on = lu[(lu.start_frame <= a) & (lu.end_frame.fillna(last) >= b - 1)]
    return a, b, [int(p) for p in on.player_id]


def _minute(db, mid: int, frame: int) -> float:
    r = db.df(f"""SELECT period, period_time_s FROM frames WHERE match_id = {int(mid)} AND frame >= {int(frame)}
                  ORDER BY frame LIMIT 1""")
    if r.empty:
        r = db.df(f"SELECT period, period_time_s FROM frames WHERE match_id = {int(mid)} ORDER BY frame DESC LIMIT 1")
    return float(r.period_time_s.iloc[0]) / 60 + 45 * (int(r.period.iloc[0]) - 1)


@_memo
def pass_network(db, mid: int, team_id: int) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Nodes: each player's average position while the team had the ball (tracking, smoothed, attacking frame),
    touches = possessions; edges: completed passes between them; all within `network_window()`."""
    start, end, starters = network_window(db, mid, team_id)
    ids = ", ".join(map(str, starters))
    nodes = db.df(f"""
        WITH {_dirs(int(mid))}
        SELECT p.player_id, avg(p.x_s * d.d) AS x, avg(p.y_s * d.d) AS y, avg(p.detected::INT) AS seen_share
        FROM positions p
        JOIN frames f ON f.match_id = p.match_id AND f.frame = p.frame
        JOIN dirs d ON d.team_id = p.team_id AND d.period = p.period
        WHERE p.match_id = {int(mid)} AND p.team_id = {int(team_id)} AND f.possession_team_id = {int(team_id)}
          AND p.frame BETWEEN {start} AND {end} AND p.player_id IN ({ids})
        GROUP BY 1""")
    touches = db.df(f"""SELECT player_id, count(*) AS touches FROM events
        WHERE match_id = {int(mid)} AND type = 'player_possession' AND frame_start BETWEEN {start} AND {end}
          AND player_id IN ({ids}) GROUP BY 1""")
    names = db.df(f"""SELECT player_id, short_name, number, role_acronym FROM lineups
                      WHERE match_id = {int(mid)} AND player_id IN ({ids})""")
    nodes = nodes.merge(names, on="player_id").merge(touches, on="player_id", how="left").fillna({"touches": 0})
    p = passes(db, mid)
    p = p[(p.team_id == team_id) & p.complete & p.frame.between(start, end) & p.player_id.isin(starters)
          & p.target_id.isin(starters)]
    edges = p.groupby(["player_id", "target_id"]).size().rename("n").reset_index()
    meta = {"start": start, "end": end, "from_min": _minute(db, mid, start), "to_min": _minute(db, mid, end),
            "passes": int(len(p))}
    return nodes, edges, meta


# -- summary --------------------------------------------------------------------------------------------------------
@_memo
def summary(db, mid: int) -> pd.DataFrame:
    """The summary table: one row per measure, home and away values, and the definition used."""
    m = info(db, mid)
    teams = [m.home_id, m.away_id]
    rows: list[tuple[str, dict, str]] = []

    def add(name, f, definition):
        rows.append((name, {t: f(t) for t in teams}, definition))

    pos = possession(db, mid).set_index("team_id")
    total = pos.frames.sum()
    tilt_total = pos.frames_final_third.sum()
    add("Possession %", lambda t: 100 * pos.frames.get(t, 0) / total if total else np.nan,
        "Share of tracking frames with a team in possession (SkillCorner's possession flag; dead ball and contested "
        "frames excluded).")
    add("Field tilt %", lambda t: 100 * pos.frames_final_third.get(t, 0) / tilt_total if tilt_total else np.nan,
        "Share of both teams' possession time spent with the ball in the opponent's final third.")
    p = passes(db, mid)
    add("Passes completed", lambda t: int(p[(p.team_id == t) & p.complete].shape[0]),
        "Possessions ending in a pass that was received.")
    add("Pass completion %", lambda t: 100 * p[p.team_id == t].complete.mean(),
        "Completed passes / all passes (offside passes count as incomplete).")
    add("Passes into final third", lambda t: f"{int(p[(p.team_id == t) & p.into_final_third & p.complete].shape[0])}"
        f" / {int(p[(p.team_id == t) & p.into_final_third].shape[0])}",
        "Completed / attempted: from outside the opponent's final third to inside it.")
    add("Passes into the box", lambda t: f"{int(p[(p.team_id == t) & p.into_box & p.complete].shape[0])}"
        f" / {int(p[(p.team_id == t) & p.into_box].shape[0])}",
        "Completed / attempted: from outside the penalty area to inside it.")
    add("Crosses", lambda t: f"{int(p[(p.team_id == t) & p.cross & p.complete].shape[0])}"
        f" / {int(p[(p.team_id == t) & p.cross].shape[0])}",
        "Completed / attempted: passes into the box from wider than the box, in the final third.")
    for col, label in (("first_line_break", "first"), ("second_last_line_break", "second-last"),
                       ("last_line_break", "last")):
        add(f"Line breaks: {label} line", lambda t, c=col: int(p[(p.team_id == t) & p.complete & p[c]].shape[0]),
            f"Completed passes that broke the opponent's {label} line (SkillCorner's line-break flags).")
    add("xThreat of completed passes", lambda t: p[(p.team_id == t) & p.complete].xthreat.sum(),
        "Sum of SkillCorner's xThreat for the targeted option of each completed pass (its value of the pass, not "
        "xG).")
    runs = db.df(f"""SELECT team_id, count(*) AS made, sum(targeted::INT) AS targeted, sum(received::INT) AS received
                     FROM events WHERE match_id = {int(mid)} AND type = 'off_ball_run' AND subtype = 'behind'
                     GROUP BY 1""").set_index("team_id")
    add("Runs in behind (made / targeted / received)",
        lambda t: " / ".join(str(int(runs.loc[t, c])) if t in runs.index else "0" for c in ("made", "targeted",
                                                                                              "received")),
        "SkillCorner off-ball runs of subtype 'behind'; targeted = a pass was aimed at the runner.")
    s = shots(db, mid)
    add("Shots", lambda t: int((s.team_id == t).sum()), "Possessions ending in a shot. No xG in this data.")
    g = goals(db, mid)
    add("Goals (events)", lambda t: int((g.team_id == t).sum()),
        "Rises in the running score the events carry, each credited to the possession that ended in the goal "
        "(own goal if it was the other team's). Compare with the official score.")
    add("Goals (official)", lambda t: m.home_score if t == m.home_id else m.away_score, "From match.json.")
    r = regains(db, mid)
    half = m.length / 2
    add("Regains", lambda t: int((r.team_id == t).sum()), "Possessions won by a recovery or an interception.")
    add(f"High regains (within {HIGH_REGAIN_M:.0f} m of goal)",
        lambda t: int(((r.team_id == t) & (r.x >= half - HIGH_REGAIN_M)).sum()),
        f"Regains starting within {HIGH_REGAIN_M:.0f} m of the opponent's goal line.")
    e = engagements(db, mid)
    add("Counter-press regains", lambda t: int(((e.team_id == t) & (e.subtype == "counter_press")
                                                & (e.outcome == "regain")).sum()),
        "Counter-press engagements (within seconds of losing the ball) ending in a direct or indirect regain.")
    own60 = -half + PPDA_SHARE * m.length  # opponent's own 60%, in the opponent's attacking frame

    def ppda(t):
        opp_passes = int(((p.team_id == m.other(t)) & (p.x0 < own60)).sum())
        eng = int(((e.team_id == t) & (e.x > -own60)).sum())
        return opp_passes / eng if eng else np.nan
    add("PPDA (engagements)", ppda,
        "Opponent passes in their own 60% of the pitch per on-ball engagement there. SkillCorner engagements "
        "include pressure without a tackle, so values run lower than event-data PPDA. Lower = more intense press.")
    ints = db.df(f"""SELECT team_id, game_interruption_after AS k, count(*) AS n FROM events
                     WHERE match_id = {int(mid)} AND type = 'player_possession'
                       AND game_interruption_after IN ('corner_for', 'corner_against', 'free_kick_for',
                                                       'free_kick_against')
                     GROUP BY 1, 2""")

    def won(t, kind):
        mine = ints[(ints.team_id == t) & (ints.k == f"{kind}_for")].n.sum()
        theirs = ints[(ints.team_id == m.other(t)) & (ints.k == f"{kind}_against")].n.sum()
        return int(mine + theirs)
    add("Corners won", lambda t: won(t, "corner"), "Corner interruptions after a possession, credited to the team "
        "awarded the corner.")
    add("Free kicks won", lambda t: won(t, "free_kick"), "Free-kick interruptions after a possession, credited to "
        "the team awarded it (fouls and offsides).")
    ph = physical(db, mid).set_index("team_id")
    add("Distance covered (km)", lambda t: ph.distance_km.get(t, np.nan),
        "All players, from tracking speed. Includes estimated positions (seen share below).")
    add(f"High-speed running (km, > {HSR_MS * 3.6:.1f} km/h)", lambda t: ph.hsr_km.get(t, np.nan),
        "Distance at over 5.5 m/s.")
    add("Tracking seen share %", lambda t: 100 * ph.seen_share.get(t, np.nan),
        "Share of player rows seen by the broadcast camera rather than estimated; tracking measures above rest on "
        "it.")
    return pd.DataFrame([{"measure": n, "home": v[m.home_id], "away": v[m.away_id], "definition": d}
                         for n, v, d in rows])


@_memo
def timeline(db, mid: int, window: int = 5) -> pd.DataFrame:
    """xThreat of completed passes per minute per team, and its rolling `window`-minute sum."""
    m = info(db, mid)
    p = passes(db, mid)
    p = p[p.complete]
    top = int(max(90, p.minute.max() + 1 if len(p) else 90))
    idx = pd.MultiIndex.from_product([[m.home_id, m.away_id], range(top + 1)], names=["team_id", "minute"])
    per = p.groupby(["team_id", "minute"]).xthreat.sum().reindex(idx, fill_value=0.0).reset_index()
    per["rolling"] = per.groupby("team_id").xthreat.transform(lambda s: s.rolling(window, min_periods=1).sum())
    return per


# -- shape and players ----------------------------------------------------------------------------------------------
_DIR = ("CASE WHEN ({t} = m.home_team_id) = ((CASE {p} WHEN 1 THEN m.home_side_1 ELSE m.home_side_2 END) "
        "= 'left_to_right') THEN 1 ELSE -1 END")


@_memo
def average_shape(db, mid: int, team_id: int) -> pd.DataFrame:
    """Each player's average position with the team in possession ('in') and out of it ('out'), over the same
    unchanged-XI spell as the pass network, in the team's attacking frame."""
    start, end, players_on = network_window(db, mid, team_id)
    ids = ", ".join(map(str, players_on))
    df = db.df(f"""
        WITH {_dirs(int(mid))}
        SELECT p.player_id, CASE WHEN f.possession_team_id = {int(team_id)} THEN 'in' ELSE 'out' END AS state,
               avg(p.x_s * d.d) AS x, avg(p.y_s * d.d) AS y, stddev_samp(p.x_s * d.d) AS sd_x,
               stddev_samp(p.y_s * d.d) AS sd_y, avg(p.detected::INT) AS seen_share, count(*) AS frames
        FROM positions p
        JOIN frames f ON f.match_id = p.match_id AND f.frame = p.frame
        JOIN dirs d ON d.team_id = p.team_id AND d.period = p.period
        WHERE p.match_id = {int(mid)} AND p.team_id = {int(team_id)} AND f.possession_team_id IS NOT NULL
          AND p.frame BETWEEN {start} AND {end} AND p.player_id IN ({ids})
        GROUP BY 1, 2""")
    names = db.df(f"""SELECT player_id, short_name, number, role_acronym FROM lineups
                      WHERE match_id = {int(mid)} AND player_id IN ({ids})""")
    out = df.merge(names, on="player_id")
    out.attrs.update(from_min=_minute(db, mid, start), to_min=_minute(db, mid, end))
    return out


def _match_filter(mids) -> str:
    return "" if mids is None else f"AND p.match_id IN ({', '.join(str(int(m)) for m in mids) or 'NULL'})"


@_memo
def player_positions(db, player_id: int, mids: tuple | None = None, step: int = 5) -> pd.DataFrame:
    """A player's tracking positions (every `step`-th frame) in his team's attacking frame, with whether his team had
    the ball. `mids`: a tuple of match ids, or None for all his matches."""
    return db.df(f"""
        SELECT p.match_id, p.frame, p.x_s * {_DIR.format(t='p.team_id', p='p.period')} AS x,
               p.y_s * {_DIR.format(t='p.team_id', p='p.period')} AS y, p.detected, p.speed,
               f.possession_team_id = p.team_id AS in_possession, f.possession_team_id IS NULL AS no_possession
        FROM positions p JOIN matches m USING (match_id)
        JOIN frames f ON f.match_id = p.match_id AND f.frame = p.frame
        WHERE p.player_id = {int(player_id)} AND p.frame % {int(step)} = 0 {_match_filter(mids)}""")


@_memo
def player_events(db, player_id: int, mids: tuple | None = None) -> pd.DataFrame:
    """A player's events (possessions, runs, passing options, engagements) in his team's attacking frame: x0/y0 the
    start, x1/y1 the end (a pass's reception or target point for possessions ending in a pass)."""
    d = _DIR.format(t="p.team_id", p="p.period")
    return db.df(f"""
        SELECT p.match_id, p.event_id, p.type, p.subtype, p.minute_start AS minute, p.start_type, p.end_type,
               p.pass_outcome, p.carry, p.targeted, p.received, p.dangerous, p.player_targeted_xthreat AS xthreat,
               p.player_targeted_id AS target_id,
               (coalesce(p.first_line_break, false) OR coalesce(p.second_last_line_break, false)
                OR coalesce(p.last_line_break, false)) AS line_break,
               p.start_x * {d} AS x0, p.start_y * {d} AS y0,
               CASE WHEN p.end_type = 'pass' THEN coalesce(p.player_targeted_x_reception, p.player_targeted_x_pass)
                    ELSE p.end_x * {d} END AS x1,
               CASE WHEN p.end_type = 'pass' THEN coalesce(p.player_targeted_y_reception, p.player_targeted_y_pass)
                    ELSE p.end_y * {d} END AS y1,
               p.end_x * {d} AS xe, p.end_y * {d} AS ye
        FROM events p JOIN matches m USING (match_id)
        WHERE p.player_id = {int(player_id)} {_match_filter(mids)}
        ORDER BY p.match_id, p.frame_start""")


@_memo
def threat_leaders(db, mid: int, n: int = 12) -> pd.DataFrame:
    """Players by SkillCorner xThreat of their completed passes in the match."""
    p = passes(db, mid)
    p = p[p.complete]
    g = p.groupby(["team_id", "player_id"]).xthreat.sum().reset_index()
    names = db.df(f"SELECT player_id, short_name FROM lineups WHERE match_id = {int(mid)}")
    return g.merge(names, on="player_id").sort_values("xthreat", ascending=False).head(n)

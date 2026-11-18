"""Tidy frames for the report charts, each with a column contract.

Charts (`app/pitch.py`, `app/report_charts.py`) draw any frame that meets its contract and never query a database,
so another source plugs in by building these frames (from its own events) rather than by touching the charts.
Optional columns switch features on: a shots frame with `xg` sizes markers by xG and gives the flow chart an xG line;
`end_y`/`end_z` would add a goal-mouth view (no source here has them yet).

Coordinates: metres, origin at the centre spot, x along the pitch, **each team attacking towards +x** (the standard
model's attacking frame). Players carry `number` and `player` (short name) so every label reads "#9 Name".

Builders here read the SkillCorner dynamic-events model through `report.py`.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import report as R

# -- contracts ------------------------------------------------------------------------------------------------------
# name: (required columns, optional columns)
CONTRACTS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "shots": (("team_id", "player_id", "number", "player", "minute", "x", "y", "outcome"),
              ("xg", "end_y", "end_z", "body_part", "situation", "match_id")),
    "goals": (("team_id", "minute", "own_goal"), ("player_id", "number", "player")),
    "passes": (("team_id", "player_id", "number", "player", "minute", "x0", "y0", "x1", "y1", "complete"),
               ("target_id", "target_number", "target", "xthreat", "into_final_third", "into_box", "line_break",
                "match_id", "event_id")),
    "carries": (("team_id", "player_id", "number", "player", "minute", "x0", "y0", "x1", "y1"),
                ("into_final_third", "into_box", "match_id", "event_id")),
    "nodes": (("player_id", "number", "player", "x", "y"), ("touches", "made", "received", "role", "seen_share")),
    "links": (("a", "b", "n"), ("n_ab", "n_ba", "xthreat")),
    "shape": (("player_id", "number", "player", "x", "y"), ("sd_x", "sd_y", "role", "minutes", "seen_share")),
    "engagements": (("team_id", "player_id", "number", "player", "minute", "x", "y", "outcome"), ("subtype",)),
    # playback (football/window.py): tracking in the fixed tracking frame, not the attacking frame.
    # event_index: one row per event as a moment to play (frames, arrow `a` [x0, y0, x1, y1] or None, the carry leg
    # before it `c` (same shape, or None), team 0/1 home or
    # away, `types` a tuple of plain types it matches); the finder and its playlist read only this
    "event_index": (("event_id", "period", "start", "end", "f", "f1", "team", "team_name", "player_id", "player",
                     "what", "clock", "label", "types"), ("a", "c", "detail", "xthreat", "match_id")),
    # the match report's Timeline (football/measures.py): bins of match time per team; changes = substitutions
    "timeline": (("team_id", "period", "x", "value", "samples", "seen", "frame", "drawn", "hollow"), ("bin",)),
    "changes": (("team_id", "frame", "x", "text"), ("how", "formation")),
    "window": (("frame", "player_id", "team_id", "x", "y", "seen"), ("unseen_s", "speed")),
    "window_frames": (("frame", "period", "period_time_s", "ball_x", "ball_y", "is_empty"),
                      ("ball_z", "ball_detected", "possession_team_id", "x_top_left", "y_top_left", "x_top_right", "y_top_right",
                       "x_bottom_right", "y_bottom_right", "x_bottom_left", "y_bottom_left")),
}
CAMERA = ("x_top_left", "y_top_left", "x_top_right", "y_top_right", "x_bottom_right", "y_bottom_right",
          "x_bottom_left", "y_bottom_left")

OUTCOMES = {  # shot outcome -> label, in drawing order (goals last, on top)
    "blocked_or_play_on": "Blocked, saved or play on",
    "off_target": "Off target (goal kick)",
    "saved_out": "Saved or deflected out (corner)",
    "goal": "Goal",
}


def check(frame: pd.DataFrame, contract: str) -> pd.DataFrame:
    """Raise if a required column is missing; add missing optional columns as NaN. Returns the frame."""
    required, optional = CONTRACTS[contract]
    missing = [c for c in required if c not in frame.columns]
    if missing:
        raise ValueError(f"{contract} frame is missing {missing}")
    for c in optional:
        if c not in frame.columns:
            frame[c] = np.nan
    return frame


def label(number, player) -> str:
    """'#9 Name', or the name alone when there's no number."""
    name = player if isinstance(player, str) and player else "unknown"
    try:
        return f"#{int(number)} {name}"
    except (TypeError, ValueError):
        return name


# -- tracking windows (any source with the standard tracking model) --------------------------------------------------
@R._memo
def _columns(db, view: str) -> frozenset:
    return frozenset(db.columns(view).column_name)


def window(db, mid: int, f0: int, f1: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Tracking for frames f0..f1 of one match, in the tracking frame (fixed ends; `matches.home_side_<period>` says
    which way each team attacks): one row per player per frame (`window` contract: smoothed `x_s`/`y_s` where the
    source has them, `seen` from `detected`, never from `unseen_s`, which can be NULL for an estimated player) and
    one row per frame (`window_frames`, every frame in the range, including those with no positions).
    Reads only the frame range: positions sorted by frame let DuckDB skip to it (17 Nov: any span up to a half,
    23-35 ms)."""
    pc, fc = _columns(db, "positions"), _columns(db, "frames")
    xy = "x_s AS x, y_s AS y" if {"x_s", "y_s"} <= pc else "x, y"
    opt = [c for c in ("unseen_s", "speed") if c in pc]
    pos = db.df(f"""SELECT frame, player_id, team_id, {xy}, detected::INT AS seen{''.join(', ' + c for c in opt)}
                    FROM positions WHERE match_id = ? AND frame BETWEEN ? AND ? ORDER BY frame, player_id""",
                [int(mid), int(f0), int(f1)])
    fopt = [c for c in CONTRACTS["window_frames"][1] if c in fc]
    fr = db.df(f"""SELECT frame, period, period_time_s, ball_x, ball_y, is_empty{''.join(', ' + c for c in fopt)}
                   FROM frames WHERE match_id = ? AND frame BETWEEN ? AND ? ORDER BY frame""",
               [int(mid), int(f0), int(f1)])
    return check(pos, "window"), check(fr, "window_frames")


# -- builders (SkillCorner model) ------------------------------------------------------------------------------------
@R._memo
def lineup(db, mid: int) -> pd.DataFrame:
    """Everyone in the match day squad: number, short name, SkillCorner role and the minutes they played."""
    m = R.info(db, mid)
    lu = db.df(f"""SELECT player_id, team_id, number, short_name AS player, role, role_acronym, role_group,
                          start_frame, end_frame FROM lineups WHERE match_id = {int(mid)}""")
    last = int(db.df(f"SELECT max(frame) AS f FROM frames WHERE match_id = {int(mid)}").f.iloc[0])
    lu["minutes"] = ((lu.end_frame.fillna(last) - lu.start_frame) / m.fps / 60).where(lu.start_frame.notna(), 0.0)
    lu["label"] = [label(n, p) for n, p in zip(lu.number, lu.player)]
    return lu


def _names(df: pd.DataFrame, lu: pd.DataFrame, id_col: str = "player_id", prefix: str = "") -> pd.DataFrame:
    """Add number and short name for `id_col` (prefixed, e.g. target_number/target)."""
    look = lu[["player_id", "number", "player"]].rename(columns={
        "player_id": id_col, "number": f"{prefix}number", "player": prefix.rstrip("_") or "player"})
    drop = [c for c in look.columns if c != id_col and c in df.columns]
    return df.drop(columns=drop).merge(look, on=id_col, how="left")


@R._memo   # same frames asked for by several charts and on every rerun (caching, 16 Nov)
def shots(db, mid: int) -> pd.DataFrame:
    """Shots with outcome from the restart that followed (the only outcome signal in these events), distance and
    angle to the goal centre. No xG in SkillCorner data: `xg` stays empty."""
    s = R.shots(db, mid).copy()
    s = _names(s, lineup(db, mid))
    s["outcome"] = np.select(
        [s.goal, s.after.eq("goal_kick_against"), s.after.eq("corner_for")],
        ["goal", "off_target", "saved_out"], "blocked_or_play_on")
    m = R.info(db, mid)
    dx, dy = m.length / 2 - s.x, s.y.abs()
    s["distance"] = np.hypot(dx, dy)
    s["match_id"] = mid
    return check(s, "shots")


@R._memo   # same frames asked for by several charts and on every rerun (caching, 16 Nov)
def goals(db, mid: int) -> pd.DataFrame:
    g = R.goals(db, mid).copy()
    lu = lineup(db, mid)
    g["player_id"] = pd.to_numeric(g.player_id, errors="coerce")
    g = g.drop(columns=["player"]).merge(lu[["player_id", "number", "player"]], on="player_id", how="left")
    return check(g, "goals")


@R._memo   # same frames asked for by several charts and on every rerun (caching, 16 Nov)
def passes(db, mid: int) -> pd.DataFrame:
    p = R.passes(db, mid).copy()
    lu = lineup(db, mid)
    p = _names(p, lu)
    p = _names(p, lu, "target_id", "target_")
    p["line_break"] = p.first_line_break | p.second_last_line_break | p.last_line_break
    p["match_id"] = int(mid)       # every event frame says its match, so a chart's "Play this moment" knows it
    return check(p, "passes")


@R._memo   # same frames asked for by several charts and on every rerun (caching, 16 Nov)
def carries(db, mid: int) -> pd.DataFrame:
    c = R.carries(db, mid).copy()
    c["match_id"] = int(mid)
    return check(_names(c, lineup(db, mid)), "carries")


@R._memo   # same frames asked for by several charts and on every rerun (caching, 16 Nov)
def engagements(db, mid: int) -> pd.DataFrame:
    e = R.engagements(db, mid).copy()
    e["match_id"] = int(mid)
    return check(_names(e, lineup(db, mid)), "engagements")


@R._memo   # same frames asked for by several charts and on every rerun (caching, 16 Nov)
def network(db, mid: int, team_id: int) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Nodes (average position in possession, touches, passes made and received) and links (completed passes
    between two players, both directions summed, with each direction kept)."""
    nodes, edges, meta = R.pass_network(db, mid, team_id)
    nodes = nodes.rename(columns={"short_name": "player", "role_acronym": "role"})
    made = edges.groupby("player_id").n.sum()
    rec = edges.groupby("target_id").n.sum()
    nodes["made"] = nodes.player_id.map(made).fillna(0).astype(int)
    nodes["received"] = nodes.player_id.map(rec).fillna(0).astype(int)
    e = edges.copy()
    e["a"] = e[["player_id", "target_id"]].min(axis=1)
    e["b"] = e[["player_id", "target_id"]].max(axis=1)
    e["ab"] = e.player_id == e.a
    links = e.groupby(["a", "b"]).apply(lambda g: pd.Series({
        "n": int(g.n.sum()), "n_ab": int(g.n[g.ab].sum()), "n_ba": int(g.n[~g.ab].sum())}),
        include_groups=False).reset_index()
    return check(nodes, "nodes"), check(links, "links"), meta


@R._memo   # same frames asked for by several charts and on every rerun (caching, 16 Nov)
def player_actions(db, pid: int, mids: tuple | None = None) -> dict[str, pd.DataFrame]:
    """One player's actions across matches (all his, or `mids`), as contract frames for the same charts the match
    report uses: passes, carries, runs, engagements, regains, receptions (where his possessions began from a
    team-mate's pass), shots. Attacking frame."""
    e = R.player_events(db, pid, mids).copy()
    lu = db.df(f"""SELECT match_id, player_id, team_id, number, short_name AS player FROM lineups
                   WHERE player_id = {int(pid)}""")
    e = e.merge(lu, on=["match_id"], how="left")
    e["player_id"] = int(pid)
    m = db.df("SELECT avg(pitch_length) AS l FROM matches").l.iloc[0]
    half, third = m / 2, m / 2 - m / 3
    in_box = lambda x, y: (x >= half - R.BOX_DEPTH) & (y.abs() <= R.BOX_HALF_WIDTH)  # noqa: E731
    pos = e[e.type == "player_possession"]
    p = pos[pos.end_type == "pass"].assign(x0=lambda d: d.xe, y0=lambda d: d.ye,
                                           complete=lambda d: d.pass_outcome.eq("successful"))
    p = p.dropna(subset=["x0", "y0", "x1", "y1"])
    p["into_final_third"] = (p.x0 < third) & (p.x1 >= third)
    p["into_box"] = ~in_box(p.x0, p.y0) & in_box(p.x1, p.y1)
    # line breaks and targets came only with the match frames, so his "line-breaking" filter showed none (Ben, 16 Nov)
    p["line_break"] = p.line_break.fillna(False).astype(bool)
    tl = db.df("SELECT DISTINCT player_id AS target_id, number AS target_number, short_name AS target FROM lineups")
    p = p.merge(tl.drop_duplicates("target_id"), on="target_id", how="left")
    c = pos[pos.carry.fillna(False)].assign(x1=lambda d: d.xe, y1=lambda d: d.ye).dropna(subset=["x0", "y0", "x1",
                                                                                                "y1"])
    c["into_final_third"] = (c.x0 < third) & (c.x1 >= third)
    c["into_box"] = ~in_box(c.x0, c.y0) & in_box(c.x1, c.y1)
    runs = e[e.type == "off_ball_run"].dropna(subset=["x0", "y0", "x1", "y1"])
    eng = e[e.type == "on_ball_engagement"].copy()
    eng["outcome"] = np.select([eng.end_type.fillna("").str.endswith("regain"),
                                eng.end_type.fillna("").str.endswith("disruption"),
                                eng.end_type.eq("foul_committed")], ["regain", "disruption", "foul"], "none")
    eng = eng.assign(x=eng.x0, y=eng.y0).dropna(subset=["x", "y"])
    reg = pos[pos.start_type.isin(R.REGAIN_STARTS)].assign(x=lambda d: d.x0, y=lambda d: d.y0)
    recv = pos[pos.start_type.eq("pass_reception")].assign(x=lambda d: d.x0, y=lambda d: d.y0)  # where he got it
    shots = [shots_one for mid in (mids or tuple(e.match_id.dropna().unique()))
             for shots_one in [FR_shots(db, int(mid), pid)] if len(shots_one)]
    sh = pd.concat(shots) if shots else check(pd.DataFrame(columns=list(CONTRACTS["shots"][0])), "shots")
    return {"passes": check(p, "passes"), "carries": check(c, "carries"), "runs": runs,
            "engagements": check(eng, "engagements"), "regains": reg, "receptions": recv, "shots": sh}


def FR_shots(db, mid: int, pid: int) -> pd.DataFrame:
    s = shots(db, mid)
    return s[s.player_id == pid]


@R._memo   # same frames asked for by several charts and on every rerun (caching, 16 Nov)
def leaders(db, mid: int, n: int = 12) -> pd.DataFrame:
    d = R.threat_leaders(db, mid, n).drop(columns=["short_name"])
    return _names(d, lineup(db, mid))


@R._memo   # same frames asked for by several charts and on every rerun (caching, 16 Nov)
def shape(db, mid: int, team_id: int) -> pd.DataFrame:
    s = R.average_shape(db, mid, team_id).rename(columns={"short_name": "player", "role_acronym": "role"})
    return check(s, "shape")


@R._memo   # asked again on every rerun of the Timeline section
def timeline(db, mid: int, measure: str, bin_s: int = 60, with_ball: bool = False) -> pd.DataFrame:
    """The Timeline's points for one measure (`measures.bins`): see football/measures.py."""
    from . import measures as M
    from . import window as W
    return check(M.bins(M.team_measures(db, mid), measure, W.halves(db, mid), bin_s, with_ball), "timeline")


@R._memo
def changes(db, mid: int) -> pd.DataFrame:
    """Each team's substitutions (spell cuts) with what they did to the shape without the ball: "kept" (lines
    carried over), "re-read" (a new shape, `formation`), "short" (too little play to read), as Playback uses them."""
    from . import formation_detect as FD
    from . import measures as M
    from . import window as W
    m = R.info(db, mid)
    lu = lineup(db, mid)
    name = dict(zip(lu.player_id.astype(int), lu.label))
    halves = W.halves(db, mid)
    rows = []
    for tid in (m.home_id, m.away_id):
        sp, _ = FD.spell_lines(db, int(tid), int(mid))
        for r in sp[(sp.key == "Out of possession") & (sp.spell > 0)].itertuples():
            x = M.frame_x(halves, int(r.f0))
            if x is None:
                continue
            on = ", ".join(name.get(int(p), str(p)) for p in r.on)
            off = ", ".join(name.get(int(p), str(p)) for p in r.off)
            what = {"re-read": f"shape re-read: {r.formation}", "kept": "lines kept",
                    "short": "too little play to re-read"}.get(r.how, r.how)
            rows.append({"team_id": int(tid), "frame": int(r.f0), "x": x, "how": r.how, "formation": r.formation,
                         "text": f"{m.name(tid)} change: {on or 'nobody'} on, {off or 'nobody'} off; {what}"})
    return check(pd.DataFrame(rows, columns=["team_id", "frame", "x", "how", "formation", "text"]), "changes")


LANES = ("down the left", "left channel", "centre", "right channel", "down the right")   # the attacker's view


def lanes(y: pd.Series) -> pd.Series:
    """Where an entry arrived across the pitch, by the box lines (as `entry_zones` draws them): wide of the box,
    between the box and the six-yard box, or in line with the six-yard box. y > 0 is the attacker's left."""
    return pd.Series(np.select([y > 20.16, y > 9.16, y >= -9.16, y >= -20.16], list(LANES[:4]), LANES[4]),
                     index=y.index)


@R._memo
def conceded_entries(db) -> pd.DataFrame:
    """Every completed pass and carry into the final third or box, as the team that *conceded* it: match_id,
    defending team_id, x1, y1 (in the attacking team's frame, as the entry charts draw it) and its lane."""
    rows = []
    for mid in sorted(int(m) for m in db.source.match_ids()):
        m = R.info(db, mid)
        other = {m.home_id: m.away_id, m.away_id: m.home_id}
        ps, cs = passes(db, mid), carries(db, mid)
        ps = ps[(ps.into_final_third.fillna(False) | ps.into_box.fillna(False)) & ps.complete]
        cs = cs[cs.into_final_third.fillna(False) | cs.into_box.fillna(False)]
        for kind, d in (("pass", ps), ("carry", cs)):
            rows.append(pd.DataFrame({"match_id": mid, "team_id": d.team_id.map(other).astype(int), "kind": kind,
                                      "x1": d.x1.to_numpy(float), "y1": d.y1.to_numpy(float)}))
    out = pd.concat(rows, ignore_index=True)
    out["lane"] = lanes(out.y1)
    return out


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
               ("target_id", "target_number", "target", "xthreat", "into_final_third", "into_box", "line_break")),
    "carries": (("team_id", "player_id", "number", "player", "minute", "x0", "y0", "x1", "y1"),
                ("into_final_third", "into_box")),
    "nodes": (("player_id", "number", "player", "x", "y"), ("touches", "made", "received", "role", "seen_share")),
    "links": (("a", "b", "n"), ("n_ab", "n_ba", "xthreat")),
    "shape": (("player_id", "number", "player", "x", "y"), ("sd_x", "sd_y", "role", "minutes", "seen_share")),
    "engagements": (("team_id", "player_id", "number", "player", "minute", "x", "y", "outcome"), ("subtype",)),
}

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


def goals(db, mid: int) -> pd.DataFrame:
    g = R.goals(db, mid).copy()
    lu = lineup(db, mid)
    g["player_id"] = pd.to_numeric(g.player_id, errors="coerce")
    g = g.drop(columns=["player"]).merge(lu[["player_id", "number", "player"]], on="player_id", how="left")
    return check(g, "goals")


def passes(db, mid: int) -> pd.DataFrame:
    p = R.passes(db, mid).copy()
    lu = lineup(db, mid)
    p = _names(p, lu)
    p = _names(p, lu, "target_id", "target_")
    p["line_break"] = p.first_line_break | p.second_last_line_break | p.last_line_break
    return check(p, "passes")


def carries(db, mid: int) -> pd.DataFrame:
    c = R.carries(db, mid).copy()
    return check(_names(c, lineup(db, mid)), "carries")


def engagements(db, mid: int) -> pd.DataFrame:
    e = R.engagements(db, mid).copy()
    return check(_names(e, lineup(db, mid)), "engagements")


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


def leaders(db, mid: int, n: int = 12) -> pd.DataFrame:
    d = R.threat_leaders(db, mid, n).drop(columns=["short_name"])
    return _names(d, lineup(db, mid))


def shape(db, mid: int, team_id: int) -> pd.DataFrame:
    s = R.average_shape(db, mid, team_id).rename(columns={"short_name": "player", "role_acronym": "role"})
    return check(s, "shape")

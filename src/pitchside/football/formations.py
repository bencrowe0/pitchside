"""Formations from SkillCorner starting roles, and a team's average shape per formation across its matches.

SkillCorner's role acronyms are slots: LM/RM are the left/right *central* midfielders (average |y| 2-6 m in the Cup
data), LW/RW the wide players (wide midfielders in a 4-4-2), LF/RF wide strikers. Slots are shown under the labels
in `SLOT_LABEL` so the picture reads as football does (LCM rather than LM). Starting roles per Cup team-match
(16 Nov 2026): 18 x (2 CF, LM, RM, LW, RW: 4-4-2), 10 x (LDM, RDM, AM, LW, RW, CF: 4-2-3-1), 4 x 3-4-3, rest single.
"""
from __future__ import annotations

import pandas as pd

from . import report as R

SLOT_LABEL = {"LM": "LCM", "RM": "RCM"}
BACK = {"CB", "LCB", "RCB", "LB", "RB"}
CENTRE_BACKS = {"CB", "LCB", "RCB"}
WING_BACKS = {"LWB", "RWB"}
DM = {"DM", "LDM", "RDM"}
CM = {"LM", "RM"}
AM = {"AM"}
WIDE = {"LW", "RW"}
STRIKERS = {"CF", "LF", "RF"}


def formation(roles: list[str]) -> str:
    """'4-2-3-1' etc. from the ten outfield starting roles (see module docstring for the slot meanings)."""
    r = [x for x in roles if x not in ("GK", "SUB")]
    n = lambda s: sum(x in s for x in r)  # noqa: E731
    cbs, wb = n(CENTRE_BACKS), n(WING_BACKS)
    back = n(BACK) + (0 if cbs == 3 else wb)
    mid_extra = wb if cbs == 3 else 0
    strikers, wide, am = n(STRIKERS), n(WIDE), n(AM)
    if strikers >= 2:              # two up front: the wide players are midfielders (4-4-2)
        lines = [back, n(DM) if (n(CM) and n(DM) and am) else 0,
                 n(CM) + mid_extra + wide + (0 if (n(CM) and n(DM) and am) else n(DM)), am, strikers]
    elif am:                       # a No. 10 with the wide players beside him: 4-2-3-1
        lines = [back, n(DM) + n(CM) + mid_extra, am + wide, strikers]
    else:                          # a front three
        lines = [back, n(DM) + n(CM) + mid_extra, wide + strikers]
    return "-".join(str(x) for x in lines if x)


@R._memo
def team_formations(db, team_id: int) -> pd.DataFrame:
    """Per match: the team's starting formation and its slots."""
    d = db.df(f"""
        SELECT l.match_id, list(l.role_acronym ORDER BY l.role_acronym) AS roles, any_value(m.label) AS label,
               any_value(m.date) AS date
        FROM lineups l JOIN matches m USING (match_id)
        JOIN (SELECT match_id, min(start_frame) AS k FROM lineups WHERE team_id = {int(team_id)}
                AND start_frame IS NOT NULL GROUP BY 1) s ON s.match_id = l.match_id AND l.start_frame = s.k
        WHERE l.team_id = {int(team_id)} GROUP BY 1""")
    d["formation"] = [formation(list(r)) for r in d.roles]
    return d.sort_values("date")


def shape_by_slot(db, team_id: int, mids, state: str):
    """See `_shape_by_slot`; `mids` may be any iterable (memoised on a sorted tuple)."""
    return _shape_by_slot(db, int(team_id), tuple(sorted(int(m) for m in mids)), state)


@R._memo
def _shape_by_slot(db, team_id: int, mids: tuple, state: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Average position per slot over `mids`, in ('in') or out of ('out') possession, attacking frame, with spread;
    and who filled each slot: minutes share per player (sums to 100% per slot).

    Only the formation's starting slots count (a role used for a few minutes after a late change is left out). A
    slot the formation has twice (two "CF"s in a 4-4-2) is split by side: each player's average y in each match puts
    him in the left or right one (LCF/RCF)."""
    ids = ", ".join(str(int(m)) for m in mids) or "NULL"
    d = R._DIR.format(t="p.team_id", p="p.period")
    poss = "=" if state == "in" else "<>"
    rows = db.df(f"""
        SELECT p.match_id, l.role_acronym AS slot, p.player_id, any_value(l.short_name) AS player,
               any_value(l.number) AS number, count(*) AS n,
               sum(p.x_s * {d}) AS sx, sum(p.y_s * {d}) AS sy,
               sum((p.x_s * {d}) ^ 2) AS sxx, sum((p.y_s * {d}) ^ 2) AS syy
        FROM positions p JOIN matches m USING (match_id)
        JOIN frames f ON f.match_id = p.match_id AND f.frame = p.frame
        JOIN lineups l ON l.match_id = p.match_id AND l.player_id = p.player_id
        WHERE p.team_id = {int(team_id)} AND p.match_id IN ({ids}) AND f.possession_team_id IS NOT NULL
          AND f.possession_team_id {poss} {int(team_id)} AND p.frame % 5 = 0
        GROUP BY 1, 2, 3""")
    if rows.empty:
        return rows, rows
    starting = team_formations(db, team_id)
    starting = starting[starting.match_id.isin(mids)]
    counts: dict[str, int] = {}
    for roles in starting.roles:
        for r_, c in pd.Series(list(roles)).value_counts().items():
            counts[r_] = max(counts.get(r_, 0), int(c))
    rows = rows[rows.slot.isin(counts)].copy()
    dup = rows.slot.map(lambda x: counts.get(x, 1) > 1)
    side = (rows.sy / rows.n > 0).map({True: "L", False: "R"})
    rows.loc[dup, "slot"] = side[dup] + rows.loc[dup, "slot"]
    agg = rows.groupby(["slot", "player_id"]).agg(player=("player", "first"), number=("number", "first"),
                                                  n=("n", "sum"), sx=("sx", "sum"), sy=("sy", "sum"),
                                                  sxx=("sxx", "sum"), syy=("syy", "sum")).reset_index()
    g = agg.groupby("slot").agg(n=("n", "sum"), sx=("sx", "sum"), sy=("sy", "sum"), sxx=("sxx", "sum"),
                                syy=("syy", "sum")).reset_index()
    g["x"], g["y"] = g.sx / g.n, g.sy / g.n
    g["sd_x"] = (g.sxx / g.n - g.x ** 2).clip(lower=0) ** 0.5
    g["sd_y"] = (g.syy / g.n - g.y ** 2).clip(lower=0) ** 0.5
    g["label"] = g.slot.map(lambda s_: SLOT_LABEL.get(s_, s_))
    who = agg.copy()
    who["share"] = who.n / who.groupby("slot").n.transform("sum")
    return g[["slot", "label", "x", "y", "sd_x", "sd_y", "n"]],         who.sort_values(["slot", "share"], ascending=[True, False])[["slot", "player_id", "player", "number",
                                                                       "share", "n"]]

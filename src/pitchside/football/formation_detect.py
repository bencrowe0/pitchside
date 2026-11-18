"""Formations detected from tracking (16 Nov 2026, latest: the pitches and tables read shapes with `match_lines`,
lines by depth from the drawn spots; the template matching described below is kept for `instances`).

Formations detected from tracking: per phase of play, per ball zone (how the shape changes with height), in and out
of possession. `formations.py` keeps the formation SkillCorner's starting role labels give; this module says
what shape the team actually took.

Method. A team's average shape over a stretch of play (one match x one context: in or out of
possession, one of six phases, or the ball in one third of the pitch) uses each outfield player's average position
relative to his team in each frame, 0-1 in depth and width (`positions.shape_sums`, the grid of Hadi Sotudeh's
position maps). The shape is matched to formation templates by the cheapest one-to-one assignment of players to
template spots (Hungarian algorithm, squared distance), which also gives every player his spot.

Comparing an average team shape with formation templates follows Bialkowski et al. 2014, "Large-scale analysis of
soccer matches using spatiotemporal tracking data" (IEEE ICDM), and Shaw & Glickman 2019, "Dynamic analysis of team
strategy in professional football" (Barca Sports Analytics Summit). The templates here are simple hand-made ones,
not fitted: lines evenly spaced from the deepest to the highest player, each line spread evenly across the width
(`LINE_WIDTHS`). Formation changes inside a match are read only at substitutions (`spell_lines`, 18 Nov, after
SoccerCPD's sessions, Kim et al. 2022); its change-point detection between substitutions isn't used.

Checked 16 Nov 2026 against the labelled formation (`formations.formation`), first spell of each of the 40 Cup
team-matches: medium block agreed 45%, out of possession 42%. Average depth alone (splitting lines at gaps, or the
grid's fixed 5 rows) agreed 8-35%. The misses read as football: a labelled 3-4-3 defends as 5-4-1, a
4-2-3-1 as 4-4-2 or 4-1-4-1. In possession the shape differs from the labelled one by design (2-3-2-3, 2-4-4, 2-5-3:
full-backs push on), so there's nothing to check it against there.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import report as R

FORMATIONS = ["4-4-2", "4-4-1-1", "4-2-3-1", "4-1-4-1", "4-3-3", "4-5-1", "4-3-1-2", "4-1-2-1-2", "4-2-2-2",
              "3-4-3", "3-5-2", "3-4-1-2", "3-4-2-1", "3-1-4-2", "5-4-1", "5-3-2",
              "2-3-5", "3-2-5", "2-4-4", "4-2-4", "3-3-4", "2-3-2-3", "3-2-2-3", "4-1-5", "2-5-3"]
LINE_WIDTHS = {1: [0.5], 2: [0.3, 0.7], 3: [0.15, 0.5, 0.85], 4: [0.0, 0.33, 0.67, 1.0],
               5: [0.0, 0.25, 0.5, 0.75, 1.0]}
LINE_SPOTS = {1: ["C"], 2: ["R", "L"], 3: ["R", "C", "L"], 4: ["R", "RC", "LC", "L"], 5: ["R", "RC", "C", "LC", "L"]}
MIN_SHAPE_FRAMES = 1200      # 2 minutes of play: shorter stretches aren't matched
CLOSE_CALL = 0.15            # runner-up within 15% of the best cost: a close call
ZONE3 = {0: "own third", 1: "own third", 2: "middle third", 3: "middle third", 4: "final third", 5: "final third"}
IN_KEYS = ["In possession", "Build-up", "Create", "Finish", "In: ball in own third", "In: ball in middle third",
           "In: ball in final third"]
OUT_KEYS = ["Out of possession", "High block", "Medium block", "Low block", "Out: ball in own third",
            "Out: ball in middle third", "Out: ball in final third"]
KEY_ORDER = IN_KEYS + OUT_KEYS
PHASE_KEY = {"build_up": "Build-up", "create": "Create", "finish": "Finish", "high_block": "High block",
             "medium_block": "Medium block", "low_block": "Low block"}


def template_points(f: str) -> np.ndarray:
    """(depth, width) spots of formation `f`, 0-1, deepest line first, each line right to left."""
    lines = [int(n) for n in f.split("-")]
    k = len(lines)
    return np.array([(i / (k - 1), w) for i, n in enumerate(lines) for w in LINE_WIDTHS[n]])


def slot_names(f: str) -> list[str]:
    """A name per template spot: line number and place in the line, '1R' (back line, right) ... '4C'."""
    return [f"{i + 1}{x}" for i, n in enumerate(int(v) for v in f.split("-")) for x in LINE_SPOTS[n]]


_TPL = {f: template_points(f) for f in FORMATIONS}


def match_shape(rx, ry) -> dict:
    """Best and runner-up formation for an average shape (outfield players' positions in any units, rescaled to 0-1
    here: averaging pulls everyone towards the middle), with costs and each player's spot in the best one."""
    from scipy.optimize import linear_sum_assignment
    xy = np.column_stack([np.asarray(rx, float), np.asarray(ry, float)])
    span = xy.max(axis=0) - xy.min(axis=0)
    xy = (xy - xy.min(axis=0)) / np.where(span > 0, span, 1)
    res = []
    for f, t in _TPL.items():
        if len(t) != len(xy):
            continue
        c = ((xy[:, None, :] - t[None, :, :]) ** 2).sum(-1)
        r, s = linear_sum_assignment(c)
        res.append((float(c[r, s].sum()), f, s[np.argsort(r)]))
    if not res:
        return {"formation": None, "cost": np.nan, "runner_up": None, "cost2": np.nan, "slots": None}
    res.sort(key=lambda z: z[0])
    best = res[0]
    second = res[1] if len(res) > 1 else (np.nan, None, None)
    names = slot_names(best[1])
    return {"formation": best[1], "cost": best[0], "runner_up": second[1], "cost2": second[0],
            "slots": [names[i] for i in best[2]]}


def _keyed(s: pd.DataFrame) -> pd.DataFrame:
    """The shape sums under every context key: in/out of possession, the six main phases, the ball in each third."""
    inout = s.assign(key=np.where(s.in_poss, "In possession", "Out of possession"))
    ph = s[s.phase.isin(PHASE_KEY)]
    ph = ph.assign(key=ph.phase.map(PHASE_KEY))
    z = s[s.zone >= 0]
    z = z.assign(key=np.where(z.in_poss, "In: ball in ", "Out: ball in ") + z.zone.map(ZONE3))
    return pd.concat([inout, ph, z], ignore_index=True)


@R._memo
def detected(db, team_id: int, mids: tuple | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Formations of `team_id` per (match, context key), and each player's spot.

    One stretch = all of a match's in-play time in that context (e.g. with the ball in their own third), so the
    minutes add up to the team's time in that context. The ten outfield players with most frames in it make the
    shape (a substitute who replaced someone for the last half hour is left out; each player's average is over his
    own frames). Earlier (16 Nov) stretches were unchanged-XI spells, which dropped every spell under 2 minutes and
    made the minutes look wrong (Ben).

    Returns (stretches, players): one row per stretch with its formation, runner-up, costs, frames, seen share and
    `close` (runner-up within CLOSE_CALL of the best); one row per player per stretch with his slot, frames, average
    position relative to the team (`rx`, `ry`, 0-1; `cx`, `cy`, m from its centre) and on the pitch in the attacking
    frame (`x`, `y`). Stretches under MIN_SHAPE_FRAMES or with fewer than ten outfield players (red cards) are left
    out."""
    from .positions import shape_sums
    s = shape_sums(db)
    s = s[s.team_id == int(team_id)]
    if mids is not None:
        s = s[s.match_id.isin(mids)]
    k = _keyed(s)
    keys = ["match_id", "key"]
    g = k.groupby(keys + ["player_id"])[["n", "seen", "sx", "sy", "srx", "sry", "ax", "ay"]].sum().reset_index()
    g = g.sort_values("n", ascending=False).groupby(keys).head(10)
    stretches, players = [], []
    for (mid, key), gg in g.groupby(keys):
        n = int(gg.n.max())
        if n < MIN_SHAPE_FRAMES or len(gg) < 10:
            continue
        m = match_shape(gg.srx / gg.n, gg.sry / gg.n)
        if m["formation"] is None:
            continue
        stretches.append({"match_id": int(mid), "key": key, "formation": m["formation"], "cost": m["cost"],
                          "runner_up": m["runner_up"], "cost2": m["cost2"], "frames": n,
                          "seen_share": float(gg.seen.sum() / gg.n.sum()),
                          "close": bool(m["cost2"] <= m["cost"] * (1 + CLOSE_CALL))})
        players.append(pd.DataFrame({"match_id": int(mid), "key": key, "formation": m["formation"],
                                     "player_id": gg.player_id.to_numpy(), "slot": m["slots"], "n": gg.n.to_numpy(),
                                     "rx": (gg.srx / gg.n).to_numpy(), "ry": (gg.sry / gg.n).to_numpy(),
                                     "cx": (gg.sx / gg.n).to_numpy(), "cy": (gg.sy / gg.n).to_numpy(),
                                     "x": (gg.ax / gg.n).to_numpy(), "y": (gg.ay / gg.n).to_numpy()}))
    cols = ["match_id", "key", "formation", "cost", "runner_up", "cost2", "frames", "seen_share", "close"]
    st_ = pd.DataFrame(stretches, columns=cols)
    pl = pd.concat(players, ignore_index=True) if players else pd.DataFrame(
        columns=["match_id", "key", "formation", "player_id", "slot", "n", "rx", "ry", "cx", "cy", "x", "y"])
    return st_, pl


def context_minutes(db, team_id: int, mids: tuple | None = None) -> pd.Series:
    """In-play minutes per context key for the team (all of it, matched to a shape or not)."""
    from .positions import shape_sums
    s = shape_sums(db)
    s = s[s.team_id == int(team_id)]
    if mids is not None:
        s = s[s.match_id.isin(mids)]
    k = _keyed(s)
    per = k.groupby(["match_id", "key", "player_id"]).n.sum().groupby(["match_id", "key"]).max()
    return per.groupby("key").sum() / 600.0


def summary(stretches: pd.DataFrame) -> pd.DataFrame:
    """Per context key: each formation's share of the frames (most used first), stretches and close calls."""
    if stretches.empty:
        return pd.DataFrame(columns=["key", "formation", "frames", "share", "stretches", "close"])
    t = stretches.groupby(["key", "formation"]).agg(frames=("frames", "sum"), stretches=("frames", "size"),
                                                    close=("close", "sum")).reset_index()
    t["share"] = t.frames / t.groupby("key").frames.transform("sum")
    t["order"] = t.key.map({k: i for i, k in enumerate(KEY_ORDER)})
    return t.sort_values(["order", "share"], ascending=[True, False]).drop(columns="order").reset_index(drop=True)


LINE_ROWS = {3: [0, 2, 4], 4: [0, 1, 3, 4], 5: [0, 1, 2, 3, 4]}   # formation line -> grid row (B D M A F)


def cell_names(ry, slots, formation: str) -> list[str]:
    """Names for an average shape's spots from Hadi Sotudeh's 5 x 5 grid (`positions.CELL`). The row comes from the
    spot's line in the detected formation (back line -> B row; in four lines: B, D, A, F; in five: B, D, M, A, F), the
    lane from the players' order across the line, as football names a line: a pair is right and left (RDM, LDM), a
    three is right, centre, left; an outside player takes the wide lane (R or L: RWB, LM, RW) only when he actually
    stood wide (outer fifth of the shape's width, rescaled to 0-1 because averaging pulls everyone towards the
    middle). So a wide player in the line in front of the defence is a wing-back (LWB), and the left one of a
    holding pair is LDM even when he's nearly central (Ben, 16 Nov: "DM" further left than the LCB looked wrong)."""
    from .positions import CELL
    ry = np.asarray(ry, float)
    sy = (ry - ry.min()) / ((ry.max() - ry.min()) or 1)
    n_lines = len(formation.split("-"))
    rows_for = LINE_ROWS.get(n_lines, list(np.linspace(0, 4, n_lines).round().astype(int)))
    line = np.array([int(s[0]) - 1 for s in slots])
    rows = np.array([rows_for[i] for i in line])
    lanes = np.full(len(sy), 2)
    menu = {1: [2], 2: [1, 3], 3: [1, 2, 3], 4: [0, 1, 3, 4], 5: [0, 1, 2, 3, 4]}
    for i in np.unique(line):
        idx = np.where(line == i)[0]
        idx = idx[np.argsort(sy[idx])]                      # right (low y) to left
        ln = list(menu.get(len(idx), np.clip(np.arange(len(idx)), 0, 4)))
        if len(idx) <= 3:
            if sy[idx[0]] < 0.2:
                ln[0] = 0
            if sy[idx[-1]] > 0.8:
                ln[-1] = 4
        if len(idx) == 1 and 0.2 <= sy[idx[0]] <= 0.8 and abs(sy[idx[0]] - 0.5) > 0.2:
            ln[0] = 1 if sy[idx[0]] < 0.5 else 3              # a lone player clearly off-centre
        lanes[idx] = ln
    return [CELL[r][h] for r, h in zip(rows, lanes)]


def average_shape(players: pd.DataFrame, key: str, formation: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The average spot on the pitch of each slot of `formation` in context `key`, over every stretch matched to it
    (weighted by frames), with spread between stretches, named from the grid (`cell_names`); and who filled each
    slot (share of its frames)."""
    p = players[(players.key == key) & (players.formation == formation)].copy()
    if p.empty:
        return p, p
    for c in ("x", "y", "rx", "ry"):
        p["w" + c] = p[c] * p.n
    p["wxx"], p["wyy"] = p.x ** 2 * p.n, p.y ** 2 * p.n
    g = p.groupby("slot").agg(n=("n", "sum"), wx=("wx", "sum"), wy=("wy", "sum"), wrx=("wrx", "sum"),
                              wry=("wry", "sum"), wxx=("wxx", "sum"), wyy=("wyy", "sum")).reset_index()
    g["x"], g["y"] = g.wx / g.n, g.wy / g.n
    g["sd_x"] = (g.wxx / g.n - g.x ** 2).clip(lower=0) ** 0.5
    g["sd_y"] = (g.wyy / g.n - g.y ** 2).clip(lower=0) ** 0.5
    g["label"] = cell_names(g.wry / g.n, g.slot, formation) if len(g) >= 2 else list(g.slot)
    who = p.groupby(["slot", "player_id"]).n.sum().reset_index()
    who["share"] = who.n / who.groupby("slot").n.transform("sum")
    return g[["slot", "label", "x", "y", "sd_x", "sd_y", "n"]], who.sort_values(["slot", "share"],
                                                                               ascending=[True, False])


def lines(stretches: pd.DataFrame, players: pd.DataFrame) -> pd.DataFrame:
    """Per context key: the back line's average distance from halfway (the deepest line of each stretch's formation)
    and the team's length from deepest to highest outfield player (average spots), weighted by frames."""
    if stretches.empty:
        return pd.DataFrame(columns=["key", "back_line", "length", "minutes"])
    p = players.merge(stretches[["match_id", "key", "frames"]], on=["match_id", "key"])
    rows = []
    for (mid, key), d in p.groupby(["match_id", "key"]):
        rows.append({"key": key, "back_line": d[d.slot.str.startswith("1")].x.mean(),
                     "length": d.x.max() - d.x.min(), "frames": d.frames.iloc[0]})
    per = pd.DataFrame(rows)
    out = []
    for key, d in per.groupby("key"):
        out.append({"key": key, "back_line": float(np.average(d.back_line, weights=d.frames)),
                    "length": float(np.average(d.length, weights=d.frames)), "minutes": d.frames.sum() / 600.0})
    return pd.DataFrame(out)


@R._memo
def league_lines(db) -> pd.DataFrame:
    """`lines` for every team over all its matches (team_id, key, back_line, length, minutes)."""
    out = []
    for tid in db.df("SELECT DISTINCT team_id FROM lineups").team_id:
        st_, pl = detected(db, int(tid))
        ln = lines(st_, pl)
        if len(ln):
            out.append(ln.assign(team_id=int(tid)))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


_LINE_NAMES = {
    "back": {1: ["CB"], 2: ["RCB", "LCB"], 3: ["RCB", "CB", "LCB"], 4: ["RB", "RCB", "LCB", "LB"],
             5: ["RWB", "RCB", "CB", "LCB", "LWB"]},
    "dm": {1: ["DM"], 2: ["RDM", "LDM"], 3: ["RDM", "DM", "LDM"], 4: ["RWB", "RDM", "LDM", "LWB"],
           5: ["RWB", "RDM", "DM", "LDM", "LWB"]},
    "mid": {1: ["CM"], 2: ["RCM", "LCM"], 3: ["RCM", "CM", "LCM"], 4: ["RM", "RCM", "LCM", "LM"],
            5: ["RM", "RCM", "CM", "LCM", "LM"]},
    "am": {1: ["AM"], 2: ["RAM", "LAM"], 3: ["RW", "AM", "LW"], 4: ["RW", "RAM", "LAM", "LW"],
           5: ["RW", "RAM", "AM", "LAM", "LW"]},
    "fwd": {1: ["CF"], 2: ["RCF", "LCF"], 3: ["RW", "CF", "LW"], 4: ["RW", "RCF", "LCF", "LW"],
            5: ["RW", "RCF", "CF", "LCF", "LW"]},
}
_LINES_FOR = {3: ["back", "mid", "fwd"], 4: ["back", "dm", "am", "fwd"], 5: ["back", "dm", "mid", "am", "fwd"]}


def slot_labels(f: str) -> dict[str, str]:
    """Football names for the slots of formation `f` ('1R' -> 'RB' in a back four), by line and place in it."""
    lines = [int(n) for n in f.split("-")]
    kinds = _LINES_FOR.get(len(lines), ["back"] + ["mid"] * (len(lines) - 2) + ["fwd"])
    out = {}
    for i, (n, kind) in enumerate(zip(lines, kinds)):
        for spot, name in zip(LINE_SPOTS[n], _LINE_NAMES[kind][n]):
            out[f"{i + 1}{spot}"] = name
    return out


# -- shapes per phase instance, and how they progress ----------------------------------------------------------------
# Each SkillCorner phase instance (a few seconds of build-up, create, a medium block...) gets its own shape from the
# players' average spots in it. Checked 16 Nov 2026: per-instance shapes, taken as the most common per team-match,
# agreed with the labelled formation as often as whole-match averages (medium block 45%, high block 42%). Counting
# players per row of Sotudeh's grid frame by frame (4-1-2-2-1 and the like) agreed 0-5%: his grid places players,
# it doesn't read formations.
INSTANCE_MIN_FRAMES = 20          # 2 s
IN_ORDER = ["build_up", "create", "finish"]
OUT_ORDER = ["high_block", "medium_block", "low_block"]
OUT_SET = set(OUT_ORDER) | {"defending_direct", "defending_quick_break", "defending_transition", "defending_set_play"}
IN_SET = set(IN_ORDER) | {"direct", "quick_break", "transition", "set_play"}
CHAIN_GAP = 50                    # frames: a gap longer than 5 s ends a chain


def _instances(db) -> pd.DataFrame:
    from .positions import instance_sums
    s = instance_sums(db)
    s = s.sort_values("n", ascending=False)
    keys = ["match_id", "team_id", "phase_id", "phase"]
    rows = []
    for k, g in s.groupby(keys):
        n = int(g.n.max())
        g = g[g.n >= 0.5 * n].head(10)
        if n < INSTANCE_MIN_FRAMES or len(g) < 10:
            continue
        m = match_shape(g.srx / g.n, g.sry / g.n)
        rows.append(dict(zip(keys, k), f0=int(g.f0.min()), f1=int(g.f1.max()), frames=n, formation=m["formation"],
                         runner_up=m["runner_up"], close=bool(m["cost2"] <= m["cost"] * (1 + CLOSE_CALL))))
    return pd.DataFrame(rows)


def instances(db) -> pd.DataFrame:
    """Every phase instance of every team with ten outfield players and 2+ s: its shape (cached on disk)."""
    from .positions import POSITIONS_VERSION
    path = db.source.cache.build(f"positions_trk/instance_forms_v{POSITIONS_VERSION}",
                                 lambda tmp: _instances(db).to_parquet(tmp, index=False))
    return pd.read_parquet(path)


def chains(inst: pd.DataFrame, side: str) -> list[list[tuple[str, str, int]]]:
    """One team's phase instances (any matches) cut into chains: runs of its own possession ("in") or of the
    opponent's ("out"), broken by the other side's phases or a gap over CHAIN_GAP frames. Each chain lists the main
    phases in it (build-up/create/finish, or high/medium/low block) as (phase, formation, frames), repeats of the
    same phase in a row merged (the longer instance's shape kept)."""
    order, other = (IN_ORDER, OUT_SET) if side == "in" else (OUT_ORDER, IN_SET)
    out: list[list[tuple[str, str, int]]] = []
    for _, g in inst.sort_values(["match_id", "f0"]).groupby("match_id"):
        cur: list[tuple[str, str, int]] = []
        last_end = None
        for r in g.itertuples():
            if r.phase in other or (last_end is not None and r.f0 - last_end > CHAIN_GAP):
                if cur:
                    out.append(cur)
                cur = []
            if r.phase in order:
                if cur and cur[-1][0] == r.phase:
                    if r.frames > cur[-1][2]:
                        cur[-1] = (r.phase, r.formation, int(r.frames))
                else:
                    cur.append((r.phase, r.formation, int(r.frames)))
            last_end = r.f1
        if cur:
            out.append(cur)
    return out


def progressions(inst: pd.DataFrame, side: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(nodes, links, paths) for one team. Nodes: instances per (phase, formation). Links: consecutive main phases
    within a chain going forward (build-up -> create -> finish; high -> medium -> low block), counted, with their
    shapes. Paths: whole forward sequences of 2+ phases, most common first."""
    order = IN_ORDER if side == "in" else OUT_ORDER
    rank = {p: i for i, p in enumerate(order)}
    sub = inst[inst.phase.isin(order)]
    nodes = sub.groupby(["phase", "formation"]).agg(n=("frames", "size"), frames=("frames", "sum")).reset_index()
    links: dict = {}
    paths: dict = {}
    for ch in chains(inst, side):
        fwd = [ch[0]]
        for step in ch[1:]:
            if rank[step[0]] > rank[fwd[-1][0]]:
                fwd.append(step)
        for a, b in zip(fwd, fwd[1:]):
            links[(a[0], a[1], b[0], b[1])] = links.get((a[0], a[1], b[0], b[1]), 0) + 1
        if len(fwd) >= 2:
            key = tuple((p, f) for p, f, _ in fwd)
            paths[key] = paths.get(key, 0) + 1
    lk = pd.DataFrame([{"from_phase": a, "from_form": b, "to_phase": c, "to_form": d, "n": n}
                       for (a, b, c, d), n in links.items()],
                      columns=["from_phase", "from_form", "to_phase", "to_form", "n"])
    pt = pd.DataFrame([{"path": k, "n": n} for k, n in paths.items()], columns=["path", "n"])
    if len(pt):
        pt = pt.sort_values("n", ascending=False).reset_index(drop=True)
    return nodes, lk, pt


# -- role placeholders: the same ten spots in every phase ------------------------------------------------------------
def match_roles(db, team_id: int, mids) -> pd.DataFrame:
    """Each player's role in each match: the nearest SkillCorner role template to his whole-match position map
    (`positions.assigned`, Sotudeh's method), under football names (LM -> LCM). Two players with the same unsided
    role in one match (two CFs) are told apart by side (RCF/LCF); a substitute takes the role he played."""
    from .formations import SLOT_LABEL
    from .positions import assigned, shape_sums
    a = assigned(db)[0]
    a = a[(a.state == "all") & (a.team_id == int(team_id)) & a.match_id.isin(list(mids)) & a.best.notna()]
    s = shape_sums(db)
    s = s[(s.team_id == int(team_id)) & s.match_id.isin(list(mids))]
    sy = s.groupby(["match_id", "player_id"])[["ay", "n"]].sum()
    side = (sy.ay / sy.n).to_dict()
    rows = []
    for mid, g in a.groupby("match_id"):
        g = g.assign(y=[side.get((mid, p), 0.0) for p in g.player_id],
                     role=g.best.map(lambda r: SLOT_LABEL.get(r, r)))
        for role, d in g.groupby("role"):
            d = d.sort_values("n", ascending=False)
            if len(d) > 1 and role[0] not in "LR":
                top2 = d.head(2).sort_values("y")
                labels = {int(top2.player_id.iloc[0]): "R" + role, int(top2.player_id.iloc[1]): "L" + role}
                for r in d.itertuples():
                    rows.append({"match_id": int(mid), "player_id": int(r.player_id),
                                 "role": labels.get(int(r.player_id), ("L" if r.y > 0 else "R") + role)})
            else:
                rows.extend({"match_id": int(mid), "player_id": int(r.player_id), "role": role}
                            for r in d.itertuples())
    return pd.DataFrame(rows, columns=["match_id", "player_id", "role"])


@R._memo
def role_shapes(db, team_id: int, mids: tuple) -> tuple[pd.DataFrame, pd.DataFrame, list]:
    """Average spot of each role in every context key over `mids` (weighted by frames), and who filled it.

    The same ten roles appear in every context, so a role can be followed from build-up to finish (Ben, 16 Nov:
    slots matched separately in each context changed players from one pitch to the next). The roles kept are the
    ten with most time with and without the ball. Returns (shapes: key, role, x, y, rx, ry, sd_x, sd_y, n; who: key,
    role, player_id, n, share; roles kept)."""
    from .positions import shape_sums
    s = shape_sums(db)
    s = s[(s.team_id == int(team_id)) & s.match_id.isin(list(mids))]
    k = _keyed(s)
    roles = match_roles(db, team_id, mids)
    k = k.merge(roles, on=["match_id", "player_id"], how="inner")
    per = k.groupby(["key", "role", "match_id", "player_id"])[["n", "srx", "sry", "ax", "ay"]].sum().reset_index()
    keep = per[per.key.isin(["In possession", "Out of possession"])].groupby("role").n.sum() \
        .sort_values(ascending=False).head(10).index.tolist()
    per = per[per.role.isin(keep)].copy()
    per["x"], per["y"] = per.ax / per.n, per.ay / per.n
    rows = []
    for (key, role), d in per.groupby(["key", "role"]):
        w = d.n.to_numpy(float)
        x, y = np.average(d.x, weights=w), np.average(d.y, weights=w)
        rows.append({"key": key, "role": role, "x": x, "y": y, "rx": d.srx.sum() / d.n.sum(),
                     "ry": d.sry.sum() / d.n.sum(), "n": int(d.n.sum()),
                     "sd_x": float(np.sqrt(np.average((d.x - x) ** 2, weights=w))),
                     "sd_y": float(np.sqrt(np.average((d.y - y) ** 2, weights=w)))})
    who = per.groupby(["key", "role", "player_id"]).n.sum().reset_index()
    who["share"] = who.n / who.groupby(["key", "role"]).n.transform("sum")
    return pd.DataFrame(rows), who.sort_values(["key", "role", "share"], ascending=[True, True, False]), keep


# Lines read from the drawn shape (Ben, 16 Nov: "the formation each stage is labelled with doesn't line up visually
# with the shape"). The template matching above works on positions relative to the team frame by frame and puts each
# formation's lines at fixed, even depths, so a shape with a big gap between two lines could still be matched to a
# template whose lines sit elsewhere. `match_lines` reads the shape that is drawn: players sorted by depth are cut
# into the formation's lines (each line's height free), and a formation is scored by how tight its lines are in depth,
# plus how well each line's players spread across the width, plus a cost per line (fewer lines unless the gaps are
# real). Checked 16 Nov against the labelled formations, per match: medium block 40% (templates 40%), low block 40%
# (30%), high block 22% (20%): no worse, and it describes what the pitch shows.
LINE_COST = 0.05     # per line, in squared depth (0-1 scale): a new line must tighten the others by this much
WIDTH_WEIGHT = 0.1   # spread across the width, relative to depth


def _unit(v: np.ndarray) -> np.ndarray:
    return (v - v.min()) / ((v.max() - v.min()) or 1)


def _line_cost(xs: np.ndarray, ys: np.ndarray, idx: np.ndarray) -> float:
    """One line's cost in `match_lines` (spots on the 0-1 scale): spread in depth plus how far its players, right to
    left, sit from the line's even spread across the width."""
    by_y = idx[np.argsort(ys[idx], kind="stable")]
    return float(((xs[idx] - xs[idx].mean()) ** 2).sum()) + \
        WIDTH_WEIGHT * float(((ys[by_y] - np.array(LINE_WIDTHS[len(idx)])) ** 2).sum())


def lines_cost(x, y, line_of) -> float:
    """`match_lines`' cost for a given cut of the players into lines (`line_of`: each player's line, 1 = deepest), so
    a kept set of lines can be weighed against the best reading of the same spots. Lines needn't be contiguous in
    depth. Infinite when a line has more players than any formation line (5)."""
    x, y, line_of = np.asarray(x, float), np.asarray(y, float), np.asarray(line_of)
    xs, ys = _unit(x), _unit(y)
    cost = 0.0
    for ln in np.unique(line_of):
        idx = np.flatnonzero(line_of == ln)
        if len(idx) not in LINE_WIDTHS:
            return float("inf")
        cost += _line_cost(xs, ys, idx) + LINE_COST
    return cost


def match_lines(x, y) -> dict:
    """Best and runner-up formation for ten average spots (pitch metres, attacking frame), each player's slot ('1R'
    ...) in the best; lines are contiguous in depth, players in a line ordered right to left."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    order = np.argsort(x, kind="stable")
    xs, ys = _unit(x), _unit(y)
    res = []
    for f in FORMATIONS:
        sizes = [int(n) for n in f.split("-")]
        if sum(sizes) != len(x):
            continue
        cost, i, slots = 0.0, 0, {}
        for li, n in enumerate(sizes):
            idx = order[i:i + n]
            cost += _line_cost(xs, ys, idx)
            by_y = idx[np.argsort(ys[idx], kind="stable")]          # right (low y) to left
            for spot, p in zip(LINE_SPOTS[n], by_y):
                slots[int(p)] = f"{li + 1}{spot}"
            i += n
        res.append((cost + LINE_COST * len(sizes), f, [slots[k] for k in range(len(x))]))
    if not res:
        return {"formation": None, "cost": np.nan, "runner_up": None, "cost2": np.nan, "slots": None}
    res.sort(key=lambda z: z[0])
    best, second = res[0], res[1] if len(res) > 1 else (np.nan, None, None)
    return {"formation": best[1], "cost": best[0], "runner_up": second[1], "cost2": second[0], "slots": best[2]}


def read_shape(shape: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """A context's role spots with their formation, read from the drawn spots (`match_lines`), and the grid name each
    role takes in it (`label`): returns (shape with `slot` and `label`, the match dict)."""
    sh = shape.reset_index(drop=True).copy()
    if len(sh) != 10:
        sh["slot"], sh["label"] = None, sh.role
        return sh, {"formation": None, "cost": np.nan, "cost2": np.nan, "runner_up": None}
    m = match_lines(sh.x, sh.y)
    sh["slot"] = m["slots"]
    sh["label"] = cell_names(sh.y, sh.slot, m["formation"])
    return sh, m


@R._memo
def player_lines(db, team_id: int, mid: int) -> pd.DataFrame:
    """Each outfield player's line in his team's shape in match `mid` (1 = the back line), with the ball and without
    (`line_in`, `line_out`): the shape the Formations section reads for the match (`role_shapes`, `read_shape`), so
    Playback's formation lines and back line agree with its pitches (PLAN.md phase 3).

    A player whose role is one of the ten the shape keeps is in that role's line. Anyone else (17 Nov: 80 of 583 Cup
    outfield players, mostly substitutes in a role the starter didn't have) is in the line of the kept role whose spot
    is nearest his own average spot in that context, so the lines don't break when a substitute comes on. NaN where
    the shape wasn't read (fewer than ten roles) or he has no frames in that context. Goalkeepers aren't listed."""
    from .positions import shape_sums
    sh, _, keep = role_shapes(db, int(team_id), (int(mid),))
    roles = match_roles(db, int(team_id), (int(mid),))
    s = shape_sums(db)
    s = s[(s.match_id == int(mid)) & (s.team_id == int(team_id))]
    out = pd.DataFrame({"player_id": sorted(int(p) for p in s.player_id.unique())})
    role_of = dict(zip(roles.player_id, roles.role))
    for key, col, in_poss in (("In possession", "line_in", True), ("Out of possession", "line_out", False)):
        rs, m = read_shape(sh[sh.key == key]) if len(sh) else (None, {"formation": None})
        if m["formation"] is None:
            out[col] = np.nan
            continue
        line_of = {r.role: int(r.slot[0]) for r in rs.itertuples()}
        spots = rs.set_index("role")[["x", "y"]]
        g = s[s.in_poss == in_poss].groupby("player_id")[["ax", "ay", "n"]].sum()
        vals = []
        for p in out.player_id:
            if role_of.get(p) in keep:
                vals.append(line_of[role_of[p]])
            elif p in g.index and g.at[p, "n"] > 0:
                px, py = g.at[p, "ax"] / g.at[p, "n"], g.at[p, "ay"] / g.at[p, "n"]
                vals.append(line_of[((spots.x - px) ** 2 + (spots.y - py) ** 2).idxmin()])
            else:
                vals.append(np.nan)
        out[col] = vals
    return out


# Lines re-read after each change of players (Ben, 18 Nov: "re-read after subs"; Brisbane switched to a back three with
# wing-backs after two substitutions, and the match's 4-2-3-1 left their holding midfielder alone in his line). The
# match splits at every change of a team's eleven (`positions.spells`), as SoccerCPD (Kim et al. 2022, "SoccerCPD:
# Formation and Role Change-Point Detection in Soccer Matches Using Spatiotemporal Tracking Data", KDD) splits a match
# into sessions at substitutions and red cards; its change-point detection inside a session isn't used. A spell's own
# reading replaces the lines carried over from the spell before only when it fits clearly better: the same eleven read
# twice changes its lines often (18 Nov, first spell of all 80 team-match contexts, all ten players in the same line:
# halves 67%, first and last 4 minutes 57%, first and last 2 minutes 45%), so re-reading at every substitution would
# move lines at like-for-like changes. With SPELL_SWITCH = 0.30, the same eleven switches in 4% of half-vs-half
# readings, 5% of 4-minute and 12.5% of 2-minute ones (an upper bound: those are an hour apart, with real changes in).
SPELL_SWITCH = 0.30


def _pair(new: list, gone: list, spot_new: dict, spot_gone: dict) -> dict:
    """Each newcomer's leaver (the cheapest pairing by distance between the newcomer's spot now and the leaver's spot
    before; in order where a spot is missing). Newcomers without a leaver map to None."""
    from itertools import permutations
    best, out = None, {}
    if new and gone:
        k = min(len(new), len(gone))
        for perm in permutations(gone, k):
            d = sum(float(np.hypot(*(np.subtract(spot_new[a], spot_gone[b]))))
                    if a in spot_new and b in spot_gone else 0.0 for a, b in zip(new, perm))
            if best is None or d < best[0]:
                best = (d, dict(zip(new, perm)))
        out = best[1]
    return {a: out.get(a) for a in new}


@R._memo
def spell_lines(db, team_id: int, mid: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Each outfield player's line (1 = back line) in every spell of match `mid`, with the ball and without.

    Spell 0 (the starting eleven) uses the match's shape (`player_lines`), so Playback agrees with the Formations
    pitches until the first change. At each later change the lines carry over: players who stayed keep theirs, a
    newcomer takes the line of the player he replaced (paired by where they stood when several change at once). If the
    new spell has at least MIN_SHAPE_FRAMES in that context, its own reading (`match_lines` on the ten players' average
    spots in the spell) replaces the carried lines when it costs SPELL_SWITCH less (`lines_cost`); the carried lines
    are kept otherwise. Returns (spells: spell, f0 (first frame; NaN for spell 0), key, formation, how ('match',
    'kept', 're-read' or 'short'), frames, on, off; lines: spell, player_id, line_in, line_out)."""
    from .positions import shape_sums, spell_cuts
    s = shape_sums(db)
    s = s[(s.match_id == int(mid)) & (s.team_id == int(team_id))]
    cuts = spell_cuts(db, int(mid)).get(int(team_id), np.array([], dtype=np.int64))
    base = player_lines(db, int(team_id), int(mid)).set_index("player_id")
    sh, _, _ = role_shapes(db, int(team_id), (int(mid),))
    nsp = len(cuts) + 1
    # who is on the pitch in each spell, from the lineups (a spell can have no in-play frames: at half-time a leaver's
    # last frame and his replacement's first are often 10 frames apart, 18 Nov)
    lu = db.df(f"""SELECT player_id, start_frame, end_frame FROM lineups WHERE match_id = {int(mid)}
                   AND team_id = {int(team_id)} AND NOT is_goalkeeper AND start_frame IS NOT NULL""")
    edges = [-np.inf, *cuts.tolist(), np.inf]
    present = {sp: sorted(int(r.player_id) for r in lu.itertuples()
                          if r.start_frame < edges[sp + 1] and (pd.isna(r.end_frame) or r.end_frame >= edges[sp]))
               for sp in range(nsp)}
    spells, lines = [], {}
    for key, col, in_poss in (("In possession", "line_in", True), ("Out of possession", "line_out", False)):
        match_form = read_shape(sh[sh.key == key])[1]["formation"] if len(sh) else None
        prev, spot, pool = None, {}, {}       # pool: players who left, not yet replaced -> their line
        for sp in range(nsp):
            who = present.get(sp, [])
            g = s[(s.spell == sp) & (s.in_poss == in_poss)].groupby("player_id")[["ax", "ay", "n"]].sum()
            g = g[g.n > 0]
            now = {int(p): (r.ax / r.n, r.ay / r.n) for p, r in g.iterrows()}
            frames = int(g.n.max()) if len(g) else 0
            if prev is None:
                cur = {p: (int(base.at[p, col]) if p in base.index and pd.notna(base.at[p, col]) else None)
                       for p in who}
                how, form = "match", match_form
            else:
                new = [p for p in who if p not in prev]
                pool.update({p: prev[p] for p in prev if p not in who})
                pairs = _pair(new, list(pool), now, spot)
                carried = {p: prev[p] for p in who if p in prev}
                for p, q in pairs.items():
                    carried[p] = pool.pop(q) if q is not None else None
                how, cur = "short", carried
                if len(who) == 10 and frames >= MIN_SHAPE_FRAMES and all(p in now for p in who):
                    x, y = [now[p][0] for p in who], [now[p][1] for p in who]
                    best = match_lines(x, y)
                    kept = lines_cost(x, y, [carried[p] for p in who]) \
                        if all(carried[p] is not None for p in who) else float("inf")
                    if best["formation"] is not None and best["cost"] < kept * (1 - SPELL_SWITCH):
                        how, cur = "re-read", {p: int(sl[0]) for p, sl in zip(who, best["slots"])}
                        pool.clear()                    # a new shape: earlier leavers' lines are gone
                    else:
                        how = "kept"
                sizes = pd.Series([v for v in cur.values() if v is not None]).value_counts().sort_index()
                form = "-".join(str(int(n)) for n in sizes) if len(sizes) else None
            spot.update(now)
            spells.append({"spell": sp, "f0": float(cuts[sp - 1]) if sp else np.nan, "key": key, "formation": form,
                           "how": how, "frames": frames,
                           "on": [p for p in who if prev is not None and p not in prev],
                           "off": [p for p in (prev or {}) if p not in who]})
            for p in who:
                lines.setdefault((sp, p), {})[col] = cur.get(p)
            prev = cur
    out = pd.DataFrame([{"spell": sp, "player_id": p, "line_in": v.get("line_in"), "line_out": v.get("line_out")}
                        for (sp, p), v in sorted(lines.items())],
                       columns=["spell", "player_id", "line_in", "line_out"])
    return pd.DataFrame(spells), out


def role_lines(shapes: pd.DataFrame) -> pd.DataFrame:
    """Per context key, from `role_shapes`: the back line's distance from halfway (the deepest line of the shape the
    ten roles make) and the length from the deepest to the highest role."""
    rows = []
    for key, d in shapes.groupby("key"):
        sh, m = read_shape(d)
        if m["formation"] is None:
            continue
        rows.append({"key": key, "back_line": float(sh[sh.slot.str.startswith("1")].x.mean()),
                     "length": float(sh.x.max() - sh.x.min()), "front": float(sh.x.max())})
    return pd.DataFrame(rows, columns=["key", "back_line", "length", "front"])


@R._memo
def league_role_lines(db) -> pd.DataFrame:
    """`role_lines` for every team over all its matches (team_id, key, back_line, length)."""
    out = []
    for tid in db.df("SELECT DISTINCT team_id FROM lineups").team_id:
        mids = tuple(int(m) for m in db.df(f"SELECT DISTINCT match_id FROM lineups WHERE team_id = {int(tid)}")
                     .match_id)
        sh, _, _ = role_shapes(db, int(tid), mids)
        ln = role_lines(sh)
        if len(ln):
            out.append(ln.assign(team_id=int(tid)))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


# -- the typical-shape ghost (PLAN.md phase 3, round C): each role's usual spot per context key ----------------------
# A team's usual spots in a key are shown only where they repeat: its odd and even matches' spots (mean distance over
# the roles both keep, at least GHOST_MIN_ROLES) must sit closer together than the team's spots sit from the league's.
# Otherwise, and for a team with one match, the league's spot for each of the team's roles is shown, labelled so. A
# threshold in metres would be a guess; this compares the team with its own noise (plan decision log, 18 Nov). Measured
# 18 Nov on the Cup: odd vs even a median 4.0 m apart, team vs league 2.4 m, so 21 of 168 team-keys show their own.
GHOST_MIN_ROLES = 6


def _spot_gap(a: pd.DataFrame, b: pd.DataFrame) -> tuple[float, int]:
    """Mean distance between two role -> (x, y) tables over the roles both have, and how many that is."""
    common = a.index.intersection(b.index)
    if not len(common):
        return float("nan"), 0
    return float(np.hypot(a.loc[common].x - b.loc[common].x, a.loc[common].y - b.loc[common].y).mean()), len(common)


@R._memo
def league_spots(db) -> pd.DataFrame:
    """Every role's usual spot per context key over all teams (each team's `role_shapes` over all its matches,
    weighted by frames): key, role, x, y (attacking frame, metres from the centre spot), n."""
    out = []
    for tid in db.df("SELECT DISTINCT team_id FROM lineups").team_id:
        mids = tuple(int(m) for m in db.df(f"SELECT DISTINCT match_id FROM lineups WHERE team_id = {int(tid)}")
                     .match_id.sort_values())
        sh = role_shapes(db, int(tid), mids)[0]
        if len(sh):
            out.append(sh[["key", "role", "x", "y", "n"]])
    if not out:
        return pd.DataFrame(columns=["key", "role", "x", "y", "n"])
    a = pd.concat(out, ignore_index=True)
    a["wx"], a["wy"] = a.x * a.n, a.y * a.n
    g = a.groupby(["key", "role"])[["wx", "wy", "n"]].sum().reset_index()
    return pd.DataFrame({"key": g.key, "role": g.role, "x": g.wx / g.n, "y": g.wy / g.n, "n": g.n})


@R._memo
def usual_spots(db, team_id: int) -> dict:
    """The typical-shape ghost for one team: {"roles": its ten kept roles (`role_shapes` over all its matches),
    "keys": {key: {"own": True when its own spots repeat (above), "x", "y": per role (None where the source has no
    spot), "odd_even", "vs_league": the two gaps in metres (None when not measured)}}}, attacking frame."""
    mids = tuple(int(m) for m in db.df(f"SELECT DISTINCT match_id FROM lineups WHERE team_id = {int(team_id)}")
                 .match_id.sort_values())
    full, _, keep = role_shapes(db, int(team_id), mids)
    lg = league_spots(db).set_index(["key", "role"])
    halves = None
    if len(mids) >= 2:
        halves = [role_shapes(db, int(team_id), mids[i::2])[0].set_index(["key", "role"]) for i in (0, 1)]
    full = full.set_index(["key", "role"]) if len(full) else full
    out = {"roles": list(keep), "keys": {}}
    for key in KEY_ORDER:
        mine = full.loc[key] if len(full) and key in full.index.get_level_values(0) else None
        league = lg.loc[key] if key in lg.index.get_level_values(0) else None
        if mine is None and league is None:
            continue
        oe = vl = None
        own = False
        if halves is not None and mine is not None and league is not None \
                and all(key in h.index.get_level_values(0) for h in halves):
            d_oe, n_oe = _spot_gap(halves[0].loc[key], halves[1].loc[key])
            d_lg, n_lg = _spot_gap(mine, league)
            if n_oe >= GHOST_MIN_ROLES and n_lg >= GHOST_MIN_ROLES:
                oe, vl, own = d_oe, d_lg, d_oe < d_lg
        src = mine if own else league
        if src is None:
            continue
        xy = [(float(src.at[r, "x"]), float(src.at[r, "y"])) if r in src.index else (None, None) for r in keep]
        out["keys"][key] = {"own": bool(own), "x": [p[0] for p in xy], "y": [p[1] for p in xy],
                            "odd_even": oe, "vs_league": vl}
    return out


# -- shapes per match and phase: the unit for "most common shape" and progressions -----------------------------------
# Why per match (16 Nov 2026, Ben: "is it really that uncertain?"): a shape read from one phase instance (median 6 s)
# matched the next instance of the same phase in the same possession only 21-39% of the time (chance ~10%), and 56%
# were close calls: over a few seconds a team's shape moves, and 2-3-5 / 2-5-3 / 2-4-4 differ by one player. Read
# from all of a match's time in a phase, odd vs even instances agreed 57-75% in create, finish and a medium block
# (30-40% in build-up and a high block, which are short), and the number at the back 55-98%.
@R._memo
def match_phase_shapes(db, team_id: int, mids: tuple) -> pd.DataFrame:
    """For each match and context key: the shape the team's ten roles made over all of that match's time there
    (`role_shapes` for that match, `read_shape`), with its runner-up, whether it was a close call, and the minutes."""
    rows = []
    for mid in mids:
        sh, _, _ = role_shapes(db, int(team_id), (int(mid),))
        if sh.empty:
            continue
        mins = context_minutes(db, int(team_id), (int(mid),))
        for key, d in sh.groupby("key"):
            _, m = read_shape(d)
            if m["formation"] is None:
                continue
            rows.append({"match_id": int(mid), "key": key, "formation": m["formation"], "runner_up": m["runner_up"],
                         "close": bool(m["cost2"] <= m["cost"] * (1 + CLOSE_CALL)), "minutes": float(mins.get(key, 0))})
    return pd.DataFrame(rows, columns=["match_id", "key", "formation", "runner_up", "close", "minutes"])


def ranked_shapes(mps: pd.DataFrame, key: str) -> pd.DataFrame:
    """The shapes used in context `key`, most used first (by minutes): formation, matches (ids), n_matches, minutes,
    share of the minutes."""
    d = mps[mps.key == key]
    if d.empty:
        return pd.DataFrame(columns=["formation", "matches", "n_matches", "minutes", "share"])
    g = d.groupby("formation").agg(matches=("match_id", lambda s: tuple(sorted(int(x) for x in s))),
                                   n_matches=("match_id", "size"), minutes=("minutes", "sum")).reset_index()
    g["share"] = g.minutes / g.minutes.sum()
    return g.sort_values(["minutes", "n_matches"], ascending=False).reset_index(drop=True)


def match_progressions(mps: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """One row per match: its shape in each of `keys` (in order), and the most common path over the matches."""
    w = mps[mps.key.isin(keys)].pivot_table(index="match_id", columns="key", values="formation", aggfunc="first")
    return w.reindex(columns=keys)

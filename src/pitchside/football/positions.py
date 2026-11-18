"""Positions from tracking: where a player stands relative to his own team, frame by frame, after Hadi Sotudeh's
"Positional Player Scouting with Tracking Data" (SkillCorner x PySport Analytics Cup 1.0, research track, Nov 2025;
https://github.com/hadisotudeh/analytics_cup_research, MIT licence). The method is reimplemented here, not copied.
Credit him wherever these maps or roles are shown publicly (README "Credits and sources").

The method, per in-play frame (a team has the ball) and per team, goalkeeper left out:
- a 5 x 5 grid is laid over the team's outfield players, from its deepest to its highest player and from its widest
  on the right to its widest on the left. Depth is split back / defence / midfield / attack / forward with weights
  (0.5, 1, 1, 1, 0.5), so the outermost rows are thin and one player far out of line can't stretch the middle rows;
  width is split into five equal lanes;
- the cell a player is in names his place in the shape at that moment (`CELL`, e.g. "LCB", "RW");
- a **position map** is the share of a player's frames in each cell: over the whole match, in or out of possession,
  or per SkillCorner phase of play;
- **templates**: the average map of all player-matches with the same SkillCorner starting role;
- a player's map is given the role of the nearest template by Hellinger distance (`assign`).

Changes from the original (16 Nov 2026):
- the grid uses smoothed positions (`x_s`, `y_s`) and keeps whether each frame was seen, so every map carries its
  seen share (broadcast tracking estimates players off camera);
- the phase of a frame is the team's own: SkillCorner's in-possession phase when the phase's team is this team, its
  out-of-possession phase otherwise. In or out of possession follows the frame's possession flag (as elsewhere in
  pitchside); the two disagree on 16% of in-play frames, mostly at changes of possession;
- templates are checked out of sample (each match's players assigned with templates built from the other matches);
- it also keeps each player's average position relative to his team's centre per phase, ball zone and unchanged-XI
  spell, for team formations (`formations.detect`).

What the templates are built from (from Sotudeh's talk): SkillCorner's role labels aren't measured by SkillCorner;
they come with the video from the video supplier, tagged by hand. Agreement with them is a sanity check, not accuracy.
The original left out substitutes who came on in the last 10 minutes; here a player-match shapes a template only with
at least 5 minutes of play in that state (`MIN_TEMPLATE_FRAMES`). Not built from the talk yet: position over match
time (a player moved from right-back to left-back at half-time shows as one blurred map here).

Cell names are football names for a place in the shape. They are not SkillCorner's role acronyms: SkillCorner's
LM/RM are central midfielders, the cells LM/RM are wide midfielders. Roles are always shown through
`formations.SLOT_LABEL` (LM -> LCM), cells as they are.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import report as R

POSITIONS_VERSION = "2"            # bump when the grid or the tables change, so the disk cache rebuilds
V_WEIGHTS = np.array([0.5, 1.0, 1.0, 1.0, 0.5])
V_EDGES = np.concatenate(([0.0], np.cumsum(V_WEIGHTS) / V_WEIGHTS.sum()))
V_LEVELS = ["B", "D", "M", "A", "F"]          # back, defence, midfield, attack, forward (deep -> high)
H_LANES = ["R", "RC", "C", "LC", "L"]          # right -> left, facing the opponent's goal (+y is left)
# CELL[v][h]: rows deep -> high, lanes right -> left
CELL = [["RB", "RCB", "CB", "LCB", "LB"],
        ["RWB", "RDM", "DM", "LDM", "LWB"],
        ["RM", "RCM", "CM", "LCM", "LM"],
        ["RW", "RAM", "AM", "LAM", "LW"],
        ["RF", "RCF", "CF", "LCF", "LF"]]
CELLS = [c for row in CELL for c in row]
CELL_ROW = {c: v for v, row in enumerate(CELL) for c in row}
CELL_LANE = {c: h for row in CELL for h, c in enumerate(row)}
N_ZONES = 6                                    # ball zones: sixths of the pitch length in the team's attacking frame
ZONE_LABEL = ["Own box area", "Own third", "Own half", "Opp. half", "Final third", "Opp. box area"]
IN_PHASES = ["build_up", "create", "finish", "direct", "quick_break", "transition", "chaotic", "set_play"]
OUT_PHASES = ["high_block", "medium_block", "low_block", "defending_direct", "defending_quick_break",
              "defending_transition", "chaotic", "defending_set_play"]
PHASE_LABEL = {"build_up": "Build-up", "create": "Create", "finish": "Finish", "direct": "Direct",
               "quick_break": "Quick break", "transition": "Transition", "chaotic": "Chaotic", "set_play": "Set play",
               "high_block": "High block", "medium_block": "Medium block", "low_block": "Low block",
               "defending_direct": "Defending direct", "defending_quick_break": "Defending quick break",
               "defending_transition": "Defending transition", "defending_set_play": "Defending set play"}


def _cached(db, name: str, build) -> pd.DataFrame:
    path = db.source.cache.build(f"positions_trk/{name}_v{POSITIONS_VERSION}",
                                 lambda tmp: build().to_parquet(tmp, index=False))
    return pd.read_parquet(path)


# -- frame level ----------------------------------------------------------------------------------------------------
def grid_cells(rel_x: np.ndarray, rel_y: np.ndarray) -> np.ndarray:
    """Cell names for positions already scaled to 0-1 within the team (0 = deepest / rightmost)."""
    v = np.clip(np.searchsorted(V_EDGES, rel_x, side="right") - 1, 0, 4)
    h = np.clip((rel_y * 5).astype(int), 0, 4)
    return np.asarray(CELLS, dtype=object)[v * 5 + h]


def spells(lineups: pd.DataFrame, last_frame: int) -> dict[int, np.ndarray]:
    """Per team, the frames where its eleven changed (substitutions, players leaving): a frame's spell number is how
    many of these come at or before it."""
    out = {}
    for tid, lu in lineups[lineups.start_frame.notna()].groupby("team_id"):
        first = int(lu.start_frame.min())
        cuts = {int(f) for f in lu.start_frame if f > first} | \
            {int(f) + 1 for f in lu.end_frame.dropna() if f < last_frame - 1}
        out[int(tid)] = np.array(sorted(cuts), dtype=np.int64)
    return out


@R._memo
def spell_cuts(db, mid: int) -> dict[int, np.ndarray]:
    """`spells` for match `mid`: per team, the frames where its eleven changed. The last frame is the last in-play
    frame with an outfield player placed, as in `match_frames` (a player leaving on it starts no spell)."""
    last = db.df(f"""
        SELECT max(p.frame) AS f FROM positions p JOIN frames f ON f.match_id = p.match_id AND f.frame = p.frame
        JOIN lineups l ON l.match_id = p.match_id AND l.player_id = p.player_id
        WHERE p.match_id = {int(mid)} AND f.possession_team_id IS NOT NULL AND NOT l.is_goalkeeper
          AND p.x_s IS NOT NULL AND p.y_s IS NOT NULL""").f.iloc[0]
    lu = db.df(f"SELECT team_id, player_id, start_frame, end_frame FROM lineups WHERE match_id = {int(mid)}")
    return spells(lu, int(last)) if pd.notna(last) else {}


def spell_at(cuts: np.ndarray, frame) -> np.ndarray:
    """The spell number of each frame: how many of the team's cuts come at or before it."""
    return np.searchsorted(cuts, np.asarray(frame), side="right")


def match_frames(db, mid: int) -> pd.DataFrame:
    """Every outfield player in every in-play frame of the match, in his team's attacking frame, with his grid cell,
    his position relative to the team's centre, the team's phase, the ball zone and the spell."""
    m = R.info(db, mid)
    df = db.df(f"""
        WITH {R._dirs(int(mid))}
        SELECT p.frame, p.player_id, p.team_id, p.x_s * d.d AS x, p.y_s * d.d AS y, p.detected,
               f.possession_team_id = p.team_id AS in_poss,
               CASE WHEN f.phase_team_in_possession_id = p.team_id THEN f.phase_in_possession
                    ELSE f.phase_out_of_possession END AS phase,
               f.ball_x * d.d AS bx, f.phase_id
        FROM positions p JOIN frames f ON f.match_id = p.match_id AND f.frame = p.frame
        JOIN dirs d ON d.team_id = p.team_id AND d.period = p.period
        JOIN lineups l ON l.match_id = p.match_id AND l.player_id = p.player_id
        WHERE p.match_id = {int(mid)} AND f.possession_team_id IS NOT NULL AND NOT l.is_goalkeeper
          AND p.x_s IS NOT NULL AND p.y_s IS NOT NULL""")
    if df.empty:
        return df
    g = df.groupby(["frame", "team_id"])
    lo_x, hi_x = g.x.transform("min"), g.x.transform("max")
    lo_y, hi_y = g.y.transform("min"), g.y.transform("max")
    df["rx"] = (df.x - lo_x) / (hi_x - lo_x + 1e-9)
    df["ry"] = (df.y - lo_y) / (hi_y - lo_y + 1e-9)
    df["cx"] = df.x - g.x.transform("mean")
    df["cy"] = df.y - g.y.transform("mean")
    df["cell"] = grid_cells(df.rx.to_numpy(), df.ry.to_numpy())
    zone = np.floor((df.bx / m.length + 0.5) * N_ZONES)
    df["zone"] = zone.clip(0, N_ZONES - 1).astype("Int64")       # NA where the ball position is missing
    df["spell"] = 0
    for tid, c in spell_cuts(db, mid).items():
        sel = df.team_id == tid
        df.loc[sel, "spell"] = spell_at(c, df.loc[sel, "frame"].to_numpy())
    df["match_id"] = int(mid)
    return df


# -- cached tables --------------------------------------------------------------------------------------------------
def _build(db) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    cells, shapes, inst = [], [], []
    for mid in db.df("SELECT match_id FROM matches ORDER BY match_id").match_id:
        f = match_frames(db, int(mid))
        if f.empty:
            continue
        f["phase"] = f.phase.fillna("none")
        f["seen"] = f.detected.fillna(False).astype(int)
        cells.append(f.groupby(["match_id", "team_id", "player_id", "in_poss", "phase", "cell"], observed=True)
                     .agg(n=("frame", "size"), seen=("seen", "sum")).reset_index())
        f["zone"] = f.zone.fillna(-1).astype(int)
        f["cxx"], f["cyy"] = f.cx ** 2, f.cy ** 2
        shapes.append(f.groupby(["match_id", "team_id", "spell", "player_id", "in_poss", "phase", "zone"],
                                observed=True)
                      .agg(n=("frame", "size"), seen=("seen", "sum"), sx=("cx", "sum"), sy=("cy", "sum"),
                           sxx=("cxx", "sum"), syy=("cyy", "sum"),
                           srx=("rx", "sum"), sry=("ry", "sum"), ax=("x", "sum"), ay=("y", "sum"))
                      .reset_index())
        # each SkillCorner phase instance (a few seconds of one phase): every player's average spot in it, for
        # shapes per instance and how they change from phase to phase (formation_detect.instances)
        g = f[f.phase_id.notna() & (f.phase != "none")]
        inst.append(g.groupby(["match_id", "team_id", "phase_id", "phase", "player_id"], observed=True)
                    .agg(n=("frame", "size"), f0=("frame", "min"), f1=("frame", "max"), srx=("rx", "sum"),
                         sry=("ry", "sum"), ax=("x", "sum"), ay=("y", "sum")).reset_index())
    return (pd.concat(cells, ignore_index=True), pd.concat(shapes, ignore_index=True),
            pd.concat(inst, ignore_index=True))


_BUILT: dict = {}


def _tables(db) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    c = db.source.cache
    names = [f"positions_trk/{t}_v{POSITIONS_VERSION}" for t in ("cells", "shapes", "instances")]
    if not all(c.has(n) for n in names):
        built = _build(db)
        for n, t in zip(names, built):
            c.build(n, lambda tmp, t=t: t.to_parquet(tmp, index=False), force=True)
    key = (id(db), str(c.dir))
    if key not in _BUILT:
        _BUILT[key] = tuple(pd.read_parquet(c.path(n)) for n in names)
    return _BUILT[key]


def cell_counts(db) -> pd.DataFrame:
    """Frames per (match, team, player, in possession, phase, cell), with how many were seen. Phase 'none' = an
    in-play frame outside SkillCorner's phases."""
    return _tables(db)[0].copy()


def shape_sums(db) -> pd.DataFrame:
    """Per (match, team, spell, player, in possession, phase, ball zone): frames, seen frames and sums of the player's
    position relative to the team's centre (`sx`, `sy`, squares `sxx`, `syy`), relative 0-1 (`srx`, `sry`) and
    absolute in the attacking frame (`ax`, `ay`). Zone -1 = ball position missing."""
    return _tables(db)[1].copy()


def instance_sums(db) -> pd.DataFrame:
    """Per (match, team, SkillCorner phase instance, the team's phase type, player): frames, first and last frame, and
    sums of relative (`srx`, `sry`) and pitch (`ax`, `ay`) position."""
    return _tables(db)[2].copy()


# -- position maps, templates, assignment ----------------------------------------------------------------------------
MIN_TEMPLATE_FRAMES = 3000     # 5 minutes of in-play time in that state, for a player-match to shape a template
TEMPLATE_EXCLUDE = {"SUB", "GK"}


def state_maps(cells: pd.DataFrame, keys=("match_id", "team_id", "player_id")) -> pd.DataFrame:
    """Frames per cell for every `keys` group and state: 'all', 'in', 'out' and each phase. One row per (keys, state)
    with a column per cell (`CELLS`), plus `n` (frames) and `seen` (seen frames)."""
    keys = list(keys)
    parts = [cells.assign(state="all"),
             cells.assign(state=np.where(cells.in_poss, "in", "out")),
             cells[cells.phase != "none"].assign(state=cells.phase)]
    long = pd.concat(parts, ignore_index=True)
    g = long.groupby(keys + ["state", "cell"], observed=True)[["n", "seen"]].sum().reset_index()
    wide = g.pivot_table(index=keys + ["state"], columns="cell", values="n", fill_value=0, aggfunc="sum")
    wide = wide.reindex(columns=CELLS, fill_value=0)
    tot = g.groupby(keys + ["state"])[["n", "seen"]].sum()
    return wide.join(tot).reset_index()


def shares(maps: pd.DataFrame) -> np.ndarray:
    a = maps[CELLS].to_numpy(dtype=float)
    return a / np.clip(a.sum(axis=1, keepdims=True), 1, None)


def hellinger(p: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Hellinger distance between each row of p (n x 25) and each row of q (k x 25): 0 identical, 1 disjoint."""
    s = np.sqrt(p) @ np.sqrt(q).T
    return np.sqrt(np.clip(1.0 - s, 0.0, None))


def player_match_maps(db) -> pd.DataFrame:
    """`state_maps` per player per match, with his SkillCorner role in that match and minutes played."""
    maps = state_maps(cell_counts(db))
    lu = db.df("""SELECT l.match_id, l.player_id, l.role_acronym AS role, l.short_name,
                         (l.end_frame - l.start_frame + 1) / m.fps / 60.0 AS minutes
                  FROM lineups l JOIN matches m USING (match_id) WHERE l.start_frame IS NOT NULL""")
    return maps.merge(lu, on=["match_id", "player_id"], how="left")


def templates(pmm: pd.DataFrame, exclude_match: int | None = None) -> pd.DataFrame:
    """Average map per (state, SkillCorner role): pooled frames of every player-match with that starting role and
    at least `MIN_TEMPLATE_FRAMES` in the state. `exclude_match` leaves one match out (for the out-of-sample check)."""
    t = pmm[~pmm.role.isin(TEMPLATE_EXCLUDE) & pmm.role.notna() & (pmm.n >= MIN_TEMPLATE_FRAMES)]
    if exclude_match is not None:
        t = t[t.match_id != exclude_match]
    g = t.groupby(["state", "role"])
    out = g[CELLS].sum()
    out[CELLS] = shares(out)
    out["players"] = g.size()
    return out.reset_index()


def assign(maps: pd.DataFrame, tmpl: pd.DataFrame) -> pd.DataFrame:
    """For each row of `maps` (any keys, a `state` column and the cell counts): the nearest template role of the same
    state by Hellinger distance, its distance, the runner-up and its distance."""
    out = []
    for state, part in maps.groupby("state"):
        t = tmpl[tmpl.state == state]
        if t.empty:
            continue
        d = hellinger(shares(part), t[CELLS].to_numpy(dtype=float))
        order = np.argsort(d, axis=1)
        roles = t.role.to_numpy()
        rows = np.arange(len(part))
        out.append(pd.DataFrame({"best": roles[order[:, 0]], "dist": d[rows, order[:, 0]],
                                 "second": roles[order[:, 1]] if d.shape[1] > 1 else None,
                                 "dist2": d[rows, order[:, 1]] if d.shape[1] > 1 else np.nan},
                                index=part.index))
    return maps.join(pd.concat(out)) if out else maps.assign(best=None, dist=np.nan, second=None, dist2=np.nan)


def assign_out_of_sample(pmm: pd.DataFrame) -> pd.DataFrame:
    """Every player-match map assigned with templates built from the other matches only."""
    parts = []
    for mid, part in pmm.groupby("match_id"):
        parts.append(assign(part, templates(pmm, exclude_match=int(mid))))
    return pd.concat(parts)


@R._memo
def assigned(db) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(player-match assignments, templates). Every player-match map in every state with the nearest template role
    (templates from all matches; `out_of_sample_check` gives the honest agreement figure)."""
    pmm = player_match_maps(db)
    tmpl = templates(pmm)
    return assign(pmm, tmpl), tmpl


@R._memo
def player_maps(db, player_id: int, mids: tuple | None = None) -> pd.DataFrame:
    """A player's maps over `mids` (all his matches when None), one row per state, assigned to the templates: his
    cells pooled over the matches, so a match counts by its frames."""
    c = cell_counts(db)
    c = c[c.player_id == int(player_id)]
    if mids is not None:
        c = c[c.match_id.isin(mids)]
    if c.empty:
        return pd.DataFrame()
    maps = state_maps(c.assign(k=0), keys=("k",)).drop(columns="k")
    return assign(maps, assigned(db)[1])


def out_of_sample_check(db) -> dict:
    """Agreement of tracking-assigned roles with SkillCorner's starting roles, each match assigned with templates
    from the other matches: exact role, and the same `stats.POSITION_OF` position. Starters' whole-match maps."""
    from .stats import POSITION_OF
    pmm = player_match_maps(db)
    a = assign_out_of_sample(pmm)
    out = {}
    for st in ("all", "in", "out"):
        e = a[(a.state == st) & ~a.role.isin(TEMPLATE_EXCLUDE) & (a.n >= MIN_TEMPLATE_FRAMES)]
        out[st] = {"n": int(len(e)), "exact": float((e.best == e.role).mean()),
                   "position": float((e.best.map(POSITION_OF) == e.role.map(POSITION_OF)).mean())}
    return out


MAIN_PHASES = ["build_up", "create", "finish", "high_block", "medium_block", "low_block"]
CONFIDENT = 0.10       # Hellinger margin to the runner-up: 0.18+ agreed with SkillCorner 96% of the time, under
CLOSE = 0.04           # 0.04 only 51% (16 Nov 2026, all-match maps of starters)


def confidence(dist: float, dist2: float) -> str:
    m = dist2 - dist
    if not np.isfinite(m):
        return ""
    return "clear" if m >= CONFIDENT else "likely" if m >= CLOSE else "close call"


@R._memo
def player_assignments(db) -> pd.DataFrame:
    """Per player and state over all his matches (his cells pooled): the nearest template role, distance, runner-up
    and confidence. Feeds the tracking-based positions in `stats` (comparison groups, roles)."""
    c = cell_counts(db)
    maps = state_maps(c, keys=("player_id",))
    a = assign(maps, assigned(db)[1])
    a["confidence"] = [confidence(d, d2) for d, d2 in zip(a.dist, a.dist2)]
    return a


# -- positions over match time (Sotudeh's talk: one label per match hides a player moved from right to left) --------
WINDOW_MIN = 5.0          # minutes of match clock per window
WINDOW_MIN_FRAMES = 600   # a window needs a minute of in-play time to be read
SWITCH_GAP = 0.05         # Hellinger: another role must be this much closer than his match role...
SWITCH_RUN = 2            # ...for this many windows in a row (10 minutes) to count as a move


def _window_rows(f: pd.DataFrame, mid: int, mr, tq: np.ndarray, roles: list) -> list[dict]:
    """One player's windows in one match (`f`: his `match_frames` rows with `minute` and `window`), each matched to
    the role templates, against his whole-match role `mr`."""
    rows = []
    for w, g in f.groupby("window"):
        if len(g) < WINDOW_MIN_FRAMES:
            continue
        counts = g.cell.value_counts().reindex(CELLS, fill_value=0).to_numpy(dtype=float)
        d = hellinger((counts / counts.sum())[None, :], tq)[0]
        o = np.argsort(d)
        m = mr if isinstance(mr, str) else roles[o[0]]
        d_match = float(d[roles.index(m)]) if m in roles else float(d[o[0]])
        rows.append({"match_id": mid, "window": int(w), "start_min": float(g.minute.min()),
                     "end_min": float(g.minute.max()), "f0": int(g.frame.min()), "f1": int(g.frame.max()),
                     "raw_role": roles[o[0]], "match_role": m, "second": roles[o[1]], "dist": float(d[o[0]]),
                     "dist2": float(d[o[1]]), "gap": d_match - float(d[o[0]]), "frames": int(len(g))})
    return rows


def _settle(w: pd.DataFrame, keys=("match_id",)) -> pd.DataFrame:
    """A window keeps the whole-match role unless SWITCH_RUN windows in a row read as the same other role by a clear
    margin; roles under football names."""
    from .formations import SLOT_LABEL
    w["role"] = w.match_role
    clear = (w.raw_role != w.match_role) & (w.gap >= SWITCH_GAP)
    for _, g in w.groupby(list(keys)):
        g = g.sort_values("window")
        run: list = []
        for i in list(g.index) + [None]:
            same = i is not None and clear[i] and run and w.at[run[-1], "raw_role"] == w.at[i, "raw_role"]                 and w.at[i, "window"] == w.at[run[-1], "window"] + 1
            if same:
                run.append(i)
                continue
            if len(run) >= SWITCH_RUN:
                w.loc[run, "role"] = w.loc[run, "raw_role"]
            run = [i] if i is not None and clear[i] else []
    for col in ("role", "raw_role", "second", "match_role"):
        w[col] = w[col].map(lambda r: SLOT_LABEL.get(r, r))
    return w


def _clocked(db, mid: int, f: pd.DataFrame) -> pd.DataFrame:
    clock = db.df(f"SELECT frame, period, period_time_s FROM frames WHERE match_id = {int(mid)}")
    f = f.merge(clock, on="frame", how="left")
    f["minute"] = f.period_time_s / 60 + 45 * (f.period - 1)
    f["window"] = (f.minute // WINDOW_MIN).astype("Int64")
    return f


def _templates(db) -> tuple[np.ndarray, list]:
    tmpl = assigned(db)[1]
    tmpl = tmpl[tmpl.state == "all"]
    return tmpl[CELLS].to_numpy(dtype=float), list(tmpl.role)


@R._memo
def player_windows(db, player_id: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """A player's role window by window: each `WINDOW_MIN` minutes of each match, his position map is matched to the
    role templates (whole-match templates, Hellinger distance, as `assign`). A window keeps the player's role for
    the whole match (`assigned`) unless at least `SWITCH_RUN` windows in a row read as the same other role, each by a
    clear margin (`SWITCH_GAP` closer than his match role). Why (Ben, 16 Nov): with every window labelled on its own,
    Halloran (LW and RW on the team sheet) showed 10 minutes at CF from two windows ten minutes apart, each a near
    call against LF/LW; a real move (right wing to left at half-time) lasts longer than a window. Returns (windows: match_id, window, start_min, end_min, f0, f1, role, raw_role, dist, dist2, frames;
    frames: match_id, frame, minute, x, y, in_poss, window, role), every 5th in-play frame, attacking frame."""
    c = cell_counts(db)
    mids = sorted(int(m) for m in c[c.player_id == int(player_id)].match_id.unique())
    tq, roles = _templates(db)
    a = assigned(db)[0]
    mrole = a[(a.state == "all") & (a.player_id == int(player_id))].set_index("match_id").best.to_dict()
    wins, frames = [], []
    for mid in mids:
        f = match_frames(db, mid)
        f = f[f.player_id == int(player_id)]
        if f.empty:
            continue
        f = _clocked(db, mid, f)
        wins += _window_rows(f, mid, mrole.get(mid), tq, roles)
        frames.append(f[f.frame % 5 == 0][["frame", "minute", "x", "y", "in_poss", "window", "cell"]].assign(match_id=mid))
    w = pd.DataFrame(wins)
    if w.empty:
        return w, pd.DataFrame()
    w = _settle(w)
    fr = pd.concat(frames, ignore_index=True)
    fr = fr.merge(w[["match_id", "window", "role"]], on=["match_id", "window"], how="left")
    return w, fr


WINDOWS_VERSION = 1    # bump when match_windows' result changes (its disk cache carries it)


@R._memo
def match_windows(db, mid: int) -> pd.DataFrame:
    """`_match_windows`, kept on disk per match (`R.disk`)."""
    return R.disk(db, f"windows/{int(mid)}_v{WINDOWS_VERSION}", lambda: _match_windows(db, mid))


def _match_windows(db, mid: int) -> pd.DataFrame:
    """`player_windows`' windows for every outfield player of one match at once (one `match_frames` read, not one
    per player and match: 0.4 s against 27 s for a match's 34 players, 18 Nov), with player_id. Playback's hover
    names a player's role at the moment from it."""
    f = match_frames(db, mid)
    if f.empty:
        return pd.DataFrame()
    f = _clocked(db, mid, f)
    tq, roles = _templates(db)
    a = assigned(db)[0]
    mrole = a[(a.state == "all") & (a.match_id == int(mid))].set_index("player_id").best.to_dict()
    rows = []
    for pid, g in f.groupby("player_id"):
        rows += [dict(r, player_id=int(pid)) for r in _window_rows(g, int(mid), mrole.get(pid), tq, roles)]
    w = pd.DataFrame(rows)
    return _settle(w, keys=("match_id", "player_id")) if len(w) else w


def positions_played(windows: pd.DataFrame, min_share: float = 0.1) -> pd.DataFrame:
    """His roles over all windows: minutes of play (in-play time), matches, share; roles under `min_share` of his
    time are kept but flagged `minor`."""
    if windows.empty:
        return pd.DataFrame(columns=["role", "minutes", "matches", "share", "minor"])
    g = windows.groupby("role").agg(minutes=("frames", lambda s: s.sum() / 600.0),
                                    matches=("match_id", "nunique")).reset_index()
    g["share"] = g.minutes / g.minutes.sum()
    g["minor"] = g.share < min_share
    return g.sort_values("minutes", ascending=False).reset_index(drop=True)

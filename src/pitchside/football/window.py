"""Playback data for the player (`pitchside.player`): one half of a match, sent in 30 s chunks, plus the match strip.

Why chunks (measured 17 Nov on match 1874553; PLAN.md phase 2, "Loading"): reading any span up to a half from the
frame-sorted positions takes 23-35 ms, but the browser payload grows with the span, about 5.4 KB per second of play
(a half is 20 MB and 14 s to build). So a half is cut into 30 s chunks from its first frame. Each chunk is built once
(an LRU of `CHUNK_CACHE` per data fingerprint) as a JSON string, and the player is sent the chunk holding the
playhead and one either side; it asks for the next set when the playhead crosses into a new chunk.

Frame count is time in the player's timing rule, so a half's frames must be consecutive with `period_time_s` exactly
(frame - first) / fps: `halves` checks both and raises otherwise (true of all 20 Cup matches, 17 Nov). Frames with no
positions (broadcast replays and camera cuts, `is_empty`) stay in as empty rows.

Coordinates are the tracking frame (fixed ends). Event coordinates from `report.py` are in the attacking frame and are
turned back with the team's direction that half (`to_tracking`).
"""
from __future__ import annotations

import functools
import json
import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import facing as FA
from . import frames as FR
from . import pose as PO
from . import report as R

CHUNK_S = 30
CHUNK_CACHE = 64                     # chunks kept per process: 64 x 30 s = 32 min of play, about 13 MB of JSON
PERIOD_START_S = {1: 0, 2: 45 * 60, 3: 90 * 60, 4: 105 * 60}   # match clock at the start of each period
# strip run kinds: who has the ball, or no tracking at all (a broadcast replay or camera cut)
HOME_BALL, AWAY_BALL, NO_BALL, NO_TRACKING = 0, 1, 2, 3
MARKER_TYPES = {"goal": "goal", "shot": "shot", "line_break": "line-breaking pass", "run_behind": "run in behind",
                "regain": "regain"}
ARROW_HOLD_S = 2                     # how long after an event its arrow stays drawn when it has no end frame


@dataclass(frozen=True)
class Half:
    match_id: int
    period: int
    first: int                       # first and last frame of the period
    last: int
    fps: float
    clock0: float                    # match clock (s) at the first frame
    home_dir: int                    # +1 when the home team attacks towards +x this period, else -1

    @property
    def chunk_len(self) -> int:
        return int(round(CHUNK_S * self.fps))

    @property
    def n_chunks(self) -> int:
        return (self.last - self.first) // self.chunk_len + 1

    def chunk_of(self, frame: int) -> int:
        return min(self.n_chunks - 1, max(0, (int(frame) - self.first) // self.chunk_len))

    def chunk_range(self, k: int) -> tuple[int, int]:
        if not 0 <= k < self.n_chunks:
            raise ValueError(f"chunk {k} outside 0-{self.n_chunks - 1} for match {self.match_id} period {self.period}")
        f0 = self.first + k * self.chunk_len
        return f0, min(self.last, f0 + self.chunk_len - 1)

    def clock(self, frame: int) -> str:
        """Match clock at `frame` as m:ss (exact: frames are 1/fps apart within a half)."""
        s = int(math.floor(self.clock0 + (int(frame) - self.first) / self.fps + 1e-9))
        return f"{s // 60}:{s % 60:02d}"

    def team_dir(self, team: int) -> int:
        """+1 when `team` (0 home, 1 away) attacks towards +x this period."""
        return self.home_dir if team == 0 else -self.home_dir


@R._memo
def halves(db, mid: int) -> dict[int, Half]:
    """The match's periods, checked: consecutive frames and a period clock that steps exactly 1/fps."""
    m = R.info(db, mid)
    sides = db.df(f"SELECT * FROM matches WHERE match_id = {int(mid)}").iloc[0]
    g = _period_rows(db, mid, m.fps)
    out = {}
    for r in g.itertuples():
        p = int(r.period)
        if r.n != r.last - r.first + 1:
            raise ValueError(f"match {mid} period {p}: {r.n} frames between {r.first} and {r.last}, not consecutive")
        if r.drift > 1e-6:
            raise ValueError(f"match {mid} period {p}: period_time_s strays {r.drift:.3f} s from frame / fps")
        side = sides.get(f"home_side_{p}")
        if side not in ("left_to_right", "right_to_left"):
            raise ValueError(f"match {mid} period {p}: home_side_{p} is {side!r}")
        out[p] = Half(int(mid), p, int(r.first), int(r.last), float(m.fps),
                      PERIOD_START_S.get(p, 0) + float(r.t0), 1 if side == "left_to_right" else -1)
    return out


def _period_rows(db, mid: int, fps: float) -> pd.DataFrame:
    return db.df(f"""
        WITH f AS (SELECT period, frame, period_time_s,
                          first_value(frame) OVER w AS f0, first_value(period_time_s) OVER w AS t0
                   FROM frames WHERE match_id = {int(mid)}
                   WINDOW w AS (PARTITION BY period ORDER BY frame))
        SELECT period, min(frame) AS first, max(frame) AS last, count(*) AS n, any_value(t0) AS t0,
               max(abs(period_time_s - t0 - (frame - f0) / {float(fps)})) AS drift
        FROM f GROUP BY period ORDER BY period""")


@R._memo
def players(db, mid: int, period: int) -> pd.DataFrame:
    """Everyone with a position in the half, home team first, by shirt number: player_id, team (0 home, 1 away),
    number, name, role (SkillCorner's label), match_role (the tracking role in this match, where read), gk, his
    line in the team's shape with and without the ball in each spell of his team (`line_in`, `line_out`: lists, one
    entry per spell of an unchanged eleven, `spells`; 1 = back line; None where he wasn't on, for goalkeepers and
    where not read; `formation_detect.spell_lines`), which Playback's formation lines and back line draw from, and
    `moves`: where his role over match time (`positions.match_windows`) left or came back to his match role, as
    [first frame, role or None (back to his match role), match minute] (empty when it never did)."""
    h = halves(db, mid)[period]
    m = R.info(db, mid)
    ids = db.df("SELECT DISTINCT player_id FROM positions WHERE match_id = ? AND frame BETWEEN ? AND ?",
                [int(mid), h.first, h.last]).player_id
    lu = FR.lineup(db, mid)
    lu = lu[lu.player_id.isin(ids)].copy()
    lu["team"] = (lu.team_id != m.home_id).astype(int)
    lu["match_role"] = _match_roles(db, mid, lu)
    gk = set(db.df("SELECT player_id FROM lineups WHERE match_id = ? AND is_goalkeeper", [int(mid)]).player_id)
    lu["gk"] = lu.player_id.isin(gk)
    lines = _player_lines(db, mid, lu)
    lu = lu.merge(lines, on="player_id", how="left")
    mv = _moves(db, mid)
    lu["moves"] = [mv.get(int(p), []) for p in lu.player_id]
    lu = lu.sort_values(["team", "number"], na_position="last")
    return lu.rename(columns={"player": "name"})[["player_id", "team_id", "team", "number", "name", "role",
                                                  "match_role", "gk", "line_in", "line_out", "moves"]]         .reset_index(drop=True)


def spells(db, mid: int) -> list[list[int]]:
    """Per team (home, away): the frames where its eleven changed (`positions.spell_cuts`); a frame's spell is how
    many of these come at or before it."""
    from .positions import spell_cuts
    m = R.info(db, mid)
    cuts = spell_cuts(db, int(mid))
    return [[int(f) for f in cuts.get(int(t), [])] for t in (m.home_id, m.away_id)]


def _player_lines(db, mid: int, lu: pd.DataFrame) -> pd.DataFrame:
    """`formation_detect.spell_lines` for both teams: per player, `line_in` and `line_out` as lists with one entry
    per spell of his team (None where he wasn't on or it wasn't read; all None when the source has no SkillCorner
    events, which the shapes need)."""
    from . import formation_detect as FD
    m = R.info(db, mid)
    cuts = dict(zip((m.home_id, m.away_id), spells(db, mid)))
    rows = []
    for tid, g in lu.groupby("team_id"):
        n = len(cuts.get(int(tid), [])) + 1
        by = {}
        if R.supported(db):
            _, ln = FD.spell_lines(db, int(tid), int(mid))
            by = {(int(r.spell), int(r.player_id)): r for r in ln.itertuples()}
        for p in g.player_id:
            rows.append({"player_id": int(p), **{c: [_line(getattr(by[(s, int(p))], c)) if (s, int(p)) in by else None
                                                     for s in range(n)] for c in ("line_in", "line_out")}})
    return pd.DataFrame(rows, columns=["player_id", "line_in", "line_out"])


def _moves(db, mid: int) -> dict[int, list]:
    """Per player: [first frame, role or None, match minute] at each change of his role over match time
    (`positions.match_windows`), None meaning back to his whole-match role."""
    from .positions import match_windows
    if not R.supported(db):
        return {}
    w = match_windows(db, int(mid))
    out: dict[int, list] = {}
    for pid, g in (w.sort_values(["player_id", "window"]).groupby("player_id") if len(w) else []):
        last = None
        for r in g.itertuples():
            now = r.role if r.role != r.match_role else None
            if now != last:
                out.setdefault(int(pid), []).append([int(r.f0), now, round(float(r.start_min), 2)])
                last = now
    return out


def _match_roles(db, mid: int, lu: pd.DataFrame) -> pd.Series:
    """The tracking role per player (`formation_detect.match_roles`), NaN where it isn't read (e.g. no events)."""
    from . import formation_detect as FD
    if not R.supported(db):
        return pd.Series(np.nan, index=lu.index)
    roles = pd.concat([FD.match_roles(db, int(t), (int(mid),)) for t in lu.team_id.unique()], ignore_index=True)
    look = dict(zip(roles.player_id, roles.role)) if len(roles) else {}
    return lu.player_id.map(look)


def _grid(values: pd.Series, fi: np.ndarray, pj: np.ndarray, n: int, p: int, digits: int,
          empty: np.ndarray | None = None) -> list:
    """n rows of p values (None where missing); rows flagged in `empty` become a single None."""
    g = np.full((n, p), np.nan)
    g[fi, pj] = values.to_numpy(float)
    g = np.round(g, digits)
    out = g.astype(object)
    out[np.isnan(g)] = None
    if digits == 0:
        out[~np.isnan(g)] = g[~np.isnan(g)].astype(int)
    rows = out.tolist()
    if empty is not None:
        rows = [None if e else r for r, e in zip(rows, empty)]
    return rows


def _ball_rows(fr: pd.DataFrame) -> list:
    """[x, y, z, seen] per frame, or None where the ball has no position. Seen is kept apart from the position because
    an estimated ball is drawn differently: its path between sightings is SkillCorner's guess (17 Nov: Ben saw the
    ball curve "for no reason"; the long smooth arcs were estimated stretches)."""
    det = fr["ball_detected"] if "ball_detected" in fr else pd.Series(pd.NA, index=fr.index)
    out = []
    for x, y, z, d in zip(fr.ball_x, fr.ball_y, fr.ball_z, det):
        if pd.isna(x) or pd.isna(y):
            out.append(None)
            continue
        out.append([round(float(x), 2), round(float(y), 2), None if pd.isna(z) else round(float(z), 2),
                    None if pd.isna(d) else int(bool(d))])
    return out


@functools.lru_cache(maxsize=CHUNK_CACHE)
def chunk_json(db, mid: int, period: int, k: int) -> str:
    """Chunk k of the half as a JSON string (immutable, so the cached copy can't be changed by a caller):
    {k, f0, n, p, x, y, seen, unseen, speed, ball, cam}. `p` lists the players (indexes into `players()`) with a
    position somewhere in the chunk; each frame's row holds a value per player in `p`, or is null when the frame has
    no positions at all (a broadcast replay or camera cut). Both keep the payload small: 26% of Cup frames have no
    positions, and second halves list ten more players than are ever on the pitch at once (17 Nov: a second-half
    payload was 767 KB with full rows, against a 600 KB target). Positions to the centimetre; speed in m/s to 0.1;
    unseen seconds to 0.1 (null when not known); ball [x, y, z, seen] (seen 1 when the camera saw it, 0 when
    SkillCorner estimated it, null when the source doesn't say) or null; cam the camera view's corners."""
    h = halves(db, mid)[period]
    f0, f1 = h.chunk_range(k)
    pos, fr = FR.window(db, mid, f0, f1)
    n = f1 - f0 + 1
    if len(fr) != n or (fr.frame.to_numpy() != np.arange(f0, f1 + 1)).any():
        raise ValueError(f"match {mid} frames {f0}-{f1}: {len(fr)} rows, not every frame")
    pl = players(db, mid, period)
    index = {int(p): j for j, p in enumerate(pl.player_id)}
    pos = pos[pos.player_id.isin(index)]
    present = sorted({index[int(p)] for p in pos.player_id.unique()})
    col = {j: q for q, j in enumerate(present)}
    fi = (pos.frame.to_numpy() - f0).astype(int)
    pj = np.array([col[index[int(p)]] for p in pos.player_id], dtype=int)
    p = len(present)
    empty = np.ones(n, dtype=bool)
    empty[fi] = False
    seen = _grid(pos.seen, fi, pj, n, p, 0, empty)
    unseen = _grid(pos.unseen_s.where(pos.seen == 0, 0.0), fi, pj, n, p, 1, empty)
    ball = _ball_rows(fr)
    cam_cols = list(FR.CAMERA)
    cam = (_grid(pd.Series(fr[cam_cols].to_numpy(float).ravel()), np.repeat(np.arange(n), 8),
                 np.tile(np.arange(8), n), n, 8, 1))
    cam = [None if all(v is None for v in row) else row for row in cam]
    out = {
        "k": int(k), "f0": int(f0), "n": int(n), "p": present,
        "x": _grid(pos.x, fi, pj, n, p, 2, empty), "y": _grid(pos.y, fi, pj, n, p, 2, empty), "seen": seen,
        "unseen": unseen, "speed": _grid(pos.speed, fi, pj, n, p, 1, empty), "ball": ball, "cam": cam,
    }
    out["ph"] = phase_rows(db, mid, f0, f1)
    if int(mid) in FA.facing_matches(db):        # real facing (body pose), whole degrees, where the source has it
        fc = db.df(f"""SELECT frame, player_id, facing_deg FROM facing
                       WHERE match_id = {int(mid)} AND frame BETWEEN {f0} AND {f1}""")
        fc = fc.merge(pos[["frame", "player_id"]], on=["frame", "player_id"])    # only where he's drawn
        g = np.full((n, p), np.nan)
        g[(fc.frame.to_numpy() - f0).astype(int), [col[index[int(q)]] for q in fc.player_id]] = fc.facing_deg
        out["face"] = [None if e else FA.encode_row(r) for r, e in zip(g, empty)]
    return json.dumps(out, separators=(",", ":"))


def phase_rows(db, mid: int, f0: int, f1: int) -> list:
    """SkillCorner's phase instances overlapping frames f0..f1, in order: [first frame, last frame, team in possession
    (0 home, 1 away), its phase, the other team's phase]. Neighbouring instances share their boundary frame; a frame
    takes the latest instance starting at or before it, as the adapter's ASOF join does. Empty where the source has no
    phases."""
    if not db.has_view("phases"):
        return []
    m = R.info(db, mid)
    ph = db.df(f"""SELECT frame_start, frame_end, team_in_possession_id, in_possession_phase, out_of_possession_phase
                   FROM phases WHERE match_id = {int(mid)} AND frame_start <= {int(f1)} AND frame_end >= {int(f0)}
                   ORDER BY frame_start""")
    return [[int(r.frame_start), int(r.frame_end), 0 if int(r.team_in_possession_id) == m.home_id else 1,
             str(r.in_possession_phase), str(r.out_of_possession_phase)] for r in ph.itertuples()]


def phase_at(rows: list, frame: int, team: int) -> str | None:
    """Team `team`'s phase at `frame` from `phase_rows` (the player's `phaseAt`), or None outside every instance."""
    at = None
    for r in rows:
        if r[0] <= frame <= r[1]:
            at = r
    if at is None:
        return None
    return at[3] if at[2] == team else at[4]


def chunks_around(h: Half, frame: int) -> list[int]:
    """The chunk holding `frame` and one either side (inside the half)."""
    k = h.chunk_of(frame)
    return [c for c in (k - 1, k, k + 1) if 0 <= c < h.n_chunks]


@R._memo
def runs(db, mid: int, period: int) -> pd.DataFrame:
    """The half as runs of frames: f0, f1, kind (HOME_BALL, AWAY_BALL, NO_BALL, or NO_TRACKING, which wins)."""
    m = R.info(db, mid)
    h = halves(db, mid)[period]
    ball = (f"WHEN possession_team_id = {m.home_id} THEN {HOME_BALL} "
            f"WHEN possession_team_id = {m.away_id} THEN {AWAY_BALL} "
            if "possession_team_id" in FR._columns(db, "frames") else "")
    return db.df(f"""
        WITH f AS (SELECT frame, CASE WHEN is_empty THEN {NO_TRACKING} {ball}ELSE {NO_BALL} END AS kind
                   FROM frames WHERE match_id = ? AND frame BETWEEN ? AND ?),
             g AS (SELECT frame, kind, frame - row_number() OVER (PARTITION BY kind ORDER BY frame) AS grp FROM f)
        SELECT min(frame) AS f0, max(frame) AS f1, kind FROM g GROUP BY kind, grp ORDER BY f0""",
                 [int(mid), h.first, h.last])


def to_tracking(x, y, direction: int):
    """Attacking-frame coordinates (the team attacks +x) to the tracking frame, for a team attacking `direction`."""
    return x * direction, y * direction


@R._memo
def markers(db, mid: int, period: int) -> pd.DataFrame:
    """Key events in the half for the strip, in time order: f (the event's frame), t (MARKER_TYPES key), team (0/1),
    label ('#9 Name, shot, 34:12'), arrow x0, y0, x1, y1 in the tracking frame (NaN when none) and f1 (last frame
    the arrow is drawn). Empty when the source has no SkillCorner-style events."""
    cols = ["f", "t", "team", "label", "x0", "y0", "x1", "y1", "f1", "event_id"]
    if not R.supported(db):
        return pd.DataFrame(columns=cols)
    h = halves(db, mid)[period]
    m = R.info(db, mid)
    hold = int(ARROW_HOLD_S * h.fps)
    team = lambda tid: 0 if int(tid) == m.home_id else 1   # noqa: E731
    lu = FR.lineup(db, mid)
    name = {int(r.player_id): r.label for r in lu.itertuples()}
    rows = []

    def add(f, t, tm, who, x0=np.nan, y0=np.nan, x1=np.nan, y1=np.nan, f1=None, eid=None, what=None):
        lead = name.get(int(who), "unknown") if pd.notna(who) else "unknown"
        rows.append({"f": int(f), "t": t, "team": tm, "label": f"{lead}, {what or MARKER_TYPES[t]}, {h.clock(f)}",
                     "x0": x0, "y0": y0, "x1": x1, "y1": y1, "f1": int(f1 if f1 is not None else f + hold),
                     "event_id": eid})

    def inside(df, col="frame"):
        return df[(df.period == period) & df[col].between(h.first, h.last)]

    goal_x = m.length / 2
    shots = inside(R.shots(db, mid))
    for r in shots.itertuples():
        tm = team(r.team_id)
        x0, y0 = to_tracking(r.x, r.y, h.team_dir(tm))
        gx, gy = to_tracking(goal_x, 0.0, h.team_dir(tm))
        add(r.frame, "goal" if r.goal else "shot", tm, r.player_id, x0, y0, gx, gy, eid=r.event_id)
    goals = inside(R.goals(db, mid))
    for r in goals[~goals.event_id.isin(shots.event_id) | goals.own_goal].itertuples():   # own goals, unshot goals
        add(r.frame, "goal", team(r.team_id), r.player_id, eid=r.event_id,
            what="own goal" if r.own_goal else "goal")
    p = inside(R.passes(db, mid))
    p = p[p.first_line_break | p.second_last_line_break | p.last_line_break]
    for r in p.itertuples():
        tm = team(r.team_id)
        x0, y0 = to_tracking(r.x0, r.y0, h.team_dir(tm))
        x1, y1 = to_tracking(r.x1, r.y1, h.team_dir(tm))
        add(r.frame, "line_break", tm, r.player_id, x0, y0, x1, y1, eid=r.event_id)
    starts = ", ".join(f"'{s}'" for s in R.REGAIN_STARTS)
    ev = db.df(f"""SELECT event_id, frame_start, frame_end, period, team_id, player_id, start_x, start_y, end_x, end_y,
                          CASE WHEN type = 'off_ball_run' THEN 'run_behind' ELSE 'regain' END AS t
                   FROM events WHERE match_id = ? AND period = ? AND frame_start BETWEEN ? AND ?
                     AND ((type = 'off_ball_run' AND subtype = 'behind')
                          OR (type = 'player_possession' AND start_type IN ({starts})))""",
               [int(mid), int(period), h.first, h.last])
    for r in ev.itertuples():
        if r.t == "run_behind":
            add(r.frame_start, "run_behind", team(r.team_id), r.player_id, r.start_x, r.start_y, r.end_x, r.end_y,
                f1=max(int(r.frame_end), int(r.frame_start) + hold), eid=r.event_id)
        else:
            add(r.frame_start, "regain", team(r.team_id), r.player_id, eid=r.event_id)
    out = pd.DataFrame(rows, columns=cols)
    return out.sort_values(["f", "t"], kind="stable").reset_index(drop=True)


@functools.lru_cache(maxsize=16)
def strip_data(db, mid: int) -> dict:
    """The match strip for the player, the whole match (17 Nov: a strip of one half showed Ben 3 of a match's 5
    goals): halves [{period, first, last, clock0}], runs [[f0, f1, kind]] covering each half, and markers
    [{f, t, team, label, a, f1, p}] with p the marker's period. Cached and shared: read it, never change it (it goes
    straight into the payload)."""
    arrow = lambda row: None if pd.isna(row.x0) or pd.isna(row.x1) else [   # noqa: E731
        round(float(row.x0), 2), round(float(row.y0), 2), round(float(row.x1), 2), round(float(row.y1), 2)]
    out = {"halves": [], "runs": [], "markers": []}
    for period, h in sorted(halves(db, mid).items()):
        out["halves"].append({"period": period, "first": h.first, "last": h.last, "clock0": h.clock0})
        out["runs"] += runs(db, mid, period)[["f0", "f1", "kind"]].astype(int).values.tolist()
        out["markers"] += [{"f": int(row.f), "t": row.t, "team": int(row.team), "label": row.label, "a": arrow(row),
                            "f1": int(row.f1), "p": period} for row in markers(db, mid, period).itertuples()]
    return out


def _plain(v):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) or v is pd.NA else v


def _line(v) -> int | None:
    v = _plain(v)
    return None if v is None else int(v)


# What a payload may weigh: the chunks around the playhead (17 Nov), and with a clicked player's body pose 650 KB
# (Ben, 18 Nov: his pose took the worst pose-match payload from 566 to 639 KB). Tests check every window of every half.
CAP, CAP_WITH_POSE = 600_000, 650_000


def payload(db, mid: int, period: int, around: int, *, version: str, seek: dict | None, opts: dict,
            style: dict, extra_markers: list | None = None, pose_player: int | None = None,
            pose_auto: bool = False, selected: int | None = None) -> dict:
    """The player's payload (`pitchside.player.PAYLOAD_KEYS`) for one half, with the chunks around frame `around`.
    `version` names the data (the source's cache fingerprint) so the player never mixes chunks from two versions.
    `extra_markers` (the event finder's `playlist`) join the strip's markers in frame order; the cached strip itself
    is never changed. `pose_player`: the clicked player, whose body pose rides along where the match has it."""
    strip = strip_data(db, mid)
    if extra_markers:
        strip = {**strip, "markers": sorted(strip["markers"] + list(extra_markers), key=lambda x: x["f"])}
    h = halves(db, mid)[period]
    m = R.info(db, mid)
    pl = players(db, mid, period)
    return {
        "id": f"{version}:{int(mid)}:{int(period)}", "fps": h.fps, "length": m.length, "width": m.width,
        "first": h.first, "last": h.last, "clock0": h.clock0, "period": int(period), "home_dir": h.home_dir,
        "chunk_len": h.chunk_len, "teams": [m.home, m.away],
        "players": [{"id": int(r.player_id), "team": int(r.team),
                     "number": None if pd.isna(r.number) else int(r.number), "name": _plain(r.name),
                     "role": _plain(r.role), "match_role": _plain(r.match_role), "gk": bool(r.gk),
                     "line_in": list(r.line_in), "line_out": list(r.line_out), "moves": list(r.moves)}
                    for r in pl.itertuples()],
        "spells": spells(db, mid),
        "chunks": [{"k": k, "data": chunk_json(db, mid, period, k)} for k in chunks_around(h, around)],
        "pose": PO.chunks(db, mid, [(k, *h.chunk_range(k)) for k in chunks_around(h, around)], pose_player,
                          pose_auto),
        "strip": strip, "seek": seek, "opts": opts, "style": style,
        "facing": FA.table_payload(FA.miss_table(db)) if FA.has_facing(db) else None,
        "usual": usual(db, mid),
        "selected": int(selected) if selected is not None and int(selected) in set(pl.player_id.astype(int)) else None,
    }


def usual(db, mid: int) -> list | None:
    """The typical-shape ghost's spots for both teams (`formation_detect.usual_spots`), compacted for the payload:
    [home, away], each {roles: [ten role names], keys: {key: [own (1/0), x1, y1, ... x10, y10]}} in the attacking
    frame to 0.1 m (None where the source has no spot for a role). None when the source has no events (no roles)."""
    from . import formation_detect as FD
    if not R.supported(db):
        return None
    m = R.info(db, mid)
    out = []
    for tid in (m.home_id, m.away_id):
        u = FD.usual_spots(db, int(tid))
        rnd = lambda v: None if v is None else round(v, 1)   # noqa: E731
        out.append({"roles": u["roles"],
                    "keys": {k: [int(v["own"])] + [rnd(c) for xy in zip(v["x"], v["y"]) for c in xy]
                             for k, v in u["keys"].items()}})
    return out


def half_of(db, mid: int, frame: int) -> Half | None:
    """The half holding `frame`, or None (half-time, or outside the match)."""
    return next((h for h in halves(db, mid).values() if h.first <= int(frame) <= h.last), None)


@R._memo
def _team_mids(db, team_id: int) -> tuple:
    return tuple(int(m) for m in db.df(f"SELECT DISTINCT match_id FROM lineups WHERE team_id = {int(team_id)}")
                 .sort_values("match_id").match_id)


@R._memo   # asked again on every rerun of the Playback section's fragment (each new chunk, each stop)
def moment(db, mid: int, frame: int) -> dict:
    """What the takeaways under the pitch say about one frame (football/takeaways.py `moment`):
    - clock, half, possession team and how long it has had the ball (from the strip's runs), the player on the ball
      (the player possession event covering the frame);
    - the defending team's back line: the deepest line of its ten outfield players' shape at this frame
      (`formation_detect.match_lines`, the same reading as the Formations pitches), in metres from halfway in its
      attacking frame, against its average in this out-of-possession phase over its matches (`role_lines`, the
      Formations strips' figure), and how many of those players are estimated;
    - how many defending outfield players are goal-side of the ball.
    Missing pieces are None (no possession, no tracking, fewer than ten outfield players)."""
    from . import formation_detect as FD
    m = R.info(db, mid)
    h = half_of(db, mid, frame)
    out = {"frame": int(frame), "clock": None, "period": None, "tracked": False, "team": None, "team_name": None,
           "held_s": None, "since_cut": False, "carrier": None, "phase_out": None, "defending": None, "back_line": None,
           "usual_back_line": None, "usual_key": None, "estimated": None, "outfield": None, "goal_side": None}
    if h is None:
        return out
    out.update(clock=h.clock(frame), period=h.period)
    fr = db.df(f"SELECT * FROM frames WHERE match_id = {int(mid)} AND frame = {int(frame)}").iloc[0]
    team = fr.get("possession_team_id")
    team = None if team is None or pd.isna(team) else int(team)
    out["phase_out"] = fr.get("phase_out_of_possession") if pd.notna(fr.get("phase_out_of_possession")) else None
    if team is not None:
        r = runs(db, mid, h.period)
        run = r[(r.f0 <= frame) & (r.f1 >= frame)]
        if len(run) and int(run.kind.iloc[0]) in (HOME_BALL, AWAY_BALL):
            start = int(run.f0.iloc[0])
            out["held_s"] = (int(frame) - start) / h.fps
            # who had the ball during a broadcast cut isn't known, so the count starts when tracking resumed
            before = r[r.f1 == start - 1]
            out["since_cut"] = bool(len(before) and int(before.kind.iloc[0]) == NO_TRACKING)
        out.update(team=team, team_name=m.name(team))
        if R.supported(db):
            c = db.df(f"""SELECT player_id FROM events WHERE match_id = {int(mid)} AND type = 'player_possession'
                          AND team_id = {team} AND frame_start <= {int(frame)} AND frame_end >= {int(frame)}
                          ORDER BY frame_start DESC LIMIT 1""")
            if len(c):
                lu = FR.lineup(db, mid)
                out["carrier"] = dict(zip(lu.player_id, lu.label)).get(int(c.player_id.iloc[0]))
    pos, _ = FR.window(db, mid, frame, frame)
    out["tracked"] = len(pos) > 0
    if team is None or not len(pos) or pd.isna(fr.ball_x):
        return out
    defending = m.away_id if team == m.home_id else m.home_id
    gk = set(db.df(f"SELECT player_id FROM lineups WHERE match_id = {int(mid)} AND is_goalkeeper").player_id)
    d = pos[(pos.team_id == defending) & ~pos.player_id.isin(gk)]
    side = h.team_dir(0 if defending == m.home_id else 1)
    x, y = d.x.to_numpy(float) * side, d.y.to_numpy(float) * side
    bx = float(fr.ball_x) * side
    out.update(defending=m.name(defending), outfield=len(d), estimated=int((d.seen == 0).sum()),
               goal_side=int((x < bx).sum()))
    if len(d) == 10:
        lines = FD.match_lines(x, y)
        if lines.get("slots") is not None:
            back = [xi for xi, s in zip(x, lines["slots"]) if str(s).startswith("1")]
            out["back_line"] = float(np.mean(back)) if back else None
    key = FD.PHASE_KEY.get(out["phase_out"], "Out of possession")
    ln = FD.role_lines(FD.role_shapes(db, defending, _team_mids(db, defending))[0])
    row = ln[ln.key == key]
    if not len(row):
        key, row = "Out of possession", ln[ln.key == "Out of possession"]
    if len(row):
        out.update(usual_back_line=float(row.back_line.iloc[0]), usual_key=key)
    return out


@R._memo
def layer_facts(db, mid: int, frame: int, bl: str, seen_only: bool) -> list[dict]:
    """What the team layers draw at one frame, per team (0 home, 1 away), measured with `geometry.py` as the player
    measures them (tests/test_geometry.py checks the two agree): {name, has_ball, hidden (outfielders "seen only"
    hides: then nothing is measured, as nothing is drawn), outfield, back_line (height in metres from halfway, by the
    `bl` definition, or None), back_n, length, width (the block outline's extent)}. Lines come from the shape with the
    ball for the team that has it, without it otherwise, in the frame's spell, as the player draws them. Empty when
    the frame has no tracking or isn't inside a half."""
    from . import geometry as G
    from .positions import spell_at
    h = half_of(db, mid, frame)
    if h is None:
        return []
    pos, fr = FR.window(db, mid, frame, frame)
    if not len(pos):
        return []
    m = R.info(db, mid)
    poss = fr.iloc[0].get("possession_team_id")
    poss = None if poss is None or pd.isna(poss) else int(poss)
    pl = players(db, mid, h.period).set_index("player_id")
    pos = pos[pos.player_id.isin(pl.index)].sort_values("player_id")
    out, cuts = [], spells(db, mid)
    for team, tid in ((0, m.home_id), (1, m.away_id)):
        sp = int(spell_at(np.array(cuts[team], dtype=np.int64), int(frame)))
        o = pos[(pos.team_id == tid) & ~pos.player_id.map(pl.gk).astype(bool)]
        has_ball = poss == tid
        row = {"name": m.home if team == 0 else m.away, "has_ball": has_ball, "outfield": len(o),
               "hidden": int((o.seen == 0).sum()) if seen_only else 0, "back_line": None, "back_n": 0,
               "length": None, "width": None}
        if len(o) and not row["hidden"]:
            d = h.team_dir(team)
            lines = [v[sp] for v in o.player_id.map(pl.line_in if has_ball else pl.line_out)]
            idx, ht = G.back_line(o.x, o.y, d, lines=lines, how=bl)
            length, width = G.block(o.x, o.y, d)
            row.update(back_line=ht, back_n=len(idx), length=length, width=width)
        out.append(row)
    return out


def space_facts(db, mid: int, frame: int, mode: str, project: bool, seen_only: bool, power: float = 2) -> dict | None:
    """What the space control layer draws at one frame, measured with `geometry.space_shares` from the positions the
    player draws (everyone in the payload, goalkeepers too) and the cleaned vx/vy, which the player's central
    difference equals within 0.01 m/s (velocities move the influence model's zones; with `project`, the Voronoi's
    players 0.5 s ahead); the influence model also reads the frame's ball. {mode, names, hidden (players "seen only"
    hides: then nothing is measured, as nothing is drawn), shares ({"pitch": [home, away], "attack_half": [home,
    away]}, or None)}. None when the frame has no tracking or isn't inside a half."""
    from . import geometry as G
    h = half_of(db, mid, frame)
    if h is None:
        return None
    pos, fr = FR.window(db, mid, frame, frame)
    if not len(pos):
        return None
    m = R.info(db, mid)
    pl = players(db, mid, h.period).set_index("player_id")
    pos = pos[pos.player_id.isin(pl.index)].sort_values("player_id")
    out = {"mode": mode, "names": [m.home, m.away], "hidden": int((pos.seen == 0).sum()) if seen_only else 0,
           "shares": None}
    if out["hidden"]:
        return out
    v = db.df(f"SELECT player_id, vx, vy FROM positions WHERE match_id = {int(mid)} AND frame = {int(frame)}")
    v = v.set_index("player_id")
    x, y = pos.x.to_numpy(float), pos.y.to_numpy(float)
    vx = pos.player_id.map(v.vx).fillna(0).to_numpy(float)
    vy = pos.player_id.map(v.vy).fillna(0).to_numpy(float)
    if mode != "influence" and project:          # the influence model already looks 0.5 s ahead
        x, y = x + 0.5 * vx, y + 0.5 * vy
    b = fr.iloc[0]
    ball = None if pd.isna(b.get("ball_x")) or pd.isna(b.get("ball_y")) else (float(b.ball_x), float(b.ball_y))
    home = (pos.team_id == m.home_id).to_numpy()
    out["shares"] = G.space_shares(x, y, home, m.length, m.width, h.team_dir(0), mode, vx=vx, vy=vy, ball=ball,
                                   power=power)
    return out


@R._memo
def ghost_facts(db, mid: int, frame: int, seen_only: bool) -> list[dict]:
    """What the typical-shape ghost draws at one frame, per team (0 home, 1 away), measured with `geometry.py` as the
    player measures it (tests/test_geometry.py checks the two agree): {name, key (the usual shape shown, or None),
    own (the team's own spots, else the league's), hidden (outfielders "seen only" hides: then nothing is measured),
    outfield, measured (players with a usual spot), worst ({label, role, metres}: the biggest departure, or None)}.
    Empty when the frame has no tracking, isn't inside a half or the source has no roles."""
    from . import geometry as G
    h = half_of(db, mid, frame)
    if h is None or not R.supported(db):
        return []
    pos, fr = FR.window(db, mid, frame, frame)
    if not len(pos):
        return []
    m = R.info(db, mid)
    b = fr.iloc[0]
    poss = b.get("possession_team_id")
    poss = None if poss is None or pd.isna(poss) else int(poss)
    rows = phase_rows(db, mid, frame, frame)
    pl = players(db, mid, h.period).set_index("player_id")
    pos = pos[pos.player_id.isin(pl.index)].sort_values("player_id")
    lu = FR.lineup(db, mid)
    names = dict(zip(lu.player_id, lu.label))
    table = usual(db, mid)
    out = []
    for team, tid in ((0, m.home_id), (1, m.away_id)):
        d = h.team_dir(team)
        bx = None if pd.isna(b.get("ball_x")) else float(b.ball_x) * d
        key = G.ghost_key(phase_at(rows, int(frame), team), None if poss is None else poss == tid, bx, m.length)
        o = pos[(pos.team_id == tid) & ~pos.player_id.map(pl.gk).astype(bool)]
        u = table[team]
        row = {"name": m.home if team == 0 else m.away, "key": key, "own": None, "outfield": len(o),
               "hidden": int((o.seen == 0).sum()) if seen_only else 0, "measured": 0, "worst": None}
        if key in u["keys"]:
            v = u["keys"][key]
            row["own"] = bool(v[0])
            spots = {r: (v[1 + 2 * i], v[2 + 2 * i]) for i, r in enumerate(u["roles"])}
            if len(o) and not row["hidden"]:
                roles = [_plain(r) for r in o.player_id.map(pl.match_role)]
                dist = G.departures(o.x.to_numpy(float), o.y.to_numpy(float), roles, spots, d)
                got = [(dd, p, r) for dd, p, r in zip(dist, o.player_id, roles) if dd is not None]
                row["measured"] = len(got)
                if got:
                    dd, p, r = max(got, key=lambda z: z[0])
                    row["worst"] = {"label": names.get(int(p), str(p)), "role": r, "metres": dd}
        out.append(row)
    return out


_EVENT_SQL = """
    SELECT event_id, type, subtype, end_type, start_type, frame_start, frame_end, team_id, player_id,
           start_x, start_y, end_x, end_y, carry, pass_outcome, targeted, received,
           player_targeted_id::BIGINT AS target_id, player_targeted_xthreat AS xthreat,
           coalesce(player_targeted_x_reception, player_targeted_x_pass) AS tx,
           coalesce(player_targeted_y_reception, player_targeted_y_pass) AS ty,
           coalesce(first_line_break, false) OR coalesce(second_last_line_break, false)
             OR coalesce(last_line_break, false) AS line_break
    FROM events WHERE match_id = ? AND type <> 'passing_option' {where} ORDER BY frame_start, event_id"""


def _moment(r, h: Half, m, goal_ids: set, names: dict) -> dict:
    """One event row (`_EVENT_SQL`) as a moment to play. The single definition behind "Play this moment"
    (`event_moment`), the event finder (`event_index`) and its playlist, so all three draw the same arrow and stop.

    A player possession is described whole (17 Nov, Ben: "carry into the box" listed passes and shots): SkillCorner
    flags a carry on the possession, which then ends in a pass or shot, so `what` reads "carry, then pass" (or
    "regain, carry, then shot"), and `c` is the carry's own leg (start to where he released the ball, tracking frame)
    drawn before the pass or shot arrow `a`. `c` is None when there's no carry or it has no length."""
    team = 0 if int(r.team_id) == m.home_id else 1
    d = h.team_dir(team)
    start, end = int(r.frame_start), int(r.frame_end)
    pt = lambda x, y: None if pd.isna(x) or pd.isna(y) else (float(x), float(y))   # noqa: E731
    a, f, c = None, start, None
    lead = []                          # what came before a possession's pass or shot
    if r.type == "player_possession":
        lead = (["regain"] if r.start_type in R.REGAIN_STARTS else []) + (["carry"] if _true(r.carry) else [])
    if r.type == "player_possession" and r.end_type == "pass":
        what = "line-breaking pass" if r.line_break else "pass"
        p0, p1 = pt(r.end_x, r.end_y), pt(*to_tracking(r.tx, r.ty, d)) if pd.notna(r.tx) else None
        a, f = (p0, p1), end
    elif r.type == "player_possession" and r.end_type == "shot":
        what = "goal" if r.event_id in goal_ids else "shot"
        a, f = (pt(r.end_x, r.end_y), to_tracking(m.length / 2, 0.0, d)), end
    elif r.type == "player_possession":
        what = ", ".join(lead) or "possession"
        a = (pt(r.start_x, r.start_y), pt(r.end_x, r.end_y))
    elif r.type == "off_ball_run":
        what = run_kind(r.subtype)
        a = (pt(r.start_x, r.start_y), pt(r.end_x, r.end_y))
    elif r.type == "on_ball_engagement":
        what = str(r.subtype).replace("_", " ") if pd.notna(r.subtype) else "engagement"
        a = (pt(r.start_x, r.start_y), pt(r.end_x, r.end_y))
    else:
        what = str(r.type).replace("_", " ")
    if r.type == "player_possession" and r.end_type in ("pass", "shot") and lead:
        what = f"{', '.join(lead)}, then {what}"
        if "carry" in lead:
            c = _leg((pt(r.start_x, r.start_y), pt(r.end_x, r.end_y)))
    arrow = _leg(a)
    name = names.get(int(r.player_id), "unknown") if pd.notna(r.player_id) else "unknown"
    hold = int(ARROW_HOLD_S * h.fps)
    return {"event_id": str(r.event_id), "period": h.period, "start": start, "end": end, "f": min(f, h.last),
            "f1": min(max(end, f) + hold, h.last), "a": arrow, "c": c, "team": team, "what": what, "player": name,
            "clock": h.clock(start), "label": f"{name}, {what}, {h.clock(start)}"}


def _leg(a) -> list | None:
    """(start, end) points as [x0, y0, x1, y1] to the centimetre, or None when a point is missing or they coincide."""
    if not a or a[0] is None or a[1] is None or a[0] == a[1]:
        return None
    return [round(a[0][0], 2), round(a[0][1], 2), round(float(a[1][0]), 2), round(float(a[1][1]), 2)]


def _true(v) -> bool:
    """A flag that may be missing (NULL counts as false)."""
    return v is not None and not pd.isna(v) and bool(v)


def run_kind(subtype) -> str:
    """An off-ball run's plain name: 'run in behind', or 'run (coming short)' etc."""
    if subtype == "behind":
        return "run in behind"
    kind = str(subtype).replace("_", " ")
    return kind if kind.startswith("run ") else f"run ({kind})"


def _moment_context(db, mid: int) -> tuple:
    lu = FR.lineup(db, mid)
    return R.info(db, mid), set(R.goals(db, mid).event_id.dropna()), dict(zip(lu.player_id, lu.label))


@R._memo   # asked on every rerun of Playback while a moment from a chart is showing
def event_moment(db, mid: int, event_id: str) -> dict | None:
    """One event as a moment to play (the ways in: "Play this moment" on a report chart): its half, `start` and `end`
    frames (`frame_start`, `frame_end`), the frame its arrow turns solid (`f`: the release for a pass or shot, the
    start for a run, carry or engagement), the last frame it's drawn (`f1`), the arrow in the tracking frame (`a`:
    x0, y0, x1, y1, or None), the team (0 home, 1 away), what it was, the player, the clock and a label
    ('#9 Name, run in behind, 34:12').
    None when the match has no such event or no SkillCorner-style events, or the event falls outside a half."""
    if not R.supported(db):
        return None
    e = db.df(_EVENT_SQL.format(where="AND event_id = ?"), [int(mid), str(event_id)])
    if e.empty:
        return None
    r = e.iloc[0]
    h = half_of(db, mid, int(r.frame_start))
    if h is None:
        return None
    return _moment(r, h, *_moment_context(db, mid))


# -- the event finder (PLAN.md phase 2, ways in, step 2) ---------------------------------------------------------------
# Plain types an event can match, in the order the finder offers them. An event carries every type that fits it (a
# line-breaking pass into the box is a pass, a line-breaking pass and a pass into the box), so ticking any one finds it.
# Entries use report.py's definitions (`passes`, `carries`), so the finder agrees with the reports' entry charts.
FINDER_TYPES = ("goal", "own goal", "shot", "pass", "line-breaking pass", "pass into the final third",
                "pass into the box", "carry", "carry into the final third", "carry into the box", "regain",
                "other possession", "run in behind")          # then the other run kinds, then engagements by outcome
ENGAGEMENT_OUTCOMES = {"regain": "engagement: won the ball", "disruption": "engagement: disrupted",
                       "foul": "engagement: foul", "none": "engagement: no outcome"}
PLAYLIST_MAX = 1000                  # playlist markers sent to the player (~130 bytes each); the list says when it's cut


def _engagement_outcome(end_type) -> str:
    """report.engagements' outcome groups, from an engagement's end_type."""
    e = "" if pd.isna(end_type) else str(end_type)
    return ("regain" if e.endswith("regain") else "disruption" if e.endswith("disruption")
            else "foul" if e == "foul_committed" else "none")


@R._memo
def event_index(db, mid: int) -> pd.DataFrame:
    """Every event of the match as a playable moment, in time order (frames contract "event_index"): its moment
    (`_moment`: period, start, end, f, f1, arrow, team 0/1, what, player label, clock, label), plus `team_name`,
    `player_id`, `types` (a tuple of the FINDER_TYPES and run and engagement kinds it matches), `detail` (outcome and
    target, in words) and `xthreat` (SkillCorner's xThreat of the pass, where it's one). Passing options (passes not
    made) are left out. Empty, with the columns, when the source has no SkillCorner-style events."""
    cols = list(FR.CONTRACTS["event_index"][0]) + list(FR.CONTRACTS["event_index"][1])
    if not R.supported(db):
        return pd.DataFrame(columns=cols)
    ctx = _moment_context(db, mid)
    m, goal_ids, names = ctx
    hv = sorted(halves(db, mid).values(), key=lambda h: h.first)
    ev = db.df(_EVENT_SQL.format(where=""), [int(mid)])
    p = R.passes(db, mid).set_index("event_id")
    c = R.carries(db, mid).set_index("event_id")
    g = R.goals(db, mid)
    own = set(g.event_id[g.own_goal].dropna())
    rows = []
    for r in ev.itertuples(index=False):
        h = next((x for x in hv if x.first <= int(r.frame_start) <= x.last), None)
        if h is None:                                   # outside a half (none in the Cup data)
            continue
        mo = _moment(r, h, *ctx)
        types, detail = [], ""
        if r.type == "player_possession":
            if r.end_type == "pass":
                types.append("pass")
                if r.line_break:
                    types.append("line-breaking pass")
                if r.event_id in p.index:
                    pr = p.loc[r.event_id]
                    types += [t for t, on in (("pass into the final third", pr.into_final_third),
                                              ("pass into the box", pr.into_box)) if on]
                tgt = names.get(int(r.target_id), "unknown") if pd.notna(r.target_id) else None
                done = r.pass_outcome == "successful"
                detail = (f"complete to {tgt}" if done else f"incomplete, meant for {tgt}" if tgt
                          else "complete" if done else "incomplete")
                into = [t.removeprefix("pass ") for t in types if t.startswith("pass into")][-1:]   # the box wins
                detail = "; ".join([detail, *into])
            elif r.end_type == "shot":
                types.append("shot")
                if r.event_id in goal_ids and r.event_id not in own:
                    types.append("goal")
                    detail = "goal"
            if _true(r.carry):
                types.append("carry")
                if r.event_id in c.index:
                    cr = c.loc[r.event_id]
                    went = [t for t, on in (("carry into the final third", cr.into_final_third),
                                            ("carry into the box", cr.into_box)) if on]
                    types += went
                    went = went[-1:]                    # into the box says enough; it's in the final third too
                    detail = "; ".join(x for x in ([t.replace("carry", "carried", 1) for t in went] + [detail]) if x)
            if r.start_type in R.REGAIN_STARTS:
                types.append("regain")
                detail = "; ".join(x for x in (str(r.start_type).replace("_", " "), detail) if x)
            if not types:
                types.append("other possession")
            if r.end_type not in ("pass", "shot") and pd.notna(r.end_type):     # how it ended: loss, clearance...
                detail = "; ".join(x for x in (detail, str(r.end_type).replace("_", " ")) if x)
            if r.event_id in own:
                types.append("own goal")
                detail = "; ".join(x for x in (detail, "own goal") if x)
        elif r.type == "off_ball_run":
            types.append(run_kind(r.subtype))
            detail = ("targeted, received" if _true(r.received) else "targeted, not received" if _true(r.targeted)
                      else "not targeted")
        elif r.type == "on_ball_engagement":
            types.append(ENGAGEMENT_OUTCOMES[_engagement_outcome(r.end_type)])
            detail = mo["what"]
        rows.append({**mo, "match_id": int(mid), "team_name": m.home if mo["team"] == 0 else m.away,
                     "player_id": None if pd.isna(r.player_id) else int(r.player_id), "types": tuple(types),
                     "detail": detail, "xthreat": float(r.xthreat) if r.end_type == "pass" and pd.notna(r.xthreat)
                     else np.nan})
    return FR.check(pd.DataFrame(rows, columns=cols), "event_index")


def finder_types(idx: pd.DataFrame) -> list[str]:
    """The types present in `idx`, in the finder's order: FINDER_TYPES, run kinds, engagement outcomes."""
    have = {t for ts in idx.types for t in ts}
    runs_ = sorted(t for t in have if t.startswith("run ") and t != "run in behind")
    order = list(FINDER_TYPES) + runs_ + list(ENGAGEMENT_OUTCOMES.values())
    return [t for t in order if t in have]


def filter_index(idx: pd.DataFrame, types=(), teams=(), players=(), periods=()) -> pd.DataFrame:
    """The events matching every filter given (an empty filter lets everything through): any of `types`, a team
    name in `teams`, a player id in `players`, a period in `periods`."""
    keep = pd.Series(True, index=idx.index)
    if types:
        ts = set(types)
        keep &= idx.types.map(lambda x: bool(ts.intersection(x)))
    if teams:
        keep &= idx.team_name.isin(list(teams))
    if players:
        keep &= idx.player_id.isin(list(players))
    if periods:
        keep &= idx.period.isin(list(periods))
    return idx[keep]


def _listed(v) -> list | None:
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else list(v)


def playlist(sub: pd.DataFrame) -> list[dict]:
    """Strip markers (type "finder") for a finder's results, at most PLAYLIST_MAX, in time order. Each marker jumps
    like "Play this moment": a lead-in before its start (`s`), a stop at its end (`e`), its arrow solid from `f`."""
    out = []
    for r in sub.head(PLAYLIST_MAX).itertuples(index=False):
        out.append({"f": int(r.f), "t": "finder", "team": int(r.team), "label": r.label,
                    "a": _listed(r.a), "c": _listed(r.c),
                    "f1": int(r.f1), "p": int(r.period), "s": int(r.start), "e": int(r.end)})
    return sorted(out, key=lambda x: x["f"])


# -- a player's key moments in a match (PLAN.md phase 2, ways in, step 3: player focus) --------------------------------
# What makes a moment key, best first: (kind shown, the finder types that make it). An event that fits several kinds
# takes the best (a line-breaking pass into the box is listed as "into the box"). The types are the finder's, so his
# list is exactly what the finder shows for him with these types ticked (the "All in Playback" playlist).
MOMENT_KINDS = (("goal", ("goal",)), ("shot", ("shot",)),
                ("into the box", ("pass into the box", "carry into the box")),
                ("run in behind", ("run in behind",)), ("line-breaking pass", ("line-breaking pass",)),
                ("into the final third", ("pass into the final third", "carry into the final third")),
                ("regain", ("regain",)))
MOMENT_TYPES = tuple(t for _, ts in MOMENT_KINDS for t in ts)
MOMENTS_TOP = 12   # 17 Nov, Cup: median 13 key moments per player-match, over 12 in 51% (621 player-matches)


def player_moments(idx: pd.DataFrame, player_id: int) -> pd.DataFrame:
    """The player's key moments in a match, in time order: the rows of `idx` (`event_index`) that `filter_index`
    finds for him with MOMENT_TYPES, plus `kind` (the best MOMENT_KINDS name the event fits) and `rank` (its place in
    MOMENT_KINDS, 0 best)."""
    sub = filter_index(idx, types=MOMENT_TYPES, players=[int(player_id)]).copy()
    best = {t: i for i, (_, ts) in enumerate(MOMENT_KINDS) for t in ts}
    sub["rank"] = [min(best[t] for t in ts if t in best) for ts in sub.types]
    sub["kind"] = [MOMENT_KINDS[r][0] for r in sub["rank"]]
    return sub


def top_moments(mo: pd.DataFrame, n: int = MOMENTS_TOP) -> pd.DataFrame:
    """The `n` best of `player_moments`, back in time order: by kind (goals first, regains last), then by xThreat
    (passes only; the rest have none), then the earlier."""
    keyed = mo.assign(_x=mo.xthreat.fillna(-np.inf))
    best = keyed.sort_values(["rank", "_x", "start"], ascending=[True, False, True], kind="stable").head(n)
    return mo.loc[sorted(best.index, key=lambda i: (mo.at[i, "start"], mo.at[i, "event_id"]))]

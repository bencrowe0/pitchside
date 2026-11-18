"""Each team's shape over a match, twice a second (PLAN.md phase 4: the match report's Timeline, the Formations
strip's "four deepest" back line, their takeaways).

Measured as Playback's layers measure a frame, with the same functions (`geometry.back_line`, `geometry.block`), on
the same smoothed positions and the same outfield players, with each player's line in his team's shape *in that
frame's spell* (`formation_detect.spell_lines`: lines are re-read after a substitution changes the shape), taken from
the shape with the ball when his team has it and without it otherwise. So the Timeline at a sampled frame is exactly
what Playback draws there (tests/test_measures.py checks 50 frames). Heights are metres from halfway in the team's
attacking frame (negative in its own half), so a team's line doesn't jump when ends change at half-time.

Only in-play frames are measured (`positions.match_frames`: a team has the ball, outfield players placed). Broadcast
cuts and stoppages are missing rows, never zeros, and a measure that can't be read at a frame (fewer than four
outfielders, nobody in line 1) is missing there too.

The Formations strips' back line ("roles") is read differently: the mean depth of the back-line roles of the shape
read for that context over all its frames (`formation_detect.role_lines`). `summary` gives both per match and context,
and how far the two disagree is measured (PLAN.md phase 4, R2).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import geometry as G
from . import report as R

VERSION = 1          # bump when a definition below changes (the cache path carries it)
PER_SECOND = 2       # samples a second: every 5th frame at 10 fps, counted from each half's first frame
COLS = ["frame", "period", "clock_s", "team_id", "in_poss", "phase", "zone", "spell", "back_deepest", "back_roles",
        "back_roles_n", "length", "width", "outfield", "seen"]


def step(fps: float) -> int:
    """Frames between samples."""
    return max(1, int(round(fps / PER_SECOND)))


def _build(db, mid: int) -> pd.DataFrame:
    from . import formation_detect as FD
    from . import window as W
    from .positions import match_frames
    mf = match_frames(db, int(mid))
    if mf.empty:
        return pd.DataFrame(columns=COLS)
    halves = W.halves(db, int(mid))
    keep = np.zeros(len(mf), bool)
    period = np.zeros(len(mf), int)
    clock = np.full(len(mf), np.nan)
    fno = mf.frame.to_numpy()
    for p, h in halves.items():
        inside = (fno >= h.first) & (fno <= h.last)
        keep |= inside & ((fno - h.first) % step(h.fps) == 0)
        period[inside] = p
        clock[inside] = h.clock0 + (fno[inside] - h.first) / h.fps
    mf = mf.assign(period=period, clock_s=clock)[keep]
    lines = []
    for tid in mf.team_id.unique():
        _, ln = FD.spell_lines(db, int(tid), int(mid))
        lines.append(ln)
    ln = pd.concat(lines, ignore_index=True) if lines else pd.DataFrame(columns=["spell", "player_id", "line_in",
                                                                                 "line_out"])
    mf = mf.merge(ln, on=["spell", "player_id"], how="left")
    mf["line"] = np.where(mf.in_poss, mf.line_in, mf.line_out)
    mf = mf.sort_values(["frame", "team_id", "player_id"], kind="stable").reset_index(drop=True)
    # one slice per (frame, team), walked as plain arrays: a pandas groupby loop took 6-11 s a match (18 Nov)
    key = mf.frame.to_numpy(np.int64) * 10_000_000 + mf.team_id.to_numpy(np.int64)
    starts = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    ends = np.r_[starts[1:], len(mf)]
    x, y = mf.x.to_numpy(float), mf.y.to_numpy(float)          # attacking frame already: d = +1
    line = mf.line.to_numpy(object)
    seen = mf.detected.to_numpy(float)
    head = mf.iloc[starts]
    deep, roles, n_roles, length, width = (np.full(len(starts), np.nan) for _ in range(5))
    for i, (a, b) in enumerate(zip(starts, ends)):
        _, d = G.back_line(x[a:b], y[a:b], 1, how="deepest")
        idx, r = G.back_line(x[a:b], y[a:b], 1, lines=list(line[a:b]), how="roles")
        ln, wd = G.block(x[a:b], y[a:b], 1)
        deep[i] = np.nan if d is None else d
        roles[i] = np.nan if r is None else r
        n_roles[i] = len(idx)
        length[i] = np.nan if ln is None else ln
        width[i] = np.nan if wd is None else wd
    return pd.DataFrame({
        "frame": head.frame.to_numpy(np.int64), "period": head.period.to_numpy(int),
        "clock_s": head.clock_s.to_numpy(float), "team_id": head.team_id.to_numpy(np.int64),
        "in_poss": head.in_poss.to_numpy(bool), "phase": head.phase.to_numpy(object),
        "zone": head.zone.fillna(-1).to_numpy(int), "spell": head.spell.to_numpy(int),
        "back_deepest": deep, "back_roles": roles, "back_roles_n": n_roles.astype(int), "length": length,
        "width": width, "outfield": (ends - starts).astype(int),
        "seen": np.add.reduceat(seen, starts) / (ends - starts)}, columns=COLS)


MEASURES = ("back_deepest", "back_roles", "length", "width")


def _summary(db) -> pd.DataFrame:
    from . import formation_detect as FD
    out = []
    for mid in sorted(int(m) for m in db.source.match_ids()):
        t = team_measures(db, mid)
        if t.empty:
            continue
        k = FD._keyed(t)
        g = k.groupby(["team_id", "key"])
        s = g[list(MEASURES)].sum(min_count=1).add_suffix("_sum")
        n = g[list(MEASURES)].count().add_suffix("_n")
        out.append(pd.concat([s, n, g.size().rename("samples"), g.seen.mean()], axis=1).reset_index()
                   .assign(match_id=mid))
    cols = ["match_id", "team_id", "key", "samples", "seen", *(f"{c}_sum" for c in MEASURES),
            *(f"{c}_n" for c in MEASURES)]
    return pd.concat(out, ignore_index=True)[cols] if out else pd.DataFrame(columns=cols)


@R._memo
def summary(db) -> pd.DataFrame:
    """Per match x team x context key (`formation_detect._keyed`: in/out of possession, the six main phases, the ball
    in each third): samples, mean seen share, and each measure's sum and count of readable samples (so means over
    several matches weight every sample alike). Disk-cached per source fingerprint and VERSION."""
    path = db.source.cache.build(f"measures/summary_v{VERSION}",
                                 lambda tmp: _summary(db).to_parquet(tmp, index=False))
    return pd.read_parquet(path)


def means(s: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Sample-weighted means of every measure in a `summary` slice, grouped by `by` (e.g. ["team_id", "key"] over a
    team's matches), with the samples behind them."""
    g = s.groupby(by)
    out = pd.DataFrame({c: g[f"{c}_sum"].sum() / g[f"{c}_n"].sum().replace(0, np.nan) for c in MEASURES})
    out["samples"] = g.samples.sum()
    return out.reset_index()


def team_lines(db, team_id: int, mids) -> pd.DataFrame:
    """The Formations strip's figures by the four deepest, for a team over `mids`: per key, back line height (mean of
    every sampled frame's four deepest) and length; the same numbers the Timeline's samples average to."""
    s = summary(db)
    s = s[(s.team_id == int(team_id)) & s.match_id.isin([int(m) for m in mids])]
    m = means(s, ["key"])
    return m.rename(columns={"back_deepest": "back_line"})[["key", "back_line", "length", "samples"]]


def league_lines(db) -> pd.DataFrame:
    """`team_lines` for every team over all its matches (team_id, key, back_line, length): the strip's league."""
    m = means(summary(db), ["team_id", "key"])
    return m.rename(columns={"back_deepest": "back_line"})[["team_id", "key", "back_line", "length", "samples"]]


@R._memo
def team_measures(db, mid: int) -> pd.DataFrame:
    """Every sampled in-play frame of match `mid` x team (COLS): back line by the four deepest and by the back-line
    roles (with how many were in it), block length and width, outfield players placed, and the share of them seen.
    Disk-cached per source fingerprint and VERSION."""
    path = db.source.cache.build(f"measures/{int(mid)}_v{VERSION}",
                                 lambda tmp: _build(db, mid).to_parquet(tmp, index=False))
    return pd.read_parquet(path)

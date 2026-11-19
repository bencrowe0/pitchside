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

# -- the Timeline: bins of match time ---------------------------------------------------------------------------------
BINS_S = (30, 60, 120, 300)          # bin widths offered
BIN_DEFAULT = 120                    # Ben, 19 Nov: "default 2 min bin width" (the page's key is `rp_tl_bin2_`, so an
                                     # old saved 1 min doesn't override it)
MIN_BIN_SAMPLES = 20                 # 10 s of in-play samples for the team in the bin, else a gap (bar R3, 18 Nov)
HOLLOW_SEEN = 0.5                    # mean seen share under this: the bin is drawn hollow, as estimated players are


def x_offsets(halves: dict) -> dict[int, float]:
    """Minutes to add to each period's match clock so the halves sit side by side on one axis without overlapping:
    the second half starts after the first half's added time (45:00 + stoppage), not on top of it."""
    out, end = {}, 0.0
    for p, h in sorted(halves.items()):
        start = h.clock0 / 60
        out[p] = max(0.0, end - start)
        end = start + out[p] + (h.last - h.first + 1) / h.fps / 60
    return out


DEFENDING = ("high_block", "medium_block", "low_block", "defending_direct", "defending_quick_break",
             "defending_transition", "defending_set_play")


def sample(t: pd.DataFrame, with_ball: bool = False) -> pd.DataFrame:
    """The samples the Timeline, its takeaways and its league use. Without the ball: the other team has it
    (`in_poss` false) *and* SkillCorner's phase says this team is defending (a block or defending a transition, a
    direct ball, a quick break or a set play). 18 Nov: by `in_poss` alone, 9% of a team's samples sat in its own
    in-possession phases (its corners while the ball was dead: back lines 25-31 m into the opponents' half) and 9% in
    "chaotic" play, which drew bins at +34 m. With the ball: every sample."""
    return t if with_ball else t[~t.in_poss & t.phase.isin(DEFENDING)]


def bins(t: pd.DataFrame, measure: str, halves: dict, bin_s: int = 60, with_ball: bool = False) -> pd.DataFrame:
    """The Timeline's points from `team_measures` rows: per team, period and bin of `bin_s` seconds of match clock,
    the mean of `measure` over the team's samples there (without the ball only, unless `with_ball`), how many
    samples, the mean seen share, the bin's first sampled frame (where a click starts playing) and x (minutes on the
    shared axis, the bin's middle). `drawn` is False under MIN_BIN_SAMPLES readable samples: the chart leaves a gap
    there, never a line across it; `hollow` when the bin is mostly estimated positions."""
    cols = ["team_id", "period", "bin", "x", "value", "samples", "seen", "frame", "drawn", "hollow"]
    d = sample(t, with_ball)
    d = d[d[measure].notna()]
    if d.empty:
        return pd.DataFrame(columns=cols)
    off = x_offsets(halves)
    d = d.assign(bin=(d.clock_s // bin_s).astype(int))
    g = d.groupby(["team_id", "period", "bin"])
    out = pd.DataFrame({"value": g[measure].mean(), "samples": g.size(), "seen": g.seen.mean(),
                        "frame": g.frame.min()}).reset_index()
    out["x"] = (out.bin + 0.5) * bin_s / 60 + out.period.map(off)
    out["drawn"] = out.samples >= MIN_BIN_SAMPLES
    out["hollow"] = out.seen < HOLLOW_SEEN
    return out[cols].sort_values(["team_id", "period", "bin"]).reset_index(drop=True)


def possession(t: pd.DataFrame, halves: dict, bin_s: int = 60) -> pd.DataFrame:
    """Who had the ball in each bin (x0, x1 in minutes on the Timeline's axis, team_id): the team with more than half
    of the bin's in-play samples; bins with neither are left out."""
    cols = ["x0", "x1", "team_id", "share"]
    if t.empty:
        return pd.DataFrame(columns=cols)
    off = x_offsets(halves)
    d = t[t.in_poss].assign(bin=(t.clock_s // bin_s).astype(int))
    total = t.assign(bin=(t.clock_s // bin_s).astype(int)).groupby(["period", "bin"]).frame.nunique()
    by = d.groupby(["period", "bin", "team_id"]).frame.nunique()
    rows = []
    for (period, b, tid), n in by.items():
        share = n / total[(period, b)]
        if share > 0.5:
            x0 = b * bin_s / 60 + off[period]
            rows.append({"x0": x0, "x1": x0 + bin_s / 60, "team_id": int(tid), "share": float(share)})
    return pd.DataFrame(rows, columns=cols)


def axis(halves: dict) -> list[dict]:
    """Each period's stretch of the Timeline's axis: period, x0, x1 (minutes) and clock0 (its match clock at x0, in
    minutes), for ticks that read as the match clock."""
    off = x_offsets(halves)
    return [{"period": p, "clock0": h.clock0 / 60, "x0": h.clock0 / 60 + off[p],
             "x1": h.clock0 / 60 + off[p] + (h.last - h.first + 1) / h.fps / 60} for p, h in sorted(halves.items())]


def frame_x(halves: dict, frame: int) -> float | None:
    """A frame's place on the Timeline's axis (minutes), or None outside every half."""
    off = x_offsets(halves)
    for p, h in halves.items():
        if h.first <= int(frame) <= h.last:
            return (h.clock0 + (int(frame) - h.first) / h.fps) / 60 + off[p]
    return None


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


@R._memo
def league_matches(db, with_ball: bool = False) -> pd.DataFrame:
    """Every team-match's mean of each measure over the Timeline's samples (`sample`): the league its takeaways
    compare with (match_id, team_id, measures..., samples)."""
    out = []
    for mid in sorted(int(m) for m in db.source.match_ids()):
        d = sample(team_measures(db, mid), with_ball)
        g = d.groupby("team_id")
        out.append(g[list(MEASURES)].mean().assign(samples=g.size(), match_id=mid).reset_index())
    cols = ["match_id", "team_id", *MEASURES, "samples"]
    return pd.concat(out, ignore_index=True)[cols] if out else pd.DataFrame(columns=cols)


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

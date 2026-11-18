"""Which way players face, for Playback's facing arrows and vision cones (PLAN.md phase 3, round C).

Real where the source has it: the body pose `facing` view (SkillCorner's two pose matches: shoulder facing at 10 fps,
degrees anticlockwise from +x in the tracking frame; 96-98% of seen player-frames). Elsewhere estimated by the rule
from the Cup's idea L: face the run above 2 m/s, else face the ball. How wrong the rule is depends on speed and on
whether the ball is behind the run (more than 120° from it), so its miss is measured on the pose matches in eight
buckets (speed band x ball behind) and drawn as an 80% arc; the cones widen by it. Measured 18 Nov: median miss
21.8°, 76.5% within 45°; the arcs from one match cover 81.2% and 78.7% on the other.

player.js applies the same rule with the same constants (tests check both).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from pitchside.core.sources import Capability

FAST = 2.0                   # m/s: above it a player faces his run, else the ball
BANDS = (1.0, 2.0, 4.0)      # speed band edges, m/s: 0-1, 1-2, 2-4, 4+
BEHIND = 120.0               # degrees between the run and the ball beyond which the ball is "behind"
Z80 = 1.2815515655446004     # |X| <= Z80 sigma holds 80% of a normal: an 80% arc's half-width as a spread
VERSION = 1                  # bump when a definition here changes, so the cached table rebuilds


def ang(a):
    """Angles in degrees wrapped to [-180, 180)."""
    return (np.asarray(a, float) + 180.0) % 360.0 - 180.0


def rule(x, y, vx, vy, bx, by) -> np.ndarray:
    """Estimated facing in degrees: the run above FAST m/s, else towards the ball; NaN when slow and the ball isn't
    known."""
    x, y, vx, vy, bx, by = (np.asarray(v, float) for v in (x, y, vx, vy, bx, by))
    run = np.degrees(np.arctan2(vy, vx))
    to_ball = np.degrees(np.arctan2(by - y, bx - x))
    return np.where(np.hypot(vx, vy) > FAST, run, to_ball)


def ball_behind(x, y, vx, vy, bx, by) -> np.ndarray:
    """True where the player moves and the ball is more than BEHIND degrees from his run."""
    x, y, vx, vy, bx, by = (np.asarray(v, float) for v in (x, y, vx, vy, bx, by))
    run = np.degrees(np.arctan2(vy, vx))
    to_ball = np.degrees(np.arctan2(by - y, bx - x))
    with np.errstate(invalid="ignore"):
        return (np.hypot(vx, vy) > 0) & np.isfinite(to_ball) & (np.abs(ang(to_ball - run)) > BEHIND)


def bucket(speed, behind) -> np.ndarray:
    """0-7: speed band (BANDS, an edge belongs to the band below) x 2, + 1 when the ball is behind."""
    return np.searchsorted(BANDS, np.asarray(speed, float), side="left") * 2 + np.asarray(behind, bool).astype(int)


def has_facing(db) -> bool:
    return Capability.FACING in db.source.capabilities


def facing_matches(db) -> frozenset:
    """Matches with real facing."""
    if not has_facing(db):
        return frozenset()
    return frozenset(int(m) for m in db.df("SELECT DISTINCT match_id FROM facing").match_id)


def misses(db, mids) -> pd.DataFrame:
    """The rule's miss against real facing, seen players with the ball known: match_id, bucket, miss (degrees,
    signed). Positions are the smoothed ones the player draws; velocity the cleaned vx/vy (the player's central
    difference equals it within 0.01 m/s)."""
    ids = ", ".join(str(int(m)) for m in mids)
    d = db.df(f"""SELECT p.match_id, p.x_s AS x, p.y_s AS y, p.vx, p.vy, f.facing_deg, fr.ball_x, fr.ball_y
                  FROM positions p
                  JOIN facing f ON f.match_id = p.match_id AND f.frame = p.frame AND f.player_id = p.player_id
                  JOIN frames fr ON fr.match_id = p.match_id AND fr.frame = p.frame
                  WHERE p.match_id IN ({ids}) AND p.detected AND fr.ball_x IS NOT NULL AND p.vx IS NOT NULL""")
    est = rule(d.x, d.y, d.vx, d.vy, d.ball_x, d.ball_y)
    b = bucket(np.hypot(d.vx, d.vy), ball_behind(d.x, d.y, d.vx, d.vy, d.ball_x, d.ball_y))
    out = pd.DataFrame({"match_id": d.match_id.astype(int), "bucket": b, "miss": ang(d.facing_deg - est)})
    return out[np.isfinite(out.miss)].reset_index(drop=True)


def _table(m: pd.DataFrame) -> pd.DataFrame:
    g = m.assign(a=m.miss.abs()).groupby("bucket").a
    t = pd.DataFrame({"n": g.size(), "p80": g.quantile(0.8)}).reindex(range(2 * (len(BANDS) + 1)))
    t["band"] = t.index // 2
    t["behind"] = (t.index % 2).astype(bool)
    t["sigma"] = t.p80 / Z80
    return t.rename_axis("bucket").reset_index()[["bucket", "band", "behind", "n", "p80", "sigma"]]


def miss_table(db, mids=None) -> pd.DataFrame:
    """The rule's miss per bucket: n, p80 (80% of misses within it, degrees) and sigma (the spread a normal with that
    80% half-width has). All matches with real facing unless `mids`; cached on disk for the default. Empty when the
    source has no facing to calibrate against."""
    if mids is not None:
        return _table(misses(db, mids))
    fm = facing_matches(db)
    if not fm:
        return _table(pd.DataFrame({"bucket": pd.Series(dtype=int), "miss": pd.Series(dtype=float)}))
    path = db.source.cache.build(f"facing/miss_v{VERSION}",
                                 lambda tmp: _table(misses(db, sorted(fm))).to_parquet(tmp, index=False))
    return pd.read_parquet(path)


# Real facing travels in the chunks as two URL-safe base-64 characters per player-frame (4095 steps of 360°: to
# 0.09°; the 4096th code, "__", means unknown): as JSON numbers it took 87.7 KB of the largest three-chunk payload
# (611 KB, over the 600 KB cap; 18 Nov), as these strings 42.3 KB. player.js `faceAt` decodes them.
B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
UNKNOWN = "__"
STEPS = 4095
STEP_DEG = 360 / STEPS


def encode_row(values) -> str:
    """Degrees (NaN/None unknown) as a string of two characters each, to the nearest step."""
    out = []
    for v in values:
        if v is None or not np.isfinite(v):
            out.append(UNKNOWN)
            continue
        s = int(round((float(v) % 360) / STEP_DEG)) % STEPS
        out.append(B64[s // 64] + B64[s % 64])
    return "".join(out)


def decode_row(s: str) -> list:
    """`encode_row` undone: degrees in [0, 360), None for unknown."""
    return [None if s[i:i + 2] == UNKNOWN else (B64.index(s[i]) * 64 + B64.index(s[i + 1])) * STEP_DEG
            for i in range(0, len(s), 2)]


# -- vision: Wide Open Gazes' field of view (Bekkers, MIT Sloan 2026; USSoccerFederation/ssac26_visual_exploratory_
# behavior, BSD-3, © UnravelSports), reimplemented: within the wedge, exp(-c_r (d / 75)^2) * exp(-c_a (θ / 0.4)^2)
# with θ in radians off the facing, c_r = min(0.25 v + 0.1, 2.6) and c_a = min(0.03 v + 0.2, 0.5): faster players see
# less far and less wide. pitchside adds the facing's uncertainty: the angular Gaussian's variance 0.4² / (2 c_a)
# plus the facing's sigma², and the wedge widened by its 80% half-width (0 for real facing).
FOV_HALVES = (60, 90)        # degrees either side of the facing: 60 is the model's 120° wedge
SIGMA_R, SIGMA_A = 75.0, 0.4


def vision_params(speed, sigma_deg, p80_deg, fov_half) -> tuple[float, float, float]:
    """(c_r, the angular variance in rad², the wedge half-width in rad) for a player's speed and facing spread."""
    ca = min(0.03 * speed + 0.2, 0.5)
    s = np.radians(sigma_deg)
    return min(0.25 * speed + 0.1, 2.6), SIGMA_A * SIGMA_A / (2 * ca) + s * s, np.radians(fov_half + p80_deg)


def vision_at(d, th, speed, sigma_deg, p80_deg, fov_half):
    """How well a player sees a spot `d` metres away and `th` radians off his facing (|th|), 0-1: 1 where he stands,
    looking straight on. The player draws the same function as thin radial slices (exact at any size)."""
    cr, var, lim = vision_params(speed, sigma_deg, p80_deg, fov_half)
    d, th = np.asarray(d, float), np.abs(np.asarray(th, float))
    return np.exp(-cr * (d / SIGMA_R) ** 2) * np.exp(-th * th / (2 * var)) * (th <= lim)


def table_payload(t: pd.DataFrame) -> list | None:
    """The table as the player reads it: [[p80, sigma]] by bucket, or None when it couldn't be measured."""
    if t.empty or t.p80.isna().any():
        return None
    return [[round(float(r.p80), 1), round(float(r.sigma), 2)] for r in t.sort_values("bucket").itertuples()]

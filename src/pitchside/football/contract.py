"""The adapter contract: checks every football source must pass before pages trust it.

Run with `pitchside check-adapter <source>`, and in pytest for every configured source. Each check returns a row
(check, ok, detail); an adapter is fit for use when every row is ok.
"""
from __future__ import annotations

import pandas as pd

from pitchside.core.db import Database, quote
from pitchside.core.sources import Capability

from .model import VIEWS


def check_adapter(db: Database, match_ids: list | None = None) -> pd.DataFrame:
    src = db.source
    rows: list[tuple[str, bool, str]] = []

    def add(name, ok, detail=""):
        rows.append((name, bool(ok), str(detail)))

    # 1. views and columns
    for view, (cap, required, _) in VIEWS.items():
        if cap not in src.capabilities:
            continue
        if not db.has_view(view):
            add(f"{view}: view exists", False, "missing")
            continue
        cols = set(db.columns(view).column_name)
        missing = [c for c in required if c not in cols]
        add(f"{view}: required columns", not missing, ", ".join(missing) or "all present")
    if Capability.TRACKING not in src.capabilities:
        return pd.DataFrame(rows, columns=["check", "ok", "detail"])

    mfilter, params = "", []
    if match_ids:
        mfilter, params = "WHERE list_contains(?, match_id)", [list(match_ids)]

    # 2. matches: units and sizes
    m = db.df(f"SELECT * FROM matches {mfilter}", params)
    add("matches: at least one", len(m) > 0, f"{len(m)} matches")
    add("matches: pitch size plausible (90-120 x 45-90 m)",
        m.pitch_length.between(90, 120).all() and m.pitch_width.between(45, 90).all(),
        f"lengths {sorted(float(v) for v in m.pitch_length.unique())}, widths {sorted(float(v) for v in m.pitch_width.unique())}")
    add("matches: fps > 0", (m.fps > 0).all(), f"fps {sorted(int(v) for v in m.fps.unique())}")
    add("matches: home side per period known",
        m.home_side_1.isin(["left_to_right", "right_to_left"]).all()
        and m.home_side_2.isin(["left_to_right", "right_to_left"]).all(), "")

    # 3. frames unique and ordered
    f = db.df(f"""SELECT count(*) n, count(DISTINCT (match_id, frame)) u,
                  sum(CASE WHEN is_empty THEN 1 ELSE 0 END) n_empty FROM frames {mfilter}""", params).iloc[0]
    add("frames: (match, frame) unique", f.n == f.u, f"{int(f.n):,} frames, {int(f.n_empty):,} empty")

    # 4. positions: metres, near the pitch, known players and teams
    p = db.df(f"""
        WITH p AS (SELECT p.*, m.pitch_length, m.pitch_width FROM positions p JOIN matches m USING (match_id)
                   {mfilter.replace('match_id', 'p.match_id')})
        SELECT count(*) n,
               max(abs(x)) max_abs_x,
               avg(CASE WHEN abs(x) <= pitch_length / 2 + 10 AND abs(y) <= pitch_width / 2 + 10 THEN 1 ELSE 0 END) near,
               avg(CASE WHEN team_id IS NULL THEN 1 ELSE 0 END) no_team,
               avg(CASE WHEN detected IS NULL THEN 1 ELSE 0 END) no_detected
        FROM p""", params).iloc[0]
    add("positions: rows", p.n > 0, f"{int(p.n):,}")
    add("positions: metres, not 0-1 normalised", p.max_abs_x > 30, f"max |x| {p.max_abs_x:.1f}")
    add("positions: 99.5% within 10 m of the pitch", p.near >= 0.995, f"{100 * p.near:.2f}%")
    add("positions: every row has a team", p.no_team == 0, f"{100 * p.no_team:.3f}% without")
    add("positions: detected flag filled", p.no_detected == 0, f"{100 * p.no_detected:.3f}% null")
    unknown = db.scalar(f"""SELECT count(DISTINCT p.player_id) FROM positions p
                            ANTI JOIN lineups l ON p.match_id = l.match_id AND p.player_id = l.player_id
                            {mfilter.replace('match_id', 'p.match_id')}""", params)
    add("positions: every player in the lineups", unknown == 0, f"{unknown} unknown player ids")

    # 5. players per non-empty frame: at most 22, mostly 22
    c = db.df(f"""SELECT n, count(*) frames FROM (SELECT match_id, frame, count(*) n FROM positions {mfilter}
                  GROUP BY ALL) GROUP BY n ORDER BY n""", params)
    share22 = c.frames[c.n == 22].sum() / c.frames.sum() if len(c) else 0
    add("positions: at most 22 per frame", (c.n <= 22).all(), f"max {c.n.max()}")
    add("positions: 22 in at least 90% of non-empty frames", share22 >= 0.9, f"{100 * share22:.1f}%")

    # 6. events inside their match's frames
    if Capability.EVENTS in src.capabilities:
        e = db.df(f"""
            WITH r AS (SELECT match_id, min(frame) f0, max(frame) f1 FROM frames GROUP BY match_id)
            SELECT count(*) n, avg(CASE WHEN e.frame_start BETWEEN r.f0 AND r.f1 THEN 1 ELSE 0 END) inside
            FROM events e JOIN r USING (match_id) {mfilter.replace('match_id', 'e.match_id')}""", params).iloc[0]
        add("events: frame_start inside the match's frames", e.inside == 1, f"{int(e.n):,} events")
    return pd.DataFrame(rows, columns=["check", "ok", "detail"])


def contract_ok(df: pd.DataFrame) -> bool:
    return bool(df.ok.all())


__all__ = ["check_adapter", "contract_ok", "quote"]

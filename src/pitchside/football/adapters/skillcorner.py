"""SkillCorner open data adapter, reading the Analytics Cup project's cleaned files.

Config (`adapter = "skillcorner"`):
- `clean_dir`: the cleaned parquet files (`<id>_frames/players/events.parquet`, optional `<id>_facing.parquet`),
  from the analytics-cup-2 repo's `scripts/clean.py` / `clean_pose.py`;
- `opendata_dir`: a SkillCorner/opendata `data/` folder, for `matches/<id>/<id>_match.json` and
  `<id>_phases_of_play.csv`;
- optional `match_ids`: a list, to use a subset.

The cleaned data is only read. Everything derived goes to the cache (`pitchside cache build`):
- `matches`, `teams`, `lineups` from match.json; `phases` from the CSVs;
- `frames`: all matches, with the standard columns, the possession team as an id, and each frame's phase of play;
- `positions/<id>`: one file per match **sorted by frame** in 25k-row groups, with team and phase columns, so a
  frame window reads one or two row groups instead of the whole match (the cleaned file is sorted by player);
- `events`: every provider column plus the standard ones (`type`, `start_x` ... in the tracking frame) and phase;
- `facing`: the body pose facing table where present.
Body pose joints (`pose_frames`, `pose_joints`, ~360 MB a match) are read where they are, never copied: views over the
cleaned `<id>_pose_frames/joints.parquet` with the match id added; nothing derived from them is cached.
SkillCorner tracking is 10 fps, in metres with the origin at the centre spot, so no coordinate conversion is needed;
event coordinates come from the cleaned `*_trk` columns (the raw ones are normalised to the attacking direction).
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path

import duckdb
import pandas as pd

from pitchside.core.db import quote
from pitchside.core.sources import Capability, Source, source_type

FPS = 10
ROW_GROUP = 25_000
CORNERS = ["x_top_left", "y_top_left", "x_top_right", "y_top_right", "x_bottom_right", "y_bottom_right",
           "x_bottom_left", "y_bottom_left"]
PHASE_COLS = ("phase_id", "phase_in_possession", "phase_out_of_possession", "phase_team_in_possession_id")


def lit(p: Path | str) -> str:
    return "'" + Path(p).as_posix().replace("'", "''") + "'"


@source_type("skillcorner")
class SkillCornerSource(Source):
    version = "1"

    def __init__(self, cfg, config):
        super().__init__(cfg, config)
        self.clean_dir = Path(cfg.options["clean_dir"])
        self.opendata_dir = Path(cfg.options["opendata_dir"])
        self._ids = cfg.options.get("match_ids")

    # -- files ----------------------------------------------------------------------------------------------------
    def clean_file(self, mid: int, kind: str) -> Path:
        return self.clean_dir / f"{mid}_{kind}.parquet"

    def match_ids(self) -> list[int]:
        found = sorted(int(m.group(1)) for p in self.clean_dir.glob("*_frames.parquet")
                       if (m := re.fullmatch(r"(\d+)_frames\.parquet", p.name)))
        return [i for i in found if not self._ids or i in self._ids]

    def meta_file(self, mid: int) -> Path:
        return self.opendata_dir / "matches" / str(mid) / f"{mid}_match.json"

    def phases_file(self, mid: int) -> Path:
        return self.opendata_dir / "matches" / str(mid) / f"{mid}_phases_of_play.csv"

    def fingerprint_files(self) -> list[Path]:
        files = []
        for mid in self.match_ids():
            files += [self.clean_file(mid, k) for k in ("frames", "players", "events")]
            files += [p for p in (self.clean_file(mid, "facing"), self.meta_file(mid), self.phases_file(mid))
                      if p.exists()]
        return files

    @property
    def capabilities(self):
        caps = {Capability.TABLES, Capability.TRACKING, Capability.EVENTS, Capability.PHASES, Capability.CAMERA}
        if any(self.clean_file(m, "facing").exists() for m in self.match_ids()):
            caps.add(Capability.FACING)
        if self.pose_ids():
            caps.add(Capability.POSE)
        return frozenset(caps)

    def pose_ids(self) -> list[int]:
        """Matches with both body pose files."""
        return [m for m in self.match_ids()
                if self.clean_file(m, "pose_frames").exists() and self.clean_file(m, "pose_joints").exists()]

    # -- cache ----------------------------------------------------------------------------------------------------
    def build_cache(self, progress: Callable[[str, float], None] | None = None) -> None:
        progress = progress or (lambda msg, frac: None)
        ids = self.match_ids()
        c = self.cache
        con = duckdb.connect(":memory:")
        progress("match metadata", 0.0)
        dims = self._dims(ids)
        for name, df in dims.items():
            c.build(name, lambda tmp, df=df: df.to_parquet(tmp, index=False))
        for name in ("matches", "teams", "lineups"):
            con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet({lit(c.path(name))})")
        progress("phases of play", 0.05)
        c.build("phases", lambda tmp: self._phases(con, ids, tmp))
        con.execute(f"CREATE VIEW phases AS SELECT * FROM read_parquet({lit(c.path('phases'))})")
        progress("frames", 0.1)
        c.build("frames", lambda tmp: self._frames(con, ids, tmp))
        for i, mid in enumerate(ids):
            progress(f"positions, match {mid} ({i + 1}/{len(ids)})", 0.15 + 0.75 * i / len(ids))
            c.build(f"positions/{mid}", lambda tmp, mid=mid: self._positions(con, mid, tmp))
        progress("events", 0.92)
        c.build("events", lambda tmp: self._events(con, ids, tmp))
        facing = [self.clean_file(m, "facing") for m in ids if self.clean_file(m, "facing").exists()]
        if facing:
            c.build("facing", lambda tmp: self._facing(con, facing, tmp))
        con.close()
        progress("done", 1.0)

    def _dims(self, ids: list[int]) -> dict[str, pd.DataFrame]:
        matches, teams, lineups = [], {}, []
        for mid in ids:
            m = json.loads(self.meta_file(mid).read_text(encoding="utf-8"))
            home, away = m["home_team"], m["away_team"]
            sides = list(m.get("home_team_side") or [None, None]) + [None, None]
            matches.append({
                "match_id": mid, "date": pd.to_datetime(m["date_time"]), "home_team_id": home["id"],
                "away_team_id": away["id"], "home_team": home["short_name"], "away_team": away["short_name"],
                "home_score": m.get("home_team_score"), "away_score": m.get("away_team_score"),
                "pitch_length": float(m["pitch_length"]), "pitch_width": float(m["pitch_width"]), "fps": FPS,
                "home_side_1": sides[0], "home_side_2": sides[1],
            })
            for t, kit in ((home, m.get("home_team_kit") or {}), (away, m.get("away_team_kit") or {})):
                teams.setdefault(t["id"], {"team_id": t["id"], "name": t["name"], "short_name": t["short_name"],
                                           "acronym": t.get("acronym"), "colour": kit.get("jersey_color"),
                                           "number_colour": kit.get("number_color")})
            for p in m["players"]:
                total = (p.get("playing_time") or {}).get("total") or {}
                role = p.get("player_role") or {}
                lineups.append({
                    "match_id": mid, "player_id": p["id"], "team_id": p["team_id"],
                    "name": f"{p.get('first_name', '')} {p.get('last_name', '')}".strip(),
                    "short_name": p.get("short_name"), "number": p.get("number"), "role": role.get("name"),
                    "role_acronym": role.get("acronym"), "role_group": role.get("position_group"),
                    "start_frame": total.get("start_frame"), "end_frame": total.get("end_frame"),
                    "is_goalkeeper": role.get("name") == "Goalkeeper",
                })
        mdf = pd.DataFrame(matches)
        mdf["label"] = mdf.date.dt.strftime("%d %b %Y") + "  " + mdf.home_team + " v " + mdf.away_team
        ldf = pd.DataFrame(lineups).astype({"start_frame": "Int64", "end_frame": "Int64", "number": "Int64"})
        return {"matches": mdf, "teams": pd.DataFrame(list(teams.values())), "lineups": ldf}

    def _phases(self, con, ids, tmp: Path) -> None:
        files = "[" + ", ".join(lit(self.phases_file(m)) for m in ids if self.phases_file(m).exists()) + "]"
        con.execute(f"""COPY (
            SELECT match_id, "index" AS phase_id, frame_start, frame_end, period, team_in_possession_id,
                   team_in_possession_phase_type AS in_possession_phase,
                   team_out_of_possession_phase_type AS out_of_possession_phase, * EXCLUDE (match_id, frame_start,
                   frame_end, period, team_in_possession_id)
            FROM read_csv({files}, union_by_name = true)
            ORDER BY match_id, frame_start
        ) TO {lit(tmp)} (FORMAT parquet)""")

    @staticmethod
    def _phase_join(alias: str, frame_col: str) -> tuple[str, str]:
        """ASOF join to the phase containing the frame (NULL outside every phase)."""
        join = (f"ASOF LEFT JOIN phases ph ON ph.match_id = {alias}.match_id AND {alias}.{frame_col} >= ph.frame_start")
        inside = f"{alias}.{frame_col} <= ph.frame_end"
        cols = (f"CASE WHEN {inside} THEN ph.phase_id END AS phase_id, "
                f"CASE WHEN {inside} THEN ph.in_possession_phase END AS phase_in_possession, "
                f"CASE WHEN {inside} THEN ph.out_of_possession_phase END AS phase_out_of_possession, "
                f"CASE WHEN {inside} THEN ph.team_in_possession_id END AS phase_team_in_possession_id")
        return join, cols

    def _frames(self, con, ids, tmp: Path) -> None:
        parts = " UNION ALL ".join(
            f"SELECT {mid} AS match_id, * FROM read_parquet({lit(self.clean_file(mid, 'frames'))})" for mid in ids)
        join, pcols = self._phase_join("f", "frame")
        con.execute(f"""COPY (
            WITH f AS ({parts})
            SELECT f.match_id, f.frame, f.period, f.period_time_s, f.clock AS clock_s, f.ball_x, f.ball_y, f.ball_z,
                   f.ball_detected, f.qc_empty_frame AS is_empty,
                   CASE f.possession_group WHEN 'home team' THEN m.home_team_id
                                           WHEN 'away team' THEN m.away_team_id END AS possession_team_id,
                   {', '.join('f.' + c for c in CORNERS)}, {pcols},
                   f.n_players, f.possession_group
            FROM f JOIN matches m USING (match_id) {join}
            ORDER BY f.match_id, f.frame
        ) TO {lit(tmp)} (FORMAT parquet, ROW_GROUP_SIZE {ROW_GROUP})""")

    def _positions(self, con, mid: int, tmp: Path) -> None:
        join, pcols = self._phase_join("p", "frame")
        con.execute(f"""COPY (
            WITH p AS (SELECT {mid} AS match_id, * FROM read_parquet({lit(self.clean_file(mid, 'players'))}))
            SELECT p.match_id, p.frame, p.period, p.player_id, l.team_id, p.x, p.y, p.x_s, p.y_s, p.vx, p.vy, p.speed,
                   p.is_detected AS detected, p.unseen_s, {pcols},
                   p.qc_off_pitch, p.qc_speed_jump, p.qc_speed_high
            FROM p LEFT JOIN lineups l ON l.match_id = p.match_id AND l.player_id = p.player_id {join}
            ORDER BY p.frame, p.player_id
        ) TO {lit(tmp)} (FORMAT parquet, ROW_GROUP_SIZE {ROW_GROUP}, COMPRESSION zstd)""")

    def _events(self, con, ids, tmp: Path) -> None:
        files = "[" + ", ".join(lit(self.clean_file(m, "events")) for m in ids) + "]"
        join, pcols = self._phase_join("e", "frame_start")
        con.execute(f"""COPY (
            WITH e AS (SELECT * FROM read_parquet({files}, union_by_name = true))
            SELECT e.match_id, e.event_id, e.frame_start, e.frame_end, e.period, e.event_type AS type,
                   e.event_subtype AS subtype, e.player_id, e.team_id, e.x_start_trk AS start_x,
                   e.y_start_trk AS start_y, e.x_end_trk AS end_x, e.y_end_trk AS end_y, {pcols},
                   e.* EXCLUDE (match_id, event_id, frame_start, frame_end, period, player_id, team_id)
            FROM e {join}
            ORDER BY e.match_id, e.frame_start
        ) TO {lit(tmp)} (FORMAT parquet)""")

    def _facing(self, con, files: list[Path], tmp: Path) -> None:
        parts = " UNION ALL ".join(
            f"SELECT {int(f.name.split('_')[0])} AS match_id, * FROM read_parquet({lit(f)})" for f in files)
        con.execute(f"COPY ({parts} ORDER BY match_id, frame, player_id) TO {lit(tmp)} (FORMAT parquet)")

    # -- views ----------------------------------------------------------------------------------------------------
    def views(self) -> list[str]:
        v = ["matches", "teams", "lineups", "phases", "frames", "positions", "events"]
        caps = self.capabilities
        return v + (["facing"] if Capability.FACING in caps else []) + (
            ["pose_frames", "pose_joints"] if Capability.POSE in caps else [])

    def register(self, con: duckdb.DuckDBPyConnection) -> None:
        c = self.cache
        if not all(c.has(n) for n in ("matches", "teams", "lineups", "phases", "frames", "events")) or \
                not all(c.has(f"positions/{m}") for m in self.match_ids()):
            self.build_cache()
        for name in ("matches", "teams", "lineups", "phases", "frames", "events") + (
                ("facing",) if c.has("facing") else ()):
            con.execute(f"CREATE VIEW {quote(name)} AS SELECT * FROM read_parquet({lit(c.path(name))})")
        pos = "[" + ", ".join(lit(c.path(f"positions/{m}")) for m in self.match_ids()) + "]"
        con.execute(f"CREATE VIEW positions AS SELECT * FROM read_parquet({pos})")
        for kind in ("pose_frames", "pose_joints"):
            parts = " UNION ALL ".join(f"SELECT {m} AS match_id, * FROM read_parquet({lit(self.clean_file(m, kind))})"
                                       for m in self.pose_ids())
            if parts:
                con.execute(f"CREATE VIEW {kind} AS {parts}")

    def view_files(self, view: str) -> list[Path]:
        c = self.cache
        if view == "positions":
            return [c.path(f"positions/{m}") for m in self.match_ids()]
        if view in ("pose_frames", "pose_joints"):
            return [self.clean_file(m, view) for m in self.pose_ids()]
        return [c.path(view)] if c.has(view) else []

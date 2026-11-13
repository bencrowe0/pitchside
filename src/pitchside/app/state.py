"""Shared, cached resources for the pages.

- Sources and their databases are process-wide (`st.cache_resource`): one DuckDB database per source, keyed by the
  source's cache fingerprint, so re-cleaned data opens a fresh one.
- Query results are cached in memory (`st.cache_data`), keyed by source, fingerprint, SQL and parameters.
- Unfiltered profiles are cached on disk with the source's derived tables, so they survive restarts.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

import pitchside.football.adapters  # noqa: F401  (registers the football source types)
from pitchside.core import profile as prof
from pitchside.core.config import load_config
from pitchside.core.db import Database
from pitchside.core.filters import Where
from pitchside.core.sources import Source, load_sources


def config_arg() -> str | None:
    argv = sys.argv[1:]
    return argv[argv.index("--config") + 1] if "--config" in argv else None


@st.cache_resource(show_spinner=False)
def _sources(config_path: str | None):
    config = load_config(config_path)
    return config, load_sources(config)


def sources() -> dict[str, Source]:
    return _sources(config_arg())[1]


def source(name: str) -> Source:
    return sources()[name]


@st.cache_resource(show_spinner="Opening the data (the first time builds the cache: about 30 s)...")
def _db(config_path: str | None, name: str, fp: str) -> Database:
    return Database(_sources(config_path)[1][name])


def db(name: str) -> Database:
    src = source(name)
    return _db(config_arg(), name, src.cache.fp)


@st.cache_data(max_entries=512, show_spinner=False)
def _query(config_path, name, fp, sql, params_json) -> pd.DataFrame:
    return _db(config_path, name, fp).df(sql, json.loads(params_json))


def query(name: str, sql: str, params: list | None = None) -> pd.DataFrame:
    src = source(name)
    return _query(config_arg(), name, src.cache.fp, sql, json.dumps(params or [], default=str))


def _cached_file(name: str, key: str, build) -> pd.DataFrame:
    src = source(name)
    path = src.cache.build(f"profile/{key}", lambda tmp: build().to_parquet(tmp))
    return pd.read_parquet(path)


@st.cache_data(max_entries=128, show_spinner="Profiling columns...")
def _profile(config_path, name, fp, view, where_json) -> pd.DataFrame:
    w = Where(**json.loads(where_json))
    d = _db(config_path, name, fp)
    if not w.clauses:  # unfiltered: on disk, survives restarts
        return _cached_file(name, f"{view}", lambda: prof.profile(d, view))
    return prof.profile(d, view, w)


def profile(name: str, view: str, where: Where) -> pd.DataFrame:
    return _profile(config_arg(), name, source(name).cache.fp, view,
                    json.dumps({"clauses": where.clauses, "params": where.params}, default=str))


@st.cache_data(max_entries=64, show_spinner="Measuring completeness by group...")
def _completeness_by(config_path, name, fp, view, group, where_json) -> pd.DataFrame:
    w = Where(**json.loads(where_json))
    d = _db(config_path, name, fp)
    if not w.clauses:
        return _cached_file(name, f"{view}__by__{group}", lambda: prof.completeness_by(d, view, group))
    return prof.completeness_by(d, view, group, w)


def completeness_by(name: str, view: str, group: str, where: Where) -> pd.DataFrame:
    return _completeness_by(config_arg(), name, source(name).cache.fp, view, group,
                            json.dumps({"clauses": where.clauses, "params": where.params}, default=str))


TEAM_ID_COLS = {"team_id", "home_team_id", "away_team_id", "team_in_possession_id", "possession_team_id",
                "phase_team_in_possession_id", "attacking_side_id"}
PLAYER_ID_COLS = {"player_id", "player_in_possession_id", "player_targeted_id"}


def is_id(column: str, duck_type: str) -> bool:
    """Integer identifiers and codes: filtered by picking values, not by a numeric range."""
    t = str(duck_type).upper()
    return (column.endswith("_id") or column in ("number", "period")) and ("INT" in t or t.startswith("VARCHAR"))


def labels(name: str, column: str) -> dict:
    """Readable names for an id column (match label, team, player), or {} when there are none."""
    views = source(name).views()
    if column == "match_id" and "matches" in views:
        return dict(query(name, "SELECT match_id, label FROM matches").values)
    if column in TEAM_ID_COLS and "teams" in views:
        return dict(query(name, "SELECT team_id, short_name FROM teams").values)
    if column in PLAYER_ID_COLS and "lineups" in views:
        q = """SELECT l.player_id, any_value(l.short_name) || ' (' || any_value(t.short_name) || ')'
               FROM lineups l JOIN teams t USING (team_id) GROUP BY l.player_id"""
        return dict(query(name, q).values)
    return {}


def files_size(name: str, view: str) -> int:
    return sum(p.stat().st_size for p in source(name).view_files(view) if Path(p).exists())


@st.cache_data(max_entries=512, show_spinner=False)
def _fig(config_path, name, fp, relpath, _build) -> bytes:
    path = _sources(config_path)[1][name].cache.dir / "figs" / relpath
    if path.exists():
        return path.read_bytes()
    data = _build()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(path)
    return data


def figure(name: str, relpath: str, build) -> bytes:
    """A PNG drawn once per data fingerprint: on disk under `.cache/<source>/<fp>/figs/<relpath>`, then in memory.
    Put every input that changes the drawing (ids, options, a version) in `relpath`."""
    return _fig(config_arg(), name, source(name).cache.fp, relpath, build)

"""Data sources: the protocol every source follows, capability flags, and the registry of source types.

A source turns its configuration into DuckDB views on a connection. Pages ask a source what it can do
(capabilities) and which views it has, and never look at how the data is stored.
"""
from __future__ import annotations

from collections.abc import Callable
from enum import Enum
from pathlib import Path

import duckdb

from .cache import CacheDir
from .config import Config, SourceConfig


class Capability(str, Enum):
    TABLES = "tables"      # generic tables (any source)
    TRACKING = "tracking"  # standard tracking views: matches, teams, lineups, frames, positions
    EVENTS = "events"
    PHASES = "phases"
    FACING = "facing"
    POSE = "pose"
    CAMERA = "camera"      # broadcast camera view corners on frames


class Source:
    """Base class. Subclasses set `capabilities`, implement `views()`, `register(con)` and `fingerprint_files()`, and
    optionally `build_cache()`."""

    capabilities: frozenset[Capability] = frozenset({Capability.TABLES})
    version = "1"  # bump when the cache-building logic changes

    def __init__(self, cfg: SourceConfig, config: Config):
        self.cfg = cfg
        self.name = cfg.name
        self.label = cfg.label or cfg.name
        self.config = config
        self._cache: CacheDir | None = None

    # -- identity and cache -------------------------------------------------------------------------------------
    def fingerprint_files(self) -> list[Path]:
        raise NotImplementedError

    @property
    def cache(self) -> CacheDir:
        if self._cache is None:
            from .cache import fingerprint
            fp = fingerprint(self.fingerprint_files(), extra=f"{type(self).__name__}:{self.version}")
            self._cache = CacheDir(self.config.cache_dir / self.name, fp)
        return self._cache

    def build_cache(self, progress: Callable[[str, float], None] | None = None) -> None:
        """Build every derived table (default: nothing to build)."""

    # -- views ----------------------------------------------------------------------------------------------------
    def views(self) -> list[str]:
        raise NotImplementedError

    def register(self, con: duckdb.DuckDBPyConnection) -> None:
        """Create this source's views on the connection (building cache files first if needed)."""
        raise NotImplementedError

    def view_files(self, view: str) -> list[Path]:
        """Files behind a view, for showing its size on disk (empty if unknown)."""
        return []

    def has(self, cap: Capability) -> bool:
        return cap in self.capabilities


SOURCE_TYPES: dict[str, type[Source]] = {}


def source_type(name: str):
    def deco(cls):
        SOURCE_TYPES[name] = cls
        return cls
    return deco


def load_sources(config: Config) -> dict[str, Source]:
    """Instantiate every configured source. Source types register themselves on import: core's own `tables` here;
    callers import `pitchside.football.adapters` (or any other package of adapters) first to add theirs."""
    from . import tables  # noqa: F401
    out = {}
    for name, cfg in config.sources.items():
        if cfg.adapter not in SOURCE_TYPES:
            raise ValueError(f"source {name}: unknown adapter {cfg.adapter!r} (known: {sorted(SOURCE_TYPES)})")
        out[name] = SOURCE_TYPES[cfg.adapter](cfg, config)
    return out

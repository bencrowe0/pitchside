"""Read `pitchside.toml`: the cache folder and one block per data source.

Relative paths in the file are resolved against the file's own folder, so the config works from any working
directory. Which file: the `--config` argument, else `PITCHSIDE_CONFIG`, else `pitchside.toml` in the working
directory.
"""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ENV_VAR = "PITCHSIDE_CONFIG"


@dataclass(frozen=True)
class SourceConfig:
    name: str
    adapter: str
    options: dict  # every other key in the block, paths already resolved to absolute Path objects
    label: str = ""


@dataclass(frozen=True)
class Config:
    path: Path
    cache_dir: Path
    sources: dict[str, SourceConfig] = field(default_factory=dict)


PATH_KEYS = {"path", "clean_dir", "opendata_dir", "dir"}


def find_config(explicit: str | os.PathLike | None = None) -> Path:
    for candidate in (explicit, os.environ.get(ENV_VAR), "pitchside.toml"):
        if candidate and Path(candidate).is_file():
            return Path(candidate).resolve()
    raise FileNotFoundError("No pitchside.toml: copy pitchside.example.toml to pitchside.toml and set the paths "
                            f"(or set {ENV_VAR}, or pass --config).")


def load_config(explicit: str | os.PathLike | None = None) -> Config:
    path = find_config(explicit)
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    base = path.parent

    def resolve(key, value):
        if key in PATH_KEYS and isinstance(value, str):
            p = Path(value)
            return (p if p.is_absolute() else base / p).resolve()
        return value

    cache_dir = resolve("dir", (raw.get("cache") or {}).get("dir", ".cache"))
    sources = {}
    for name, block in (raw.get("sources") or {}).items():
        block = dict(block)
        adapter = block.pop("adapter")
        label = block.pop("label", "")
        sources[name] = SourceConfig(name, adapter, {k: resolve(k, v) for k, v in block.items()}, label)
    return Config(path, cache_dir, sources)

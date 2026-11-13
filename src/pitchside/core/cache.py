"""On-disk cache for derived tables, keyed so it can't serve stale data.

Layout: `<cache_dir>/<source>/<fingerprint>/<name>.parquet`. A source's fingerprint hashes the files it reads (path,
size, modification time) plus a version string its adapter bumps when the build logic changes. Re-cleaning the data
changes the fingerprint, so a new folder is built and the old one becomes stale (`pitchside cache clear --stale`).
Writes go to a `.part` file first and are renamed when complete, so a crash never leaves a half-written table.
"""
from __future__ import annotations

import hashlib
import os
import shutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path


def fingerprint(files: Iterable[Path], extra: str = "") -> str:
    """Short hash of (name, size, mtime) for each file, in sorted order, plus `extra`."""
    h = hashlib.sha1(extra.encode())
    for f in sorted(Path(p) for p in files):
        st = f.stat()
        h.update(f"{f.as_posix()}|{st.st_size}|{st.st_mtime_ns}\n".encode())
    return h.hexdigest()[:12]


@dataclass
class CacheDir:
    root: Path          # <cache_dir>/<source>
    fp: str             # current fingerprint

    @property
    def dir(self) -> Path:
        return self.root / self.fp

    def path(self, name: str) -> Path:
        return self.dir / f"{name}.parquet"

    def has(self, name: str) -> bool:
        return self.path(name).exists()

    def build(self, name: str, writer: Callable[[Path], None], force: bool = False) -> Path:
        """Return the cached file, calling writer(tmp_path) to create it if missing. writer must write parquet to the
        path it's given."""
        target = self.path(name)
        if target.exists() and not force:
            return target
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".part")
        tmp.unlink(missing_ok=True)
        writer(tmp)
        os.replace(tmp, target)
        return target

    def stale_dirs(self) -> list[Path]:
        if not self.root.exists():
            return []
        return [d for d in self.root.iterdir() if d.is_dir() and d.name != self.fp]

    def size_bytes(self, d: Path | None = None) -> int:
        d = d or self.dir
        return sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) if d.exists() else 0

    def clear(self, stale_only: bool = True) -> list[Path]:
        removed = self.stale_dirs() if stale_only else ([self.root] if self.root.exists() else [])
        for d in removed:
            shutil.rmtree(d)
        return removed

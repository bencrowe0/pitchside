import os
import time

import pandas as pd

from pitchside.core.cache import CacheDir, fingerprint


def test_fingerprint_changes_when_a_file_changes(tmp_path):
    f = tmp_path / "a.parquet"
    f.write_bytes(b"one")
    fp1 = fingerprint([f], extra="v1")
    assert fingerprint([f], extra="v1") == fp1
    assert fingerprint([f], extra="v2") != fp1
    time.sleep(0.01)
    f.write_bytes(b"two!")
    os.utime(f, None)
    assert fingerprint([f], extra="v1") != fp1


def test_build_is_atomic_and_cached(tmp_path):
    c = CacheDir(tmp_path / "src", "abc")
    calls = []

    def writer(tmp):
        calls.append(tmp)
        assert tmp.name.endswith(".part")
        pd.DataFrame({"x": [1]}).to_parquet(tmp)

    p = c.build("t/one", writer)
    assert p.exists() and not p.with_name(p.name + ".part").exists()
    c.build("t/one", writer)
    assert len(calls) == 1  # second call served from the cache


def test_stale_folders_are_found_and_cleared(tmp_path):
    old = CacheDir(tmp_path / "src", "old")
    old.build("x", lambda tmp: pd.DataFrame({"x": [1]}).to_parquet(tmp))
    new = CacheDir(tmp_path / "src", "new")
    new.build("x", lambda tmp: pd.DataFrame({"x": [2]}).to_parquet(tmp))
    assert [d.name for d in new.stale_dirs()] == ["old"]
    new.clear(stale_only=True)
    assert not old.dir.exists() and new.dir.exists()

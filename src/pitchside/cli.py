"""Command line.

  pitchside run [--config FILE]                       start the app
  pitchside cache build|status|clear [--source NAME] [--all]
  pitchside check-adapter SOURCE [--matches ID ...]   run the adapter contract
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

from pitchside.core.config import load_config
from pitchside.core.sources import load_sources


def _sources(args):
    import pitchside.football.adapters  # noqa: F401  (registers the football source types)
    config = load_config(args.config)
    sources = load_sources(config)
    if getattr(args, "source", None):
        sources = {args.source: sources[args.source]}
    return config, sources


def _mb(n: int) -> str:
    return f"{n / 1e6:,.1f} MB"


def cmd_cache(args) -> int:
    _, sources = _sources(args)
    for name, src in sources.items():
        c = src.cache
        if args.action == "build":
            t = time.perf_counter()
            src.build_cache(lambda msg, frac: print(f"  [{name}] {frac:4.0%} {msg}", flush=True))
            print(f"{name}: built in {time.perf_counter() - t:.1f} s, {_mb(c.size_bytes())} in {c.dir}")
        elif args.action == "status":
            built = c.dir.exists()
            stale = c.stale_dirs()
            print(f"{name}: fingerprint {c.fp}, {'built' if built else 'not built'} ({_mb(c.size_bytes())}); "
                  f"{len(stale)} stale folder(s) ({_mb(sum(c.size_bytes(d) for d in stale))})")
        elif args.action == "clear":
            removed = c.clear(stale_only=not args.all)
            print(f"{name}: removed {len(removed)} folder(s)")
    return 0


def cmd_check(args) -> int:
    from pitchside.core.db import Database
    from pitchside.football.contract import check_adapter
    _, sources = _sources(args)
    src = sources[args.source]
    df = check_adapter(Database(src), [int(m) for m in args.matches] if args.matches else None)
    for r in df.itertuples():
        print(f"{'ok  ' if r.ok else 'FAIL'}  {r.check}  ({r.detail})")
    return 0 if df.ok.all() else 1


def cmd_run(args) -> int:
    app = Path(__file__).parent / "app" / "main.py"
    from pitchside.app.theme import STREAMLIT_THEME
    cmd = [sys.executable, "-m", "streamlit", "run", str(app)]
    for k, v in STREAMLIT_THEME.items():
        cmd += [f"--{k}", v]
    if args.port:
        cmd += ["--server.port", str(args.port)]
    if args.headless:
        cmd += ["--server.headless", "true"]
    cmd += ["--"] + (["--config", str(Path(args.config).resolve())] if args.config else [])
    return subprocess.call(cmd)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pitchside", description="Football data viewer.")
    parser.add_argument("--config", help="pitchside.toml (default: PITCHSIDE_CONFIG or ./pitchside.toml)")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="start the app")
    run.add_argument("--port", type=int)
    run.add_argument("--headless", action="store_true")
    cache = sub.add_parser("cache", help="build, inspect or clear the derived-table cache")
    cache.add_argument("action", choices=["build", "status", "clear"])
    cache.add_argument("--source")
    cache.add_argument("--all", action="store_true", help="clear: everything, not only stale folders")
    check = sub.add_parser("check-adapter", help="run the adapter contract on a configured source")
    check.add_argument("source")
    check.add_argument("--matches", nargs="*")
    args = parser.parse_args(argv)
    return {"run": cmd_run, "cache": cmd_cache, "check-adapter": cmd_check}[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())

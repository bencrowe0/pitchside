"""Command line: `pitchside run`, `pitchside cache build|status|clear`, `pitchside check-adapter <source>`.

Phase 0 stub: the commands are filled in from phase 1 on.
"""
from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pitchside", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run", help="start the app")
    cache = sub.add_parser("cache", help="build, inspect or clear the derived-table cache")
    cache.add_argument("action", choices=["build", "status", "clear"])
    check = sub.add_parser("check-adapter", help="run the adapter contract on a configured source")
    check.add_argument("source")
    args = parser.parse_args(argv)
    print(f"pitchside {args.command}: not built yet (phase 0)", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

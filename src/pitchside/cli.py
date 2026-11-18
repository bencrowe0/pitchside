"""Command line.

  pitchside run [--config FILE]                       start the app (in this console)
  pitchside open                                      start it in the background if needed, open the browser
  pitchside stop | restart                            stop or restart the background server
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
            if "match_ids" in dir(src):           # tracking sources: the reports' per-match tables too (football/warm.py)
                from pitchside.core.db import Database
                from pitchside.football import report as R
                from pitchside.football.warm import warm
                db = Database(src)
                if R.supported(db):
                    warm(db, lambda msg, frac: print(f"  [{name}] {frac:4.0%} {msg}", flush=True))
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


# Background server for the desktop shortcut and bookmark. It runs the repo's own code (editable install), so edits
# show up on a browser refresh for pages, or after `pitchside restart` for imported modules.
ROOT = Path(__file__).resolve().parents[2]
PORT = 8601
URL = f"http://localhost:{PORT}"
PIDFILE = ROOT / ".cache" / "server.pid"
LOGFILE = ROOT / ".cache" / "server.log"


def _listening(port: int = PORT) -> bool:
    import socket
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _pid_on_port(port: int = PORT) -> int | None:
    """Windows: the PID listening on the port (netstat), for a server not started by `open`."""
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True).stdout
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 5 and parts[1].endswith(f":{port}") and parts[3] == "LISTENING":
            return int(parts[4])
    return None


def _start_background(args) -> None:
    PIDFILE.parent.mkdir(exist_ok=True)
    config = Path(args.config).resolve() if args.config else ROOT / "pitchside.toml"
    py = Path(sys.executable)
    pyw = py.with_name("pythonw.exe")
    cmd = [str(pyw if pyw.exists() else py), "-m", "pitchside.cli", "--config", str(config),
           "run", "--port", str(PORT), "--headless"]
    flags = (subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
             | subprocess.CREATE_NEW_PROCESS_GROUP) if sys.platform == "win32" else 0
    log = open(LOGFILE, "a", encoding="utf-8")
    log.write(f"\n--- started {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
    log.flush()
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         creationflags=flags, start_new_session=sys.platform != "win32")
    PIDFILE.write_text(str(p.pid), encoding="utf-8")


def _wait(up: bool, seconds: float = 60) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if _listening() == up:
            return True
        time.sleep(0.5)
    return False


def cmd_open(args) -> int:
    import webbrowser
    if not _listening():
        _start_background(args)
        if not _wait(True):
            print(f"pitchside didn't start within 60 s; see {LOGFILE}")
            return 1
    if not getattr(args, "no_browser", False):
        webbrowser.open(URL)
    print(f"pitchside is running at {URL}")
    return 0


def cmd_stop(args) -> int:
    pids = set()
    if PIDFILE.exists():
        pids.add(int(PIDFILE.read_text(encoding="utf-8").strip() or 0))
    if (p := _pid_on_port()):
        pids.add(p)
    pids.discard(0)
    for pid in pids:
        if sys.platform == "win32":  # /T: the launcher process and the streamlit child it started
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        else:
            import os, signal
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
    PIDFILE.unlink(missing_ok=True)
    ok = _wait(False, 15)
    print("pitchside stopped" if ok else f"something is still listening on port {PORT}")
    return 0 if ok else 1


def cmd_restart(args) -> int:
    cmd_stop(args)
    return cmd_open(args)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pitchside", description="Football data viewer.")
    parser.add_argument("--config", help="pitchside.toml (default: PITCHSIDE_CONFIG or ./pitchside.toml)")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="start the app")
    run.add_argument("--port", type=int)
    run.add_argument("--headless", action="store_true")
    opn = sub.add_parser("open", help="start in the background if needed and open the browser")
    opn.add_argument("--no-browser", action="store_true", help="start only (for login autostart)")
    sub.add_parser("stop", help="stop the background server")
    rst = sub.add_parser("restart", help="restart the background server (after editing imported modules)")
    rst.add_argument("--no-browser", action="store_true")
    cache = sub.add_parser("cache", help="build, inspect or clear the derived-table cache")
    cache.add_argument("action", choices=["build", "status", "clear"])
    cache.add_argument("--source")
    cache.add_argument("--all", action="store_true", help="clear: everything, not only stale folders")
    check = sub.add_parser("check-adapter", help="run the adapter contract on a configured source")
    check.add_argument("source")
    check.add_argument("--matches", nargs="*")
    args = parser.parse_args(argv)
    return {"run": cmd_run, "open": cmd_open, "stop": cmd_stop, "restart": cmd_restart,
            "cache": cmd_cache, "check-adapter": cmd_check}[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())

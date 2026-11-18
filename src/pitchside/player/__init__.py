"""The playback component: plays one half of a match on a pitch in the browser, fed in 30 s chunks.

A Streamlit custom component (`st.components.v2`: no iframe, no JavaScript build). Playing, pausing, scrubbing,
speed, jumps to key events and skips run in the browser with no Python rerun, so playback never restarts when
something else on the page reruns. The player talks to Python only when it must:
- `chunk` ({k, token}): the playhead entered chunk k, so Python sends chunks k-1..k+1 (the next 30 s is already
  there, so playback doesn't wait); `token` names the seek the request belongs to, so a stale one can be ignored;
- `frame`: the frame shown when playback stops (pause, a jump or scrub while paused, the end);
- `opts`: the viewer's options changed (lead-in, stop at the event, skip stretches with no tracking, same attacking
  direction, marker types), so the page can keep them;
- `goto` ({frame, stop, marker, n}): the viewer asked for a moment in another half (a click on that half of the match
  strip, or a jump to an event there); Python switches half and seeks (`n` counts requests, so each is seen once);
- `clicked` (a trigger: None on later runs): a player's id after a click on his dot, or DESELECTED (-1) after a
  second click on the selected player, which deselects him everywhere (Ben, 18 Nov).

Usable in any Streamlit app: `pitch_player(payload, key=...)`; `football/window.py` builds the data. The payload's
shape is checked here (`check_payload`), so a malformed one fails in Python with a message rather than drawing nothing.

Timing rule (the same in `player.js`, run under node by the tests): at speed s the player shows the data frame at
elapsed seconds x fps x s, so 1x is real time; drawing is capped at the screen's refresh rate. A gap of over a second
between drawn frames (a background tab) isn't counted, so playback resumes where it was. Waiting for a chunk holds
the clock rather than skipping time.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import streamlit as st

HERE = Path(__file__).parent
DESELECTED = -1                           # `clicked` after a click on the selected player: nobody is selected
SPEED_MIN, SPEED_MAX = 0.1, 10.0          # the slider runs 0.1x-10x on a log scale, 1x in the middle
LEADS = (5, 10, 30)                       # seconds of lead-in before a key event
MARKER_TYPES = ("goal", "shot", "line_break", "run_behind", "regain", "finder")   # finder: the event finder's list
RUN_KINDS = (0, 1, 2, 3)                  # home ball, away ball, nobody's ball, no tracking (football/window.py)
MAX_LINES = 5                             # lines in a team's shape (formation_detect.FORMATIONS: up to 4-1-2-2-1)
# Layers drawn on the pitch (PLAN.md phase 3), in the order the player offers them. Off by default, except the camera's
# view, drawn since phase 2. Their settings: trail and earlier-ghost seconds, the back line's definition ("deepest":
# the four deepest outfielders; "roles": line 1 of the team's shape), and "seen only" (hide estimated players).
# Space control (round B, `football/geometry.py`): "smooth" (nearest-player distances, softening with distance; the
# default), "influence" (Fernández & Bornn's model, as databallpy) or "voronoi", in the team colours; `project` moves
# the players 0.5 s ahead at their velocity for smooth and Voronoi (the influence model already looks 0.5 s ahead).
# Ben, 18 Nov: smooth as granular as a Voronoi with better smoothing, the influence model kept as an option. Then
# ("option to switch between white and black and adjust smoothing and how much is considered neutral"): `even`, the
# colour the team colours blend through at 50/50; `soft`, the smooth mode's power k (geometry.SMOOTH_POWERS: 2 softest,
# 8 sharpest); `band`, how far either side of 50% a share is drawn fully even (0.1: 40-60%).
# Round C2: "usual", the typical-shape ghost (each role's usual spot for the team's phase, its own where it repeats,
# else the league's: formation_detect.usual_spots); the scoreboard gains the phase of play.
LAYERS = ("trails", "velocity", "facing", "vision", "hull", "lines", "backline", "ghost", "usual", "halo", "space",
          "score", "camera")
TRAILS, GHOSTS, BACK_LINES = (2, 3, 5), (1, 2, 3), ("deepest", "roles")
SPACE_MODES = ("smooth", "influence", "voronoi")
# Facing (round C; football/facing.py, which the tests check these against): estimated as the run above FACING_FAST
# m/s, else the ball; its miss table is by speed band (FACING_BANDS edges) x ball behind (over FACING_BEHIND degrees).
FACING_FAST, FACING_BANDS, FACING_BEHIND = 2.0, (1.0, 2.0, 4.0), 120.0
FOV_HALVES = (60, 90)       # the vision cone either side of the facing (facing.FOV_HALVES)
SMOOTH_POWERS, EVENS, BANDS = (2, 3, 4, 6, 8), ("white", "black"), (0, 0.05, 0.1, 0.15, 0.2)
# Display options (round C2; PLAN.md phase 3: not layers): `vertical` stands the pitch on end (the home team attacking
# up when "same attacking direction" is on); `follow` zooms in on the ball or the clicked player, the view `zoom`
# metres across, panning with a centred one-second average so it doesn't shake.
FOLLOWS, ZOOMS = ("off", "ball", "player"), (30, 45, 60)
CHOICES = (("trail", TRAILS), ("ghost", GHOSTS), ("bl", BACK_LINES), ("space", SPACE_MODES), ("soft", SMOOTH_POWERS),
           ("even", EVENS), ("band", BANDS), ("fov", FOV_HALVES), ("follow", FOLLOWS), ("zoom", ZOOMS))
BOOLS = ("seen_only", "project", "vertical")
# Opening setup (Ben, 18 Nov: "default to this setup on open"): goals only on the strip, the camera view; then
# ("have scoreboard on by default too") the scoreboard. A following camera shows 60 m across at first (Ben, 18 Nov).
DEFAULT_OPTS = {"lead": 30, "stop": True, "skip": True, "flip": True, "types": ["goal"],
                "layers": ["score", "camera"], "trail": 3, "ghost": 2, "bl": "deepest", "seen_only": False,
                "space": "smooth", "project": False, "soft": 2, "even": "white", "band": 0, "fov": 60,
                "vertical": False, "follow": "off", "zoom": 60}

# payload keys -> what they hold (p = players)
PAYLOAD_KEYS = {
    "id": "a string naming this half; a new id resets the player",
    "fps": "data frames per second",
    "length": "pitch length in metres", "width": "pitch width in metres",
    # The half's frames are consecutive (football/window.py checks), so frame count is time in the timing rule.
    "first": "first frame of the half", "last": "last frame of the half",
    "clock0": "match clock in seconds at the first frame", "period": "1 or 2 (3, 4 in extra time)",
    "home_dir": "+1 when the home team attacks towards +x this half, else -1",
    "chunk_len": "frames per chunk; chunk k starts at first + k * chunk_len",
    "teams": "[home name, away name]",
    "players": "p dicts: id, team (0 home, 1 away), number, name; optional role, match_role, gk (a goalkeeper), "
               "line_in and line_out (his line in the team's shape with and without the ball in each spell of his "
               "team, one entry per spell: 1 = back line, up to MAX_LINES; null where he wasn't on, for a goalkeeper "
               "or where not read), moves ([[first frame, role or null, match minute]]: his role over match time "
               "where it left his match role; null = back to it)",
    "spells": "[home, away]: the frames where each team's eleven changed; a frame's spell is how many come at or "
              "before it",
    "chunks": "[{k, data}] in order of k; data is the chunk as a JSON string: {k, f0, n, p, x, y, seen, unseen, "
              "speed, ball, cam, ph}; ball rows are [x, y, z, seen] or null; ph the phase instances overlapping the "
              "chunk, [first frame, last frame, team in possession 0/1, its phase, the other team's phase] in order "
              "(a frame takes the latest one starting at or before it)",
    "strip": "the whole match: {halves: [{period, first, last, clock0}], runs: [[f0, f1, kind]] covering each half, "
             "markers: [{f, t, team, label, a, f1, p, s?, e?, c?}]} in frame order (`c`: a carry leg drawn solid before "
             "the arrow `a`); a jump to a marker leads in from `s` "
             "(else `f`) and stops at `e` (else `f`); type `finder` markers are the event finder's playlist",
    "seek": "{frame, token, stop?, marker?, event?} to show, or null; a new token moves the player there (paused), "
            "with `stop` the frame to stop on, `marker` the frame of the strip event it was a jump to, and `event` an "
            "arrow for an event from a chart: {s (start: the lead-in counts from it), f (solid from), f1 (drawn "
            "until), a (x0, y0, x1, y1 or null), c (a carry leg before it, same shape, or null), team, label? (the "
            "scoreboard layer shows it)}",
    "facing": "the estimated facing's miss on body pose data: [[p80, sigma]] in degrees for buckets 0-7 (speed band "
              "by FACING_BANDS x 2, + 1 when the ball is behind the run), or null when the source has no facing to "
              "measure it against",
    "pose": "body pose where the match has it, else null: {player (the clicked one's id, or null before a click), "
            "chunks [{k, data}]}, "
            "data a JSON string {f0, n, rows}: a row per frame, null or a string of two base-64 characters per "
            "coordinate (29 joints: x, y relative to his hips, z; centimetres + 2048; '__' unknown)",
    "usual": "the typical-shape ghost, or null where the source has no roles: [home, away], each {roles: [role "
             "names], keys: {context key: [own (1 the team's own spots, 0 the league's), x1, y1, ... per role]}} in "
             "the team's attacking frame (null where there's no spot for a role)",
    "selected": "the clicked player's id (the page remembers him across halves and reruns), or null",
    "opts": "the viewer's options: see DEFAULT_OPTS",
    "style": "colours and font: see STYLE_KEYS",
}
# per chunk, rows of n frames: a row holds a value for each player in the chunk's `p` (indexes into `players`; null
# when he has no position), or is null when the frame has no positions at all (a broadcast replay or camera cut)
CHUNK_ROWS = {"x": "metres", "y": "metres",
              # Seen is its own array: an estimated player's time unseen can be unknown (SkillCorner: unseen since a
              # broadcast cut, so `unseen_s` is NULL), and reading that NULL as "seen" drew estimated players as seen.
              "seen": "1 seen, 0 estimated", "unseen": "seconds since last seen (0 when seen; null when not known)",
              "speed": "m/s"}
# optional per chunk, same shape (null rows where the frame has no positions): only where the source has them
OPTIONAL_CHUNK_ROWS = {"face": "real facing (body pose), degrees anticlockwise from +x, as a string of two base-64 "
                               "characters per player (football/facing.py encode_row; '__' unknown)"}
STYLE_KEYS = ["bg", "grass", "line", "text", "muted", "panel", "border", "accent", "font", "teams", "neutral"]


def _fail(msg: str) -> None:
    raise ValueError(f"player payload: {msg}")


def check_chunk(c: dict, p: dict) -> None:
    """Raise ValueError naming the first thing wrong with one parsed chunk of payload `p`."""
    first, last, cl, n_pl = p["first"], p["last"], p["chunk_len"], len(p["players"])
    k = c.get("k")
    if not isinstance(k, int) or c.get("f0") != first + k * cl:
        _fail(f"chunk {k} starts at {c.get('f0')}, not first + k * chunk_len")
    n = min(cl, last - c["f0"] + 1)
    if c.get("n") != n or n <= 0:
        _fail(f"chunk {k} has n = {c.get('n')}, expected {n}")
    for key in (*CHUNK_ROWS, "ball", "cam"):
        if len(c.get(key, [])) != n:
            _fail(f"chunk {k} '{key}' has {len(c.get(key, []))} rows for {n} frames")
    cols = c.get("p")
    if not isinstance(cols, list) or cols != sorted(set(cols)) or any(not 0 <= j < n_pl for j in cols):
        _fail(f"chunk {k} 'p' must list distinct player indexes 0-{n_pl - 1} in order")
    for key in CHUNK_ROWS:
        bad = next((i for i, row in enumerate(c[key]) if row is not None and len(row) != len(cols)), None)
        if bad is not None:
            _fail(f"chunk {k} '{key}' row {bad} has {len(c[key][bad])} values for {len(cols)} players")
    rows = [key for key in (*CHUNK_ROWS, *OPTIONAL_CHUNK_ROWS) if key in c]
    for key in OPTIONAL_CHUNK_ROWS:
        if key in c and (len(c[key]) != n or any(r is not None and (not isinstance(r, str) or len(r) != 2 * len(cols))
                                                 for r in c[key])):
            _fail(f"chunk {k} '{key}' must have {n} rows of {2 * len(cols)} characters (or null)")
    if len({tuple(i for i, row in enumerate(c[key]) if row is None) for key in rows}) != 1:
        _fail(f"chunk {k}: frames with no positions must be null in every row array")
    ph = c.get("ph", [])
    if not isinstance(ph, list) or any(not (isinstance(r, list) and len(r) == 5 and r[0] <= r[1] and r[2] in (0, 1)
                                            and r[0] <= c["f0"] + n - 1 and r[1] >= c["f0"]) for r in ph) \
            or [r[0] for r in ph] != sorted(r[0] for r in ph):
        _fail(f"chunk {k} 'ph' must list [f0, f1, team 0/1, phase, phase] overlapping the chunk, in order")
    if any(b is not None and (len(b) != 4 or b[3] not in (0, 1, None)) for b in c["ball"]) \
            or any(cm is not None and len(cm) != 8 for cm in c["cam"]):
        _fail(f"chunk {k}: ball rows need [x, y, z, seen 0/1/null] or null, and camera rows 8 corners or null")


def _leg_ok(v) -> bool:
    """An arrow leg: [x0, y0, x1, y1] or None."""
    return v is None or (isinstance(v, list) and len(v) == 4)


def check_payload(p: dict[str, Any]) -> None:
    """Raise ValueError naming the first thing wrong with a payload."""
    missing = [k for k in PAYLOAD_KEYS if k not in p]
    if missing:
        _fail(f"missing {missing}")
    if not (p["fps"] and p["fps"] > 0 and p["length"] > 0 and p["width"] > 0 and p["chunk_len"] > 0):
        _fail("needs positive fps, length, width and chunk_len")
    if not p["first"] <= p["last"]:
        _fail(f"first frame {p['first']} is after last {p['last']}")
    if p["home_dir"] not in (1, -1) or len(p["teams"]) != 2:
        _fail("home_dir must be 1 or -1, with two team names")
    if len(p["spells"]) != 2 or any(not isinstance(c, list) or c != sorted(set(c)) for c in p["spells"]):
        _fail("spells must be two lists of frames, each in order")
    if not p["players"]:
        _fail("needs at least one player")
    for pl in p["players"]:
        if pl.get("team") not in (0, 1) or "id" not in pl:
            _fail(f"player entry {pl!r} needs an id and team 0 or 1")
        n_sp = len(p["spells"][pl["team"]]) + 1
        if not all(pl.get(k) is None or isinstance(pl[k], list) and len(pl[k]) == n_sp
                   and all(v is None or (isinstance(v, int) and 1 <= v <= MAX_LINES) for v in pl[k])
                   for k in ("line_in", "line_out")) or not isinstance(pl.get("gk", False), bool):
            _fail(f"player entry {pl!r}: line_in/line_out must list {n_sp} spells of 1-{MAX_LINES} or null, "
                  "gk true/false")
        mv = pl.get("moves", [])
        if not isinstance(mv, list) or any(not (isinstance(e, list) and len(e) == 3 and isinstance(e[0], int)
                                                and (e[1] is None or isinstance(e[1], str))) for e in mv)                 or [e[0] for e in mv] != sorted({e[0] for e in mv}):
            _fail(f"player entry {pl!r}: moves must be [first frame, role or null, minute] in frame order")
    ks = []
    for item in p["chunks"]:
        c = json.loads(item["data"])
        if c.get("k") != item.get("k"):
            _fail(f"chunk labelled {item.get('k')} holds chunk {c.get('k')}")
        check_chunk(c, p)
        ks.append(c["k"])
    if ks != sorted(set(ks)):
        _fail(f"chunks must be distinct and in order, got {ks}")
    halves, runs = p["strip"]["halves"], p["strip"]["runs"]
    here = [h for h in halves if h["period"] == p["period"]]
    if not here or (here[0]["first"], here[0]["last"]) != (p["first"], p["last"]):
        _fail(f"strip halves must include this half ({p['period']}: {p['first']}-{p['last']})")
    for h in halves:
        rs = [r for r in runs if h["first"] <= r[0] <= h["last"]]
        if (not rs or rs[0][0] != h["first"] or rs[-1][1] != h["last"]
                or any(b[0] != a[1] + 1 for a, b in zip(rs, rs[1:]))
                or any(r[2] not in RUN_KINDS or r[0] > r[1] for r in rs)):
            _fail(f"strip runs must cover half {h['period']} in order with no gap or overlap, kinds 0-3")
    if [r[0] for r in runs] != sorted(r[0] for r in runs):
        _fail("strip runs must be in frame order")
    period_of = lambda f: next((h["period"] for h in halves if h["first"] <= f <= h["last"]), None)  # noqa: E731
    for m in p["strip"]["markers"]:
        if period_of(m["f"]) != m.get("p") or m["t"] not in MARKER_TYPES or m["team"] not in (0, 1)                 or any(m.get(k) is not None and period_of(m[k]) != m["p"] for k in ("s", "e"))                 or not all(_leg_ok(m.get(k)) for k in ("a", "c")):
            _fail(f"marker {m!r} is outside its half or of an unknown type")
    if [m["f"] for m in p["strip"]["markers"]] != sorted(m["f"] for m in p["strip"]["markers"]):
        _fail("strip markers must be in frame order")
    sk = p["seek"]
    if sk is not None and not (isinstance(sk.get("token"), int) and p["first"] <= sk.get("frame", -1) <= p["last"]
                               and all(sk.get(k) is None or p["first"] <= sk[k] <= p["last"]
                                       for k in ("stop", "marker"))):
        _fail(f"seek {sk!r} needs an int token and frame, stop and marker inside the half")
    ev = (sk or {}).get("event")
    if ev is not None and not (isinstance(ev, dict)
                               and all(p["first"] <= ev.get(k, -1) <= p["last"] for k in ("s", "f", "f1"))
                               and ev.get("team") in (0, 1)
                               and all(_leg_ok(ev.get(k)) for k in ("a", "c"))):
        _fail(f"seek event {ev!r} needs s, f and f1 inside the half, team 0 or 1, and arrows (a, c) of 4 numbers "
              "or null")
    o = p["opts"]
    if (o.get("lead") not in LEADS or not all(isinstance(o.get(b), bool) for b in ("stop", "skip", "flip"))
            or not set(o.get("types", [])) <= set(MARKER_TYPES)):
        _fail(f"opts {o!r} need lead in {LEADS}, stop/skip/flip booleans and known marker types")
    if not isinstance(o.get("layers"), list) or not set(o["layers"]) <= set(LAYERS):
        _fail(f"opts layers {o.get('layers')!r} must be a list of known layers {LAYERS}")
    for k, allowed in CHOICES:
        if o.get(k) not in allowed or isinstance(o.get(k), bool):
            _fail(f"opts {k} in {allowed}, got {o.get(k)!r}")
    for b in BOOLS:
        if not isinstance(o.get(b), bool):
            _fail(f"opts {b} must be true/false, got {o.get(b)!r}")
    if p["selected"] is not None and p["selected"] not in {pl["id"] for pl in p["players"]}:
        _fail(f"selected {p['selected']!r} must be one of the players' ids or null")
    u = p["usual"]
    if u is not None and not (isinstance(u, list) and len(u) == 2 and all(
            isinstance(t, dict) and isinstance(t.get("roles"), list) and isinstance(t.get("keys"), dict)
            and all(isinstance(v, list) and len(v) == 1 + 2 * len(t["roles"]) and v[0] in (0, 1)
                    for v in t["keys"].values()) for t in u)):
        _fail("usual must be null or [home, away] of {roles, keys: {key: [own 0/1, x, y per role]}}")
    ps = p["pose"]
    if ps is not None and (not isinstance(ps, dict) or ps.get("player") not in {pl["id"] for pl in p["players"]} | {None}
                           or not isinstance(ps.get("chunks"), list)
                           or any(not isinstance(c.get("data"), str) for c in ps["chunks"])):
        _fail("pose must be null or {player: one of the players' ids or null, chunks: [{k, data: JSON string}]}")
    style_missing = [k for k in STYLE_KEYS if k not in p["style"]]
    if style_missing or len(p["style"]["teams"]) != 2 or len(p["style"]["neutral"]) != 2:
        _fail(f"style needs {STYLE_KEYS} with two team colours and two even colours (missing {style_missing})")


def clean_opts(o: Any) -> dict:
    """Options as the player reported them, with the defaults for anything missing or malformed."""
    o = o if isinstance(o, dict) else {}
    out = dict(DEFAULT_OPTS)
    if o.get("lead") in LEADS:
        out["lead"] = o["lead"]
    for b in ("stop", "skip", "flip"):
        if isinstance(o.get(b), bool):
            out[b] = o[b]
    if isinstance(o.get("types"), list):
        out["types"] = [t for t in MARKER_TYPES if t in o["types"]]
    if isinstance(o.get("layers"), list):
        out["layers"] = [t for t in LAYERS if t in o["layers"]]
    for k, allowed in CHOICES:
        if o.get(k) in allowed and not isinstance(o.get(k), bool):    # True == 1: not a scale
            out[k] = o[k]
    for b in BOOLS:
        if isinstance(o.get(b), bool):
            out[b] = o[b]
    return out


def data_frame_at(elapsed_s: float, fps: float, speed: float, n_frames: int) -> int:
    """Index of the data frame shown `elapsed_s` seconds after play started from the first frame (the timing rule)."""
    if not SPEED_MIN <= speed <= SPEED_MAX:
        raise ValueError(f"speed {speed} outside {SPEED_MIN}-{SPEED_MAX}")
    return min(n_frames - 1, math.floor(elapsed_s * fps * speed + 1e-9))


def speed_from_slider(u: float) -> float:
    """Slider position 0..1 -> speed on a log scale, 0.1x at 0, 1x at 0.5, 10x at 1."""
    return SPEED_MIN * (SPEED_MAX / SPEED_MIN) ** min(1.0, max(0.0, u))


_component = st.components.v2.component(
    "pitchside_player",
    html='<div class="ps-player" tabindex="0"></div>',
    css=(HERE / "player.css").read_text(encoding="utf-8"),
    js=(HERE / "player.js").read_text(encoding="utf-8"),
)


def pitch_player(payload: dict[str, Any], *, key: str) -> dict[str, Any]:
    """Draw the player. Returns what Python last heard: {"frame": shown when playback stopped, or None; "chunk":
    {k, token} the playhead is in, or None; "opts": the viewer's options, or None; "goto": a moment asked for in
    another half, or None; "clicked": a player's id clicked on this run, DESELECTED, or None}."""
    check_payload(payload)
    res = _component(key=key, data=payload, default={"frame": None, "chunk": None, "opts": None, "goto": None},
                     on_frame_change=lambda: None, on_chunk_change=lambda: None, on_opts_change=lambda: None,
                     on_goto_change=lambda: None, on_clicked_change=lambda: None)
    return {k: getattr(res, k, None) for k in ("frame", "chunk", "opts", "goto", "clicked")}

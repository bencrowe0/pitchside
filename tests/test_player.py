"""The playback component (pitchside/player): payload checks, the timing rule, and player.js's own rules run under
node (timing, chunks, skips, jumps to key events, keys)."""
import copy
import json
import re
import shutil
import subprocess

import pytest

from pitchside import player as P


def _chunk(k, f0, n, players=2):
    return {"k": k, "data": json.dumps({
        "k": k, "f0": f0, "n": n, "p": list(range(players)), "x": [[0.0] * players] * n, "y": [[0.0] * players] * n,
        "seen": [[1, 0][:players] + [1] * max(0, players - 2)] * n,
        "unseen": [[0.0, None][:players] + [0.0] * max(0, players - 2)] * n,
        "speed": [[1.0] * players] * n, "ball": [[0.0, 0.0, 0.0, 1]] * n, "cam": [None] * n,
        "ph": [[f0, f0 + n - 1, 0, "build_up", "high_block"]]})}


def _payload(players=2):
    """A half of frames 100-104 in chunks of 3: chunk 0 = 100-102, chunk 1 = 103-104."""
    return {
        "id": "t", "fps": 10.0, "length": 105.0, "width": 68.0, "first": 100, "last": 104, "clock0": 0.0,
        "period": 1, "home_dir": 1, "chunk_len": 3, "teams": ["Home", "Away"],
        "players": [{"id": k, "team": k % 2, "number": k + 1, "name": f"P{k}"} for k in range(players)],
        "spells": [[], []],
        "chunks": [_chunk(0, 100, 3, players), _chunk(1, 103, 2, players)],
        "strip": {"halves": [{"period": 1, "first": 100, "last": 104, "clock0": 0.0},
                             {"period": 2, "first": 200, "last": 203, "clock0": 2700.0}],
                  "runs": [[100, 101, 0], [102, 104, 3], [200, 203, 1]],
                  "markers": [{"f": 101, "t": "shot", "team": 0, "label": "#1 P0, shot, 0:00", "a": None, "f1": 121,
                               "p": 1},
                              {"f": 201, "t": "goal", "team": 1, "label": "#2 P1, goal, 45:00", "a": None, "f1": 221,
                               "p": 2}]},
        "seek": {"frame": 102, "token": 1}, "opts": dict(P.DEFAULT_OPTS), "facing": None, "pose": None,
        "selected": None,
        "usual": [{"roles": ["RB", "CF"], "keys": {"Build-up": [1, -30.0, -25.0, 20.0, None]}},
                  {"roles": ["LB"], "keys": {"High block": [0, -20.0, 25.0]}}],
        "style": {k: "#000" for k in P.STYLE_KEYS} | {"teams": ["#33BBEE", "#EE7733"],
                                                       "neutral": ["#C8D0DC", "#000000"]},
    }


def _edit_chunk(payload, i, **change):
    c = json.loads(payload["chunks"][i]["data"])
    c.update(change)
    payload["chunks"][i]["data"] = json.dumps(c)


def test_a_good_payload_passes():
    P.check_payload(_payload())


@pytest.mark.parametrize("change, message", [
    (lambda p: p.pop("strip"), "missing"),
    (lambda p: p.update(fps=0), "positive fps"),
    (lambda p: p.update(first=200), "after last"),
    (lambda p: p["players"][0].update(team=2), "team 0 or 1"),
    (lambda p: p["style"].update(teams=["#fff"]), "two team colours"),
    (lambda p: _edit_chunk(p, 1, f0=104), "chunk 1 starts at 104"),
    (lambda p: _edit_chunk(p, 1, n=3), "chunk 1 has n = 3, expected 2"),
    (lambda p: _edit_chunk(p, 0, x=[[0.0, 0.0]] * 2), "'x' has 2 rows for 3 frames"),
    (lambda p: _edit_chunk(p, 0, seen=[[1], [1], [1]]), "'seen' row 0 has 1 values for 2 players"),
    (lambda p: _edit_chunk(p, 0, p=[1, 0]), "'p' must list distinct player indexes"),
    (lambda p: _edit_chunk(p, 0, p=[0, 5]), "'p' must list distinct player indexes"),
    (lambda p: _edit_chunk(p, 0, x=[None, [0.0, 0.0], [0.0, 0.0]]), "null in every row array"),
    (lambda p: p["chunks"].reverse(), "distinct and in order"),
    (lambda p: p["chunks"][0].update(k=1), "labelled 1 holds chunk 0"),
    (lambda p: p["strip"].update(runs=[[100, 101, 0], [103, 104, 3], [200, 203, 1]]), "no gap or overlap"),
    (lambda p: p["strip"].update(runs=[[100, 104, 7], [200, 203, 1]]), "kinds 0-3"),
    (lambda p: p["strip"].update(runs=[[100, 104, 0]]), "cover half 2"),
    (lambda p: p["strip"]["halves"].pop(0), "must include this half"),
    (lambda p: p["strip"]["markers"][0].update(f=500), "outside its half"),
    (lambda p: p["strip"]["markers"][1].update(p=1), "outside its half"),
    (lambda p: p.update(seek={"frame": 99, "token": 2}), "inside the half"),
    (lambda p: p.update(seek={"frame": 101, "token": 2, "stop": 201}), "inside the half"),
    (lambda p: _edit_chunk(p, 0, ball=[[0.0, 0.0, 0.0]] * 3), "ball rows need"),
    (lambda p: p.update(seek={"frame": 101, "token": 2, "event": {"s": 100, "f": 101, "f1": 500, "a": None,
                                                                  "team": 0}}), "seek event"),
    (lambda p: p.update(seek={"frame": 101, "token": 2, "event": {"s": 100, "f": 101, "f1": 102, "a": [1, 2],
                                                                  "team": 0}}), "seek event"),
    (lambda p: p.update(seek={"frame": 101, "token": 2, "event": {"f": 101, "f1": 102, "a": None, "team": 0}}),
     "seek event"),
    (lambda p: _edit_chunk(p, 0, ball=[[0.0, 0.0, 0.0, 2]] * 3), "ball rows need"),
    (lambda p: p["opts"].update(lead=7), "lead in"),
    (lambda p: p["opts"].update(types=["corner"]), "known marker types"),
    (lambda p: p["opts"].update(layers=["hull", "fog"]), "known layers"),
    (lambda p: p["opts"].update(trail=4), "trail in"),
    (lambda p: p["opts"].update(ghost=0), "ghost in"),
    (lambda p: p["opts"].update(bl="widest"), "bl in"),
    (lambda p: p["opts"].update(seen_only="no"), "seen_only"),
    (lambda p: p["opts"].update(space="pitch control"), "space in"),
    (lambda p: p["opts"].update(soft=5), "soft in"),
    (lambda p: p["opts"].update(even="grey"), "even in"),
    (lambda p: p["opts"].update(band=0.5), "band in"),
    (lambda p: p["opts"].update(project=1), "project"),
    # round C2: phase instances in the chunks, the usual shape, the display options
    (lambda p: _edit_chunk(p, 0, ph=[[90, 99, 0, "create", "medium_block"]]), "'ph' must list"),
    (lambda p: _edit_chunk(p, 0, ph=[[100, 102, 2, "create", "medium_block"]]), "'ph' must list"),
    (lambda p: _edit_chunk(p, 0, ph=[[101, 102, 0, "a", "b"], [100, 101, 1, "c", "d"]]), "'ph' must list"),
    (lambda p: p["usual"][0]["keys"].update({"Create": [1, 0.0]}), "usual must be"),
    (lambda p: p["usual"][1]["keys"].update({"Create": [3, 0.0, 0.0]}), "usual must be"),
    (lambda p: p.update(usual=[p["usual"][0]]), "usual must be"),
    (lambda p: p["opts"].update(vertical="yes"), "vertical"),
    (lambda p: p["opts"].update(follow="striker"), "follow in"),
    (lambda p: p["opts"].update(zoom=50), "zoom in"),
    (lambda p: p.update(selected=99), "selected 99"),
])
def test_a_bad_payload_says_what_is_wrong(change, message):
    p = copy.deepcopy(_payload())
    change(p)
    with pytest.raises(ValueError, match=re.escape(message)):
        P.check_payload(p)


def test_clean_opts_keeps_good_values_and_defaults_the_rest():
    assert P.clean_opts(None) == P.DEFAULT_OPTS
    o = P.clean_opts({"lead": 10, "stop": False, "skip": "yes", "types": ["regain", "corner", "goal"]})
    assert o == {**P.DEFAULT_OPTS, "lead": 10, "stop": False, "types": ["goal", "regain"]}
    # phase 3 layers: known ones kept in the player's order, settings only from their allowed values
    o = P.clean_opts({"layers": ["hull", "fog", "trails"], "trail": 5, "ghost": 7, "bl": "roles", "seen_only": True})
    assert o == {**P.DEFAULT_OPTS, "layers": ["trails", "hull"], "trail": 5, "bl": "roles", "seen_only": True}
    assert P.DEFAULT_OPTS["layers"] == ["score", "camera"]   # the camera patch (phase 2) and the scoreboard (18 Nov)
    assert set(P.DEFAULT_OPTS["layers"]) <= set(P.LAYERS)
    # round B: space control and its settings
    assert "space" in P.LAYERS
    o = P.clean_opts({"layers": ["space"], "space": "voronoi", "project": True})
    assert o == {**P.DEFAULT_OPTS, "layers": ["space"], "space": "voronoi", "project": True}
    # settings from round B's first try (18 Nov: scale, palette) are dropped; an unknown mode falls back to smooth
    o = P.clean_opts({"space": "fog", "scale": 4, "palette": "bwr", "project": "yes"})
    assert (o["space"], o["project"]) == ("smooth", False) and "scale" not in o and "palette" not in o
    assert P.SPACE_MODES == ("smooth", "influence", "voronoi") and P.DEFAULT_OPTS["space"] == "smooth"
    # Ben, 18 Nov: even colour, smoothing, even band
    o = P.clean_opts({"soft": 8, "even": "black", "band": 0.15})
    assert (o["soft"], o["even"], o["band"]) == (8, "black", 0.15)
    o = P.clean_opts({"soft": 5, "even": "grey", "band": True})
    assert (o["soft"], o["even"], o["band"]) == (2, "white", 0)      # Ben's defaults: most smoothing, white, 50% only
    from pitchside.football import geometry as G
    assert P.SMOOTH_POWERS == G.SMOOTH_POWERS and G.SMOOTH_POWER == P.DEFAULT_OPTS["soft"]
    # round C2: the usual shape is a layer; the vertical pitch and camera follow are display options, off at first
    assert "usual" in P.LAYERS and P.LAYERS.index("usual") == P.LAYERS.index("ghost") + 1
    assert (P.DEFAULT_OPTS["vertical"], P.DEFAULT_OPTS["follow"], P.DEFAULT_OPTS["zoom"]) == (False, "off", 60)
    o = P.clean_opts({"vertical": True, "follow": "player", "zoom": 30})
    assert (o["vertical"], o["follow"], o["zoom"]) == (True, "player", 30)
    o = P.clean_opts({"vertical": 1, "follow": "keeper", "zoom": True})
    assert (o["vertical"], o["follow"], o["zoom"]) == (False, "off", 60)    # Ben: follow at 60 m by default


def test_timing_rule_matches_the_plan():
    # PLAN.md phase 2: 1x -> 10 data frames a second, 0.1x -> 1, 10x -> 100 (drawn at the screen's rate)
    assert P.data_frame_at(1.0, 10, 1.0, 1000) == 10
    assert P.data_frame_at(1.0, 10, 0.1, 1000) == 1
    assert P.data_frame_at(1.0, 10, 10.0, 1000) == 100
    assert P.data_frame_at(0.3, 10, 1.0, 1000) == 3          # no float shortfall (0.3 * 10 = 2.9999...)
    assert P.data_frame_at(60.0, 10, 10.0, 100) == 99         # stops on the last frame
    with pytest.raises(ValueError):
        P.data_frame_at(1.0, 10, 20.0, 100)


def test_speed_slider_is_log_with_1x_in_the_middle():
    assert P.speed_from_slider(0) == pytest.approx(0.1)
    assert P.speed_from_slider(0.5) == pytest.approx(1.0)
    assert P.speed_from_slider(1) == pytest.approx(10.0)
    assert P.speed_from_slider(-1) == pytest.approx(0.1) and P.speed_from_slider(2) == pytest.approx(10.0)


def _node(script: str):
    """Run `script` under node with player.js imported as `m`; return what it prints as JSON."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed: the JavaScript tests need it")
    src = (P.HERE / "player.js").as_uri()
    # the script goes in on stdin, not `-e`: a real payload is far longer than a Windows command line (WinError 206)
    out = subprocess.run([node, "--input-type=module"], input=f"const m = await import({src!r});\n{script}",
                         capture_output=True, text=True, encoding="utf-8", timeout=60, check=True)
    return json.loads(out.stdout)


def test_javascript_timing_is_the_rule():
    """Runs player.js's own advance() with simulated browser ticks and checks the frame shown against
    data_frame_at at every tick: steady 60 Hz, jittered ticks, a speed change mid-play, a stall, a tick stamped before
    the click."""
    r = _node("""
const play = (ticks, fps, speeds) => {          // ticks: ms after the click; speeds: [at_ms, speed], first at 0
  const s = { pos: 0, last: 0, playing: true, speed: speeds[0][1], data: { fps } };  // the click sets last = 0
  const todo = speeds.slice(1), out = [];
  for (const t of ticks) {
    while (todo.length && todo[0][0] <= t) { const [at, sp] = todo.shift(); m.setSpeed(s, sp, at); }
    ({ pos: s.pos, last: s.last } = m.advance(s.pos, s.last, t, fps, s.speed));
    out.push(s.pos);
  }
  return out;
};
let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const steady = Array.from({ length: 600 }, (_, k) => (k + 1) * 1000 / 60);
const jitter = []; for (let t = 0; t < 10000;) { t += 4 + rnd() * 36; jitter.push(t); }
console.log(JSON.stringify({
  steady: play(steady, 10, [[0, 1]]), steadyTicks: steady,
  jitter: play(jitter, 10, [[0, 0.32]]), jitterTicks: jitter,
  change: play([1000, 2000, 3000, 4000, 5000, 5500, 6000], 10, [[0, 1], [4500, 10]]).pop(),
  paused: (() => { const s = { pos: 7, last: null, playing: false, speed: 1, data: { fps: 10 } };
                   m.setSpeed(s, 3, 5000); return [s.pos, s.speed]; })(),
  stall: play([100, 30100, 30200], 10, [[0, 1]]),
  early: m.advance(0, 1000, 999.5, 10, 1),
  frames: [m.frameAt(2.9999999999), m.frameAt(3), m.frameAt(3.99)],
}));
""")
    for pos, t in zip(r["steady"], r["steadyTicks"]):
        assert pos == pytest.approx(t / 1000 * 10, abs=1e-9)
    assert P.data_frame_at(r["steadyTicks"][-1] / 1000, 10, 1.0, 1000) == 100
    for pos, t in zip(r["jitter"], r["jitterTicks"]):
        assert pos == pytest.approx(t / 1000 * 10 * 0.32, abs=1e-9)
        assert int(pos + 1e-9) == P.data_frame_at(t / 1000, 10, 0.32, 10**6)
    # a speed change between ticks counts from its own moment: 4.5 s at 1x, then 1.5 s at 10x
    assert r["change"] == pytest.approx(45 + 150, abs=1e-9)
    assert r["paused"] == [7, 3]                                  # while paused it only changes the speed
    assert r["stall"] == pytest.approx([1.0, 11.0, 12.0], abs=1e-9)   # a 30 s stall counts as 1 s
    assert r["early"] == {"pos": 0, "last": 1000}                # a tick stamped before the click never steps back
    assert r["frames"] == [3, 3, 3]                               # float shortfall absorbed


def test_javascript_chunks_and_rows():
    """Frames map to chunks from the half's first frame; a frame in a chunk not sent has no row (the player holds);
    a chunk already parsed is reused, not parsed again."""
    r = _node("""
const p = %s;
const store = m.mergeChunks(new Map(), p.chunks);
const again = m.mergeChunks(store, [p.chunks[1]]);
const at = (f) => { const x = m.rowAt(store, f, 100, 3); return x ? [x.c.k, x.i] : null; };
console.log(JSON.stringify({
  chunkOf: [100, 102, 103, 104].map((f) => m.chunkOf(f, 100, 3)),
  rows: [100, 102, 103, 104, 105, 99].map(at),
  reused: again.get(1) === store.get(1), size: again.size,
}));
""" % json.dumps(_payload()))
    assert r["chunkOf"] == [0, 0, 1, 1]
    assert r["rows"] == [[0, 0], [0, 2], [1, 0], [1, 1], None, None]
    assert r["reused"] and r["size"] == 1


def test_javascript_strip_rules():
    """Skipping stretches with no tracking, lead-ins, next/previous events and the frame they count from."""
    r = _node("""
const runs = [[100, 149, 0], [150, 199, 3], [200, 300, 1]];
const mk = [{f: 160, t: 'shot', f1: 180}, {f: 220, t: 'regain', f1: 240}, {f: 260, t: 'shot', f1: 280}];
console.log(JSON.stringify({
  runAt: [100, 149, 150, 300, 99, 301].map((f) => m.runAt(runs, f)),
  skip: [120.5, 150, 175.2, 199.9, 200].map((p) => m.skipNoTracking(runs, p, 300)),
  skipToEnd: m.skipNoTracking([[0, 9, 0], [10, 20, 3]], 15, 20),
  lead: [m.leadIn(260, 5, 10, 100), m.leadIn(500, 30, 10, 100), m.leadIn(260, 30, 10, 100)],
  next: [m.nextMarker(mk, 100, ['shot', 'regain'], 1), m.nextMarker(mk, 160, ['shot', 'regain'], 1),
         m.nextMarker(mk, 160, ['shot'], 1), m.nextMarker(mk, 260, ['shot'], 1), m.nextMarker(mk, 260, ['shot'], -1),
         m.nextMarker(mk, 160, ['shot'], -1)],
  ref: [m.markerRef(mk, 0, 110), m.markerRef(mk, 0, 181), m.markerRef(mk, null, 110)],
}));
""")
    assert r["runAt"] == [0, 0, 1, 2, -1, -1]
    assert r["skip"] == [120.5, 200, 200, 200, 200]               # inside a no-tracking run -> first tracked frame
    assert r["skipToEnd"] == 20                                    # no tracking to the end: stop on the last frame
    assert r["lead"] == [210, 200, 100]                            # 5 s and 30 s before; never before the half
    assert r["next"] == [0, 1, 2, -1, 0, -1]
    # after jumping to the shot at 160 (landing at its lead-in, say 110), "next" counts from 160, not 110,
    # so it doesn't find the same shot again; once its moment is over (past f1) it counts from the playhead
    assert r["ref"] == [160, 181, 110]


def test_javascript_play_step_holds_or_jumps():
    """One tick of playback: plays inside loaded chunks; holds the clock at a chunk not loaded yet; a skip over a
    stretch with no tracking lands on its far side even when that chunk is still on its way (17 Nov: holding at the old
    frame made the player ask for two chunks in turn, a rerun loop); stops on the event or the half's last frame."""
    r = _node("""
const d = { fps: 10, first: 0, last: 899, chunk_len: 300,
            strip: { runs: [[0, 99, 0], [100, 449, 3], [450, 899, 1]] } };
const chunk = (k) => ({ k, f0: k * 300, n: 300 });
const store = (...ks) => new Map(ks.map((k) => [k, chunk(k)]));
const st = (pos, extra) => ({ pos, last: 0, speed: 1, playing: true, stopAt: null, opts: { skip: false }, ...extra });
console.log(JSON.stringify({
  plays: m.playStep(st(10), d, store(0), 1000),
  holds: m.playStep(st(295), d, store(0), 1000),
  skipLoaded: m.playStep(st(90, { opts: { skip: true } }), d, store(0, 1), 1000),
  skipMissing: m.playStep(st(90, { opts: { skip: true } }), d, store(0), 1000),
  stops: m.playStep(st(195, { stopAt: 200 }), d, store(0), 1000),
  end: m.playStep(st(895), d, store(2), 1000),
}));
""")
    assert r["plays"] == {"pos": 20, "last": 1000, "playing": True, "stopAt": None, "waiting": False}
    assert r["holds"] == {"pos": 295, "last": 1000, "playing": True, "stopAt": None, "waiting": True}
    assert r["skipLoaded"]["pos"] == 450 and not r["skipLoaded"]["waiting"]
    # lands on the far side (450, chunk 1) and waits there, so the playhead names the one chunk it needs
    assert r["skipMissing"] == {"pos": 450, "last": 1000, "playing": True, "stopAt": None, "waiting": True}
    assert r["stops"] == {"pos": 200, "last": 1000, "playing": False, "stopAt": None, "waiting": False}
    assert r["end"]["pos"] == 899 and r["end"]["playing"] is False


def test_javascript_strip_covers_the_whole_match():
    """The match strip lays the halves side by side in proportion to their length, with a gap; x and frame map both
    ways, and a frame in either half lands in that half's part (17 Nov: a strip of one half showed 3 of 5 goals)."""
    r = _node("""
const L = m.stripLayout([{first: 0, last: 299}, {first: 1000, last: 1099}], 408, 8);
console.log(JSON.stringify({
  parts: L.parts.map((p) => [p.x0, p.w]),
  xs: [0, 150, 300, 1000, 1050, 1100].map((f) => L.x(f)),
  frames: [0, 150, 299, 303, 305, 310, 400, 408].map((x) => L.frame(x)),
}));
""")
    assert r["parts"] == [[0, 300], [308, 100]]
    assert r["xs"] == [0, 150, 300, 308, 358, 408]
    assert r["frames"] == [0, 150, 298, 299, 1000, 1002, 1091, 1099]


def test_javascript_draws_between_frames():
    """Dots glide between data frames: halfway between two frames a player and the ball are drawn halfway; a player
    missing from the next frame, or a next frame with no positions, is drawn where he is; seen, time unseen and speed
    come from the frame itself."""
    r = _node("""
const d = { first: 0, last: 5, chunk_len: 3 };
const c0 = { k: 0, f0: 0, n: 3, p: [0, 1], x: [[0, 10], [2, 10], [4, 10]], y: [[0, 0], [0, 0], [2, 0]],
             seen: [[1, 0], [1, 0], [0, 1]], unseen: [[0, 3.5], [0, 4], [1, 0]], speed: [[1, 1], [2, 2], [3, 3]],
             ball: [[0, 0, 0, 1], [1, 1, 2, 0], [3, 3, 4, 1]], cam: [null, null, null] };
const c1 = { k: 1, f0: 3, n: 3, p: [0], x: [[6], null, [9]], y: [[2], null, [9]], seen: [[1], null, [1]],
             unseen: [[0], null, [0]], speed: [[1], null, [1]], ball: [[5, 5, 0, 1], null, [6, 6, 0, 1]],
             cam: [null, null, null] };
const store = new Map([[0, c0], [1, c1]]);
const at = (pos) => m.frameData(store, pos, d);
console.log(JSON.stringify({
  half: at(0.5), cross: at(2.5), toEmpty: at(3.5), missingChunk: m.frameData(new Map([[0, c0]]), 2.5, d),
  none: m.frameData(new Map([[1, c1]]), 1.0, d),
}));
""")
    h = r["half"]
    assert [(p["j"], p["x"], p["y"]) for p in h["players"]] == [(0, 1, 0), (1, 10, 0)]
    assert h["players"][1]["seen"] == 0 and h["players"][1]["unseen"] == 3.5    # from the frame itself
    assert h["ball"] == [0.5, 0.5, 1, 1]
    # across chunks: player 0 glides from (4, 2) to (6, 2); player 1 isn't in the next chunk, so he stays put
    assert [(p["j"], p["x"], p["y"]) for p in r["cross"]["players"]] == [(0, 5, 2), (1, 10, 0)]
    assert r["toEmpty"]["players"] == [{"j": 0, "x": 6, "y": 2, "seen": 1, "unseen": 0, "speed": 1}]
    assert r["toEmpty"]["ball"] == [5, 5, 0, 1]                                 # next frame empty: no glide
    assert [(p["x"], p["y"]) for p in r["missingChunk"]["players"]] == [(4, 2), (10, 0)]
    assert r["none"] is None


def test_javascript_draws_the_right_arrow():
    """The strip event last jumped to wins; else the one-off event a chart asked to play; else none."""
    r = _node("""
const mk = [{f: 10, f1: 30, a: [0, 0, 1, 1], team: 0}, {f: 50, f1: 70, a: [2, 2, 3, 3], team: 1}];
const one = {f: 90, f1: 110, a: [4, 4, 5, 5], team: 1};
console.log(JSON.stringify([m.currentArrow(mk, 1, one), m.currentArrow(mk, null, one), m.currentArrow(mk, null, null),
                            m.currentArrow(mk, 0, null)]));
""")
    assert [x and x["f"] for x in r] == [50, 90, None, 10]


def test_javascript_keys_and_speed_presets():
    r = _node("""
console.log(JSON.stringify({
  keys: [[' ', false, 'DIV'], ['ArrowLeft', false, 'DIV'], ['ArrowLeft', true, 'CANVAS'], ['ArrowRight', true, 'DIV'],
         [',', false, 'DIV'], ['.', false, 'DIV'], ['[', false, 'DIV'], [']', false, 'DIV'], ['<', false, 'DIV'],
         ['>', false, 'DIV'], ['r', false, 'DIV'], ['x', false, 'DIV'],
         [' ', false, 'INPUT'], ['ArrowLeft', false, 'SELECT'], ['r', false, 'TEXTAREA'], [' ', false, 'BUTTON']]
        .map(([k, s, t]) => m.keyAction(k, s, t)),
  presets: [m.stepPreset(1, 1), m.stepPreset(1, -1), m.stepPreset(4, 1), m.stepPreset(0.25, -1),
            m.stepPreset(0.7, 1), m.stepPreset(0.7, -1), m.stepPreset(10, -1)],
  clock: [m.clockLabel(0, 10, 10, 10), m.clockLabel(0, 10, 10, 609), m.clockLabel(0, 10, 10, 610),
          m.clockLabel(2700, 29000, 10, 29000), m.clockLabel(2700, 29000, 10, 60300)],
}));
""")
    assert r["keys"] == ["play", "back5", "back30", "fwd30", "frameBack", "frameFwd", "prevEvent", "nextEvent",
                         "slower", "faster", "replay", None, None, None, None, None]
    assert r["presets"] == [2, 0.5, 4, 0.25, 1, 0.5, 4]
    assert r["clock"] == ["0:00", "0:59", "1:00", "45:00", "97:10"]


def test_javascript_mirrors_the_python_rule():
    """player.js re-implements the speed range, the lead-ins, the marker types and the payload's 'seen' use; drift
    breaks playback silently, so they are pinned here."""
    js = (P.HERE / "player.js").read_text(encoding="utf-8")
    assert f"SPEED_MIN = {P.SPEED_MIN:g}, SPEED_MAX = {P.SPEED_MAX:g};" in js
    assert "for (const v of [%s])" % ", ".join(str(v) for v in P.LEADS) in js
    types = re.search(r"const TYPES = \{(.*?)\};", js, re.S).group(1)
    assert re.findall(r"(\w+):", types) == list(P.MARKER_TYPES)
    assert "advance(s.pos, s.last, now, d.fps, s.speed)" in js
    # estimated vs seen comes from the 'seen' array, never from unseen being 0 or null
    assert "seen: c.seen[i][q]" in js and "!pl.seen" in js and "pl.seen ? 'seen'" in js
    assert not re.search(r"\b(un|unseen)\[[^\]]*\](\[[^\]]*\])?\s*\|\|", js), "an unseen value defaulted with ||"


def test_javascript_finder_playlist_rules():
    """The finder's list: next/previous step through it alone while its chip is ticked and it holds events; a seek
    naming a frame picks the list's own marker; an active marker survives a new list around it."""
    r = _node("""
const mk = [{f: 160, t: 'shot', p: 1, label: 'A'}, {f: 170, t: 'finder', p: 1, label: 'B'},
            {f: 220, t: 'regain', p: 1, label: 'C'}, {f: 220, t: 'finder', p: 1, label: 'D'},
            {f: 300, t: 'finder', p: 1, label: 'E'}];
const all = ['shot', 'regain', 'finder'];
const newer = [{f: 100, t: 'finder', p: 1, label: 'Z'}, ...mk];
console.log(JSON.stringify({
  step: [m.stepTypes(mk, all), m.stepTypes(mk, ['shot', 'regain']), m.stepTypes(mk.filter((x) => x.t !== 'finder'), all)],
  next: [m.nextMarker(mk, 160, m.stepTypes(mk, all), 1), m.nextMarker(mk, 170, m.stepTypes(mk, all), 1),
         m.nextMarker(mk, 220, m.stepTypes(mk, all), -1)],
  seek: [m.seekMarker(mk, 220, 1, all), m.seekMarker(mk, 220, 1, ['regain']), m.seekMarker(mk, 220, 2, all),
         m.seekMarker(mk, 160, 1, all)],
  remap: [m.remapActive(mk, 3, newer), m.remapActive(mk, 3, mk.slice(0, 3)), m.remapActive(mk, null, newer)],
}));
""")
    assert r["step"] == [["finder"], ["shot", "regain"], ["shot", "regain", "finder"]]
    assert r["next"] == [1, 3, 1]                  # 160 -> the list's 170, 170 -> 220 (list), back from 220 -> 170
    assert r["seek"] == [3, 2, -1, 0]              # the list's marker at 220 when the list is in use, else the first
    assert r["remap"] == [4, None, None]


def test_every_option_is_kept_by_the_match_report():
    """Playback keeps each player option as an `rp_pb_` key (saved with the report's choices, restored by Back): a new
    option in DEFAULT_OPTS gets one without another list to update."""
    from pitchside.app import playback_ui as PB
    K = PB.keys("cup")
    assert all(K[k] == f"rp_pb_{k}_cup" for k in P.DEFAULT_OPTS)


def test_javascript_offers_the_python_layers():
    r = _node("console.log(JSON.stringify(m.LAYER_KEYS));")
    assert r == list(P.LAYERS)


def test_a_payload_without_the_layer_options_is_refused():
    p = copy.deepcopy(_payload())
    del p["opts"]["layers"]
    with pytest.raises(ValueError, match="known layers"):
        P.check_payload(p)


def test_player_never_overwrites_its_controls():
    """18 Nov, browser: the space cache was stored as `el.space`, the space-mode dropdown, and the next rerun crashed in
    styleControls ("Cannot set properties of undefined (setting 'background')"). Only these `el` slots may be assigned
    after `build()`; every other key holds a control."""
    import re
    src = (P.HERE / "player.js").read_text(encoding="utf-8")
    assigned = set(re.findall(r"\bel\.(\w+)\s*(?:\?\?)?=(?!=)", src))
    assert assigned <= {"layout", "mouse", "stripMouse", "spaceCanvas", "spaceImg", "spaceCache", "faceCache",
                        "visCanvas", "visCache"}, assigned


FAKE_DOM = """
// A fake DOM: every element, context and method exists and does nothing; what's set on it is kept; '__' slots start
// empty (the component keeps its state there). Enough to run the component's own code paths under node.
const fake = (name) => {
  const store = {};
  return new Proxy(function () {}, {
    get(t, k) {
      if (k in store) return store[k];
      if (k === Symbol.toPrimitive) return () => 0;
      if (k === Symbol.iterator) return function* () {};
      if (k === 'then' || (typeof k === 'string' && k.startsWith('__'))) return undefined;
      if (k === 'children') return [];
      if (k === 'clientWidth') return 818;
      return (store[k] = fake(name + '.' + String(k)));
    },
    set(t, k, v) { store[k] = v; return true; },
    apply() { return fake(name + '()'); },
  });
};
globalThis.document = fake('document');
globalThis.window = { devicePixelRatio: 1, innerWidth: 1400, innerHeight: 900 };
globalThis.ResizeObserver = class { constructor(cb) { this.cb = cb; } observe() {} disconnect() {} };
globalThis.requestAnimationFrame = () => 0;
globalThis.cancelAnimationFrame = () => {};
"""


def test_the_component_mounts_reruns_and_draws_every_layer(cup):
    """18 Nov: two bugs only the browser showed (the space cache stored over a control; `has` used before it was
    declared in styleControls). This runs the component itself under node with a fake DOM: mount with every layer on,
    rerun with each space mode and option, draw with a clicked player. Any exception fails it."""
    import json as _json

    from pitchside import style
    from pitchside.football import window as W
    _, db = cup
    mid = 1996435                                  # a body pose match: real facing in its chunks
    h = W.halves(db, mid)[1]
    opts = dict(P.DEFAULT_OPTS, layers=list(P.LAYERS))
    pid = int(db.df(f"SELECT player_id FROM positions WHERE match_id = {mid} AND frame = {h.first + 9000} "
                    "AND detected LIMIT 1").player_id.iloc[0])
    p = W.payload(db, mid, 1, h.first + 9000, version="t", seek={"frame": h.first + 9000, "token": 1}, opts=opts,
                  style=style.player_style(), pose_player=pid,          # with a pose stream: the skeleton panel draws
                  selected=pid)                                         # and him selected: his box pinned to him
    assert p["pose"] is not None
    r = _node(FAKE_DOM + """
const p = %s, sent = [];
const host = fake('host'), parent = { querySelector: () => host };     // one host: reruns reuse its elements
const comp = (data) => ({ data, parentElement: parent, setStateValue: (k, v) => sent.push(k),
                          setTriggerValue: (k, v) => sent.push(k) });
m.default(comp(p));
const s = parent.__psPlayer;
for (const space of ['smooth', 'influence', 'voronoi']) {
  s.opts = { ...s.opts, space, project: space !== 'influence', seen_only: space === 'voronoi', fov: 90 };
  m.default(comp({ ...p, opts: { ...p.opts, space } }));
}
s.selected = 3; s.pos += 7; s.skelYaw = 1.2;
m.default(comp(p));
const els = host.__els, sizes = [[els.canvas.width, els.canvas.height, els.strip.width]];   // with the pose panel
// round C2: the pitch on end, then a camera following the ball and the clicked player
for (const [vertical, follow] of [[true, 'off'], [true, 'ball'], [false, 'player'], [false, 'ball']]) {
  s.opts = { ...s.opts, vertical, follow, zoom: 30 };
  m.default(comp(p));
  sizes.push([els.canvas.width, els.canvas.height, els.strip.width]);
}
m.default(comp({ ...p, pose: { player: null, chunks: [] } }));   // a pose match before a click: the hint
m.default(comp({ ...p, pose: null }));               // no pose: no panel
console.log(JSON.stringify({ draws: s.drawMs.length, id: s.id, sizes, sel: s.selected,
                             pid: p.players.findIndex((q) => q.id === p.selected) }));
""" % _json.dumps(p))
    assert r["draws"] >= 11 and r["id"] == p["id"]
    assert p["selected"] == pid and r["pid"] >= 0          # the page's selection reached the player
    # the strip spans the whole player (818 px in the fake) beside the pose panel and under a vertical pitch; the
    # vertical pitch is taller than wide, the landscape one wider than tall
    (pw, ph, sw), *rest = r["sizes"]
    assert sw == 818 and pw < 818 and pw > ph
    assert all(s_ == 818 for _, _, s_ in rest)
    assert rest[0][0] < rest[0][1] and rest[2][0] > rest[2][1]


def test_playback_opens_with_goals_and_the_camera_view():
    """Ben, 18 Nov: "default to this setup on open": goals only, camera view only, every new session (not saved)."""
    from pitchside.app import prefs
    assert P.DEFAULT_OPTS["types"] == ["goal"] and P.DEFAULT_OPTS["layers"] == ["score", "camera"]   # + scoreboard
    assert not prefs.wanted("rp_pb_types_cup") and not prefs.wanted("rp_pb_layers_cup")
    assert prefs.wanted("rp_pb_space_cup") and prefs.wanted("rp_pb_lead_cup")      # other choices still kept


# -- round C2 ----------------------------------------------------------------------------------------------------------
def test_javascript_phase_of_play_and_the_usual_shape():
    """A frame takes the latest phase instance starting at or before it (neighbours share their boundary frame), each
    team its own side of it; the ghost keys on that phase and reads the payload's usual spots."""
    p = _payload()
    _edit_chunk(p, 0, ph=[[95, 101, 0, "build_up", "high_block"], [101, 140, 1, "create", "medium_block"]])
    _edit_chunk(p, 1, ph=[[101, 140, 1, "create", "medium_block"]])
    p["usual"][1]["keys"]["Medium block"] = [1, -10.0, 20.0]
    r = _node("""
const d = %s, store = m.mergeChunks(new Map(), d.chunks);
const at = (f, t) => m.phaseAt(store, d, f, t);
console.log(JSON.stringify({ ph: [at(100, 0), at(100, 1), at(101, 0), at(101, 1), at(104, 1)],
  none: m.phaseAt(new Map(), d, 100, 0),
  g: [m.ghostAt(store, d, 100, 0), m.ghostAt(store, d, 101, 0), m.ghostAt(store, d, 101, 1)]
     .map((g) => ({ key: g.key, own: g.own, dir: g.dir, spots: g.spots && [...g.spots] })),
  words: ['Build-up', 'In: ball in own third', 'Out: ball in final third'].map(m.keyWords) }));
""" % json.dumps(p))
    assert r["ph"] == ["build_up", "high_block", "medium_block", "create", "create"]
    assert r["none"] is None
    # frame 100: home builds up (its own spots, the CF has none); 101: home's medium block has no spots in the
    # payload; away (attacking -x) creates... from its usual table only "High block" and "Medium block" exist
    assert r["g"][0] == {"key": "Build-up", "own": True, "dir": 1, "spots": [["RB", [-30.0, -25.0]]]}
    assert r["g"][1] == {"key": "Medium block", "own": None, "dir": 1, "spots": None}
    assert r["g"][2] == {"key": "Create", "own": None, "dir": -1, "spots": None}
    assert r["words"] == ["build-up", "with the ball, ball in their own third", "without the ball, ball in their final third"]


def test_javascript_click_selects_and_a_second_click_deselects():
    """Ben, 18 Nov: a clicked player keeps his box until he's clicked again, which deselects him everywhere, or
    someone else is clicked; the page's `selected` id puts the selection back after a new half or a rerun."""
    p = _payload()
    r = _node("""
const d = %s;
console.log(JSON.stringify({ first: m.clickSelect(null, 1, 11), again: m.clickSelect(1, 1, 11),
  other: m.clickSelect(1, 0, 10), sent: m.DESELECTED,
  idx: [m.selectedIndex({ ...d, selected: 1 }), m.selectedIndex({ ...d, selected: null }),
        m.selectedIndex({ ...d, selected: 77 })] }));
""" % json.dumps(p))
    assert r["first"] == {"selected": 1, "send": 11}
    assert r["again"] == {"selected": None, "send": P.DESELECTED} and r["sent"] == P.DESELECTED == -1
    assert r["other"] == {"selected": 0, "send": 10}
    assert r["idx"] == [1, None, None]


def test_javascript_camera_follow_pans_smoothly_and_stays_on_the_pitch():
    """The following camera centres on the target's mean over the data frames within FOLLOW_S either side (those
    loaded and with him in), glides between data frames, and gives up (null) when nothing is found."""
    p = _payload()
    _edit_chunk(p, 0, x=[[0.0, 1.0], [2.0, 1.0], [4.0, None]], y=[[0.0, 0.0], [0.0, 0.0], [6.0, None]],
                ball=[[10.0, 0.0, 0.0, 1], None, [20.0, 3.0, 0.0, 0]])
    r = _node("""
const d = %s, store = m.mergeChunks(new Map(), d.chunks);
console.log(JSON.stringify({ ball: m.followCentre(store, d, 100, 'ball'), p0: m.followCentre(store, d, 100.5, 0),
  p1: m.followCentre(store, d, 100, 1), none: m.followCentre(new Map(), d, 100, 'ball'), s: m.FOLLOW_S }));
""" % json.dumps(p))
    # chunk 1 (103-104) has the ball at the centre spot; chunk 0's ball: 10, missing, 20 (and y 0, -, 3)
    assert r["s"] == 1
    assert r["ball"] == pytest.approx([(10 + 20 + 0 + 0) / 4, (0 + 3) / 4])
    assert r["p0"] == pytest.approx([(0 + 2 + 4 + 0 + 0) / 5, 6 / 5])          # 100 and 101 average to the same
    assert r["p1"] == pytest.approx([(1 + 1 + 0 + 0) / 4, 0])                    # a frame without him is skipped
    assert r["none"] is None


def test_javascript_view_turns_and_zooms_the_pitch():
    """Landscape and unzoomed, the view is the old drawing exactly; vertical stands it on end with the home goal at the
    bottom when home attacks +x and the same direction is kept (no mirror image); zoomed, the pitch and its run-off
    always fill the canvas, the target centred where that allows."""
    r = _node("""
const d = { length: 105, width: 68 }, k = 10, P = (M, x, y) => [M[0] * x + M[2] * y + M[4], M[1] * x + M[3] * y + M[5]];
const land = [1, -1].map((f) => m.viewMatrix(d, false, f, k, 1110, 740, null));
const vert = m.viewMatrix(d, true, 1, k, 740, 1110, null);
const zoom = m.viewMatrix(d, false, 1, 30, 1110, 740, [50, 30]), mid = m.viewMatrix(d, false, 1, 30, 1110, 740, [0, 0]);
console.log(JSON.stringify({
  land: land.map((M) => [[-52.5, 34], [10, -20]].map(([x, y]) => P(M, x, y))),
  vert: [[52.5, 0], [-52.5, 0], [0, 34]].map(([x, y]) => P(vert, x, y)),
  zoom: [P(zoom, 55.5, 37), P(zoom, 50, 30)], mid: P(mid, 0, 0),
  det: [land[0], vert].map((M) => M[0] * M[3] - M[1] * M[2]) }));
""")
    M_ = 3
    old = lambda f, x, y: [(f * x + 52.5 + M_) * 10, (34 - f * y + M_) * 10]     # noqa: E731  the old px, py
    for f, pts in zip((1, -1), r["land"]):
        assert pts == [pytest.approx(old(f, -52.5, 34)), pytest.approx(old(f, 10, -20))]
    up, down, left = r["vert"]
    assert up == pytest.approx([370, 30]) and down == pytest.approx([370, 1080]) and left == pytest.approx([30, 555])
    assert r["det"][0] < 0 and r["det"][1] < 0                # a turn, not a mirror: the same handedness as landscape
    assert r["zoom"][0] == pytest.approx([1110, 0])          # held at the run-off's corner, not past it
    assert r["mid"] == pytest.approx([555, 370])             # room all round: the target in the middle

// pitchside playback component (st.components.v2). See __init__.py for the payload, the timing rule and what the
// player tells Python.
//
// Streamlit calls the default export on mount and again whenever the payload changes. Playback state (position,
// playing, speed, the chunks already parsed) lives on the component's root and survives those calls, so a rerun
// elsewhere never restarts playback; only a new payload id (another match or half) resets it. DOM listeners read the
// current state through `cur()`, so they stay right across calls. Positions are kept by frame number; a frame whose
// chunk hasn't arrived holds the clock until it does.
//
// The functions exported below hold the rules (timing, chunks, skips, jumps, keys) with no DOM, so
// tests/test_player.py runs them under node.

const SPEED_MIN = 0.1, SPEED_MAX = 10;
const speedFrom = (u) => SPEED_MIN * Math.pow(SPEED_MAX / SPEED_MIN, Math.min(1, Math.max(0, u)));
const sliderFrom = (s) => Math.log(s / SPEED_MIN) / Math.log(SPEED_MAX / SPEED_MIN);
const PRESETS = [0.25, 0.5, 1, 2, 4];   // the < and > keys step through these
const MARGIN = 3;                 // metres of run-off drawn around the pitch
const FADE_S = 10;                // an estimated player fades to its faintest after this many seconds unseen
const MIN_ALPHA = 0.3;
const MAX_STEP_MS = 1000;         // longest gap between ticks counted as playing time
const NO_TRACKING = 3;            // strip run kind (football/window.py)
const STRIP_H = 34, MARK_ROW = 14; // strip height and its marker row, px
const HALF_GAP = 8;               // px between the halves on the match strip
const HOVER_ID = 'ps-player-hover';
const TYPES = { goal: 'Goals', shot: 'Shots', line_break: 'Line-breaking passes', run_behind: 'Runs in behind',
  regain: 'Regains', finder: 'Finder list' };
// layers drawn on the pitch (PLAN.md phase 3), in __init__.py's LAYERS order (a test checks the two agree)
const LAYERS = { trails: 'Trails', velocity: 'Velocity', facing: 'Facing', vision: 'Vision', hull: 'Block outline',
  lines: 'Formation lines',
  backline: 'Back line', ghost: 'Earlier', usual: 'Usual shape', halo: 'Uncertainty', space: 'Space control',
  score: 'Scoreboard', camera: 'Camera view' };
export const LAYER_KEYS = Object.keys(LAYERS);

// -- rules (exported for the tests) -----------------------------------------------------------------------------------

// The timing rule (data_frame_at in __init__.py): position in frames advances by elapsed seconds x fps x speed.
export function advance(pos, last, now, fps, speed) {
  // a tick's timestamp is when its frame began, so it can sit just before the click time: never step backwards.
  // A gap over MAX_STEP_MS means the browser stopped drawing (background tab, hidden pane): resume where it was
  // rather than jump ahead by the time away.
  if (last !== null) pos += Math.min(MAX_STEP_MS, Math.max(0, now - last)) / 1000 * fps * speed;
  return { pos, last: Math.max(now, last ?? now) };
}

// A speed change applies from the moment it is made: the time played so far is counted at the old speed first.
export function setSpeed(s, speed, now) {
  if (s.playing && s.last !== null) ({ pos: s.pos, last: s.last } = advance(s.pos, s.last, now, s.data.fps, s.speed));
  s.speed = speed;
}

export function frameAt(pos) { return Math.floor(pos + 1e-9); }

export function chunkOf(frame, first, chunkLen) { return Math.floor((frame - first) / chunkLen); }

// The row for `frame`: {c: chunk, i: row} from a Map of parsed chunks by k, or null when that chunk isn't here.
export function rowAt(store, frame, first, chunkLen) {
  const c = store.get(chunkOf(frame, first, chunkLen));
  if (!c) return null;
  const i = frame - c.f0;
  return i >= 0 && i < c.n ? { c, i } : null;
}

// Index of the strip run holding `frame` (runs sorted, covering the half), or -1.
export function runAt(runs, frame) {
  let lo = 0, hi = runs.length - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1, r = runs[mid];
    if (frame < r[0]) hi = mid - 1; else if (frame > r[1]) lo = mid + 1; else return mid;
  }
  return -1;
}

// Skipping stretches with no tracking: a position inside one moves to the first tracked frame after it (or the
// half's last frame); anywhere else it stays.
export function skipNoTracking(runs, pos, last) {
  const r = runs[runAt(runs, frameAt(pos))];
  return r && r[2] === NO_TRACKING ? Math.min(last, r[1] + 1) : pos;
}

// Where a jump to a key event lands: `lead` seconds before it, not before the half starts.
export function leadIn(markerFrame, lead, fps, first) { return Math.max(first, markerFrame - lead * fps); }

// The next (dir 1) or previous (dir -1) marker of a ticked type after or before frame `ref`; -1 if none.
export function nextMarker(markers, ref, types, dir) {
  if (dir > 0) { for (let i = 0; i < markers.length; i++) if (markers[i].f > ref && types.includes(markers[i].t)) return i; }
  else { for (let i = markers.length - 1; i >= 0; i--) if (markers[i].f < ref && types.includes(markers[i].t)) return i; }
  return -1;
}

// The types next/previous step through: the finder's list alone while it's ticked and holds events (a playlist:
// "all of his runs in behind" steps run to run, not via every goal and shot between), else the ticked types.
export function stepTypes(markers, types) {
  return types.includes('finder') && markers.some((m) => m.t === 'finder') ? ['finder'] : types;
}

// The marker a seek from Python names by its frame: the finder's own marker when its list is in use (a row picked
// in the finder, or a jump to a list event in the other half), else the first marker at that frame.
export function seekMarker(markers, frame, period, types) {
  const at = (m) => m.f === frame && m.p === period;
  const i = stepTypes(markers, types)[0] === 'finder' ? markers.findIndex((m) => at(m) && m.t === 'finder') : -1;
  return i >= 0 ? i : markers.findIndex(at);
}

// After a new payload, the index of the marker that was active in the old one (the finder's list may have changed
// around it), or null when it's gone.
export function remapActive(oldMarkers, active, newMarkers) {
  if (active === null || active < 0 || !oldMarkers || !oldMarkers[active]) return null;
  const a = oldMarkers[active];
  const i = newMarkers.findIndex((m) => m.f === a.f && m.t === a.t && m.p === a.p && m.label === a.label);
  return i >= 0 ? i : null;
}

// The frame next/previous counts from: the event last jumped to while its moment is still on, else the playhead.
// (Counting from the playhead alone, a jump lands before its event, so "next" would find the same event again.)
export function markerRef(markers, active, frame) {
  return active !== null && active >= 0 && frame <= markers[active].f1 ? markers[active].f : frame;
}

// The arrow to draw: the strip event last jumped to, else a one-off event a chart asked to play (seek.event).
export function currentArrow(markers, active, oneoff) {
  return active !== null && active >= 0 ? markers[active] ?? null : oneoff ?? null;
}

export function stepPreset(speed, dir) {
  if (dir > 0) return PRESETS.find((p) => p > speed + 1e-9) ?? speed;
  return [...PRESETS].reverse().find((p) => p < speed - 1e-9) ?? speed;
}

// The action for a key press on the player, or null. Keys pressed in a list, box, slider or on a button are left
// to that control.
export function keyAction(key, shift, targetTag) {
  if (['INPUT', 'SELECT', 'TEXTAREA', 'BUTTON'].includes(targetTag)) return null;
  const map = { ' ': 'play', ArrowLeft: shift ? 'back30' : 'back5', ArrowRight: shift ? 'fwd30' : 'fwd5',
    ',': 'frameBack', '.': 'frameFwd', '[': 'prevEvent', ']': 'nextEvent', '<': 'slower', '>': 'faster',
    r: 'replay', R: 'replay' };
  return map[key] ?? null;
}

export function clockLabel(clock0, first, fps, frame) {
  const s = Math.floor(clock0 + (frame - first) / fps + 1e-9);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

// One tick of playback: {pos, last, playing, stopAt, waiting} after time `now` for player state `s`, payload `d` and
// the parsed chunks. A frame whose chunk isn't here holds the clock (time is held, never skipped). A skip over a
// stretch with no tracking is a jump, so the playhead moves to where it lands even if that chunk is still on its way:
// the player then asks for one chunk only. (17 Nov: holding at the old frame while asking for the landing's chunk made
// the player ask for two chunks in turn, a rerun loop.)
export function playStep(s, d, store, now) {
  let { pos, last } = advance(s.pos, s.last, now, d.fps, s.speed);
  let jumped = false;
  if (s.opts.skip) { const t = skipNoTracking(d.strip.runs, pos, d.last); jumped = t !== pos; pos = t; }
  let stop = false, stopAt = s.stopAt;
  if (stopAt !== null && pos >= stopAt) { pos = stopAt; stop = true; }
  if (pos >= d.last) { pos = d.last; stop = true; }
  if (!rowAt(store, frameAt(pos), d.first, d.chunk_len)) {
    return { pos: jumped ? frameAt(pos) : s.pos, last: now, playing: s.playing, stopAt, waiting: true };
  }
  return { pos, last, playing: s.playing && !stop, stopAt: stop ? null : stopAt, waiting: false };
}

// Where each half sits on the match strip (the whole match, 17 Nov: a strip of one half showed 3 of 5 goals): halves
// side by side, widths in proportion to their length, `gap` px apart. x(frame) and frame(x) both ways.
export function stripLayout(halves, w, gap) {
  const total = halves.reduce((a, h) => a + h.last - h.first + 1, 0);
  const avail = Math.max(1, w - gap * (halves.length - 1));
  let at = 0;
  const parts = halves.map((h) => {
    const p = { ...h, x0: at, w: (h.last - h.first + 1) / total * avail }; at += p.w + gap; return p;
  });
  const partOf = (f) => parts.find((q) => f >= q.first && f <= q.last + 1) ?? (f < parts[0].first ? parts[0] : parts[parts.length - 1]);
  return {
    parts,
    x: (f) => { const p = partOf(f); return p.x0 + (Math.min(Math.max(f, p.first), p.last + 1) - p.first) / (p.last - p.first + 1) * p.w; },
    frame: (x) => {
      const p = parts.find((q) => x < q.x0 + q.w + gap / 2) ?? parts[parts.length - 1];
      return Math.round(p.first + Math.min(1, Math.max(0, (x - p.x0) / p.w)) * (p.last - p.first));
    },
  };
}

// What to draw at playhead `pos`: every player and the ball moved part of the way (pos - frame) towards the next data
// frame, so dots glide between the data's 10 frames a second instead of jumping (17 Nov: a fast ball jumps up to
// 2.5 m a frame, which looked erratic). Only between two frames that both have the player or ball; seen, time
// unseen and speed come from the frame itself. Null when the frame's chunk isn't here.
export function frameData(store, pos, d) {
  const f = frameAt(pos), A = rowAt(store, f, d.first, d.chunk_len);
  if (!A) return null;
  const t = Math.min(1, Math.max(0, pos - f));
  const B = t > 0 && f + 1 <= d.last ? rowAt(store, f + 1, d.first, d.chunk_len) : null;
  const { c, i } = A, lerp = (a, b) => a + (b - a) * t;
  const bx = B && B.c.x[B.i] ? B : null;
  const players = [];
  if (c.x[i]) c.p.forEach((j, q) => {
    let x = c.x[i][q], y = c.y[i][q];
    if (x === null || y === null) return;
    const qb = bx ? bx.c.p.indexOf(j) : -1;
    if (qb >= 0 && bx.c.x[bx.i][qb] !== null && bx.c.y[bx.i][qb] !== null) {
      x = lerp(x, bx.c.x[bx.i][qb]); y = lerp(y, bx.c.y[bx.i][qb]);
    }
    players.push({ j, x, y, seen: c.seen[i][q], unseen: c.unseen[i][q], speed: c.speed[i][q] });
  });
  let ball = c.ball[i];
  const nb = B ? B.c.ball[B.i] : null;
  if (ball && nb) {
    ball = [lerp(ball[0], nb[0]), lerp(ball[1], nb[1]),
      ball[2] !== null && nb[2] !== null ? lerp(ball[2], nb[2]) : ball[2], ball[3]];
  }
  return { frame: f, players, ball, cam: c.cam[i], empty: !c.x[i] };
}

// -- geometry for the layers (PLAN.md phase 3). The same algorithms as football/geometry.py, which the tests run
// side by side on real frames. Coordinates: the tracking frame; `d` the team's attacking direction (+1 towards +x).

// Convex hull corners, anticlockwise, from the lowest-x (then lowest-y) point: Andrew's monotone chain; points on an
// edge are left out; [] under three points or when all lie on one line.
export function hull(xs, ys) {
  if (xs.length < 3) return [];
  const order = xs.map((_, i) => i).sort((a, b) => xs[a] - xs[b] || ys[a] - ys[b] || a - b);
  const cross = (o, a, b) => (xs[a] - xs[o]) * (ys[b] - ys[o]) - (ys[a] - ys[o]) * (xs[b] - xs[o]);
  const half = (seq) => {
    const out = [];
    for (const i of seq) {
      while (out.length >= 2 && cross(out[out.length - 2], out[out.length - 1], i) <= 0) out.pop();
      out.push(i);
    }
    return out;
  };
  const lower = half(order), upper = half([...order].reverse());
  const h = lower.slice(0, -1).concat(upper.slice(0, -1));
  return h.length >= 3 ? h : [];
}

// A team's back line: { idx, h }. 'deepest': the four outfielders nearest their own goal; 'roles': those in line 1 of
// the team's shape (`lines`). h: their mean x in the attacking frame (metres from halfway, negative in their own half).
export function backLine(xs, ys, d, lines, how) {
  const ax = xs.map((x) => x * d);
  let idx;
  if (how === 'deepest') {
    if (ax.length < 4) return { idx: [], h: null };
    idx = ax.map((_, i) => i).sort((a, b) => ax[a] - ax[b] || a - b).slice(0, 4).sort((a, b) => a - b);
  } else if (how === 'roles') {
    idx = (lines || []).map((ln, i) => (ln === 1 ? i : -1)).filter((i) => i >= 0);
  } else throw new Error(`back line '${how}': use 'deepest' or 'roles'`);
  if (!idx.length) return { idx: [], h: null };
  return { idx, h: idx.reduce((t, i) => t + ax[i], 0) / idx.length };
}

// Positions at data frame f: Map player index -> { x, y, seen, unseen }, or null when f isn't loaded or has none.
export function positionsAt(store, d, f) {
  if (f < d.first || f > d.last) return null;
  const A = rowAt(store, f, d.first, d.chunk_len);
  if (!A || !A.c.x[A.i]) return null;
  const { c, i } = A, out = new Map();
  c.p.forEach((j, q) => {
    const x = c.x[i][q], y = c.y[i][q];
    if (x !== null && y !== null) out.set(j, { x, y, seen: c.seen[i][q], unseen: c.unseen[i][q] });
  });
  return out;
}

// Velocity (m/s) of player j at frame f: the central difference over ±2 frames (the cleaned vx/vy are exactly this:
// median gap 0.01 m/s, 17 Nov), or null when either frame lacks him.
export function velocityAt(store, d, f, j) {
  const a = positionsAt(store, d, f - 2), b = positionsAt(store, d, f + 2);
  const pa = a && a.get(j), pb = b && b.get(j);
  if (!pa || !pb) return null;
  const dt = 4 / d.fps;
  return [(pb.x - pa.x) / dt, (pb.y - pa.y) / dt];
}

// The spell (stretch with an unchanged eleven) a frame is in, from the team's change frames: how many come at or
// before it (positions.spell_at).
export function spellAt(cuts, f) {
  let lo = 0, hi = cuts.length;
  while (lo < hi) { const m = (lo + hi) >> 1; if (cuts[m] <= f) lo = m + 1; else hi = m; }
  return lo;
}

// A player's line in his team's shape in spell `sp`, with or without the ball, or null.
export function lineOf(p, hasBall, sp) {
  const v = (hasBall ? p.line_in : p.line_out)?.[sp];
  return v === undefined ? null : v;
}

// Each team's lines at one frame: [[line 1 players], [line 2 players], ...] (frameData players), each line ordered
// right to left as the team attacks. With the ball a team uses its in-possession shape, otherwise (and when nobody has
// it) its out-of-possession one, as read for spell `sp` (lines are re-read after substitutions: Ben, 18 Nov).
export function teamLines(dPlayers, players, team, hasBall, d, sp) {
  const by = new Map();
  for (const pl of players) {
    const p = dPlayers[pl.j], ln = lineOf(p, hasBall, sp);
    if (p.team !== team || p.gk || ln == null) continue;
    if (!by.has(ln)) by.set(ln, []);
    by.get(ln).push(pl);
  }
  return [...by.keys()].sort((a, b) => a - b).map((k) => by.get(k).sort((a, b) => a.y * d - b.y * d));
}

// The segments that draw one line: its players joined in order, or, for a player alone in his line (the lone striker
// of a 4-2-3-1, a holding midfielder whose partner was substituted), a bar LONE_BAR m either side of him across the
// pitch, so a line of one still shows (Ben, 18 Nov: "why isn't blue dm connected"). The bar's ends carry his `seen`.
export const LONE_BAR = 4;
export function lineSegments(line) {
  if (line.length === 1) {
    const p = line[0], end = (dy) => ({ x: p.x, y: p.y + dy, seen: p.seen });
    return [[end(-LONE_BAR), end(LONE_BAR)]];
  }
  return line.slice(1).map((b, k) => [line[k], b]);
}

// A team's outfield players at one frame for the team layers, and how many "seen only" hides: with any hidden, the
// team layers aren't drawn (a partial team draws a false shape) and say "incomplete" instead.
export function teamOutfield(players, dPlayers, team, seenOnly) {
  const out = players.filter((pl) => dPlayers[pl.j].team === team && !dPlayers[pl.j].gk);
  return { out, hidden: seenOnly ? out.filter((pl) => !pl.seen).length : 0 };
}

// The uncertainty halo's radius in metres for a player unseen `unseen` seconds: an assumption, 1 m per second, capped
// at HALO_MAX; `dashed` when the time unseen isn't known (unseen since a broadcast cut). The nearest published figure:
// Penn, Donnelly & Bhatt (2025, R Soc Open Sci 12(10):251175; arXiv 2311.14642), whose own method's mean error stays under 10 m with up to 10 s to
// the nearest sighting (before or after). No figure exists for SkillCorner's estimates.
export const HALO_MAX = 20;
export function haloRadius(unseen) {
  if (unseen === null || unseen === undefined) return { r: HALO_MAX, dashed: true };
  return { r: Math.min(HALO_MAX, Math.max(0, unseen)), dashed: false };
}

// -- space control (round B): football/geometry.py's voronoi_cells, grid_centres and control_grid, the same arithmetic
// (the tests compare them on real frames). A visual aid from nearest-player distances, nothing fitted on data.

// The part of a convex polygon ([[x, y], ...]) where (p - m) . n <= 0 (Sutherland-Hodgman).
function clipHalf(poly, mx, my, nx, ny) {
  const out = [];
  for (let k = 0; k < poly.length; k++) {
    const [px, py] = poly[k], [qx, qy] = poly[(k + 1) % poly.length];
    const fp = (px - mx) * nx + (py - my) * ny, fq = (qx - mx) * nx + (qy - my) * ny;
    if (fp <= 0) out.push([px, py]);
    if ((fp <= 0) !== (fq <= 0)) { const t = fp / (fp - fq); out.push([px + t * (qx - px), py + t * (qy - py)]); }
  }
  return out;
}

// Each player's Voronoi cell: the pitch clipped by the bisector with every other player; [] when nothing is left.
export function voronoiCells(xs, ys, length, width) {
  return xs.map((_, i) => {
    let poly = [[-length / 2, -width / 2], [length / 2, -width / 2], [length / 2, width / 2], [-length / 2, width / 2]];
    for (let j = 0; j < xs.length && poly.length; j++) {
      if (j === i) continue;
      const nx = xs[j] - xs[i], ny = ys[j] - ys[i];
      if (nx === 0 && ny === 0) continue;
      poly = clipHalf(poly, (xs[i] + xs[j]) / 2, (ys[i] + ys[j]) / 2, nx, ny);
    }
    return poly;
  });
}

// The smooth layer's grid: cells of about `step` m tiling the pitch exactly; columns left to right, rows top (high y)
// to bottom.
export function gridCentres(length, width, step = 1) {
  const nx = Math.max(1, Math.floor(length / step + 0.5)), ny = Math.max(1, Math.floor(width / step + 0.5));
  const xs = Array.from({ length: nx }, (_, c) => -length / 2 + (c + 0.5) * (length / nx));
  const ys = Array.from({ length: ny }, (_, r) => width / 2 - (r + 0.5) * (width / ny));
  return { xs, ys, nx, ny };
}

// Smooth mode (the default; Ben, 18 Nov: "as granular as it was before, just with better smoothing"): with dH, dA each
// team's nearest-player distance, home share dA^4 / (dH^4 + dA^4) on a 0.5 m grid (geometry.smooth_grid): the Voronoi
// split near the players, softer the further both are. Squared distances squared, no sqrt. pts: [{x, y, home}].
export const SMOOTH_STEP = 0.5;
// q^(k/2) for a squared distance q: multiplies for the offered k (twice as fast as Math.pow in node, 18 Nov); the same
// branches in geometry.pow_half, so the two stay equal.
export function powHalf(q, k) {
  if (k === 2) return q;
  if (k === 4) return q * q;
  if (k === 6) return q * q * q;
  if (k === 8) { const q2 = q * q; return q2 * q2; }
  if (k === 3) return q * Math.sqrt(q);
  return Math.pow(q, k / 2);
}
export function smoothGrid(pts, length, width, k = 2) {
  const { xs, ys, nx, ny } = gridCentres(length, width, SMOOTH_STEP);
  const g = new Float64Array(nx * ny);
  const side = (h) => { const q = pts.filter((p) => p.home === h); return [Float64Array.from(q, (p) => p.x), Float64Array.from(q, (p) => p.y)]; };
  const [hx, hy] = side(true), [ax, ay] = side(false);
  if (!hx.length || !ax.length) return { g: g.fill(hx.length ? 1 : 0), nx, ny };
  const near2 = (px, py, x, y) => {
    let m = Infinity;
    for (let i = 0; i < px.length; i++) { const dx = px[i] - x, dy = py[i] - y, q = dx * dx + dy * dy; if (q < m) m = q; }
    return m;
  };
  for (let r = 0; r < ny; r++) {
    const y = ys[r];
    for (let c = 0; c < nx; c++) {
      const x = xs[c], a = near2(hx, hy, x, y), b = near2(ax, ay, x, y);
      const a2 = powHalf(a, k), b2 = powHalf(b, k), s = a2 + b2;   // (squared distance)^(k/2) = d^k
      g[r * nx + c] = s > 0 ? b2 / s : 0.5;
    }
  }
  return { g, nx, ny };
}

// The influence model (Fernández & Bornn 2018, with databallpy's parameters; geometry.py's influence_radius,
// influence_shape, player_influence and influence_grid, step for step). Ben, 18 Nov: rounded zones, not a blurred Voronoi.
export const INFLUENCE = { minR: 4, maxR: 10, ballCube: 972, maxSpeed: 13 };
export function influenceRadius(dBall) {
  if (dBall === null || dBall === undefined || !Number.isFinite(dBall)) return INFLUENCE.maxR;
  return Math.min(INFLUENCE.minR + dBall ** 3 / INFLUENCE.ballCube, INFLUENCE.maxR);
}
// [centre x, centre y, var x, var y, cov xy]: centred 0.5 s ahead; axes R(1 + r) along his run, max(R(1 - r), 0.001)
// across it, r = (speed capped at 13 m/s)^2 / 13^2.
export function influenceShape(x, y, vx, vy, dBall) {
  const R = influenceRadius(dBall), M = INFLUENCE.maxSpeed;
  const sp = Math.min(Math.hypot(vx, vy), M), ra = sp * sp / (M * M);
  const s1 = R + R * ra, s2 = Math.max(R - R * ra, 0.001);
  const an = Math.atan2(vy, vx), c = Math.cos(an), s = Math.sin(an), a = s1 * s1, b = s2 * s2;
  return [x + 0.5 * vx, y + 0.5 * vy, c * c * a + s * s * b, s * s * a + c * c * b, c * s * (a - b)];
}
// The home team's share of each cell (row by row from the top): sigmoid(home influence - away influence), each team's
// the sum of its players' Gaussians, each scaled to peak 1 on the grid. pts: [{x, y, vx, vy, home}]; ball [x, y] or null.
export function influenceGrid(pts, ball, length, width) {
  const { xs, ys, nx, ny } = gridCentres(length, width);
  const H = new Float64Array(nx * ny), A = new Float64Array(nx * ny), e = new Float64Array(nx * ny);
  for (const p of pts) {
    const d = ball ? Math.hypot(p.x - ball[0], p.y - ball[1]) : null;
    const [mx, my, vxx, vyy, cv] = influenceShape(p.x, p.y, p.vx, p.vy, d), det = vxx * vyy - cv * cv;
    let m = -Infinity;
    for (let r = 0; r < ny; r++) {
      const dy = ys[r] - my;
      for (let c = 0; c < nx; c++) {
        const dx = xs[c] - mx, v = -0.5 * (dx * (vyy * dx - cv * dy) + dy * (vxx * dy - cv * dx)) / det;
        e[r * nx + c] = v; if (v > m) m = v;
      }
    }
    const T = p.home ? H : A;
    for (let i = 0; i < e.length; i++) T[i] += Math.exp(e[i] - m);
  }
  const g = new Float64Array(nx * ny);
  for (let i = 0; i < g.length; i++) g[i] = 1 / (1 + Math.exp(-(H[i] - A[i])));
  return { g, nx, ny };
}

// Everyone space control draws from at one frame (goalkeepers too), and how many "seen only" hides per team: with any
// hidden it isn't drawn (space split among a partial set of players is false) and says "incomplete" instead.
export function spacePlayers(players, dPlayers, seenOnly) {
  const hidden = [0, 0];
  if (seenOnly) for (const pl of players) if (!pl.seen) hidden[dPlayers[pl.j].team] += 1;
  return { pts: players, hidden };
}

const rgbOf = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
export const SPACE_ALPHA = 0.5;
// A cell's colour for home share v: the controlling team's colour blended towards the pale neutral as the share nears
// even, at one alpha, so a 50/50 line reads light on the dark pitch (fading to clear drew dark creases; Ben, 18 Nov:
// team colours). Returns [r, g, b, alpha 0-1].
// How far a share is from even, 0 to 1, with shares within `band` of 50% counted fully even (Ben, 18 Nov: "how much
// is considered neutral"); band 0: |2v - 1|.
export function spaceRamp(v, band = 0) {
  return Math.min(1, Math.max(0, (Math.abs(v - 0.5) - band) / (0.5 - band)));
}
export function spaceRGBA(v, teams, neutral, band = 0) {
  const t = spaceRamp(v, band), c = rgbOf(teams[v >= 0.5 ? 0 : 1]), n = rgbOf(neutral);
  return [...n.map((x, i) => Math.round(x + (c[i] - x) * t)), SPACE_ALPHA];
}

// -- facing and vision (round C; football/facing.py, the same rule and arithmetic: the tests compare them). Real
// facing comes in the chunks as two base-64 characters per player ("__" unknown, 4095 steps of 360°); elsewhere the
// rule from the Cup's idea L: face the run above 2 m/s, else the ball, with its miss measured on the body pose matches
// by speed band x ball behind (`data.facing`: [p80, sigma] per bucket). Angles: degrees anticlockwise from +x.
export const FACING = { fast: 2, bands: [1, 2, 4], behind: 120 };
const B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';
const DEG = 180 / Math.PI, RAD = Math.PI / 180;   // numpy's degrees()/radians() multiply by these constants
export const wrapDeg = (a) => (((a + 180) % 360) + 360) % 360 - 180;
export function decodeFace(s, q) {
  const a = s.charAt(2 * q), b = s.charAt(2 * q + 1);
  if (a === '_' && b === '_') return null;
  return (B64.indexOf(a) * 64 + B64.indexOf(b)) * (360 / 4095);
}
export function ruleFacing(x, y, vx, vy, bx, by) {
  if (Math.hypot(vx, vy) > FACING.fast) return Math.atan2(vy, vx) * DEG;
  if (bx === null || bx === undefined || by === null || by === undefined) return null;
  return Math.atan2(by - y, bx - x) * DEG;
}
export function ballBehind(x, y, vx, vy, bx, by) {
  if (!(Math.hypot(vx, vy) > 0) || bx === null || bx === undefined) return false;
  return Math.abs(wrapDeg(Math.atan2(by - y, bx - x) * DEG - Math.atan2(vy, vx) * DEG)) > FACING.behind;
}
export function facingBucket(speed, behind) {
  return FACING.bands.filter((e) => e < speed).length * 2 + (behind ? 1 : 0);
}

// Facing of everyone with a position at data frame f: Map j -> {deg (null when unknown), est, p80, sigma, x, y,
// speed}. Real facing has no spread (no label-noise figure exists); estimated takes its bucket's; with no table both
// are null and the legend says it's uncalibrated.
export function facingFrame(store, d, f) {
  const pos = positionsAt(store, d, f);
  if (!pos) return null;
  const A = rowAt(store, f, d.first, d.chunk_len);
  const faceRow = A.c.face ? A.c.face[A.i] : null, ball = A.c.ball[A.i];
  const bx = ball ? ball[0] : null, by = ball ? ball[1] : null;
  const out = new Map();
  for (const [j, q] of pos) {
    const v = velocityAt(store, d, f, j) || [0, 0], speed = Math.hypot(v[0], v[1]);
    const real = faceRow ? decodeFace(faceRow, A.c.p.indexOf(j)) : null;
    if (real !== null) { out.set(j, { deg: real, est: false, p80: 0, sigma: 0, x: q.x, y: q.y, speed }); continue; }
    const t = d.facing ? d.facing[facingBucket(speed, ballBehind(q.x, q.y, v[0], v[1], bx, by))] : null;
    out.set(j, { deg: ruleFacing(q.x, q.y, v[0], v[1], bx, by), est: true, p80: t ? t[0] : null,
      sigma: t ? t[1] : null, x: q.x, y: q.y, speed });
  }
  return out;
}

// Wide Open Gazes' field of view (Bekkers 2026, BSD-3, © UnravelSports; facing.vision_params / vision_at): how
// well a player sees a spot d metres away and th radians off his facing, 0-1. Speed shortens and narrows it; the
// facing's sigma widens its angular spread and its 80% half-width the wedge.
export const FOV = { sigmaR: 75, sigmaA: 0.4 };
export function visionParams(speed, sigmaDeg, p80Deg, fovHalf) {
  const ca = Math.min(0.03 * speed + 0.2, 0.5), s = sigmaDeg * RAD;
  return { cr: Math.min(0.25 * speed + 0.1, 2.6), v: FOV.sigmaA * FOV.sigmaA / (2 * ca) + s * s,
    lim: (fovHalf + p80Deg) * RAD };
}
export function visionAt(d, th, p) {
  const a = Math.abs(th);
  return a <= p.lim ? Math.exp(-p.cr * (d / FOV.sigmaR) ** 2) * Math.exp(-a * a / (2 * p.v)) : 0;
}

// Whose vision is drawn: the clicked player while he's on the pitch, else whoever is nearest the ball.
export function visionTarget(faces, selected, ball) {
  if (selected !== null && selected !== undefined && faces.has(selected)) return selected;
  if (!ball) return null;
  let best = null, bd = Infinity;
  for (const [j, q] of faces) { const dd = (q.x - ball[0]) ** 2 + (q.y - ball[1]) ** 2; if (dd < bd) { bd = dd; best = j; } }
  return best;
}

// -- body pose (round C; football/pose.py): the clicked player's joints stream with the chunks (`data.pose`), one
// string per frame where a pose frame falls on it (5 a second): per joint x, y relative to his hips and z, two base-64
// characters each in cm + 2048. The panel right of the pitch draws them, interpolated, so it moves with playback (Ben,
// 18 Nov: "the skeleton doesn't move when i click play ... can this view also be shown to the right side of the pitch").
export const JOINTS = ['nose', 'neck', 'lEye', 'rEye', 'lEar', 'rEar', 'lShoulder', 'rShoulder', 'lElbow', 'rElbow',
  'lWrist', 'rWrist', 'lThumb', 'rThumb', 'lPinky', 'rPinky', 'midHip', 'lHip', 'rHip', 'lKnee', 'rKnee', 'lAnkle',
  'rAnkle', 'lHeel', 'rHeel', 'lBigToe', 'rBigToe', 'lSmallToe', 'rSmallToe'];
export const BONES = [['nose', 'lEye'], ['nose', 'rEye'], ['lEye', 'lEar'], ['rEye', 'rEar'], ['nose', 'neck'],
  ['neck', 'lShoulder'], ['neck', 'rShoulder'], ['lShoulder', 'lElbow'], ['rShoulder', 'rElbow'],
  ['lElbow', 'lWrist'], ['rElbow', 'rWrist'], ['lWrist', 'lThumb'], ['rWrist', 'rThumb'], ['lWrist', 'lPinky'],
  ['rWrist', 'rPinky'], ['neck', 'midHip'], ['midHip', 'lHip'], ['midHip', 'rHip'], ['lHip', 'lKnee'],
  ['rHip', 'rKnee'], ['lKnee', 'lAnkle'], ['rKnee', 'rAnkle'], ['lAnkle', 'lHeel'], ['rAnkle', 'rHeel'],
  ['lAnkle', 'lBigToe'], ['rAnkle', 'rBigToe'], ['lBigToe', 'lSmallToe'], ['rBigToe', 'rSmallToe']];
const BONE_IX = BONES.map(([a, b]) => [JOINTS.indexOf(a), JOINTS.indexOf(b)]);
export function decodePose(s) {
  const out = new Float64Array(JOINTS.length * 3);
  for (let i = 0; i < out.length; i++) {
    const a = s.charAt(2 * i), b = s.charAt(2 * i + 1);
    out[i] = a === '_' && b === '_' ? NaN : (B64.indexOf(a) * 64 + B64.indexOf(b) - 2048) / 100;
  }
  return out;
}
// The pose at playhead `pos`: between the stored frames either side (each within 2 frames: they come every other
// frame), linearly; one side alone when it's within 2 frames (the first pose of a run can be 2 frames on: Ben, 18 Nov,
// paused at kick-off, saw none); else null (not seen, or no pose for him here).
export function poseAt(poseStore, d, pos) {
  const row = (f) => {
    const c = poseStore.get(chunkOf(f, d.first, d.chunk_len));
    const i = c ? f - c.f0 : -1;
    return c && i >= 0 && i < c.n && c.rows[i] ? c.rows[i] : null;
  };
  const f = Math.floor(pos + 1e-9);
  let fa = null, fb = null;
  for (let k = 0; k <= 2 && fa === null; k++) if (row(f - k)) fa = f - k;
  for (let k = 1; k <= 2 && fb === null; k++) if (row(f + k)) fb = f + k;
  if (fa !== null && fb !== null) {
    const A = decodePose(row(fa)), B = decodePose(row(fb)), t = (pos - fa) / (fb - fa);
    return A.map((v, i) => v + (B[i] - v) * t);
  }
  if (fa !== null && pos - fa <= 2) return decodePose(row(fa));
  if (fb !== null && fb - pos <= 2) return decodePose(row(fb));
  return null;
}

// The even colour and band in words, for the space legend line.
const evenNote = (o) => `${o.even} where it's even` +
  (o.band ? ` (shares ${Math.round(100 * (0.5 - o.band))}-${Math.round(100 * (0.5 + o.band))}% count as even)` : '');

// What each layer shows, for the legend under the player (one line per layer that's on).
export const LAYER_NOTES = {
  trails: (o) => `Trails: the last ${o.trail} s of each player's movement, fading with age.`,
  velocity: () => 'Velocity: where each player would be in 1 s at his current speed (none under 0.5 m/s).',
  hull: () => 'Block outline: the area the ten outfield players of each team cover; dashed through an estimated player.',
  lines: () => 'Formation lines: each line of the team\'s shape (with or without the ball), as the Formations ' +
    'section reads it for the starting eleven, then re-read after each substitution when the players on the pitch ' +
    'fit another shape clearly better (otherwise a substitute takes his predecessor\'s line; the Formations section ' +
    'lists the shape after each change). A player alone in his line gets a short bar.',
  backline: (o) => (o.bl === 'deepest' ? 'Back line: the four deepest outfield players'
    : 'Back line: the players in the back line of the team\'s shape') + ', height in metres from halfway.',
  ghost: (o) => `Earlier: faint discs where the players were ${o.ghost} s ago.`,
  usual: () => 'Usual shape: diamonds where each role usually stands in the team\'s current phase of play (else ' +
    'with the ball in that third, with or without the ball), averaged over the team\'s matches, with a dashed line ' +
    'from each player to his role\'s spot. A team\'s own spots are shown only where its odd and even matches agree ' +
    'more closely than it differs from the league; otherwise (and for a team with one match) the league\'s spots for ' +
    'its roles, captioned "league\'s". Hover a player for his distance (data-driven ghosting after Le et al. 2017; ' +
    'no model of where he should be).',
  halo: () => `Uncertainty (an assumption): a ring around an estimated player growing 1 m per second unseen, up to ` +
    `${HALO_MAX} m; dashed when the time unseen is unknown. SkillCorner publishes no error figure; one published ` +
    'method stays under 10 m on average with up to 10 s to the nearest sighting (Penn, Donnelly & Bhatt 2025).',
  facing: () => 'Facing: a half-ring on the side each player faces. Bright where body pose measured it; faint where ' +
    'estimated (his run above 2 m/s, else the ball; on the pose matches that misses by a median 22°, far more when ' +
    'the ball is behind him).',
  vision: (o) => `Vision: what the clicked player (else the one nearest the ball) can see: a ${2 * o.fov}° view, ` +
    'fading with distance and angle, shorter and narrower when he runs, wider where his facing is estimated ' +
    '(Wide Open Gazes, Bekkers 2026).',
  space: (o) => (o.space === 'voronoi'
    ? 'Space control (Voronoi): each spot of the pitch goes to the nearest player; an estimated player\'s area is ' +
      'fainter' + (o.project ? '; players moved 0.5 s ahead at their current velocity' : '') +
      '. Distances alone (after Taki & Hasegawa 2000).'
    : o.space === 'smooth'
    ? 'Space control (smooth): which team\'s nearest player is nearer, sharp beside the players and paler where both ' +
      `are far or level (smoothing ${{ 2: 'most', 3: 'more', 4: 'medium', 6: 'less', 8: 'least' }[o.soft]})` +
      (o.project ? '; players moved 0.5 s ahead at their current velocity' : '') +
      `; ${evenNote(o)}. Distances alone, nothing fitted.`
    : 'Space control (influence): each player\'s zone is an oval centred where he\'ll be in 0.5 s, stretched along ' +
      'his run the faster he goes and wider the further he is from the ball (4-10 m); the colour shows which team\'s ' +
      `zones outweigh the other's; ${evenNote(o)}. Fernández & Bornn 2018's model with databallpy's ` +
      'published parameters, not fitted to this data.'),
  score: () => 'Scoreboard: score, clock, each team\'s phase of play (SkillCorner\'s phases) and the moment being ' +
    'played.',
  camera: () => 'Camera view: the part of the pitch the broadcast shows; players outside it are estimated.',
};

// -- phase of play and the typical-shape ghost (round C2; football/window.py phase_at, geometry.py ghost_key and
// departures: the tests compare them on real frames). Each chunk lists the SkillCorner phase instances overlapping it
// (`ph`: [first, last, team in possession, its phase, the other team's]); neighbours share their boundary frame and a
// frame takes the latest instance starting at or before it, as the adapter's join does.
export function phaseAt(store, d, f, team) {
  const c = store.get(chunkOf(f, d.first, d.chunk_len));
  if (!c || !c.ph) return null;
  let at = null;
  for (const r of c.ph) if (r[0] <= f && f <= r[1]) at = r;
  return at === null ? null : at[2] === team ? at[3] : at[4];
}
export const GHOST_PHASES = { build_up: 'Build-up', create: 'Create', finish: 'Finish', high_block: 'High block',
  medium_block: 'Medium block', low_block: 'Low block' };
const GHOST_THIRDS = ['own third', 'own third', 'middle third', 'middle third', 'final third', 'final third'];
// The context key of a team's usual shape at one frame: its own main phase, else the ball's third (ballX in its
// attacking frame) with or without the ball, else in or out of possession; null when nobody has the ball.
export function ghostKey(phase, inPoss, ballX, length) {
  if (phase in GHOST_PHASES) return GHOST_PHASES[phase];
  if (inPoss === null || inPoss === undefined) return null;
  if (ballX !== null && ballX !== undefined) {
    const z = Math.min(GHOST_THIRDS.length - 1, Math.max(0, Math.floor((ballX / length + 0.5) * GHOST_THIRDS.length)));
    return (inPoss ? 'In: ball in ' : 'Out: ball in ') + GHOST_THIRDS[z];
  }
  return inPoss ? 'In possession' : 'Out of possession';
}
// A team's usual spots in one key from the payload's `usual` entry: { own, spots: Map role -> [x, y] (attacking
// frame) }, or null when the key has none.
export function usualSpots(u, key) {
  const v = u && key ? u.keys[key] : null;
  if (!v) return null;
  const spots = new Map();
  u.roles.forEach((r, i) => { if (v[1 + 2 * i] !== null && v[2 + 2 * i] !== null) spots.set(r, [v[1 + 2 * i], v[2 + 2 * i]]); });
  return { own: v[0] === 1, spots };
}
// Each player's distance (m) from his role's usual spot, or null (no spot for his role); positions in the tracking
// frame, d the team's attacking direction.
export function departures(xs, ys, roles, spots, d) {
  return xs.map((x, i) => {
    const s = spots.get(roles[i]);
    return s ? Math.hypot(x - s[0] * d, ys[i] - s[1] * d) : null;
  });
}
// The ghost for team `team` at data frame f: { key, dir, own, spots (Map role -> [x, y], attacking frame) }; spots
// null when there's no usual shape to show (nobody on the ball, or the key has none). Possession comes from the
// strip's runs (the frames' possession, as the shapes were filed), the ball from the frame.
export function ghostAt(store, d, f, team) {
  const A = rowAt(store, f, d.first, d.chunk_len), ball = A ? A.c.ball[A.i] : null;
  const kind = d.strip.runs[runAt(d.strip.runs, f)]?.[2];
  const dir = team === 0 ? d.home_dir : -d.home_dir;
  const inPoss = kind === 0 || kind === 1 ? kind === team : null;
  const key = ghostKey(phaseAt(store, d, f, team), inPoss, ball ? ball[0] * dir : null, d.length);
  const u = d.usual ? usualSpots(d.usual[team], key) : null;
  return { key, dir, own: u ? u.own : null, spots: u ? u.spots : null };
}
// A context key in words: "build-up", "with the ball in their own third", "out of possession".
export function keyWords(key) {
  if (!key) return '';
  const m = /^(In|Out): ball in (.*)$/.exec(key);
  if (m) return `${m[1] === 'In' ? 'with' : 'without'} the ball, ball in their ${m[2]}`;
  return key.toLowerCase();
}
const PHASE_WORDS = (p) => (p ? p.replace(/_/g, ' ') : null);

// -- camera follow and the vertical pitch (round C2; display options, not layers) ------------------------------------
// Where the view centres when following: the target's mean position over the data frames within FOLLOW_S either side
// (those loaded and with him in), so the view pans without shaking; between data frames it moves part of the way to
// the next frame's centre, as the dots do. target: 'ball' or a player index. Null when nothing is found.
export const FOLLOW_S = 1;
export function followCentre(store, d, pos, target) {
  const at = (f) => {
    const half = Math.round(FOLLOW_S * d.fps);
    let sx = 0, sy = 0, n = 0;
    for (let g = Math.max(d.first, f - half); g <= Math.min(d.last, f + half); g++) {
      const A = rowAt(store, g, d.first, d.chunk_len);
      if (!A) continue;
      let p = null;
      if (target === 'ball') { const b = A.c.ball[A.i]; if (b) p = b; }
      else if (A.c.x[A.i]) {
        const q = A.c.p.indexOf(target);
        if (q >= 0 && A.c.x[A.i][q] !== null && A.c.y[A.i][q] !== null) p = [A.c.x[A.i][q], A.c.y[A.i][q]];
      }
      if (p) { sx += p[0]; sy += p[1]; n += 1; }
    }
    return n ? [sx / n, sy / n] : null;
  };
  const f = frameAt(pos), a = at(f);
  const t = pos - f, b = t > 0 && f + 1 <= d.last ? at(f + 1) : null;
  if (!a) return b;
  return b ? [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t] : a;
}

// The view: an affine map from the tracking frame (metres) to canvas pixels, [a, b, c, d, e, f] as the canvas's
// transform takes it (X = a x + c y + e, Y = b x + d y + f). Landscape: x to the right, y up; vertical: the pitch turned
// a quarter anticlockwise, so x runs up and y to the left. f flips both (same attacking direction). k is pixels a metre;
// the view centres on `centre` (the pitch centre when null) and is held so the pitch and its run-off always fill it
// where they can.
export function viewMatrix(dims, vertical, f, k, w, h, centre) {
  const [a, b, c, dd] = vertical ? [0, -f * k, -f * k, 0] : [f * k, 0, 0, -f * k];
  const cx = centre ? centre[0] : 0, cy = centre ? centre[1] : 0;
  let e = w / 2 - (a * cx + c * cy), g = h / 2 - (b * cx + dd * cy);
  const hl = dims.length / 2 + MARGIN, hw = dims.width / 2 + MARGIN;
  const X = [[-hl, -hw], [hl, -hw], [hl, hw], [-hl, hw]].map(([x, y]) => [a * x + c * y + e, b * x + dd * y + g]);
  const fit = (lo, hi, size) => (hi - lo <= size ? (size - lo - hi) / 2 : lo > 0 ? -lo : hi < size ? size - hi : 0);
  e += fit(Math.min(...X.map((p) => p[0])), Math.max(...X.map((p) => p[0])), w);
  g += fit(Math.min(...X.map((p) => p[1])), Math.max(...X.map((p) => p[1])), h);
  return [a, b, c, dd, e, g];
}

// A click on player j's dot (Ben, 18 Nov: "keep his hover box with him until he is clicked again (which completely
// deselects him in all regards) or someone else is clicked"): { selected: who is selected after it, send: what Python
// hears, his id or DESELECTED }.
export const DESELECTED = -1;     // pitchside.player.DESELECTED
export function clickSelect(selected, j, id) {
  return selected === j ? { selected: null, send: DESELECTED } : { selected: j, send: id };
}
// The selected player's index from the payload's `selected` id, or null.
export function selectedIndex(data) {
  if (data.selected === null || data.selected === undefined) return null;
  const j = data.players.findIndex((p) => p.id === data.selected);
  return j >= 0 ? j : null;
}

// Goals scored by each team up to frame f (the strip's goal markers carry the scoring team).
export function scoreAt(markers, f) {
  const s = [0, 0];
  for (const m of markers) if (m.t === 'goal' && m.f <= f) s[m.team] += 1;
  return s;
}

// The parsed chunks for a payload: chunks already parsed (same k, same id) are reused, the rest parsed once.
export function mergeChunks(old, items) {
  const store = new Map();
  for (const { k, data } of items) store.set(k, old.get(k) ?? JSON.parse(data));
  return store;
}

// -- component ------------------------------------------------------------------------------------------------------

export default function (component) {
  const { data, parentElement, setStateValue, setTriggerValue } = component;
  const host = parentElement.querySelector('.ps-player');
  if (!host || !data || !data.players) return;

  let s = parentElement.__psPlayer;
  if (!s || s.id !== data.id) {
    s = { id: data.id, pos: data.first, playing: false, speed: 1, last: null, raf: null, token: null, stopAt: null,
      active: null, reqK: null, waiting: false, store: new Map(),
      opts: { ...data.opts, types: [...data.opts.types], layers: [...data.opts.layers] },
      // the list size the viewer has already seen: a half switch with the same list mustn't re-tick a chip unticked
      finderN: data.strip.markers.filter((m) => m.t === 'finder').length };
    parentElement.__psPlayer = s;
  }
  if (s.data && s.data.strip !== data.strip) s.active = remapActive(s.data.strip.markers, s.active, data.strip.markers);
  const nFinder = data.strip.markers.filter((m) => m.t === 'finder').length;
  // a new finder list switches its chip on, so [ ] step through it at once (Ben can untick it)
  const tickFinder = nFinder > 0 && !s.finderN && !s.opts.types.includes('finder');
  s.finderN = nFinder;
  s.data = data;
  s.send = { setStateValue, setTriggerValue };
  if (s.selFrom !== data.selected) { s.selected = selectedIndex(data); s.selFrom = data.selected; }
  if (tickFinder) { s.opts.types = [...s.opts.types, 'finder']; sendOpts(s); }
  s.store = mergeChunks(s.store, data.chunks);
  if (data.pose) {                         // the clicked player's body pose; a new player starts a new store
    if (s.posePlayer !== data.pose.player) { s.poseStore = new Map(); s.posePlayer = data.pose.player; }
    s.poseAuto = !!data.pose.auto;
    s.poseStore = mergeChunks(s.poseStore, data.pose.chunks);
  } else { s.poseStore = null; s.posePlayer = null; }
  if (data.seek && data.seek.token !== s.token) {          // Python moved the player (a moment, a bookmark, Back)
    s.token = data.seek.token; s.pos = Math.min(data.last, Math.max(data.first, data.seek.frame));
    s.playing = false; s.last = null; s.reqK = null;
    s.stopAt = data.seek.stop ?? null;
    s.oneoff = data.seek.event ?? null;
    const mi = data.seek.marker == null ? -1
      : seekMarker(data.strip.markers, data.seek.marker, data.period, s.opts.types);
    s.active = mi >= 0 ? mi : null;
  }
  const cur = () => parentElement.__psPlayer;

  if (!host.__els) host.__els = build(host, cur);
  const el = host.__els;
  styleControls(s, el);
  const ro = new ResizeObserver(() => draw(cur(), el));
  ro.observe(host);
  request(s);
  draw(s, el);
  if (s.playing) start(s, el, cur);

  return () => {
    ro.disconnect();
    const c = cur();
    if (c && c.raf) { cancelAnimationFrame(c.raf); c.raf = null; }
    if (c) c.last = null;          // resume without counting the time the component was away
    hideHover();
  };
}

function build(host, cur) {
  const mk = (tag, cls, text) => {
    const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e;
  };
  const btn = (label, title) => { const b = mk('button', null, label); b.type = 'button'; b.title = title; return b; };
  const canvas = mk('canvas', 'ps-pitch');
  const skel = mk('canvas', 'ps-skel'), stage = mk('div', 'ps-stage');
  stage.append(canvas, skel);
  const strip = mk('canvas', 'ps-strip');
  const bar = mk('div', 'ps-bar');
  const prev = btn('⏮', 'Previous key event ( [ )'), back = btn('−10 s', 'Back 10 s (← 5 s, Shift+← 30 s)');
  const play = btn('Play', 'Play or pause (Space)');
  const fwd = btn('+10 s', 'Forward 10 s (→ 5 s, Shift+→ 30 s)'), next = btn('⏭', 'Next key event ( ] )');
  const clock = mk('span', 'ps-label ps-clock');
  const speed = mk('input', 'ps-speed'); speed.type = 'range'; speed.min = '0'; speed.max = '1000'; speed.step = '1';
  speed.title = 'Speed, 0.1×-10× (double-click for 1×; < and > step)';
  const speedLabel = mk('span', 'ps-label');
  bar.append(prev, back, play, fwd, next, clock, mk('span', 'ps-gap'), speed, speedLabel);

  const optsRow = mk('div', 'ps-opts');
  const lead = mk('select'); lead.title = 'Where a jump to a key event lands';
  for (const v of [5, 10, 30]) { const o = mk('option', null, `${v} s before`); o.value = String(v); lead.append(o); }
  const check = (label, title) => {
    const l = mk('label', 'ps-check'); const c = mk('input'); c.type = 'checkbox'; l.title = title;
    l.append(c, document.createTextNode(label)); return [l, c];
  };
  const [stopL, stop] = check('Stop at the event', 'After a jump, pause on the event itself');
  const [skipL, skip] = check('Skip replays and camera cuts', 'Jump over stretches with no tracking');
  const [flipL, flip] = check('Home attacks left to right', 'The same attacking direction in both halves');
  const chips = mk('span', 'ps-chips');
  for (const t of Object.keys(TYPES)) {
    const b = btn(TYPES[t], `Show ${TYPES[t].toLowerCase()} on the strip`); b.dataset.t = t; b.className = 'ps-chip';
    chips.append(b);
  }
  // display options (round C2): the pitch on end, and a camera that zooms in and follows
  const [vertL, vertical] = check('Vertical pitch', 'Stand the pitch on end (home attacking up when it attacks left ' +
    'to right)');
  const follow = mk('select'); follow.title = 'Zoom in and follow the ball or the clicked player';
  for (const [v, t] of [['off', 'whole pitch'], ['ball', 'follow the ball'], ['player', 'follow the clicked player']]) {
    const o = mk('option', null, t); o.value = v; follow.append(o);
  }
  const zoom = mk('select'); zoom.title = 'How much of the pitch the following camera shows';
  for (const v of [30, 45, 60]) { const o = mk('option', null, `${v} m across`); o.value = String(v); zoom.append(o); }
  optsRow.append(mk('span', 'ps-label', 'Jump to'), lead, stopL, skipL, flipL, chips, vertL, follow, zoom);

  // layers (PLAN.md phase 3): a chip each; a layer's setting shows beside the chips while the layer is on
  const layersRow = mk('div', 'ps-opts');
  const lchips = mk('span', 'ps-chips');
  for (const t of LAYER_KEYS) {
    const b = btn(LAYERS[t], `Draw ${LAYERS[t].toLowerCase()} on the pitch`); b.dataset.t = t; b.className = 'ps-chip';
    lchips.append(b);
  }
  const select = (title, values, label) => {
    const e = mk('select'); e.title = title;
    for (const v of values) { const o = mk('option', null, label(v)); o.value = String(v); e.append(o); }
    return e;
  };
  const trail = select('Length of the trails', [2, 3, 5], (v) => `trails ${v} s`);
  const ghost = select('How far back the earlier positions are', [1, 2, 3], (v) => `${v} s earlier`);
  const bl = select('Which players make the back line', ['deepest', 'roles'],
    (v) => (v === 'deepest' ? 'back line: four deepest' : 'back line: back-line roles'));
  const space = select('How space control is drawn', ['smooth', 'influence', 'voronoi'], (v) => `space: ${v}`);
  // Ben, 18 Nov: "option to switch between white and black and adjust smoothing and how much is considered neutral"
  const soft = select('Smoothing: how gradually space passes from one team to the other (the power k in ' +
    'dA^k / (dH^k + dA^k); lower is softer)', [2, 3, 4, 6, 8],
    (v) => `smoothing: ${{ 2: 'most', 3: 'more', 4: 'medium', 6: 'less', 8: 'least' }[v]}`);
  const even = select('The colour where neither team has the space', ['white', 'black'], (v) => `even: ${v}`);
  const band = select('How far either side of 50% a share is drawn as even', [0, 0.05, 0.1, 0.15, 0.2],
    (v) => (v ? `even: ${Math.round(100 * (0.5 - v))}-${Math.round(100 * (0.5 + v))}%` : 'even: 50% only'));
  const fov = select('How wide the vision cone is, either side of the facing', [60, 90], (v) => `vision ±${v}°`);
  const [projectL, project] = check('0.5 s ahead', 'Space from where the players will be in 0.5 s at their current ' +
    'velocity (the influence model already looks 0.5 s ahead)');
  const [seenL, seen] = check('Seen only', 'Hide players out of the camera\'s view (estimated positions)');
  layersRow.append(mk('span', 'ps-label', 'Layers'), lchips, trail, ghost, bl, space, soft, even, band, projectL, fov, seenL);

  const legend = mk('div', 'ps-legend');
  const dot = (cls, fill) => `<svg width="12" height="12" viewBox="0 0 12 12"><circle class="${cls}" cx="6" cy="6" ` +
    `r="4.5" fill="${fill}" stroke-width="1.5"/></svg>`;
  legend.innerHTML = `<span>${dot('seen', 'currentColor')} seen by the camera</span>` +
    `<span>${dot('est', 'none')} estimated: hollow, fading the longer the player is out of view</span>` +
    `<span class="ps-dir"></span>` +
    `<span>Keys (click the pitch first): Space, ← →, Shift+← →, comma and full stop for a frame, [ ] events, ` +
    `&lt; &gt; speed, R replay</span>`;
  const notes = mk('div', 'ps-legend ps-notes');          // a line per layer that's on: what it shows
  host.replaceChildren(stage, strip, bar, optsRow, layersRow, legend, notes);
  let turning = null;                      // dragging the skeleton round
  skel.addEventListener('pointerdown', (e) => { turning = { x: e.clientX, y: e.clientY }; skel.setPointerCapture(e.pointerId); });
  skel.addEventListener('pointermove', (e) => {
    if (!turning) return;
    const s = cur();
    s.skelYaw = (s.skelYaw ?? 0) + (e.clientX - turning.x) * 0.012;
    s.skelTilt = Math.min(1.3, Math.max(-0.2, (s.skelTilt ?? 0.2) + (e.clientY - turning.y) * 0.006));
    turning = { x: e.clientX, y: e.clientY }; draw(s, el);
  });
  skel.addEventListener('pointerup', () => { turning = null; });
  const el = { host, canvas, skel, stage, ctx: canvas.getContext('2d'), strip, sctx: strip.getContext('2d'), play, prev, next,
    back, fwd, clock, speed, speedLabel, lead, stop, skip, flip, vertical, follow, zoom, chips, lchips, trail, ghost,
    bl, space, soft, even, band, project, projectL, fov, seen, legend, notes, layout: null, mouse: null, stripMouse: null, spaceCanvas: null,
    spaceImg: null, spaceCache: null, faceCache: null, visCanvas: null, visCache: null };

  const act = (a) => { const s = cur(); if (s) doAction(s, el, cur, a); };
  play.addEventListener('click', () => act('play'));
  back.addEventListener('click', () => act('back10'));
  fwd.addEventListener('click', () => act('fwd10'));
  prev.addEventListener('click', () => act('prevEvent'));
  next.addEventListener('click', () => act('nextEvent'));
  speed.addEventListener('input', () => {
    const s = cur(); setSpeed(s, speedFrom(Number(speed.value) / 1000), performance.now()); draw(s, el);
  });
  speed.addEventListener('dblclick', () => {
    const s = cur(); setSpeed(s, 1, performance.now()); styleControls(s, el); draw(s, el);
  });
  const optChanged = () => {
    const s = cur(); s.opts.lead = Number(lead.value); s.opts.stop = stop.checked; s.opts.skip = skip.checked;
    s.opts.flip = flip.checked; s.opts.trail = Number(trail.value); s.opts.ghost = Number(ghost.value);
    s.opts.bl = bl.value; s.opts.seen_only = seen.checked; s.opts.space = space.value; s.opts.project = project.checked;
    s.opts.soft = Number(soft.value); s.opts.even = even.value; s.opts.band = Number(band.value);
    s.opts.fov = Number(fov.value);
    s.opts.vertical = vertical.checked; s.opts.follow = follow.value; s.opts.zoom = Number(zoom.value);
    sendOpts(s); styleControls(s, el); draw(s, el);
  };
  for (const c of [lead, stop, skip, flip, vertical, follow, zoom, trail, ghost, bl, space, soft, even, band, project,
    fov, seen]) {
    c.addEventListener('change', optChanged);
  }
  chips.addEventListener('click', (e) => {
    const t = e.target.dataset && e.target.dataset.t; if (!t) return;
    const s = cur();
    s.opts.types = Object.keys(TYPES).filter((x) => (x === t) !== s.opts.types.includes(x));
    sendOpts(s); styleControls(s, el); draw(s, el);
  });
  lchips.addEventListener('click', (e) => {
    const t = e.target.dataset && e.target.dataset.t; if (!t) return;
    const s = cur();
    s.opts.layers = LAYER_KEYS.filter((x) => (x === t) !== s.opts.layers.includes(x));
    sendOpts(s); styleControls(s, el); draw(s, el);
  });
  host.addEventListener('keydown', (e) => {
    const a = keyAction(e.key, e.shiftKey, e.target.tagName);
    if (!a) return;
    e.preventDefault(); act(a);
  });
  // the pointer is remembered so each draw re-tests it: during playback the dots move under a still pointer
  canvas.addEventListener('mousemove', (e) => { el.mouse = { clientX: e.clientX, clientY: e.clientY }; hover(cur(), el); });
  canvas.addEventListener('mouseleave', () => { el.mouse = null; hover(cur(), el); });
  canvas.addEventListener('click', (e) => {
    host.focus({ preventScroll: true });
    const s = cur(); const hit = hitTest(s, el, e);
    if (hit && hit.player) {
      // vision, the following camera and his hover box go with him; Python hears of it below (the bar, the pose)
      const c = clickSelect(s.selected, hit.pl.j, hit.player.id);
      s.selected = c.selected; draw(s, el);
      s.send.setTriggerValue('clicked', c.send);
    }
  });
  // strip: click or drag to move the playhead; click a marker to jump to it
  let dragging = false;
  const stripFrame = (e) => {
    const s = cur(), r = strip.getBoundingClientRect();
    return stripLayout(s.data.strip.halves, r.width, HALF_GAP).frame(e.clientX - r.left);
  };
  strip.addEventListener('pointerdown', (e) => {
    host.focus({ preventScroll: true });
    const s = cur(), m = stripMarker(s, el, e);
    if (m >= 0) { jumpTo(s, el, m); return; }
    const f = stripFrame(e);
    if (f < s.data.first || f > s.data.last) { sendGoto(s, f, null, null); return; }   // the other half
    dragging = true; strip.setPointerCapture(e.pointerId); seek(s, el, f);
  });
  strip.addEventListener('pointermove', (e) => {
    el.stripMouse = { clientX: e.clientX, clientY: e.clientY };
    if (dragging) seek(cur(), el, stripFrame(e)); else stripHover(cur(), el);
  });
  strip.addEventListener('pointerup', () => {
    if (!dragging) return;
    dragging = false; const s = cur(); if (!s.playing) sendFrame(s);
  });
  strip.addEventListener('pointerleave', () => { el.stripMouse = null; hideHover(); });
  const onScroll = () => {
    if (!host.isConnected) { document.removeEventListener('scroll', onScroll, true); hideHover(); return; }
    const s = cur(); if (s) hover(s, el);
  };
  document.addEventListener('scroll', onScroll, { capture: true, passive: true });
  return el;
}

function styleControls(s, el) {
  const st = s.data.style;
  el.host.style.setProperty('--ps-accent', st.accent);
  el.host.style.fontFamily = `"${st.font}", "Arial Narrow", sans-serif`;
  el.host.style.color = st.text;
  for (const b of [el.play, el.prev, el.next, el.back, el.fwd, el.lead, el.trail, el.ghost, el.bl, el.space, el.soft,
    el.even, el.band, el.fov, el.follow, el.zoom]) {
    b.style.background = st.panel; b.style.color = st.text; b.style.border = `1px solid ${st.border}`;
  }
  el.lead.value = String(s.opts.lead); el.stop.checked = s.opts.stop; el.skip.checked = s.opts.skip;
  el.flip.checked = s.opts.flip; el.seen.checked = s.opts.seen_only;
  el.trail.value = String(s.opts.trail); el.ghost.value = String(s.opts.ghost); el.bl.value = s.opts.bl;
  el.space.value = s.opts.space; el.project.checked = s.opts.project;
  el.soft.value = String(s.opts.soft); el.even.value = s.opts.even; el.band.value = String(s.opts.band);
  el.fov.value = String(s.opts.fov);
  el.vertical.checked = s.opts.vertical; el.follow.value = s.opts.follow; el.zoom.value = String(s.opts.zoom);
  el.zoom.style.display = s.opts.follow !== 'off' ? '' : 'none';
  const has = (t) => s.opts.layers.includes(t);
  el.fov.style.display = has('vision') ? '' : 'none';
  el.trail.style.display = has('trails') ? '' : 'none';
  el.ghost.style.display = has('ghost') ? '' : 'none';
  el.bl.style.display = has('backline') ? '' : 'none';
  el.space.style.display = has('space') ? '' : 'none';
  el.projectL.style.display = has('space') && s.opts.space !== 'influence' ? '' : 'none';
  el.soft.style.display = has('space') && s.opts.space === 'smooth' ? '' : 'none';
  for (const c of [el.even, el.band]) c.style.display = has('space') && s.opts.space !== 'voronoi' ? '' : 'none';
  const chip = (b, on) => {
    b.style.background = on ? st.panel : 'transparent'; b.style.color = on ? st.text : st.muted;
    b.style.border = `1px solid ${on ? st.accent : st.border}`;
  };
  for (const b of el.chips.children) {
    if (b.dataset.t === 'finder') b.style.display = s.finderN ? '' : 'none';    // only when the finder has a list
    chip(b, s.opts.types.includes(b.dataset.t));
  }
  for (const b of el.lchips.children) chip(b, has(b.dataset.t));
  const lines = LAYER_KEYS.filter(has).map((t) => LAYER_NOTES[t](s.opts));
  if (s.opts.seen_only) lines.push('Seen only: players out of the camera\'s view are hidden; team layers wait for ' +
    'the whole team to be seen.');
  if (s.opts.follow !== 'off') lines.push(`Following ${s.opts.follow === 'ball' ? 'the ball' : 'the clicked player ' +
    '(the ball until you click one)'}: the view is ${s.opts.zoom} m across, centred on where it was on average over ` +
    `the ${FOLLOW_S} s either side, so it pans without shaking.`);
  el.notes.innerHTML = lines.map((t) => `<span>${esc(t)}</span>`).join('');
  el.notes.style.color = st.muted;
  el.speed.value = String(Math.round(sliderFrom(s.speed) * 1000));
  el.legend.style.color = st.muted;
  el.legend.querySelectorAll('circle').forEach((c) => c.setAttribute('stroke', st.muted));
  el.legend.querySelector('.seen').setAttribute('fill', st.muted);
}

// -- moving the playhead --------------------------------------------------------------------------------------------

function seek(s, el, frame) {
  s.pos = Math.min(s.data.last, Math.max(s.data.first, frame));
  if (s.playing) s.last = performance.now();
  s.stopAt = null;
  request(s); draw(s, el);
}

function jumpTo(s, el, i) {
  const d = s.data, m = d.strip.markers[i];
  s.oneoff = null;
  if (m.p !== d.period) {                                  // an event in another half: Python switches half
    const h = d.strip.halves.find((x) => x.period === m.p);
    sendGoto(s, leadIn(m.s ?? m.f, s.opts.lead, d.fps, h.first), s.opts.stop ? m.e ?? m.f : null, m.f);
    return;
  }
  s.active = i;
  s.pos = leadIn(m.s ?? m.f, s.opts.lead, d.fps, d.first);    // a list event leads in from its start, stops at its end
  s.stopAt = s.opts.stop ? m.e ?? m.f : null;
  if (s.playing) s.last = performance.now();
  request(s); draw(s, el);
  if (!s.playing) sendFrame(s);
}

function doAction(s, el, cur, a) {
  const d = s.data;
  const step = (sec) => { seek(s, el, frameAt(s.pos) + sec * d.fps); if (!s.playing) sendFrame(s); };
  switch (a) {
    case 'play':
      if (s.playing) { s.playing = false; sendFrame(s); }
      else {
        if (frameAt(s.pos) >= d.last) s.pos = d.first;
        if (s.stopAt !== null && frameAt(s.pos) >= s.stopAt) s.stopAt = null;   // play on past the event
        s.playing = true; s.last = performance.now();     // elapsed time counts from the click, not the first tick
        start(s, el, cur);
      }
      break;
    case 'back5': step(-5); break;
    case 'fwd5': step(5); break;
    case 'back10': step(-10); break;
    case 'fwd10': step(10); break;
    case 'back30': step(-30); break;
    case 'fwd30': step(30); break;
    case 'frameBack': case 'frameFwd':
      s.playing = false;
      seek(s, el, frameAt(s.pos) + (a === 'frameFwd' ? 1 : -1)); sendFrame(s); break;
    case 'prevEvent': case 'nextEvent': {
      const ref = markerRef(d.strip.markers, s.active, frameAt(s.pos));
      const i = nextMarker(d.strip.markers, ref, stepTypes(d.strip.markers, s.opts.types), a === 'nextEvent' ? 1 : -1);
      if (i >= 0) jumpTo(s, el, i);
      break;
    }
    case 'replay': if (s.active !== null) jumpTo(s, el, s.active); break;
    case 'slower': case 'faster':
      setSpeed(s, stepPreset(s.speed, a === 'faster' ? 1 : -1), performance.now()); styleControls(s, el); break;
  }
  draw(s, el);
}

function start(s, el, cur) {
  if (s.raf) return;
  const tick = (now) => {
    const c = cur();
    if (c !== s || !s.playing) { s.raf = null; s.last = null; return; }
    Object.assign(s, playStep(s, s.data, s.store, now));
    request(s);
    draw(s, el);
    if (!s.playing) { s.raf = null; s.last = null; sendFrame(s); return; }
    s.raf = requestAnimationFrame(tick);
  };
  s.raf = requestAnimationFrame(tick);
}

// Ask Python for the chunks around the playhead when it's in a chunk not asked for yet. The playhead is the only
// thing a request is made from, so two requests can't take turns (see playStep).
function request(s) {
  const d = s.data;
  const k = chunkOf(frameAt(s.pos), d.first, d.chunk_len);
  if (k !== s.reqK) { s.reqK = k; s.send.setStateValue('chunk', { k, token: s.token }); }
}

function sendFrame(s) { s.send.setStateValue('frame', frameAt(s.pos)); }
// A moment in another half: Python switches half and sends it back as a seek. `n` makes every request new to Python.
function sendGoto(s, frame, stop, marker) {
  s.playing = false;
  s.send.setStateValue('goto', { frame, stop, marker, n: Date.now() });
}
function sendOpts(s) {
  s.send.setStateValue('opts', { ...s.opts, types: [...s.opts.types], layers: [...s.opts.layers] });
}

// -- drawing --------------------------------------------------------------------------------------------------------

function layout(s, el) {
  const d = s.data;
  const panel = !!s.poseStore;
  el.stage.classList.toggle('has-skel', panel);
  const hostW = el.host.clientWidth || 600, skelW = skelWidth(hostW);
  const sw = Math.max(200, hostW - (panel ? skelW + SKEL_GAP : 0));     // the landscape pitch's width; the strip's
  const PL = d.length + 2 * MARGIN, PW = d.width + 2 * MARGIN, vertical = !!s.opts.vertical;
  // vertical: the pitch stands on end, as tall as the landscape one or most of the window, whichever is taller
  const hLand = Math.round(sw / PL * PW);
  const k0 = vertical ? Math.min(sw / PW, Math.max(hLand, (window.innerHeight || 800) - 180) / PL) : sw / PL;
  const w = Math.round(vertical ? k0 * PW : sw), h = Math.round(k0 * (vertical ? PL : PW));
  el.canvas.style.width = w + 'px'; el.skel.style.width = skelW + 'px';
  const dpr = window.devicePixelRatio || 1;
  // the strip spans the whole player (its CSS width is 100%), under the pitch and any panel beside it
  for (const [c, cw, ch] of [[el.canvas, w, h], [el.strip, hostW, STRIP_H]]) {
    if (c.width !== Math.round(cw * dpr) || c.height !== Math.round(ch * dpr)) {
      c.width = Math.round(cw * dpr); c.height = Math.round(ch * dpr); c.style.height = ch + 'px';
    }
  }
  // same attacking direction: turn the pitch round in a half where the home team attacks towards -x
  const f = s.opts.flip && d.home_dir < 0 ? -1 : 1;
  // camera follow: zoom so the view's longer side spans `zoom` metres (never further out than the whole pitch),
  // centred on the ball or the clicked player (else the ball), smoothed over a second either side
  let k = k0, centre = null;
  if (s.opts.follow !== 'off') {
    const target = s.opts.follow === 'player' && s.selected !== null && s.selected !== undefined ? s.selected : 'ball';
    centre = followCentre(s.store, d, s.pos, target);
    if (centre) k = Math.max(k0, Math.max(w, h) / s.opts.zoom);
  }
  const M = viewMatrix(d, vertical, f, k, w, h, centre);
  // dots and the ball grow with the zoom, so a following camera shows them to the pitch's scale (Ben, 18 Nov)
  const zs = k / k0, r = Math.max(7, Math.min(12, k0 * 1.1)) * zs;
  const L = { w, h, k, r, zs, dpr, f, skelW, stripW: hostW, M, vertical, following: !!centre,
    px: (x, y) => M[0] * x + M[2] * y + M[4],
    py: (x, y) => M[1] * x + M[3] * y + M[5],
    // the screen angle (radians, y down) of a direction `a` (radians anticlockwise from +x on the pitch)
    ang: (a) => Math.atan2(M[1] * Math.cos(a) + M[3] * Math.sin(a), M[0] * Math.cos(a) + M[2] * Math.sin(a)) };
  el.layout = L;
  return L;
}

function draw(s, el) {
  if (!s || !s.data) return;
  const t0 = performance.now();
  drawFrame(s, el);
  // drawing time, kept for the speed check (PLAN.md phase 3 bar: median under 8 ms with every layer on)
  (s.drawMs ??= []).push(performance.now() - t0);
  if (s.drawMs.length > 120) s.drawMs.shift();
}

function drawFrame(s, el) {
  const d = s.data, st = d.style, ctx = el.ctx, L = layout(s, el), fr = frameAt(s.pos);
  ctx.setTransform(L.dpr, 0, 0, L.dpr, 0, 0);
  ctx.fillStyle = st.bg; ctx.fillRect(0, 0, L.w, L.h);
  drawPitch(ctx, d, L);
  const fd = frameData(s.store, s.pos, d);
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  if (!fd) {
    message(ctx, st, L, 'Loading…', 'This part of the half is on its way');
  } else {
    if (s.opts.layers.includes('space')) drawSpace(s, el, ctx, st, L, fd, fr);    // first: under everything else
    const cam = fd.cam;
    if (cam && s.opts.layers.includes('camera')) {    // the camera's view: a light patch
      ctx.beginPath();
      for (let j = 0; j < 4; j++) {
        const x = cam[2 * j], y = cam[2 * j + 1], X = L.px(x, y), Y = L.py(x, y);
        if (j) ctx.lineTo(X, Y); else ctx.moveTo(X, Y);
      }
      ctx.closePath(); ctx.fillStyle = 'rgba(255,255,255,0.045)'; ctx.fill();
    }
    if (s.opts.layers.includes('vision')) drawVision(s, el, ctx, st, L, fd, fr);
    drawLayers(s, ctx, st, L, fd, fr);
    if (s.opts.layers.includes('facing')) drawFacing(s, el, ctx, st, L, fd, fr);
    drawArrow(s, ctx, st, L, fr);
    ctx.font = `600 ${Math.round(L.r * 1.05)}px "${st.font}", "Arial Narrow", sans-serif`;
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    const any = fd.players.length > 0;
    fd.players.forEach((pl) => {
      if (s.opts.seen_only && !pl.seen) return;
      const p = d.players[pl.j], cx = L.px(pl.x, pl.y), cy = L.py(pl.x, pl.y), colour = st.teams[p.team];
      ctx.beginPath(); ctx.arc(cx, cy, L.r, 0, 2 * Math.PI);
      if (!pl.seen) {                         // estimated: hollow, fading with time unseen (faintest when unknown)
        ctx.globalAlpha = pl.unseen === null ? MIN_ALPHA : Math.max(MIN_ALPHA, 1 - pl.unseen / FADE_S);
        ctx.lineWidth = 2; ctx.strokeStyle = colour; ctx.stroke();
        ctx.fillStyle = colour;
      } else {
        ctx.globalAlpha = 1; ctx.fillStyle = colour; ctx.fill();
        ctx.lineWidth = 1; ctx.strokeStyle = st.bg; ctx.stroke();
        ctx.fillStyle = st.bg;
      }
      if (p.number !== null && p.number !== undefined) ctx.fillText(String(p.number), cx, cy + 0.5);
      ctx.globalAlpha = 1;
      if (pl.j === s.selected) {              // the selected player: a ring (click him again to deselect)
        ctx.beginPath(); ctx.arc(cx, cy, L.r + 4, 0, 2 * Math.PI);
        ctx.lineWidth = 2; ctx.strokeStyle = st.text; ctx.stroke();
      }
    });
    const b = fd.ball;
    if (b) {
      const z = Math.max(0, b[2] ?? 0);
      ctx.beginPath(); ctx.arc(L.px(b[0], b[1]), L.py(b[0], b[1]), (3.5 + Math.min(z, 6) * 0.5) * L.zs, 0, 2 * Math.PI);
      if (b[3] === 0) {                       // estimated ball: hollow, like estimated players (its path is a guess)
        ctx.globalAlpha = 0.75; ctx.lineWidth = 1.8; ctx.strokeStyle = '#ffffff'; ctx.stroke(); ctx.globalAlpha = 1;
      } else {
        ctx.fillStyle = '#ffffff'; ctx.fill(); ctx.lineWidth = 1; ctx.strokeStyle = st.bg; ctx.stroke();
      }
    }
    if (s.opts.layers.includes('score')) drawScoreboard(s, ctx, st, L, fr);
    if (!any) {                                 // no positions in this frame: say why rather than show an empty pitch
      const r = d.strip.runs[runAt(d.strip.runs, fr)];
      const back = r && r[1] < d.last ? `Tracking resumes at ${clockLabel(d.clock0, d.first, d.fps, r[1] + 1)}`
        : 'Tracking does not resume before the end of the half';
      message(ctx, st, L, 'No tracking here: broadcast replay or camera cut', back);
    }
  }
  drawStrip(s, el);
  drawSkeleton(s, el, st, L);
  el.play.textContent = s.playing ? 'Pause' : 'Play';
  const half = { 1: '1st half', 2: '2nd half' }[d.period] ?? 'extra time';
  el.clock.textContent = `${clockLabel(d.clock0, d.first, d.fps, fr)} · ${half}${s.waiting ? ' · loading' : ''}`;
  el.clock.style.color = st.text;
  const sp = s.speed;
  el.speedLabel.textContent = (sp < 1 ? sp.toFixed(2) : sp.toFixed(1)) + '×';
  el.speedLabel.style.color = st.muted;
  // which way each team attacks on screen: the home goal it attacks, through the view (vertical: up or down)
  const ha = L.ang(d.home_dir > 0 ? 0 : Math.PI), hx = Math.cos(ha), hy = Math.sin(ha);
  const way = (sg) => (Math.abs(hx) >= Math.abs(hy) ? (sg * hx > 0 ? '→' : '←') : (sg * hy > 0 ? '↓' : '↑'));
  el.legend.querySelector('.ps-dir').innerHTML =
    `<b style="color:${st.teams[0]}">${esc(d.teams[0])}</b> attack ${way(1)} · ` +
    `<b style="color:${st.teams[1]}">${esc(d.teams[1])}</b> attack ${way(-1)}`;
  hover(s, el);
}

// -- layers (PLAN.md phase 3, round A), drawn under the dots in this order: block outlines, formation lines, back
// lines, trails, earlier positions, velocity arrows, uncertainty halos. Team layers use each team's outfield players;
// with "seen only" a team with anyone out of view isn't drawn but labelled "incomplete" (a partial team would draw a
// false shape). Segments touching an estimated player are dashed.
function drawLayers(s, ctx, st, L, fd, fr) {
  const d = s.data, on = (t) => s.opts.layers.includes(t), P = d.players;
  if (!fd.players.length) return;
  const kind = d.strip.runs[runAt(d.strip.runs, fr)]?.[2];
  const dirOf = (team) => (team === 0 ? d.home_dir : -d.home_dir);
  const shown = (pl) => !s.opts.seen_only || pl.seen;
  ctx.save();
  const incomplete = [], captions = [];
  for (const team of [0, 1]) {
    const colour = st.teams[team], dir = dirOf(team);
    const { out, hidden } = teamOutfield(fd.players, P, team, s.opts.seen_only);
    if (!out.length || !(on('hull') || on('lines') || on('backline') || on('usual'))) continue;
    if (hidden) { incomplete.push([team, hidden]); continue; }
    if (on('hull')) {
      const h = hull(out.map((p) => p.x), out.map((p) => p.y));
      if (h.length) {
        ctx.beginPath();
        h.forEach((i, k) => (k ? ctx.lineTo(L.px(out[i].x, out[i].y), L.py(out[i].x, out[i].y)) : ctx.moveTo(L.px(out[i].x, out[i].y), L.py(out[i].x, out[i].y))));
        ctx.closePath();
        ctx.globalAlpha = 0.10; ctx.fillStyle = colour; ctx.fill();
        ctx.globalAlpha = 0.55; ctx.strokeStyle = colour; ctx.lineWidth = 1.5;
        ctx.setLineDash(h.some((i) => !out[i].seen) ? [5, 4] : []); ctx.stroke(); ctx.setLineDash([]);
      }
    }
    const hasBall = kind === team;               // strip run kinds: 0 home ball, 1 away ball
    const sp = spellAt(d.spells[team], fr);
    if (on('lines')) {
      for (const line of teamLines(P, out, team, hasBall, dir, sp)) {
        strokeSegments(ctx, L, lineSegments(line), colour, 0.7, 2);
      }
    }
    if (on('backline')) {
      const lines = out.map((pl) => lineOf(P[pl.j], hasBall, sp));
      const b = backLine(out.map((p) => p.x), out.map((p) => p.y), dir, lines, s.opts.bl);
      if (b.idx.length) {
        const mem = b.idx.map((i) => out[i]).sort((a, c) => a.y * dir - c.y * dir);
        polyline(ctx, L, mem, colour, 0.95, 4);
        const end = mem[mem.length - 1], h = b.h;
        ctx.globalAlpha = 0.95; ctx.fillStyle = colour; ctx.textBaseline = 'bottom';
        ctx.font = `600 12px "${st.font}", "Arial Narrow", sans-serif`;
        const text = `back line ${Math.abs(h).toFixed(0)} m ${h <= 0 ? 'inside own half' : 'into their half'}`;
        // beside the line's last player, on whichever side keeps it on the canvas
        const ex = L.px(end.x, end.y), right = ex + L.r + 4 + ctx.measureText(text).width <= L.w - 4;
        ctx.textAlign = right ? 'left' : 'right';
        ctx.fillText(text, right ? ex + L.r + 4 : ex - L.r - 4, Math.max(14, L.py(end.x, end.y) - L.r));
      }
    }
    if (on('usual')) drawUsual(s, ctx, st, L, fr, team, out, captions);
  }
  const players = fd.players.filter(shown);
  if (on('trails')) {
    const n = Math.round(s.opts.trail * d.fps), BUCKETS = 5, per = Math.ceil(n / BUCKETS);
    const past = [];
    for (let k = n; k >= 0; k--) past.push(positionsAt(s.store, d, fr - k));
    ctx.lineWidth = 2;
    for (const pl of players) {
      ctx.strokeStyle = st.teams[P[pl.j].team];
      for (let b = 0; b < BUCKETS; b++) {             // older parts fainter
        ctx.globalAlpha = 0.08 + 0.42 * (b + 1) / BUCKETS;
        ctx.beginPath();
        let pen = false;
        for (let k = b * per; k <= Math.min(n, (b + 1) * per); k++) {
          const q = past[k] && past[k].get(pl.j);
          if (!q) { pen = false; continue; }             // a cut or a missing frame breaks the trail
          if (pen) ctx.lineTo(L.px(q.x, q.y), L.py(q.x, q.y)); else ctx.moveTo(L.px(q.x, q.y), L.py(q.x, q.y));
          pen = true;
        }
        ctx.stroke();
      }
    }
  }
  if (on('ghost')) {
    const then = positionsAt(s.store, d, fr - Math.round(s.opts.ghost * d.fps));
    if (then) {
      // faint filled discs: hollow rings would look like estimated players (17 Nov, seen in the browser)
      ctx.globalAlpha = 0.28;
      for (const [j, q] of then) {
        if (s.opts.seen_only && !q.seen) continue;
        ctx.fillStyle = st.teams[P[j].team];
        ctx.beginPath(); ctx.arc(L.px(q.x, q.y), L.py(q.x, q.y), L.r * 0.75, 0, 2 * Math.PI); ctx.fill();
      }
    }
  }
  if (on('velocity')) {
    ctx.lineWidth = 2; ctx.globalAlpha = 0.85;
    for (const pl of players) {
      const v = velocityAt(s.store, d, fr, pl.j);
      if (!v || Math.hypot(v[0], v[1]) < 0.5) continue;    // standing: no arrow
      ctx.strokeStyle = ctx.fillStyle = st.teams[P[pl.j].team];
      arrow(ctx, L.px(pl.x, pl.y), L.py(pl.x, pl.y), L.px(pl.x + v[0], pl.y + v[1]), L.py(pl.x + v[0], pl.y + v[1]), 6);
    }
  }
  if (on('halo')) {
    ctx.lineWidth = 1.5;
    for (const pl of players) {
      if (pl.seen) continue;
      const { r, dashed } = haloRadius(pl.unseen);
      if (r * L.k <= L.r) continue;                     // inside the dot: nothing to add
      ctx.strokeStyle = st.teams[P[pl.j].team]; ctx.globalAlpha = 0.4; ctx.setLineDash(dashed ? [4, 4] : []);
      ctx.beginPath(); ctx.arc(L.px(pl.x, pl.y), L.py(pl.x, pl.y), r * L.k, 0, 2 * Math.PI); ctx.stroke();
    }
    ctx.setLineDash([]);
  }
  ctx.restore();
  ctx.save();
  for (const [team, n] of incomplete) {        // home at the bottom left, away at the bottom right
    ctx.fillStyle = st.teams[team]; ctx.globalAlpha = 0.95; ctx.textAlign = team === 0 ? 'left' : 'right';
    ctx.textBaseline = 'top'; ctx.font = `600 12px "${st.font}", "Arial Narrow", sans-serif`;
    ctx.fillText(`${d.teams[team]}: team layers incomplete, ${n} not seen`, team === 0 ? 8 : L.w - 8, L.h - 20);
  }
  captions.forEach(([team, text], i) => {      // what the usual shape shows, one line a team, above those labels
    ctx.fillStyle = st.teams[team]; ctx.globalAlpha = 0.9; ctx.textAlign = 'left'; ctx.textBaseline = 'top';
    ctx.font = `600 12px "${st.font}", "Arial Narrow", sans-serif`;
    ctx.fillText(text, 8, L.h - 36 - 15 * (captions.length - 1 - i));
  });
  ctx.restore();
}

// The typical-shape ghost of one team (round C2): a faint diamond at each role's usual spot for the team's phase (its
// own spots where they repeat between its matches, else the league's for its roles), the role's name under it, and a
// thin dashed line from each player to his role's spot; a caption says which shape it is. Under the dots.
function drawUsual(s, ctx, st, L, fr, team, out, captions) {
  const d = s.data, colour = st.teams[team];
  if (!d.usual) { captions.push([team, `${d.teams[team]}: no usual shape (the source has no roles)`]); return; }
  const g = ghostAt(s.store, d, fr, team);
  if (!g.spots) {
    captions.push([team, `${d.teams[team]}: no usual shape here` + (g.key ? ` (none for ${keyWords(g.key)})`
      : ' (nobody on the ball)')]);
    return;
  }
  ctx.save();
  ctx.strokeStyle = colour; ctx.lineWidth = 1; ctx.globalAlpha = 0.4; ctx.setLineDash([3, 3]);
  for (const pl of out) {
    const sp = g.spots.get(d.players[pl.j].match_role);
    if (!sp) continue;
    ctx.beginPath(); ctx.moveTo(L.px(pl.x, pl.y), L.py(pl.x, pl.y));
    ctx.lineTo(L.px(sp[0] * g.dir, sp[1] * g.dir), L.py(sp[0] * g.dir, sp[1] * g.dir)); ctx.stroke();
  }
  ctx.setLineDash([]);
  const q = L.r * 0.75;
  ctx.font = `600 10px "${st.font}", "Arial Narrow", sans-serif`; ctx.textAlign = 'center'; ctx.textBaseline = 'top';
  for (const [role, sp] of g.spots) {
    const X = L.px(sp[0] * g.dir, sp[1] * g.dir), Y = L.py(sp[0] * g.dir, sp[1] * g.dir);
    ctx.beginPath(); ctx.moveTo(X, Y - q); ctx.lineTo(X + q, Y); ctx.lineTo(X, Y + q); ctx.lineTo(X - q, Y); ctx.closePath();
    ctx.globalAlpha = 0.18; ctx.fillStyle = colour; ctx.fill();
    ctx.globalAlpha = 0.65; ctx.lineWidth = 1.5; ctx.stroke();
    ctx.globalAlpha = 0.75; ctx.fillText(role, X, Y + q + 2);
  }
  ctx.restore();
  // short, so it fits a narrow pitch; the legend line says what "league's" means
  captions.push([team, `${d.teams[team]}: usual spots, ${keyWords(g.key)} (${g.own ? 'their own' : 'league\'s'})`]);
}

// Space control (round B), under the camera patch and every other layer. Voronoi: each player's cell in his colour
// (an estimated player's at half the alpha), white edges. Smooth: the grid as an image scaled over the pitch with
// smoothing; the pitch turns round through the transform. With "seen only" and anyone hidden, a label instead.
function drawSpace(s, el, ctx, st, L, fd, fr) {
  const d = s.data;
  if (!fd.players.length) return;
  const { hidden } = spacePlayers(fd.players, d.players, s.opts.seen_only);
  if (hidden[0] + hidden[1]) {
    ctx.save(); ctx.font = `600 12px "${st.font}", "Arial Narrow", sans-serif`; ctx.textAlign = 'center';
    ctx.textBaseline = 'alphabetic'; ctx.fillStyle = st.muted;
    ctx.fillText(`Space control incomplete: ${hidden[0] + hidden[1]} not seen`, L.w / 2, L.h - 20);
    ctx.restore();
    return;
  }
  // The surface is built once per data frame and setting (spaceKey) and reused by the animation frames in between:
  // positions change 10 times a second, the browser draws up to 60 (Ben, 18 Nov: "it runs a bit laggy").
  const key = spaceKey(d.id, fr, s.opts);
  // (el.space is the mode dropdown: the cache has its own name. Storing it as el.space broke the controls on the next
  // rerun, 18 Nov, browser.)
  if (!el.spaceCache || el.spaceCache.key !== key) el.spaceCache = buildSpace(s, el, st, fr, key);
  const sp = el.spaceCache;
  if (!sp) return;
  ctx.save();
  if (sp.cells) {
    sp.cells.forEach((c, i) => {
      if (c.length < 3) return;
      ctx.beginPath();
      c.forEach(([x, y], k) => (k ? ctx.lineTo(L.px(x, y), L.py(x, y)) : ctx.moveTo(L.px(x, y), L.py(x, y))));
      ctx.closePath();
      ctx.fillStyle = sp.fills[i]; ctx.fill();
      ctx.strokeStyle = 'rgba(255,255,255,0.5)'; ctx.lineWidth = 1; ctx.stroke();
    });
  } else {
    // the grid's rows run from high y down, so in the image's own frame (u, v) = (x, -y): the view's map, y negated
    const off = sp.canvas, M = L.M;
    ctx.transform(M[0], M[1], -M[2], -M[3], M[4], M[5]);
    ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(off, -d.length / 2, -d.width / 2, d.length, d.width);
  }
  ctx.restore();
}

// Facing at the data frame, cached like the space surface (positions change 10 times a second).
function facesAt(s, el, fr) {
  const key = `${s.data.id}|${fr}`;
  if (!el.faceCache || el.faceCache.key !== key) el.faceCache = { key, faces: facingFrame(s.store, s.data, fr) };
  return el.faceCache.faces;
}

// A half-ring on the side each shown player faces, drawn round his dot at the interpolated position: bright where
// measured, faint where estimated (dashes on so small a ring looked like gear teeth: 18 Nov, browser); none where the
// facing isn't known.
function drawFacing(s, el, ctx, st, L, fd, fr) {
  const faces = facesAt(s, el, fr);
  if (!faces) return;
  ctx.save(); ctx.lineWidth = 2.5; ctx.strokeStyle = st.text;
  for (const pl of fd.players) {
    const fc = faces.get(pl.j);
    if (!fc || fc.deg === null || (s.opts.seen_only && !pl.seen)) continue;
    const sa = L.ang(fc.deg * RAD);                   // on screen (y down), through the view's turn and flip
    ctx.globalAlpha = fc.est ? 0.35 : 0.95;
    ctx.beginPath(); ctx.arc(L.px(pl.x, pl.y), L.py(pl.x, pl.y), L.r + 3, sa - Math.PI / 2, sa + Math.PI / 2); ctx.stroke();
  }
  ctx.restore();
}

// The vision field of one player (visionTarget), white over the pitch, under the dots; not drawn for a player
// "seen only" hides. Drawn exactly (Ben, 18 Nov: "improve resolution of vision"; a 1 m grid showed steps): 1° slices
// from the player, each a radial gradient of visionAt, added up ('lighter') on an offscreen canvas so the slices'
// shared edges sum to one (no seams), clipped to the pitch; cached per data frame, player, setting and size.
const VISION_ALPHA = 0.42, VISION_STOPS = 10;
function drawVision(s, el, ctx, st, L, fd, fr) {
  const d = s.data, faces = facesAt(s, el, fr);
  if (!faces || !fd.players.length) return;
  const A = rowAt(s.store, fr, d.first, d.chunk_len), ball = A && A.c.ball[A.i];
  const j = visionTarget(faces, s.selected, ball);
  const fc = j === null ? null : faces.get(j), shown = fd.players.find((p) => p.j === j);
  if (!fc || fc.deg === null || !shown || (s.opts.seen_only && !shown.seen)) return;
  const W_ = Math.round(L.w * L.dpr), H_ = Math.round(L.h * L.dpr);
  // the view (turn, flip, zoom and pan) is in the key: following, it changes with every drawn frame
  const key = `${d.id}|${fr}|${j}|${s.opts.fov}|${W_}x${H_}|${L.M.map((v) => v.toFixed(2)).join(',')}`;
  if (!el.visCache || el.visCache.key !== key) {
    const off = el.visCanvas ??= document.createElement('canvas');
    if (off.width !== W_ || off.height !== H_) { off.width = W_; off.height = H_; }
    const o = off.getContext('2d');
    o.setTransform(1, 0, 0, 1, 0, 0); o.clearRect(0, 0, W_, H_);
    o.setTransform(L.dpr, 0, 0, L.dpr, 0, 0);
    o.save(); pitchPath(o, L, d.length / 2, d.width / 2); o.clip();
    o.globalCompositeOperation = 'lighter';
    const p = visionParams(fc.speed, fc.sigma ?? 0, fc.p80 ?? 0, s.opts.fov);
    const R = Math.max(...[[-1, -1], [-1, 1], [1, -1], [1, 1]].map(([a, b]) =>
      Math.hypot(a * d.length / 2 - fc.x, b * d.width / 2 - fc.y))) + 1;
    const cx = L.px(fc.x, fc.y), cy = L.py(fc.x, fc.y), face = fc.deg * RAD, lim = Math.min(p.lim, Math.PI);
    for (let a0 = -lim; a0 < lim; a0 += RAD) {
      const a1 = Math.min(a0 + RAD, lim), w = visionAt(0, (a0 + a1) / 2, p);
      if (w < 0.002) continue;
      const g = o.createRadialGradient(cx, cy, 0, cx, cy, R * L.k);
      for (let k = 0; k <= VISION_STOPS; k++) {
        g.addColorStop(k / VISION_STOPS,
          `rgba(255,255,255,${(VISION_ALPHA * visionAt(R * k / VISION_STOPS, (a0 + a1) / 2, p)).toFixed(4)})`);
      }
      o.beginPath(); o.moveTo(cx, cy);
      o.lineTo(L.px(fc.x + R * Math.cos(face + a0), fc.y + R * Math.sin(face + a0)), L.py(fc.x + R * Math.cos(face + a0), fc.y + R * Math.sin(face + a0)));
      o.lineTo(L.px(fc.x + R * Math.cos(face + a1), fc.y + R * Math.sin(face + a1)), L.py(fc.x + R * Math.cos(face + a1), fc.y + R * Math.sin(face + a1)));
      o.closePath(); o.fillStyle = g; o.fill();
    }
    o.restore();
    el.visCache = { key, canvas: off };
  }
  ctx.save(); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.drawImage(el.visCache.canvas, 0, 0); ctx.restore();
}

// The skeleton panel right of the pitch: the clicked player's pose at the playhead, looked at from the broadcast side
// by default (pitch x across, as on the pitch), turned by dragging (kept in the player's state: it survives playback
// and reruns). Orthographic, metres, his team's colour; says so when there's no pose at this moment.
// The panel takes about a third of the player's width, 300-420 px (Ben, 18 Nov: "make it wider").
const SKEL_GAP = 8;
export const skelWidth = (hostW) => Math.round(Math.min(420, Math.max(300, hostW * 0.32)));
function drawSkeleton(s, el, st, L) {
  const c = el.skel, d = s.data;
  if (!s.poseStore) return;
  const H = L.h, dpr = L.dpr, SKEL_W = L.skelW;
  if (c.width !== Math.round(SKEL_W * dpr) || c.height !== Math.round(H * dpr)) {
    c.width = Math.round(SKEL_W * dpr); c.height = Math.round(H * dpr); c.style.height = H + 'px';
  }
  const x = c.getContext('2d');
  x.setTransform(dpr, 0, 0, dpr, 0, 0);
  x.fillStyle = st.bg; x.fillRect(0, 0, SKEL_W, H);
  const p = d.players.find((q) => q.id === s.posePlayer);
  const colour = p ? st.teams[p.team] : st.text;
  x.font = `600 13px "${st.font}", "Arial Narrow", sans-serif`; x.textAlign = 'left'; x.textBaseline = 'top';
  x.fillStyle = st.text;
  x.fillText(p ? `${p.number != null ? '#' + p.number + ' ' : ''}${p.name ?? ''}` : '', 10, 8);
  x.fillStyle = st.muted; x.font = `12px "${st.font}", "Arial Narrow", sans-serif`;
  x.fillText(s.poseAuto ? 'Nearest the ball as the half opened · click a player to switch' : 'Body pose · drag to turn',
    10, 26);
  if (s.posePlayer === null) {             // a pose match before any click: say how to get one
    x.textAlign = 'center'; x.fillText('This match has body pose:', SKEL_W / 2, H / 2 - 8);
    x.fillText('click a player to see his', SKEL_W / 2, H / 2 + 8);
    return;
  }
  const pose = poseAt(s.poseStore, d, s.pos);
  if (!pose) {
    x.textAlign = 'center'; x.fillText('No pose at this moment', SKEL_W / 2, H / 2 - 8);
    x.fillText('(only while the camera sees him)', SKEL_W / 2, H / 2 + 8);
    return;
  }
  // pixels a metre: from the panel's height, but no wider than the panel allows (a vertical pitch makes the panel tall,
  // and a figure scaled by height alone ran off its sides, 18 Nov); then he stands in the middle of the panel
  const Sh = (H - 70) / 2.1, S = Math.min(Sh, (SKEL_W - 20) / 1.2);
  const yaw = s.skelYaw ?? 0, tilt = s.skelTilt ?? 0.2, cx = SKEL_W / 2, gy = S < Sh ? Math.round(H / 2 + S * 1.05) : H - 18;
  const cy = Math.cos(yaw), sy = Math.sin(yaw), ct = Math.cos(tilt), stt = Math.sin(tilt);
  const P = (j) => {
    const px = pose[3 * j] * L.f, py = pose[3 * j + 1] * L.f, pz = pose[3 * j + 2];
    const u = px * cy - py * sy, w = px * sy + py * cy;
    return [cx + u * S, gy - (pz * ct + w * stt) * S, Number.isFinite(px + py + pz)];
  };
  x.strokeStyle = st.border; x.lineWidth = 1;
  x.beginPath(); x.ellipse(cx, gy, 0.45 * S, 0.45 * S * stt + 2, 0, 0, 2 * Math.PI); x.stroke();     // the ground
  x.strokeStyle = colour; x.lineWidth = 3; x.lineCap = 'round';
  for (const [a, b] of BONE_IX) {
    const A = P(a), B = P(b);
    if (!A[2] || !B[2]) continue;
    x.beginPath(); x.moveTo(A[0], A[1]); x.lineTo(B[0], B[1]); x.stroke();
  }
  x.fillStyle = st.text;
  for (let j = 0; j < JOINTS.length; j++) {
    const A = P(j);
    if (A[2]) { x.beginPath(); x.arc(A[0], A[1], 2, 0, 2 * Math.PI); x.fill(); }
  }
}

// What decides the space surface: the half, the data frame and the space settings (not the flip: drawing turns it).
export function spaceKey(id, fr, o) {
  return [id, fr, o.space, o.soft, o.project, o.even, o.band].join('|');
}

// Builds the space surface at data frame fr from that frame's positions: Voronoi cells and their fills, or the smooth /
// influence grid painted on an offscreen canvas (one pixel a cell). null when the frame has no positions.
function buildSpace(s, el, st, fr, key) {
  const d = s.data, pos = positionsAt(s.store, d, fr);
  if (!pos || !pos.size) return null;
  const pts = [...pos].map(([j, q]) => ({ j, x: q.x, y: q.y, seen: q.seen, team: d.players[j].team }));
  const vel = (pl) => velocityAt(s.store, d, fr, pl.j) || [0, 0];     // null at a chunk edge: treat as still
  const P = pts.map((pl) => {                  // smooth and Voronoi: optionally 0.5 s ahead at his current velocity
    if (!s.opts.project || s.opts.space === 'influence') return [pl.x, pl.y];
    const v = vel(pl); return [pl.x + 0.5 * v[0], pl.y + 0.5 * v[1]];
  });
  if (s.opts.space === 'voronoi') {
    const cells = voronoiCells(P.map((p) => p[0]), P.map((p) => p[1]), d.length, d.width);
    const fills = pts.map((pl) => {
      const [r, g, b] = spaceRGBA(pl.team === 0 ? 1 : 0, st.teams, st.neutral[0]);
      return `rgba(${r},${g},${b},${pl.seen ? 0.24 : 0.12})`;
    });
    return { key, cells, fills };
  }
  let grid;
  if (s.opts.space === 'smooth') {
    grid = smoothGrid(P.map((p, i) => ({ x: p[0], y: p[1], home: pts[i].team === 0 })), d.length, d.width, s.opts.soft);
  } else {
    const A_ = rowAt(s.store, fr, d.first, d.chunk_len), b = A_ && A_.c.ball[A_.i];
    grid = influenceGrid(pts.map((pl) => {
      const v = vel(pl); return { x: pl.x, y: pl.y, vx: v[0], vy: v[1], home: pl.team === 0 };
    }), b ? [b[0], b[1]] : null, d.length, d.width);
  }
  const { g, nx, ny } = grid;
  const off = el.spaceCanvas ??= document.createElement('canvas');
  if (off.width !== nx || off.height !== ny) { off.width = nx; off.height = ny; el.spaceImg = null; }
  const octx = off.getContext('2d'), img = el.spaceImg ??= octx.createImageData(nx, ny), px = img.data;
  const H = rgbOf(st.teams[0]), A = rgbOf(st.teams[1]), N = rgbOf(st.neutral[s.opts.even === 'black' ? 1 : 0]);
  const a = Math.round(SPACE_ALPHA * 255), bd = s.opts.band;
  for (let i = 0; i < g.length; i++) {       // spaceRGBA inline: colours parsed once, not per cell
    const v = g[i], t = spaceRamp(v, bd), c = v >= 0.5 ? H : A;
    px[4 * i] = N[0] + (c[0] - N[0]) * t; px[4 * i + 1] = N[1] + (c[1] - N[1]) * t;
    px[4 * i + 2] = N[2] + (c[2] - N[2]) * t; px[4 * i + 3] = a;
  }
  octx.putImageData(img, 0, 0);
  return { key, canvas: off };
}

// A line through players in order, dashed where it touches an estimated one.
function polyline(ctx, L, pts, colour, alpha, width) {
  strokeSegments(ctx, L, pts.slice(1).map((b, k) => [pts[k], b]), colour, alpha, width);
}

function strokeSegments(ctx, L, segs, colour, alpha, width) {
  ctx.strokeStyle = colour; ctx.globalAlpha = alpha; ctx.lineWidth = width;
  for (const [a, b] of segs) {
    ctx.setLineDash(a.seen && b.seen ? [] : [6, 4]);
    ctx.beginPath(); ctx.moveTo(L.px(a.x, a.y), L.py(a.x, a.y)); ctx.lineTo(L.px(b.x, b.y), L.py(b.x, b.y)); ctx.stroke();
  }
  ctx.setLineDash([]);
}

function arrow(ctx, x0, y0, x1, y1, hd) {
  const ang = Math.atan2(y1 - y0, x1 - x0);
  ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(x1, y1);
  ctx.lineTo(x1 - hd * Math.cos(ang - 0.45), y1 - hd * Math.sin(ang - 0.45));
  ctx.lineTo(x1 - hd * Math.cos(ang + 0.45), y1 - hd * Math.sin(ang + 0.45)); ctx.closePath(); ctx.fill();
}

// Clock, score and the moment being played, in a box at the top left of the pitch.
function drawScoreboard(s, ctx, st, L, fr) {
  const d = s.data, sc = scoreAt(d.strip.markers, fr);
  const half = { 1: '1st half', 2: '2nd half' }[d.period] ?? 'extra time';
  const m = currentArrow(d.strip.markers, s.active, s.oneoff);
  const lines = [`${d.teams[0]} ${sc[0]}-${sc[1]} ${d.teams[1]}`, `${clockLabel(d.clock0, d.first, d.fps, fr)} · ${half}`];
  // the phase of play (round C2), each team's own, from SkillCorner's phase instances
  const ph = [0, 1].map((t) => PHASE_WORDS(phaseAt(s.store, d, fr, t)));
  if (ph[0] || ph[1]) lines.push(`${d.teams[0]}: ${ph[0] ?? '-'} · ${d.teams[1]}: ${ph[1] ?? '-'}`);
  else if (d.strip.runs[runAt(d.strip.runs, fr)]?.[2] !== NO_TRACKING) lines.push('Phase: none (between phases)');
  if (m && m.label && fr >= leadIn(m.s ?? m.f, s.opts.lead, d.fps, d.first) && fr <= m.f1) lines.push(m.label);
  ctx.save();
  ctx.font = `600 13px "${st.font}", "Arial Narrow", sans-serif`;
  const w = Math.max(...lines.map((t) => ctx.measureText(t).width)) + 16, h = 18 * lines.length + 8;
  ctx.globalAlpha = 0.85; ctx.fillStyle = st.panel; ctx.fillRect(8, 8, w, h);
  ctx.globalAlpha = 1; ctx.strokeStyle = st.border; ctx.lineWidth = 1; ctx.strokeRect(8.5, 8.5, w, h);
  ctx.textAlign = 'left'; ctx.textBaseline = 'top';
  lines.forEach((t, k) => { ctx.fillStyle = k ? st.muted : st.text; ctx.fillText(t, 16, 13 + 18 * k); });
  ctx.restore();
}

function message(ctx, st, L, line1, line2) {
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.fillStyle = st.text; ctx.font = `600 16px "${st.font}", "Arial Narrow", sans-serif`;
  ctx.fillText(line1, L.w / 2, L.h / 2 - 11);
  ctx.fillStyle = st.muted; ctx.font = `14px "${st.font}", "Arial Narrow", sans-serif`;
  ctx.fillText(line2, L.w / 2, L.h / 2 + 11);
}

// The event last jumped to, from its lead-in until its arrow's end frame (faint until it happens): a carry leg `c`
// first, solid (as carries are in the reports), from the possession's start, then the pass or shot `a`, dashed, from
// the release. A possession that carried into the box and then passed shows both (17 Nov: Ben saw only the pass).
function drawArrow(s, ctx, st, L, fr) {
  const d = s.data, m = currentArrow(d.strip.markers, s.active, s.oneoff);
  // drawn from the lead-in before the action starts (`s`; strip markers start at their frame) to its end frame
  if (!m || !(m.a || m.c) || fr < leadIn(m.s ?? m.f, s.opts.lead, d.fps, d.first) || fr > m.f1) return;
  const colour = st.teams[m.team], hd = 9;
  const leg = (v, dashed, on) => {
    const [x0, y0, x1, y1] = [L.px(v[0], v[1]), L.py(v[0], v[1]), L.px(v[2], v[3]), L.py(v[2], v[3])], ang = Math.atan2(y1 - y0, x1 - x0);
    ctx.globalAlpha = on ? 0.95 : 0.45;
    ctx.lineWidth = 2.5; ctx.setLineDash(dashed ? [7, 5] : []);
    ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke(); ctx.setLineDash([]);
    ctx.beginPath(); ctx.moveTo(x1, y1);
    ctx.lineTo(x1 - hd * Math.cos(ang - 0.45), y1 - hd * Math.sin(ang - 0.45));
    ctx.lineTo(x1 - hd * Math.cos(ang + 0.45), y1 - hd * Math.sin(ang + 0.45)); ctx.closePath(); ctx.fill();
  };
  ctx.save();
  ctx.strokeStyle = colour; ctx.fillStyle = colour;
  if (m.c) leg(m.c, false, fr >= (m.s ?? m.f));
  if (m.a) leg(m.a, true, fr >= m.f);
  ctx.restore();
}

function drawStrip(s, el) {
  const d = s.data, st = d.style, c = el.sctx, L = el.layout, w = L.stripW;     // the whole player's width
  c.setTransform(L.dpr, 0, 0, L.dpr, 0, 0);
  c.fillStyle = st.bg; c.fillRect(0, 0, w, STRIP_H);
  const SL = stripLayout(d.strip.halves, w, HALF_GAP), X = SL.x;
  const y0 = MARK_ROW + 2, bh = STRIP_H - y0 - 4;
  const dim = (f) => (f < d.first || f > d.last ? 0.4 : 1);   // the other half is dimmed: a click there switches to it
  for (const [f0, f1, kind] of d.strip.runs) {
    const x = X(f0), ww = Math.max(1, X(f1 + 1) - x), a = dim(f0);
    if (kind === 0 || kind === 1) { c.globalAlpha = 0.55 * a; c.fillStyle = st.teams[kind]; c.fillRect(x, y0, ww, bh); }
    else if (kind === NO_TRACKING) { c.globalAlpha = 0.5 * a; c.fillStyle = st.muted; c.fillRect(x, y0 + bh / 3, ww, bh / 3); }
    else { c.globalAlpha = 0.25 * a; c.fillStyle = st.border; c.fillRect(x, y0, ww, bh); }
  }
  c.fillStyle = st.accent; c.globalAlpha = 0.6;          // the chunks in the browser: a thin line under the band
  for (const ch of s.store.values()) c.fillRect(X(ch.f0), STRIP_H - 2, Math.max(1, X(ch.f0 + ch.n) - X(ch.f0)), 2);
  c.globalAlpha = 1;
  c.textAlign = 'center'; c.textBaseline = 'middle';
  d.strip.markers.forEach((m, i) => {
    if (!s.opts.types.includes(m.t)) return;
    const x = X(m.f);
    if (m.t === 'goal') { c.globalAlpha = dim(m.f); c.font = '12px sans-serif'; c.fillText('⚽', x, MARK_ROW / 2 + 1); return; }
    if (m.t === 'finder') {                  // the finder's list: an accent dot on top of the marker row
      c.globalAlpha = (i === s.active ? 1 : 0.85) * dim(m.f); c.fillStyle = st.accent;
      c.beginPath(); c.arc(x, 3.5, i === s.active ? 3.5 : 2.5, 0, 2 * Math.PI); c.fill(); return;
    }
    c.fillStyle = st.teams[m.team]; c.globalAlpha = (i === s.active ? 1 : 0.8) * dim(m.f);
    const h = m.t === 'shot' ? MARK_ROW - 2 : m.t === 'line_break' ? 8 : 5, wd = m.t === 'shot' ? 3 : 2;
    c.fillRect(x - wd / 2, MARK_ROW - h, wd, h);
  });
  c.globalAlpha = 1;
  c.fillStyle = st.text; c.fillRect(X(s.pos) - 1, 0, 2, STRIP_H);      // playhead
}

function stripMarker(s, el, e) {
  const d = s.data, r = el.strip.getBoundingClientRect();
  if (e.clientY - r.top > MARK_ROW + 3) return -1;
  const x = e.clientX - r.left, SL = stripLayout(d.strip.halves, r.width, HALF_GAP);
  let best = -1, bestD = 6;
  d.strip.markers.forEach((m, i) => {
    if (!s.opts.types.includes(m.t)) return;
    const dd = Math.abs(SL.x(m.f) - x);
    if (dd <= bestD) { bestD = dd; best = i; }
  });
  return best;
}

function stripHover(s, el) {
  if (!el.stripMouse) { hideHover(); return; }
  const d = s.data, i = stripMarker(s, el, el.stripMouse), r = el.strip.getBoundingClientRect();
  const SL = stripLayout(d.strip.halves, r.width, HALF_GAP);
  if (i < 0) {
    const f = SL.frame(el.stripMouse.clientX - r.left);
    const h = d.strip.halves.find((x) => f >= x.first && f <= x.last) ?? d.strip.halves[0];
    const other = f < d.first || f > d.last;
    showBox(s, [clockLabel(h.clock0, h.first, d.fps, f), other ? 'click to go to this half' : 'click or drag to go there'],
      d.style.border, el.stripMouse.clientX, r.top, r, true);
    return;
  }
  const m = d.strip.markers[i];
  showBox(s, [`<b>${m.t === 'finder' ? 'Finder list: ' : ''}${esc(m.label)}</b>`,
    `click to jump to ${s.opts.lead} s before it`], d.style.teams[m.team],
    r.left + SL.x(m.f), r.top, r, true);
}

// A rectangle of the pitch (tracking frame, x0..x1 by y0..y1) as a path through the view.
function rectPath(ctx, L, x0, y0, x1, y1) {
  ctx.beginPath();
  [[x0, y0], [x1, y0], [x1, y1], [x0, y1]].forEach(([x, y], i) => (i ? ctx.lineTo(L.px(x, y), L.py(x, y))
    : ctx.moveTo(L.px(x, y), L.py(x, y))));
  ctx.closePath();
}
function pitchPath(ctx, L, hl, hw) { rectPath(ctx, L, -hl, -hw, hl, hw); }

function drawPitch(ctx, d, L) {
  const st = d.style, hl = d.length / 2, hw = d.width / 2;
  const rect = (x0, y0, x1, y1) => { rectPath(ctx, L, x0, y0, x1, y1); ctx.stroke(); };
  ctx.fillStyle = st.grass; pitchPath(ctx, L, hl, hw); ctx.fill();
  ctx.strokeStyle = st.line; ctx.lineWidth = 1.4;
  rect(-hl, -hw, hl, hw);
  ctx.beginPath(); ctx.moveTo(L.px(0, hw), L.py(0, hw)); ctx.lineTo(L.px(0, -hw), L.py(0, -hw)); ctx.stroke();
  ctx.beginPath(); ctx.arc(L.px(0, 0), L.py(0, 0), 9.15 * L.k, 0, 2 * Math.PI); ctx.stroke();
  for (const sgn of [-1, 1]) {
    const g = sgn * hl;
    rect(g, -20.16, g - sgn * 16.5, 20.16);
    rect(g, -9.16, g - sgn * 5.5, 9.16);
    rect(g, -3.66, g + sgn * 1.5, 3.66);
    ctx.beginPath(); ctx.arc(L.px(g - sgn * 11, 0), L.py(g - sgn * 11, 0), 1.5, 0, 2 * Math.PI);
    ctx.fillStyle = st.line; ctx.fill();
  }
  ctx.beginPath(); ctx.arc(L.px(0, 0), L.py(0, 0), 1.5, 0, 2 * Math.PI); ctx.fill();
}

// -- hover ----------------------------------------------------------------------------------------------------------

function hover(s, el) {
  const under = el.mouse ? hitTest(s, el, el.mouse) : null;
  el.canvas.classList.toggle('over', !!(under && under.player));
  if (!under && el.stripMouse) return;                 // the strip's own box
  const hit = under || pinned(s, el);
  if (!hit) { hideHover(); return; }
  const st = s.data.style;
  if (hit.ball) {
    const z = hit.z;
    showBox(s, ['<b>Ball</b>', z === null ? 'height not tracked' : z < 0.3 ? 'on the ground' : `${z.toFixed(1)} m up`,
      hit.seen === 0 ? 'estimated: out of the camera’s view' : 'seen'], st.border, hit.cx, hit.cy, hit.rect);
    return;
  }
  const p = hit.player, pl = hit.pl;
  const name = (p.number !== null && p.number !== undefined ? `#${p.number} ` : '') + (p.name || p.id);
  const lines = [`<b>${esc(name)}</b>`];
  const mv = moveAt(p.moves, s.pos);              // his role at this moment, where it moved off his match role
  if (mv) {
    lines.push(esc(`${mv[1]} since ${Math.floor(mv[2])}'` + (p.match_role ? `; ${p.match_role} over the match` : '')));
    if (p.role) lines.push(esc(`SkillCorner: ${p.role}`));
  } else if (p.match_role && p.role) lines.push(esc(`${p.match_role} in this match (SkillCorner: ${p.role})`));
  else if (p.match_role || p.role) lines.push(esc(p.match_role || p.role));
  if (s.opts.layers.includes('usual') && s.data.usual && !p.gk) {     // how far he is from his usual spot
    const g = ghostAt(s.store, s.data, frameAt(s.pos), p.team), sp = g.spots && g.spots.get(p.match_role);
    if (sp) {
      const dd = departures([pl.x], [pl.y], [p.match_role], g.spots, g.dir)[0];
      lines.push(esc(`${dd.toFixed(1)} m from his usual ${p.match_role} spot (${keyWords(g.key)})`));
    } else if (g.spots) lines.push(esc(`no usual spot for his role${p.match_role ? ` (${p.match_role})` : ''}`));
  }
  if (pl.speed !== null) lines.push(`${(pl.speed * 3.6).toFixed(1)} km/h`);
  lines.push(pl.seen ? 'seen' : pl.unseen === null ? 'estimated, time unseen not known'
    : `estimated, unseen for ${pl.unseen.toFixed(1)} s`);
  showBox(s, lines, st.teams[p.team], hit.cx, hit.cy, hit.rect);
}

// A player's role at frame f where his role over match time has left his match role: [first frame, role, minute],
// or null (no move, or back to his match role).
export function moveAt(moves, f) {
  let at = null;
  for (const m of moves || []) { if (m[0] <= f) at = m; else break; }
  return at && at[1] ? at : null;
}

// The selected player's box, kept on him while he's drawn and his dot is in view; null otherwise.
function pinned(s, el) {
  const L = el.layout;
  if (!L || s.selected === null || s.selected === undefined) return null;
  const fd = frameData(s.store, s.pos, s.data);
  const pl = fd && fd.players.find((q) => q.j === s.selected);
  if (!pl || (s.opts.seen_only && !pl.seen)) return null;
  const rect = el.canvas.getBoundingClientRect(), x = L.px(pl.x, pl.y), y = L.py(pl.x, pl.y);
  const cx = rect.left + x, cy = rect.top + y;
  if (x < 0 || y < 0 || x > rect.width || y > rect.height || cy < 0 || cy > (window.innerHeight || 0)
      || cx < 0 || cx > (window.innerWidth || 0)) return null;
  return { player: s.data.players[pl.j], pl, cx, cy, rect };
}

function hitTest(s, el, e) {
  const L = el.layout; if (!L) return null;
  const d = s.data, fd = frameData(s.store, s.pos, d);
  if (!fd) return null;
  const rect = el.canvas.getBoundingClientRect();
  const mx = e.clientX - rect.left, my = e.clientY - rect.top;
  let best = null, bestD = (L.r + 3) ** 2;
  fd.players.forEach((pl) => {
    const dd = (L.px(pl.x, pl.y) - mx) ** 2 + (L.py(pl.x, pl.y) - my) ** 2;
    if (dd <= bestD) {
      bestD = dd; best = { player: d.players[pl.j], pl, cx: rect.left + L.px(pl.x, pl.y), cy: rect.top + L.py(pl.x, pl.y), rect };
    }
  });
  const b = fd.ball;
  if (!best && b) {
    const dd = (L.px(b[0], b[1]) - mx) ** 2 + (L.py(b[0], b[1]) - my) ** 2;
    if (dd <= 64) best = { ball: true, z: b[2], seen: b[3], cx: rect.left + L.px(b[0], b[1]), cy: rect.top + L.py(b[0], b[1]), rect };
  }
  return best;
}

function hoverBox() {
  let box = document.getElementById(HOVER_ID);
  if (!box) {
    box = document.createElement('div'); box.id = HOVER_ID;
    box.style.cssText = 'position:fixed;z-index:100000;pointer-events:none;display:none;padding:6px 9px;' +
      'border-radius:4px;font-size:14px;line-height:1.35;white-space:nowrap;';
    document.body.appendChild(box);
  }
  return box;
}

function hideHover() { const b = document.getElementById(HOVER_ID); if (b) b.style.display = 'none'; }

// Same placement as the reports' hover boxes (theme.HOVER_JS): a corner at the point, the box opening away from the
// chart's centre, kept inside the window. `above` opens it upwards (the strip sits under the pitch).
function showBox(s, lines, border, px, py, rect, above) {
  const st = s.data.style, box = hoverBox();
  box.innerHTML = lines.join('<br>');
  box.style.background = st.panel; box.style.color = st.text; box.style.border = `1px solid ${border}`;
  box.style.fontFamily = `"${st.font}", "Arial Narrow", sans-serif`;
  box.style.display = 'block';
  const GAP = 10, PAD = 6, bw = box.offsetWidth, bh = box.offsetHeight;
  const cx = rect.left + rect.width / 2, cy = rect.top + rect.height / 2;
  let left = px >= cx ? px + GAP : px - GAP - bw;
  let top = above ? py - GAP - bh : (py >= cy ? py + GAP : py - GAP - bh);
  left = Math.min(Math.max(left, PAD), window.innerWidth - PAD - bw);
  top = Math.min(Math.max(top, PAD), window.innerHeight - PAD - bh);
  box.style.left = left + 'px'; box.style.top = top + 'px';
}

function esc(t) {
  return String(t).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

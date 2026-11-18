"""Geometry of one frame, for the overlays Playback draws (PLAN.md phase 3) and the takeaways under it.

The player (`pitchside/player/player.js`) draws the same measures in the browser with the same algorithms; its exported
functions are run under node against these on real frames (`tests/test_geometry.py`), so the two can't drift. Phase
4b's clips will draw from this side.

Coordinates are the tracking frame (fixed ends, metres from the centre spot). `d` is the team's attacking direction
that half (+1 towards +x, -1 towards -x): a team's measures are read in its attacking frame (x * d), so "deep" means
near its own goal and heights are metres from halfway (negative in its own half), as the Formations strips give them.
"""
from __future__ import annotations

import numpy as np

BACK_LINE_N = 4                      # "four deepest outfielders": the back line when it isn't read from roles


def hull(x, y) -> list[int]:
    """Indexes of the convex hull's corners, anticlockwise, from the lowest-x (then lowest-y) point (Andrew's monotone
    chain; points on an edge are left out). Empty for fewer than three points or when all lie on one line."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) < 3:
        return []
    order = sorted(range(len(x)), key=lambda i: (x[i], y[i]))

    def cross(o, a, b):
        return (x[a] - x[o]) * (y[b] - y[o]) - (y[a] - y[o]) * (x[b] - x[o])

    lower, upper = [], []
    for i in order:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], i) <= 0:
            lower.pop()
        lower.append(i)
    for i in reversed(order):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], i) <= 0:
            upper.pop()
        upper.append(i)
    h = lower[:-1] + upper[:-1]
    return h if len(h) >= 3 else []


def area(x, y) -> float:
    """Signed area of a polygon (shoelace): positive when its corners run anticlockwise."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def back_line(x, y, d: int, lines=None, how: str = "deepest") -> tuple[list[int], float | None]:
    """A team's back line from its outfield players at one frame: (indexes, height). `how`: "deepest", the
    BACK_LINE_N players nearest their own goal; "roles", the players in line 1 of the team's shape (`lines`, from
    `formation_detect.player_lines`). Height: their mean x in the attacking frame. ([], None) when there are fewer
    than BACK_LINE_N outfielders, or no one is in line 1."""
    ax = np.asarray(x, float) * d
    if how == "deepest":
        if len(ax) < BACK_LINE_N:
            return [], None
        idx = sorted(np.argsort(ax, kind="stable")[:BACK_LINE_N].tolist())
    elif how == "roles":
        idx = [i for i, ln in enumerate(lines if lines is not None else []) if ln == 1]
    else:
        raise ValueError(f"back line '{how}': use 'deepest' or 'roles'")
    if not idx:
        return [], None
    return idx, float(ax[idx].mean())


def block(x, y, d: int) -> tuple[float | None, float | None]:
    """Length (deepest to highest, attacking frame) and width of a team's outfield block; (None, None) under two."""
    ax, y = np.asarray(x, float) * d, np.asarray(y, float)
    if len(ax) < 2:
        return None, None
    return float(ax.max() - ax.min()), float(y.max() - y.min())


# -- space control (PLAN.md phase 3, round B). Three modes, none with anything fitted on this data:
# - "smooth" (default): each team's nearest-player distance, home share dA^4 / (dH^4 + dA^4) on a 0.5 m grid: as
#   granular as a Voronoi near the players, softening with distance (Ben, 18 Nov: "as granular as it was before, just
#   with better smoothing", against Ben Griffis' frames);
# - "influence": Fernández & Bornn 2018's ("Wide Open Spaces") player influence model, with the parameters and
#   formulas of databallpy's `features/pitch_control.py` (MIT, Alexander Oonk et al.): rounded zones (Ben kept it as
#   an option);
# - "voronoi": each spot to its nearest player (Taki & Hasegawa's dominant region).
# player.js draws the same with the same arithmetic.
SPACE_MODES = ("smooth", "influence", "voronoi")
SMOOTH_POWER = 2                               # dA^k / (dH^k + dA^k): Ben's default, "smoothing most" (18 Nov)
SMOOTH_POWERS = (2, 3, 4, 6, 8)                # the player's smoothing setting (Ben, 18 Nov): 2 softest, 8 sharpest
SMOOTH_STEP = 0.5                              # m: the smooth grid (1.2 ms a frame in node; 0.25 m took 4.4 ms)
INFLUENCE_MIN_R, INFLUENCE_MAX_R = 4.0, 10.0   # a player's influence radius, m (databallpy)
INFLUENCE_BALL_CUBE = 972.0                    # R = min(4 + d^3 / 972, 10), d = distance to the ball
INFLUENCE_MAX_SPEED = 13.0                     # m/s: the speed ratio's cap


def _clip(poly: list, mx: float, my: float, nx: float, ny: float) -> list:
    """Sutherland-Hodgman: the part of a convex polygon where (p - m) . n <= 0."""
    out = []
    for k in range(len(poly)):
        px, py = poly[k]
        qx, qy = poly[(k + 1) % len(poly)]
        fp = (px - mx) * nx + (py - my) * ny
        fq = (qx - mx) * nx + (qy - my) * ny
        if fp <= 0:
            out.append((px, py))
        if (fp <= 0) != (fq <= 0):
            t = fp / (fp - fq)
            out.append((px + t * (qx - px), py + t * (qy - py)))
    return out


def _pitch(length: float, width: float) -> list:
    return [(-length / 2, -width / 2), (length / 2, -width / 2), (length / 2, width / 2), (-length / 2, width / 2)]


def voronoi_cells(x, y, length: float, width: float) -> list[np.ndarray]:
    """Each player's Voronoi cell on the pitch: the pitch rectangle clipped by the bisector with every other player
    (anticlockwise corners, an (n, 2) array; empty when nothing is left, e.g. a player off the pitch behind another).
    O(n^2) clips, fine for 22 players. Two players on the same spot share their cell (skipped bisector)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    cells = []
    for i in range(len(x)):
        poly = _pitch(length, width)
        for j in range(len(x)):
            if j == i:
                continue
            nx, ny = x[j] - x[i], y[j] - y[i]
            if nx == 0 and ny == 0:
                continue
            poly = _clip(poly, (x[i] + x[j]) / 2, (y[i] + y[j]) / 2, nx, ny)
            if not poly:
                break
        cells.append(np.array(poly, float).reshape(-1, 2))
    return cells


def grid_centres(length: float, width: float, step: float = 1.0) -> tuple[np.ndarray, np.ndarray, int, int]:
    """The smooth layer's grid: column centres left to right and row centres top (high y) to bottom, in cells of about
    `step` metres that tile the pitch exactly; and the counts."""
    # floor(v + 0.5), not round(): Python rounds halves to even, player.js's Math.round up; 104.5 m must agree
    nx, ny = max(1, int(np.floor(length / step + 0.5))), max(1, int(np.floor(width / step + 0.5)))
    xs = -length / 2 + (np.arange(nx) + 0.5) * (length / nx)
    ys = width / 2 - (np.arange(ny) + 0.5) * (width / ny)
    return xs, ys, nx, ny


def influence_radius(d_ball) -> float:
    """A player's influence radius in metres from his distance to the ball (databallpy): 4 m at the ball, growing with
    its cube to 10 m from about 22 m away; the maximum when the ball's whereabouts are unknown."""
    if d_ball is None or not np.isfinite(d_ball):
        return INFLUENCE_MAX_R
    return min(INFLUENCE_MIN_R + d_ball ** 3 / INFLUENCE_BALL_CUBE, INFLUENCE_MAX_R)


def influence_shape(x, y, vx, vy, d_ball) -> tuple[float, float, float, float, float]:
    """The centre and covariance of one player's influence (Fernández & Bornn 2018, appendix formulas 20-21, as
    databallpy computes them): centre 0.5 s ahead at his velocity; axes R(1 + r) along his run and max(R(1 - r), 0.001)
    across it, r = (speed capped at 13 m/s)^2 / 13^2. Returns (mx, my, var_x, var_y, cov_xy). The same arithmetic in
    player.js, step by step."""
    R = influence_radius(d_ball)
    sp = min(float(np.hypot(vx, vy)), INFLUENCE_MAX_SPEED)
    ra = sp * sp / (INFLUENCE_MAX_SPEED * INFLUENCE_MAX_SPEED)
    s1, s2 = R + R * ra, max(R - R * ra, 0.001)
    an = np.arctan2(vy, vx)
    c, s = np.cos(an), np.sin(an)
    a, b = s1 * s1, s2 * s2
    return x + 0.5 * vx, y + 0.5 * vy, c * c * a + s * s * b, s * s * a + c * c * b, c * s * (a - b)


def player_influence(x, y, vx, vy, d_ball, xs, ys) -> np.ndarray:
    """One player's influence over the grid (rows `ys`, columns `xs`): the bivariate normal of `influence_shape`,
    scaled so its largest value on the grid is 1 (databallpy's normalisation)."""
    mx, my, vxx, vyy, cv = influence_shape(x, y, vx, vy, d_ball)
    det = vxx * vyy - cv * cv
    dx, dy = xs[None, :] - mx, ys[:, None] - my
    e = -0.5 * (dx * (vyy * dx - cv * dy) + dy * (vxx * dy - cv * dx)) / det
    return np.exp(e - e.max())


def influence_grid(x, y, vx, vy, home, ball, length: float, width: float, step: float = 1.0) -> np.ndarray:
    """The home team's share of each grid cell (rows top to bottom, as `grid_centres`): sigmoid(home influence - away
    influence), each team's the sum of its players'. `home`: a boolean per player; `ball`: (x, y) or None."""
    xs, ys, _, _ = grid_centres(length, width, step)
    x, y, vx, vy = (np.asarray(v, float) for v in (x, y, vx, vy))
    H, A = np.zeros((len(ys), len(xs))), np.zeros((len(ys), len(xs)))
    for i in range(len(x)):
        d = None if ball is None else float(np.hypot(x[i] - ball[0], y[i] - ball[1]))
        inf = player_influence(x[i], y[i], vx[i], vy[i], d, xs, ys)
        if home[i]:
            H += inf
        else:
            A += inf
    return 1 / (1 + np.exp(-(H - A)))


def pow_half(q, k):
    """q^(k/2) for squared distances q: multiplies for the offered k, as player.js's powHalf (same branches, so the two
    stay equal)."""
    if k == 2:
        return q
    if k == 4:
        return q * q
    if k == 6:
        return q * q * q
    if k == 8:
        q2 = q * q
        return q2 * q2
    if k == 3:
        return q * np.sqrt(q)
    return np.power(q, k / 2)


def smooth_grid(x, y, home, length: float, width: float, step: float = SMOOTH_STEP,
                power: float = SMOOTH_POWER) -> np.ndarray:
    """The home team's share of each grid cell (rows top to bottom, as `grid_centres`): with dH, dA each team's
    nearest-player distance, dA^k / (dH^k + dA^k) for k = `power`, i.e. the logistic of k ln(dA / dH): 0.5 on the
    bisector, sharp near the players and softer the further both are; a smaller k is softer. Squared distances to the
    power k/2 (no sqrt), as player.js. A team with no one present controls nothing; a cell on top of both nearest
    players is even."""
    xs, ys, nx, ny = grid_centres(length, width, step)
    x, y, home = np.asarray(x, float), np.asarray(y, float), np.asarray(home, bool)
    if not home.any() or home.all():
        return np.full((ny, nx), 1.0 if home.any() else 0.0)
    X, Y = xs[None, None, :], ys[None, :, None]

    def near2(px, py):
        dx, dy = px[:, None, None] - X, py[:, None, None] - Y
        return (dx * dx + dy * dy).min(axis=0)

    a, b = near2(x[home], y[home]), near2(x[~home], y[~home])
    a2, b2 = pow_half(a, power), pow_half(b, power)
    s = a2 + b2
    return np.where(s > 0, b2 / np.where(s > 0, s, 1), 0.5)


def space_shares(x, y, home, length: float, width: float, home_dir: int, mode: str = "smooth", vx=None, vy=None,
                 ball=None, power: float = SMOOTH_POWER) -> dict:
    """Each team's share of the pitch and of the half it attacks, as the space control layer draws it:
    {"pitch": [home, away], "attack_half": [home, away]}. `home`: a boolean per player; `home_dir`: +1 when home
    attacks towards +x; `vx`, `vy`, `ball` for the influence model; `power` the smooth mode's k."""
    if mode not in SPACE_MODES:
        raise ValueError(f"space control '{mode}': use one of {SPACE_MODES}")
    x, y, home = np.asarray(x, float), np.asarray(y, float), np.asarray(home, bool)
    half = length * width / 2
    if mode == "voronoi":
        cells = voronoi_cells(x, y, length, width)

        def owned(team, d=None):
            tot = 0.0
            for c, h in zip(cells, home):
                if h != (team == 0):
                    continue
                poly = [tuple(p) for p in c]
                if d is not None and poly:      # the half where x * d >= 0
                    poly = _clip(poly, 0.0, 0.0, -d, 0.0)
                if len(poly) >= 3:
                    a = np.array(poly)
                    tot += abs(area(a[:, 0], a[:, 1]))
            return tot

        return {"pitch": [owned(0) / (2 * half), owned(1) / (2 * half)],
                "attack_half": [owned(0, home_dir) / half, owned(1, -home_dir) / half]}
    step = SMOOTH_STEP if mode == "smooth" else 1.0
    g = (smooth_grid(x, y, home, length, width, power=power) if mode == "smooth"
         else influence_grid(x, y, vx, vy, home, ball, length, width))
    xs, _, nx, ny = grid_centres(length, width, step)
    cw = length / nx

    def frac(d):                                # each column's fraction lying in the half where x * d >= 0
        return np.clip(d * xs / cw + 0.5, 0, 1)

    wh, wa = frac(home_dir), frac(-home_dir)
    return {"pitch": [float(g.mean()), float(1 - g.mean())],
            "attack_half": [float((g * wh).sum() / (ny * wh.sum())), float(((1 - g) * wa).sum() / (ny * wa.sum()))]}


# -- typical-shape ghost (round C): which usual shape a frame shows, and how far each player is from his usual spot.
# The player's `ghostKey` and `departures` are the same rules (tests/test_geometry.py runs both on real frames).
GHOST_ZONES = 6                                    # positions.N_ZONES: the ball's sixths, read as thirds (ZONE3)
GHOST_THIRDS = ("own third", "own third", "middle third", "middle third", "final third", "final third")
GHOST_PHASES = {"build_up": "Build-up", "create": "Create", "finish": "Finish", "high_block": "High block",
                "medium_block": "Medium block", "low_block": "Low block"}     # formation_detect.PHASE_KEY


def ghost_key(phase, in_poss, ball_x, length: float) -> str | None:
    """The context key of a team's usual shape at one frame, as `formation_detect._keyed` files its frames: the
    team's own SkillCorner phase where it's one of the six main ones; else, with possession known, the ball's third
    in the team's attacking frame (`ball_x` already multiplied by its direction; None when unknown), or in/out of
    possession alone; None when nobody has the ball (nothing to key it by)."""
    if phase in GHOST_PHASES:
        return GHOST_PHASES[phase]
    if in_poss is None:
        return None
    if ball_x is not None:
        z = min(GHOST_ZONES - 1, max(0, int(np.floor((ball_x / length + 0.5) * GHOST_ZONES))))
        return ("In: ball in " if in_poss else "Out: ball in ") + GHOST_THIRDS[z]
    return "In possession" if in_poss else "Out of possession"


def departures(x, y, roles, spots: dict, d: int) -> list[float | None]:
    """Each player's distance (m) from his role's usual spot: `spots` role -> (x, y) in the attacking frame (None
    coordinates or a missing role: None); positions in the tracking frame, `d` the team's attacking direction."""
    out = []
    for px, py, r in zip(x, y, roles):
        s = spots.get(r)
        if s is None or s[0] is None or s[1] is None:
            out.append(None)
            continue
        out.append(float(np.hypot(px - s[0] * d, py - s[1] * d)))
    return out

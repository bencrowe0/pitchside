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


# -- space control (PLAN.md phase 3, round B): a visual aid from nearest-player distances, nothing fitted on data.
# Voronoi after Taki & Hasegawa's dominant region and Fernández & Bornn 2018; the smooth layer is a simplification in
# the spirit of Spearman 2018's pitch control, not that model. player.js draws the same with the same arithmetic.
SPACE_MODES = ("voronoi", "smooth")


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


def control_grid(hx, hy, ax, ay, length: float, width: float, scale: float, step: float = 1.0) -> np.ndarray:
    """The home team's share of each grid cell (rows top to bottom, as `grid_centres`): the logistic of the gap between
    the away and home nearest-player distances over `scale` metres, 0.5 where they're equally near. A team with no one
    present controls nothing."""
    xs, ys, nx, ny = grid_centres(length, width, step)
    hx, hy, ax, ay = (np.asarray(v, float) for v in (hx, hy, ax, ay))
    if not len(hx) or not len(ax):
        return np.full((ny, nx), 0.0 if not len(hx) else 1.0)
    X, Y = xs[None, None, :], ys[None, :, None]

    def near(px, py):                          # squared distances, one sqrt per team per cell (as player.js)
        dx, dy = px[:, None, None] - X, py[:, None, None] - Y
        return np.sqrt((dx * dx + dy * dy).min(axis=0))

    return 1 / (1 + np.exp((near(hx, hy) - near(ax, ay)) / scale))


def space_shares(hx, hy, ax, ay, length: float, width: float, home_dir: int, mode: str = "voronoi",
                 scale: float = 2.0) -> dict:
    """Each team's share of the pitch and of the half it attacks, as the space control layer draws it:
    {"pitch": [home, away], "attack_half": [home, away]}. `home_dir`: +1 when home attacks towards +x."""
    if mode not in SPACE_MODES:
        raise ValueError(f"space control '{mode}': use one of {SPACE_MODES}")
    half = length * width / 2
    if mode == "voronoi":
        cells = voronoi_cells(np.r_[hx, ax], np.r_[hy, ay], length, width)
        n_home = len(np.asarray(hx))

        def owned(team, d=None):
            cs = cells[:n_home] if team == 0 else cells[n_home:]
            tot = 0.0
            for c in cs:
                poly = [tuple(p) for p in c]
                if d is not None and poly:      # the half where x * d >= 0
                    poly = _clip(poly, 0.0, 0.0, -d, 0.0)
                if len(poly) >= 3:
                    a = np.array(poly)
                    tot += abs(area(a[:, 0], a[:, 1]))
            return tot

        return {"pitch": [owned(0) / (2 * half), owned(1) / (2 * half)],
                "attack_half": [owned(0, home_dir) / half, owned(1, -home_dir) / half]}
    g = control_grid(hx, hy, ax, ay, length, width, scale)
    xs, _, nx, ny = grid_centres(length, width)
    cw = length / nx

    def frac(d):                                # each column's fraction lying in the half where x * d >= 0
        return np.clip(d * xs / cw + 0.5, 0, 1)

    wh, wa = frac(home_dir), frac(-home_dir)
    return {"pitch": [float(g.mean()), float(1 - g.mean())],
            "attack_half": [float((g * wh).sum() / (ny * wh.sum())), float(((1 - g) * wa).sum() / (ny * wa.sum()))]}

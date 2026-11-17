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

"""Scatter labels that never overlap, and axis ranges that ignore wide intervals.

Plotly doesn't move text labels apart, so names on a busy scatter pile on top of each other (Ben, 16 Nov). `place`
works in approximate screen pixels: in priority order, each label tries above, below, right and left of its point and
is kept only where it overlaps no kept label and no other point; the rest are left to hover. `axis_range` sets an
axis from the points alone: with plotly's autorange a 90% interval as wide as the league (possession %, for one)
stretched the axis and squeezed every team into the middle.
"""
from __future__ import annotations

import numpy as np

CHAR_W = 0.56          # average character width as a share of the font size (condensed type)
POSITIONS = ("top center", "bottom center", "middle right", "middle left")
DIAGONALS = ("top right", "top left", "bottom right", "bottom left")   # clear of a point's own whiskers


def axis_range(values, pad: float = 0.08, extra=None, stretch: float = 0.3) -> list[float] | None:
    """The points' range plus `pad`. `extra` (interval ends of the chosen players) may stretch it by up to `stretch`
    of the span on each side, so more of an interval shows without squeezing the points (Ben, 16 Nov)."""
    v = np.asarray([x for x in values if x is not None], dtype=float)
    v = v[np.isfinite(v)]
    if not len(v):
        return None
    lo, hi = float(v.min()), float(v.max())
    span = hi - lo or abs(hi) or 1.0
    a, b = lo - pad * span, hi + pad * span
    e = np.asarray([x for x in (extra or []) if x is not None], dtype=float)
    e = e[np.isfinite(e)]
    if len(e):
        a = min(a, max(float(e.min()) - 0.02 * span, lo - stretch * span))
        b = max(b, min(float(e.max()) + 0.02 * span, hi + stretch * span))
    return [a, b]


def _box(px, py, text, pos, font, gap):
    w, h = len(text) * font * CHAR_W, font * 1.2
    if pos == "top center":
        return px - w / 2, py + gap, px + w / 2, py + gap + h
    if pos == "bottom center":
        return px - w / 2, py - gap - h, px + w / 2, py - gap
    if pos in DIAGONALS:
        d = gap * 0.7
        x0 = px + d if pos.endswith("right") else px - d - w
        y0 = py + d if pos.startswith("top") else py - d - h
        return x0, y0, x0 + w, y0 + h
    if pos == "middle right":
        return px + gap, py - h / 2, px + gap + w, py + h / 2
    return px - gap - w, py - h / 2, px - gap, py + h / 2


def _hit(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def place(xs, ys, texts, xr, yr, width_px: float = 390, height_px: float = 380, priority=None, font: float = 12,
          point_px=6, gap: float = 7, whiskered=None) -> list[str | None]:
    """A plotly textposition per point, or None where its label would overlap (show it on hover instead).
    `priority`: higher first (default: input order). `point_px`: marker radius in pixels, one number or one per
    point. `whiskered`: True for points drawn with error bars; their labels go diagonally, off the bars. The default
    width is a half-width card's plot area at a 1600 px window; erring narrow keeps labels apart
    on smaller screens. Labels must stay inside the plot area."""
    n = len(texts)
    xs, ys = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
    px = (xs - xr[0]) / (xr[1] - xr[0]) * width_px
    py = (ys - yr[0]) / (yr[1] - yr[0]) * height_px
    rad = np.broadcast_to(np.asarray(point_px, dtype=float), px.shape)
    points = [(x - r, y - r, x + r, y + r) for x, y, r in zip(px, py, rad)]
    order = range(n) if priority is None else np.argsort(-np.asarray(priority, dtype=float), kind="stable")
    kept: list[tuple] = []
    out: list[str | None] = [None] * n
    for i in order:
        if not texts[i] or not (np.isfinite(px[i]) and np.isfinite(py[i])):
            continue
        for pos in (DIAGONALS if whiskered is not None and whiskered[i] else POSITIONS + DIAGONALS):
            b = _box(px[i], py[i], str(texts[i]), pos, font, gap + rad[i] - 6)
            if b[0] < 0 or b[2] > width_px or b[1] < 0 or b[3] > height_px:
                continue
            if any(_hit(b, k) for k in kept) or any(_hit(b, p) for j, p in enumerate(points) if j != i):
                continue
            kept.append(b)
            out[i] = pos
            break
    return out


def outlying(xs, ys) -> np.ndarray:
    """Priority for labels: distance from the middle of the cloud in standard units (extremes get names first)."""
    xs, ys = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
    zx = (xs - np.nanmedian(xs)) / (np.nanstd(xs) or 1)
    zy = (ys - np.nanmedian(ys)) / (np.nanstd(ys) or 1)
    return np.nan_to_num(np.hypot(zx, zy))

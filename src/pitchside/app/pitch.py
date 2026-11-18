"""Interactive pitch kit (plotly): a pitch figure that takes coordinates in the standard attacking frame (metres,
origin at the centre spot, attacking +x) and draws players, links, arrows, grids, hulls and ellipses with hover text.

Every player-bearing trace carries `customdata` whose first two items are ("player", player_id) or ("match",
match_id), so `nav.clicked()` can turn a click into "open his report / compare". Nothing here queries data: callers
pass frames that meet the contracts in `football/frames.py`.
"""
from __future__ import annotations

import math
from typing import Iterable, Sequence

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from pitchside.football.pose import BONES
from pitchside.style import AWAY, BG, GRASS, GREY, HOME, MUTED, PANEL, TEXT  # noqa: F401 (re-exported)
from pitchside.style import ACCENT as PASS
from pitchside.style import FONT_STACK as FONT
from pitchside.style import HOME as CARRY
from pitchside.style import PITCH_LINE as LINE
FS = 16          # base font size, px
HOVER = dict(bgcolor="#0f131b", bordercolor="#3a4560", font=dict(size=15, family=FONT, color=TEXT))


def faded(hex_colour: str, alpha: float) -> str:
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"


def _visible(t: str) -> int:
    import re
    return len(re.sub(r"<[^>]+>", "", t))


def wrap_words(p: str, width: int) -> list[str]:
    """Word-wrap one line of plotly text to ~`width` visible characters, never inside an HTML tag or an open
    <span> (plotly clips text, it never wraps it)."""
    out = []
    while _visible(p) > width:
        spaces, depth, seen = [], 0, 0   # spaces outside tags and spans, with the visible length before each
        for i, ch in enumerate(p):
            depth += ch == "<"
            if depth == 0:
                if ch == " " and p[:i].count("<span") == p[:i].count("</span"):
                    spaces.append((i, seen))
                seen += 1
            depth -= ch == ">"
        fits = [i for i, n in spaces if n <= width]
        cut = fits[-1] if fits else (spaces[0][0] if spaces else None)
        if not cut:
            break
        out.append(p[:cut])
        p = p[cut + 1:]
    return out + [p]


def wrap(text: str, width: int = 70) -> list[str]:
    """Split a subtitle at " | " separators (or spaces) into lines of at most ~`width` visible characters, since
    plotly titles don't wrap. Inline HTML tags don't count towards the width."""
    import re
    parts = [w for p in re.split(r"\s\|\s", text) if p for w in wrap_words(p, width)]
    lines, cur = [], ""
    for p in parts:
        cand = f"{cur} | {p}" if cur else p
        if _visible(cand) <= width or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = p
    return lines + ([cur] if cur else [])


HOVER_WIDTH = 52


def wrap_hover(text, width: int = HOVER_WIDTH):
    """Wrap each <br>-separated line of a hover text: a long hover box ran past the chart's edge and was cut off
    (Ben, 16 Nov)."""
    if not isinstance(text, str):
        return text
    return "<br>".join(w for ln in text.split("<br>") for w in wrap_words(ln, width))


def _wrap_hovers(fig: go.Figure) -> None:
    for tr in fig.data:
        ht = getattr(tr, "hovertext", None)
        if ht is None:
            continue
        if isinstance(ht, str):
            tr.hovertext = wrap_hover(ht)
        else:
            try:
                tr.hovertext = [wrap_hover(h) for h in ht]
            except TypeError:
                pass


def base_layout(fig: go.Figure, title: str = "", sub: str = "", height: int = 520, legend: bool = False,
                wrap_at: int = 70) -> go.Figure:
    """Dark theme, large type, title with subtitle lines (what is drawn, the sample). Long hover texts are wrapped."""
    _wrap_hovers(fig)
    lines = wrap(sub, wrap_at) if sub else []
    subtitle = "".join(f"<br><span style='font-size:14px;color:{MUTED}'>{ln}</span>" for ln in lines)
    top = 66 + 20 * len(lines)  # room for the title block: it was clipped by ~7 px (Ben, 16 Nov)
    fig.update_layout(
        title=dict(text=f"<b>{title.upper()}</b>" + subtitle,
                   x=0.01, xanchor="left", y=1, yanchor="top", pad=dict(t=22),
                   font=dict(size=19, family=FONT, color=TEXT)),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor=PANEL, font=dict(family=FONT, size=FS, color=TEXT),
        margin=dict(l=10, r=10, t=top, b=10), height=height + 20 * max(len(lines) - 1, 0), hoverlabel=HOVER,
        showlegend=legend, clickmode="event+select",
        legend=dict(orientation="h", yanchor="top", y=-0.02, x=0.5, xanchor="center", font=dict(size=14),
                    bgcolor="rgba(0,0,0,0)", itemclick="toggle", itemdoubleclick="toggleothers"))
    return fig


# Heatmaps everywhere: clear where nothing happened, then green, yellow, orange, red (Ben, 16 Nov)
HEAT = [[0, "rgba(0,0,0,0)"], [0.06, "rgba(46,160,90,0.30)"], [0.3, "rgba(60,190,100,0.75)"],
        [0.55, "#e8d44d"], [0.78, "#f08a3c"], [1, "#e8423f"]]
PX_PER_M = 4.2   # a half-width card draws the 105 m pitch about 440 px wide


def spread(x, y, size_px, iters: int = 60):
    """Nudge circles (marker diameter `size_px`, one or per point) apart until none overlap, moving each as little
    as possible: average spots of central players often sit within a few metres, and their circles and numbers
    covered each other (Ben, 16 Nov). Positions in metres; hover text keeps the true average."""
    P = np.column_stack([np.asarray(x, dtype=float), np.asarray(y, dtype=float)])
    if len(P) < 2:
        return P[:, 0], P[:, 1]
    r = np.broadcast_to(np.asarray(size_px, dtype=float) / 2 / PX_PER_M, (len(P),))
    ok = np.isfinite(P).all(axis=1)
    for _ in range(iters):
        moved = False
        for i in range(len(P)):
            for j in range(i + 1, len(P)):
                if not (ok[i] and ok[j]):
                    continue
                d = P[j] - P[i]
                dist = float(np.hypot(*d))
                need = r[i] + r[j] + 0.3
                if dist < need:
                    u = d / dist if dist > 1e-6 else np.array([0.0, 1.0])
                    push = (need - dist) / 2
                    P[i] -= u * push
                    P[j] += u * push
                    moved = True
        if not moved:
            break
    return P[:, 0], P[:, 1]


class Pitch:
    """A pitch figure. `half=True` shows the attacking half only; `vertical=True` turns the pitch so the team attacks
    upwards (shot maps). All drawing methods take attacking-frame coordinates."""

    def __init__(self, length: float = 105.0, width: float = 68.0, half: bool = False, vertical: bool = False,
                 x_from: float | None = None):
        """`x_from`: with `half`, start the view this far up the pitch (attacking frame x) instead of halfway."""
        self.length, self.width, self.half, self.vertical = float(length), float(width), half, vertical
        self.x_from = x_from
        self.fig = go.Figure()
        self._draw()

    # coordinates
    def xy(self, x, y):
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        return (-y, x) if self.vertical else (x, y)

    def _shape(self, kind: str, x0, y0, x1, y1, **kw) -> dict:
        (a0, b0), (a1, b1) = self.xy(x0, y0), self.xy(x1, y1)
        return dict(type=kind, x0=float(min(a0, a1)), y0=float(min(b0, b1)), x1=float(max(a0, a1)),
                    y1=float(max(b0, b1)), layer="below", line=dict(color=LINE, width=1.4), **kw)

    def _draw(self) -> None:
        L, W = self.length / 2, self.width / 2
        sh = [self._shape("rect", -L, -W, L, W, fillcolor=GRASS),
              self._shape("line", 0, -W, 0, W)]
        cx, cy = self.xy([0], [0])
        sh.append(dict(type="circle", x0=float(cx[0]) - 9.15, y0=float(cy[0]) - 9.15, x1=float(cx[0]) + 9.15,
                       y1=float(cy[0]) + 9.15, line=dict(color=LINE, width=1.4), layer="below"))
        for s in (-1, 1):
            g = s * L
            sh += [self._shape("rect", g, -20.16, g - s * 16.5, 20.16),
                   self._shape("rect", g, -9.16, g - s * 5.5, 9.16),
                   self._shape("rect", g, -3.66, g + s * 1.2, 3.66, fillcolor="rgba(231,234,241,0.15)")]
            px_, py_ = self.xy([g - s * 11], [0])
            sh.append(dict(type="circle", x0=float(px_[0]) - .35, y0=float(py_[0]) - .35, x1=float(px_[0]) + .35,
                           y1=float(py_[0]) + .35, line=dict(color=LINE, width=1), fillcolor=LINE, layer="below"))
            # penalty arc outside the box
            t = np.linspace(-0.93, 0.93, 30)
            ax_, ay_ = self.xy(g - s * 11 - s * 9.15 * np.cos(t), 9.15 * np.sin(t))
            keep = (np.abs(np.asarray(g - s * 11 - s * 9.15 * np.cos(t))) <= L - 16.5)
            if keep.any():
                path = "M " + " L ".join(f"{a:.2f},{b:.2f}" for a, b in zip(ax_[keep], ay_[keep]))
                sh.append(dict(type="path", path=path, line=dict(color=LINE, width=1.4), layer="below"))
        self.fig.update_layout(shapes=sh)
        pad = 2.5
        xr, yr = (-L - pad, L + pad), (-W - pad, W + pad)
        if self.half:
            xr = (-2 if self.x_from is None else max(-2.0, self.x_from), L + pad)
        if self.vertical:
            xr, yr = (-W - pad, W + pad), xr
        self.fig.update_xaxes(range=list(xr), visible=False, fixedrange=True)
        self.fig.update_yaxes(range=list(yr), visible=False, scaleanchor="x", scaleratio=1, fixedrange=True)

    def height_for(self, width_px: int = 620) -> int:
        """A figure height that keeps the pitch aspect for a given width (plus title room)."""
        (x0, x1), (y0, y1) = self.fig.layout.xaxis.range, self.fig.layout.yaxis.range
        return int(width_px * (y1 - y0) / (x1 - x0)) + 90

    def attack_hint(self) -> None:
        if self.vertical:
            return
        L, W = self.length / 2, self.width / 2
        self.fig.add_annotation(x=8, y=-W - 1.6, ax=-8, ay=-W - 1.6, xref="x", yref="y", axref="x", ayref="y",
                                showarrow=True, arrowhead=2, arrowwidth=1.4, arrowcolor=MUTED, text="")

    # drawing
    def players(self, df: pd.DataFrame, colour: str, size=26, hover: Sequence[str] | None = None,
                name: str = "", outline: str = TEXT, show_numbers: bool = True, opacity: float = 1.0,
                legend: bool = False, symbol: str = "circle") -> None:
        """Player dots with shirt numbers inside. `hover`: one string per row (HTML allowed)."""
        if df.empty:
            return
        X, Y = self.xy(df.x, df.y)
        nums = [str(int(n)) if pd.notna(n) else "" for n in df.get("number", pd.Series([None] * len(df)))]
        self.fig.add_trace(go.Scatter(
            x=X, y=Y, mode="markers+text" if show_numbers else "markers", text=nums if show_numbers else None,
            textfont=dict(color=BG, size=13, family=FONT), textposition="middle center",
            marker=dict(size=size, color=colour, line=dict(color=outline, width=1.6), opacity=opacity, symbol=symbol),
            customdata=[["player", int(p)] for p in df.player_id],
            hovertext=list(hover) if hover is not None else None, hoverinfo="text" if hover is not None else "skip",
            name=name, showlegend=legend))

    def points(self, x, y, colour, size=10, hover=None, name="", symbol="circle", line_colour=None, line_width=0.0,
               opacity=1.0, custom=None, legend=True, fill=True, group: str | None = None) -> None:
        X, Y = self.xy(x, y)
        if len(X) == 0:
            return
        self.fig.add_trace(go.Scatter(
            x=X, y=Y, mode="markers", name=name or group or "", showlegend=legend, legendgroup=group,
            marker=dict(size=size, color=colour if (fill or symbol.endswith("-open")) else "rgba(0,0,0,0)", symbol=symbol, opacity=opacity,
                        line=dict(color=line_colour or colour, width=line_width or (0 if fill else 2))),
            customdata=custom, hovertext=list(hover) if hover is not None else None,
            hoverinfo="text" if hover is not None else "skip"))

    def links(self, x0, y0, x1, y1, widths, colour, hover, opacities=None, custom=None) -> None:
        """Lines between players; hover sits on an invisible marker at each midpoint (plotly doesn't hover lines)."""
        X0, Y0 = self.xy(x0, y0)
        X1, Y1 = self.xy(x1, y1)
        ops = opacities if opacities is not None else [0.7] * len(X0)
        for a, b, c, d, w, o in zip(X0, Y0, X1, Y1, widths, ops):
            self.fig.add_trace(go.Scatter(x=[a, c], y=[b, d], mode="lines", line=dict(color=faded(colour, o),
                                          width=w), hoverinfo="skip", showlegend=False))
        self.fig.add_trace(go.Scatter(x=(X0 + X1) / 2, y=(Y0 + Y1) / 2, mode="markers",
                                      marker=dict(size=14, color="rgba(0,0,0,0)"), hovertext=list(hover),
                                      hoverinfo="text", customdata=custom, showlegend=False))

    def arrows(self, x0, y0, x1, y1, colour, width=2.0, hover=None, name="", dash="solid", opacity=0.9,
               legend=True, head=9, custom=None) -> None:
        """Arrows as one line trace (None-separated) plus triangle heads rotated to each arrow's direction."""
        X0, Y0 = self.xy(x0, y0)
        X1, Y1 = self.xy(x1, y1)
        if len(X0) == 0:
            return
        xs = np.column_stack([X0, X1, np.full(len(X0), np.nan)]).ravel()
        ys = np.column_stack([Y0, Y1, np.full(len(Y0), np.nan)]).ravel()
        group = name or colour
        self.fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=colour, width=width, dash=dash),
                                      opacity=opacity, hoverinfo="skip", name=name, legendgroup=group,
                                      showlegend=legend))
        ang = np.degrees(np.arctan2(X1 - X0, Y1 - Y0))
        self.fig.add_trace(go.Scatter(
            x=X1, y=Y1, mode="markers", marker=dict(symbol="triangle-up", size=head, color=colour, angle=ang,
                                                    opacity=opacity, line=dict(width=0)),
            hovertext=list(hover) if hover is not None else None, hoverinfo="text" if hover is not None else "skip",
            customdata=custom, legendgroup=group, showlegend=False, name=name))

    def grid(self, x, y, values=None, bins=(6, 4), colour=HOME, hover_fmt="{:.2f}", label: str = "value",
             show_text=True, statistic="sum", edges=None, text_size: int = 15, max_alpha: float = 0.8,
             line_colour: str | None = None) -> pd.DataFrame:
        """A zone grid (sum or count of `values` per zone) as filled rectangles with the value written in each.
        `edges` = (x edges, y edges) in attacking-frame metres replaces the even `bins` (points outside are left out,
        e.g. zones that start exactly at the final-third line). Returns the zone table (x0, x1, y0, y1, value, n)."""
        L, W = self.length / 2, self.width / 2
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        v = np.ones_like(x) if values is None else np.asarray(values, dtype=float)
        ok = np.isfinite(x) & np.isfinite(y) & np.isfinite(v)
        x, y, v = x[ok], y[ok], v[ok]
        if edges is not None:
            xe, ye = np.asarray(edges[0], dtype=float), np.asarray(edges[1], dtype=float)
            inside = (x >= xe[0]) & (x <= xe[-1]) & (y >= ye[0]) & (y <= ye[-1])
            x, y, v = x[inside], y[inside], v[inside]
            bins = (len(xe) - 1, len(ye) - 1)
        else:
            xe, ye = np.linspace(-L, L, bins[0] + 1), np.linspace(-W, W, bins[1] + 1)
        xi = np.clip(np.digitize(x, xe) - 1, 0, bins[0] - 1)
        yi = np.clip(np.digitize(y, ye) - 1, 0, bins[1] - 1)
        rows = []
        for i in range(bins[0]):
            for j in range(bins[1]):
                sel = (xi == i) & (yi == j)
                val = v[sel].sum() if statistic == "sum" else sel.sum() if statistic == "count" else \
                    (v[sel].mean() if sel.any() else np.nan)
                rows.append((xe[i], xe[i + 1], ye[j], ye[j + 1], val, int(sel.sum())))
        z = pd.DataFrame(rows, columns=["x0", "x1", "y0", "y1", "value", "n"])
        top = np.nanmax(z.value) if len(z) and np.isfinite(z.value).any() and np.nanmax(z.value) > 0 else 1.0
        shapes = list(self.fig.layout.shapes)
        for r in z.itertuples():
            if not r.value or not np.isfinite(r.value):
                continue
            s = self._shape("rect", r.x0, r.y0, r.x1, r.y1,
                            fillcolor=faded(colour, 0.08 + (max_alpha - 0.08) * r.value / top))
            s["line"] = dict(color=line_colour or BG, width=1)
            s["layer"] = "below"
            shapes.insert(1, s)  # above the grass, below the markings
        self.fig.layout.shapes = shapes   # assign: update_layout(shapes=...) merges by position and lost the zones
        cx, cy = self.xy((z.x0 + z.x1) / 2, (z.y0 + z.y1) / 2)
        text = [hover_fmt.format(v) if v and np.isfinite(v) else "" for v in z.value]
        self.fig.add_trace(go.Scatter(
            x=cx, y=cy, mode="text" if show_text else "markers", text=text if show_text else None,
            textfont=dict(size=text_size, color=TEXT), marker=dict(size=40, color="rgba(0,0,0,0)", symbol="square"),
            hovertext=[f"{label}: {t or 0}<br>{n} actions in this zone" for t, n in zip(text, z.n)],
            hoverinfo="text", showlegend=False))
        return z

    def density(self, x, y, colour, cell: float = 2.5, smooth: float = 1.2, hover_unit: str = "of his time") -> None:
        """A smoothed occupancy heatmap: share of rows per cell, transparent where he never was."""
        from scipy.ndimage import gaussian_filter
        L, W = self.length / 2, self.width / 2
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        ok = np.isfinite(x) & np.isfinite(y)
        if not ok.any():
            return
        # bins end exactly at the touchlines and goal lines (arange overshot by up to a cell, so heat spilled past
        # the pitch: Ben, 16 Nov); positions just off the pitch count in the edge cells
        xe = np.linspace(-L, L, max(int(round(2 * L / cell)), 1) + 1)
        ye = np.linspace(-W, W, max(int(round(2 * W / cell)), 1) + 1)
        h, _, _ = np.histogram2d(np.clip(x[ok], -L, L), np.clip(y[ok], -W, W), bins=[xe, ye])
        h = gaussian_filter(h / h.sum(), smooth)
        z = h.T if not self.vertical else h
        cx, cy = (xe[:-1] + xe[1:]) / 2, (ye[:-1] + ye[1:]) / 2
        X, Y = (cx, cy) if not self.vertical else (-cy[::-1], cx)
        if self.vertical:
            z = h[:, ::-1]
        top = z.max() or 1
        self.fig.add_trace(go.Heatmap(
            x=X, y=Y, z=z, zmin=0, zmax=top, showscale=False, zsmooth="best", hoverongaps=False,
            colorscale=HEAT,
            hovertemplate=f"%{{z:.1%}} {hover_unit} in this {cell:g} m cell<extra></extra>"))

    def hull(self, x, y, colour, opacity=0.12) -> None:
        from scipy.spatial import ConvexHull
        pts = np.column_stack(self.xy(x, y))
        pts = pts[np.isfinite(pts).all(axis=1)]
        if len(pts) < 3:
            return
        h = pts[ConvexHull(pts).vertices]
        path = "M " + " L ".join(f"{a:.2f},{b:.2f}" for a, b in h) + " Z"
        self.fig.add_shape(type="path", path=path, fillcolor=faded(colour, opacity), line=dict(color=colour, width=1),
                           layer="below")

    def ellipses(self, x, y, sx, sy, colour, opacity=0.18, k: float = 0.5) -> None:
        """Axis-aligned ellipses of k standard deviations (how far a player strays from his average spot)."""
        for a, b, c, d in zip(x, y, sx, sy):
            if not (np.isfinite(c) and np.isfinite(d)):
                continue
            (X,), (Y,) = self.xy([a], [b])
            rx, ry = (k * d, k * c) if self.vertical else (k * c, k * d)
            self.fig.add_shape(type="circle", x0=X - rx, x1=X + rx, y0=Y - ry, y1=Y + ry, layer="below",
                               fillcolor=faded(colour, opacity), line=dict(color=faded(colour, 0.45), width=1, dash="dot"))

    def line(self, x0, y0, x1, y1, colour=MUTED, dash="dash", width=1.2, label: str = "") -> None:
        (a, c), (b, d) = self.xy([x0, x1], [y0, y1])
        self.fig.add_shape(type="line", x0=a, y0=b, x1=c, y1=d, line=dict(color=colour, dash=dash, width=width))
        if label:
            self.fig.add_annotation(x=c, y=d, text=label, showarrow=False, font=dict(size=13, color=MUTED),
                                    yshift=10)

    def finish(self, title: str, sub: str = "", width_px: int = 620, legend: bool = False,
               height: int | None = None) -> go.Figure:
        self.attack_hint()
        base_layout(self.fig, title, sub, height or self.height_for(width_px) + (40 if legend else 0), legend)
        return self.fig


def hover_lines(*parts: Iterable[str]) -> list[str]:
    """Zip per-row strings into one hover text per row, joined by line breaks."""
    return ["<br>".join(p for p in row if p) for row in zip(*parts)]


def angle_deg(dx: float, dy: float) -> float:
    return math.degrees(math.atan2(dy, dx))


# -- figure cache ----------------------------------------------------------------------------------------------------
# Building a plotly pitch figure (markings, ellipses, layout, hover wrapping) was most of each rerun's 0.3-0.5 s, and
# Streamlit reruns the page on every click (Ben, 16 Nov: "improve caching"). Chart builders are pure functions of
# their frames and options, so each figure is remembered by a fingerprint of its inputs and handed back as is.
# Callers must not change a returned figure; the views only pass it to st.plotly_chart.
FIG_CACHE_SIZE = 256


def _fingerprint(v):
    import pickle
    if isinstance(v, (pd.DataFrame, pd.Series)):
        try:
            h = int(pd.util.hash_pandas_object(v, index=True).sum())
        except TypeError:   # unhashable cells (lists): fall back to the pickled bytes
            h = hash(pickle.dumps(v))
        cols = tuple(map(str, v.columns)) if isinstance(v, pd.DataFrame) else (str(v.name),)
        return ("pd", v.shape, cols, h)
    if isinstance(v, np.ndarray):
        return ("np", v.shape, str(v.dtype), hash(v.tobytes()))
    if isinstance(v, (list, tuple)):
        return (type(v).__name__,) + tuple(_fingerprint(x) for x in v)
    if isinstance(v, dict):
        return ("dict",) + tuple(sorted((str(k), _fingerprint(x)) for k, x in v.items()))
    try:
        hash(v)
        return v
    except TypeError:
        return ("pickle", hash(pickle.dumps(v)))


def figcache(fn):
    """Remember `fn`'s figure per fingerprint of its arguments (least recently used dropped past FIG_CACHE_SIZE)."""
    import functools
    from collections import OrderedDict
    store: OrderedDict = OrderedDict()

    @functools.wraps(fn)
    def wrap(*args, **kwargs):
        try:
            key = (_fingerprint(args), _fingerprint(kwargs))
        except Exception:   # anything that can't be fingerprinted is simply built
            return fn(*args, **kwargs)
        if key in store:
            store.move_to_end(key)
            return store[key]
        fig = fn(*args, **kwargs)
        store[key] = fig
        if len(store) > FIG_CACHE_SIZE:
            store.popitem(last=False)
        return fig
    wrap.cache = store
    return wrap


def cache_figures(namespace: dict, names) -> None:
    """Wrap the named chart builders of a module in `figcache` (call at the end of the module)."""
    for n in names:
        namespace[n] = figcache(namespace[n])


# -- skeleton panel (PLAN.md phase 3, round C) ------------------------------------------------------------------------
POSE_ERR_CM = 15     # joints SkillCorner knows only to more than this are drawn faint (its own shoulder gate)


def skeleton_fig(joints: pd.DataFrame, title: str, sub: str, colour: str) -> go.Figure:
    """One player's body pose in 3D (`football.pose.skeleton`'s joints): bones as lines, joints as dots (faint where
    known only to over POSE_ERR_CM cm), centred on his hips, metres, true proportions; drag to turn it."""
    j = joints.set_index("joint")
    ox, oy = j.loc["midHip", "x"], j.loc["midHip", "y"]
    bx, by, bz = [], [], []
    for a, b in BONES:
        if j.loc[[a, b], ["x", "y", "z"]].notna().all().all():
            bx += [j.loc[a, "x"] - ox, j.loc[b, "x"] - ox, None]
            by += [j.loc[a, "y"] - oy, j.loc[b, "y"] - oy, None]
            bz += [j.loc[a, "z"], j.loc[b, "z"], None]
    fig = go.Figure(go.Scatter3d(x=bx, y=by, z=bz, mode="lines", line=dict(color=colour, width=7), hoverinfo="skip"))
    ok = j.err.fillna(np.inf) <= POSE_ERR_CM
    for keep, alpha in ((ok, 1.0), (~ok, 0.3)):
        d = j[keep]
        fig.add_trace(go.Scatter3d(
            x=d.x - ox, y=d.y - oy, z=d.z, mode="markers", opacity=alpha, marker=dict(size=4, color=TEXT),
            text=[f"{n}: known to {e:.0f} cm" if np.isfinite(e) else n for n, e in zip(d.index, d.err)],
            hovertemplate="%{text}<extra></extra>"))
    span = max(1.0, float(np.nanmax(np.abs(np.r_[j.x - ox, j.y - oy]))))
    axis = dict(showbackground=False, gridcolor=LINE, zerolinecolor=LINE, color=MUTED, title="")
    fig.update_layout(scene=dict(xaxis=dict(axis, range=[-span, span]), yaxis=dict(axis, range=[-span, span]),
                                 zaxis=dict(axis, range=[0, max(2.0, float(j.z.max()))]), aspectmode="data",
                                 camera=dict(eye=dict(x=1.6, y=1.6, z=0.6))))
    return base_layout(fig, title, sub, height=420)

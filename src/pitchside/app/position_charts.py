"""Charts for positions and formations from tracking (football/positions.py, football/formation_detect.py).

- `position_grid`: a player's position map, Hadi Sotudeh's 5 x 5 grid relative to his team (after "Positional Player
  Scouting with Tracking Data", Analytics Cup 1.0; https://github.com/hadisotudeh/analytics_cup_research);
- `progression_table`: each match's shape in each phase, build-up to finish (or high to low block);
- `line_strips`: back line height (on a pitch) and length per context, the team against every other team;
- `role_pitch`: the team's ten roles where they stood on average in one context, the same roles on every pitch.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from pitchside.app.pitch import BG, GREY, HEAT, MUTED, TEXT, Pitch, base_layout, cache_figures, faded, spread
from pitchside.football import formation_detect as FD
from pitchside.football import positions as PS

ROW_NAMES = ["Back", "Defence", "Midfield", "Attack", "Forward"]
LANE_NAMES = ["Right", "Right-centre", "Centre", "Left-centre", "Left"]
# Paul Tol's muted and bright sets: one colour per formation, the same everywhere
_PALETTE = ["#33BBEE", "#EE7733", "#009988", "#EE3377", "#CCBB44", "#AA4499", "#88CCEE", "#DDCC77", "#44AA99",
            "#CC6677", "#999933", "#882255", "#117733", "#6699CC", "#BBBBBB"]
OTHER = "other"


def formation_colour(f: str) -> str:
    if f == OTHER:
        return "#5a6275"
    i = FD.FORMATIONS.index(f) if f in FD.FORMATIONS else len(FD.FORMATIONS)
    return _PALETTE[i % len(_PALETTE)]


def position_grid(counts: pd.Series, title: str, sub: str, height: int = 330) -> go.Figure:
    """A position map: share of frames in each cell of the grid, deep (left) to high (right), the right lane at the
    bottom (attacking left to right, as on the pitch charts)."""
    total = float(sum(counts.get(c, 0) for c in PS.CELLS)) or 1.0
    z = np.zeros((5, 5))
    text = [["" for _ in range(5)] for _ in range(5)]
    hover = [["" for _ in range(5)] for _ in range(5)]
    for c in PS.CELLS:
        v, h = PS.CELL_ROW[c], PS.CELL_LANE[c]
        s = float(counts.get(c, 0)) / total
        z[h][v] = s
        text[h][v] = f"<b>{c}</b><br>{100 * s:.0f}%" if s >= 0.005 else f"<span style='color:{MUTED}'>{c}</span>"
        hover[h][v] = f"<b>{c}</b> ({ROW_NAMES[v].lower()} row, {LANE_NAMES[h].lower()} lane)<br>" \
                      f"{100 * s:.1f}% of his frames"
    fig = go.Figure(go.Heatmap(
        z=z, x=["Back", "Def", "Mid", "Att", "Fwd →"], y=["R", "RC", "C", "LC", "L"], text=text,
        texttemplate="%{text}", textfont=dict(size=13, color=TEXT), hovertext=hover, hoverinfo="text",
        colorscale=HEAT, zmin=0, zmax=max(float(z.max()), 0.05), xgap=3, ygap=3, showscale=False))
    # no grid lines through the cells (Ben, 16 Nov)
    fig.update_xaxes(side="bottom", fixedrange=True, tickfont=dict(size=12, color=MUTED), tickangle=0,
                     showgrid=False, zeroline=False, showline=False)
    fig.update_yaxes(fixedrange=True, tickfont=dict(size=12, color=MUTED), showgrid=False, zeroline=False,
                     showline=False)
    base_layout(fig, title, sub, height=height, wrap_at=44)
    fig.update_layout(plot_bgcolor=BG)
    return fig


LIGHT = ["#77AADD", "#EE8866", "#EEDD88", "#FFAABB", "#44BB99", "#BBCC33", "#99DDFF", "#AAAA00", "#DDDDDD",
         "#CC99CC"]   # Paul Tol's "light" set (dark text reads on all of them), plus a lilac


def formation_colours(formations) -> dict[str, str]:
    """Distinct colours for the formations on one chart, most frequent first (Ben, 16 Nov: 4-2-2-2 and 4-2-3-1 were
    two near-identical teals when colours came from a fixed list of 25 formations)."""
    order = pd.Series([f for f in formations if isinstance(f, str)]).value_counts().index
    return {f: LIGHT[i % len(LIGHT)] for i, f in enumerate(order)}


def progression_table(prog: pd.DataFrame, labels: dict, keys: list[str], tops: list[tuple[str, dict]], title: str,
                      sub: str, hover: dict | None = None) -> go.Figure:
    """Shapes phase by phase: first the most common and second most common shape in each phase (`tops`: (row label,
    key -> formation)), a divider, then one row per match (`prog`: index match_id, a column per key) (Ben, 16 Nov).
    Boxes coloured by formation, arrows between phases. `hover`: (row id, key) -> text; row ids are "top0", "top1"
    and match ids."""
    rows = [(f"top{i}", lab) for i, (lab, _) in enumerate(tops)] + \
        [(int(m), labels.get(int(m), str(m))) for m in prog.index]
    nt = len(tops)
    cells = {}
    for i, (rid, _) in enumerate(rows):
        for j, k in enumerate(keys):
            f = tops[i][1].get(k) if i < nt else (prog.loc[rid, k] if k in prog.columns else None)
            if isinstance(f, str):
                cells[(i, j)] = f
    col = formation_colours(list(cells.values()))
    gap = 0.5                                             # extra space for the divider
    y = {i: i + (gap if i >= nt else 0) for i in range(len(rows))}
    fig = go.Figure()
    hx, hy, ht = [], [], []
    for (i, j), f in cells.items():
        top = i < nt
        fig.add_shape(type="rect", x0=j - 0.4, x1=j + 0.4, y0=y[i] - 0.36, y1=y[i] + 0.36, layer="below",
                      fillcolor=col[f], line=dict(color=TEXT if top else BG, width=2 if top else 1))
        fig.add_annotation(x=j, y=y[i], text=f"<b>{f}</b>", showarrow=False, font=dict(size=15, color=BG))
        hx.append(j)
        hy.append(y[i])
        ht.append((hover or {}).get((rows[i][0], keys[j]), f"{_short(keys[j])}: {f}"))
    for i in range(1, nt):                                # a ranked row with no shape: every match used one shape
        for j, k in enumerate(keys):
            if (i, j) not in cells and (0, j) in cells:
                fig.add_shape(type="rect", x0=j - 0.4, x1=j + 0.4, y0=y[i] - 0.36, y1=y[i] + 0.36, layer="below",
                              fillcolor="rgba(0,0,0,0)", line=dict(color=MUTED, width=1, dash="dot"))
                fig.add_annotation(x=j, y=y[i], text="only one shape", showarrow=False,
                                   font=dict(size=12, color=MUTED))
    for i in range(len(rows)):
        for j in range(len(keys) - 1):
            if (i, j) in cells and (i, j + 1) in cells:
                fig.add_annotation(x=j + 0.5, y=y[i], text="→", showarrow=False, font=dict(size=16, color=MUTED))
    if nt and len(rows) > nt:
        yd = nt - 1 + (1 + gap) / 2
        fig.add_shape(type="line", x0=-0.5, x1=len(keys) - 0.5, y0=yd, y1=yd, line=dict(color=MUTED, width=1,
                                                                                         dash="dot"))
    fig.add_trace(go.Scatter(x=hx, y=hy, mode="markers", marker=dict(size=40, color="rgba(0,0,0,0)"),
                             hovertext=ht, hoverinfo="text", showlegend=False))
    fig.update_xaxes(range=[-0.5, len(keys) - 0.5], tickvals=list(range(len(keys))),
                     ticktext=[f"<b>{_short(k).upper()}</b>" for k in keys], side="top", fixedrange=True,
                     showgrid=False, zeroline=False, tickfont=dict(size=13, color=MUTED))
    fig.update_yaxes(range=[y[len(rows) - 1] + 0.5, -0.5], tickvals=[y[i] for i in range(len(rows))],
                     ticktext=[r[1] for r in rows], fixedrange=True, showgrid=False, zeroline=False,
                     tickfont=dict(size=14))
    base_layout(fig, title, sub, height=130 + 54 * (len(rows) + gap))
    fig.update_layout(plot_bgcolor="rgba(0,0,0,0)", margin=dict(t=150 if sub else 90))
    return fig


def line_strips(league: pd.DataFrame, team_id: int, team_vals: dict, keys: list[str], metric: str, colour: str,
                title: str, sub: str, higher: str, length: float | None = None) -> go.Figure:
    """One row per context: every team's all-match value as a grey dot, this team's as a coloured dot, its rank at
    the right (1 = most `higher`). `length`: draw a pitch behind it (the axis is metres from halfway), so a back line
    reads against the halfway line, the thirds and the boxes (Ben, 16 Nov)."""
    fig = go.Figure()
    rows = [k for k in keys if k in team_vals and k in set(league.key)]
    shown = [_strip_label(k) for k in rows]
    n = len(rows)
    if length:
        # A real pitch behind the dots, to scale: the y axis is metres across the pitch (68 m), locked 1:1 to x, and
        # the rows are spread across that width (Ben, 16 Nov: on a categorical y the pitch came out stretched). The x
        # range fits the data (at least 50 m), and the figure's height follows from it.
        L, W = length / 2, 68.0
        line = "rgba(190,200,215,0.55)"
        band = 23.0                                        # show the middle 46 m of the width: boxes and circle
        ypos = list(np.linspace(band - 4, -band + 4, n)) if n > 1 else [0.0]
        sh = [dict(type="rect", x0=-L, x1=L, y0=-W / 2, y1=W / 2, fillcolor="#1d2a26", line=dict(color=line,
                                                                                               width=1.4),
                   layer="below"),
              dict(type="line", x0=0, x1=0, y0=-W / 2, y1=W / 2, line=dict(color=line, width=1.4), layer="below"),
              dict(type="circle", x0=-9.15, x1=9.15, y0=-9.15, y1=9.15, line=dict(color=line, width=1.4),
                   layer="below")]
        for s in (-1, 1):
            sh += [dict(type="rect", x0=s * L, x1=s * (L - 16.5), y0=-20.16, y1=20.16, line=dict(color=line, width=1.4),
                        layer="below"),
                   dict(type="rect", x0=s * L, x1=s * (L - 5.5), y0=-9.16, y1=9.16, line=dict(color=line, width=1.4),
                        layer="below"),
                   dict(type="circle", x0=s * (L - 11) - 0.4, x1=s * (L - 11) + 0.4, y0=-0.4, y1=0.4,
                        fillcolor=line, line=dict(color=line, width=1), layer="below")]
        fig.update_layout(shapes=sh)
        allx = list(league[league.key.isin(rows)][metric]) + [team_vals[k] for k in rows]
        lo, hi = max(min(allx) - 6, -L - 2), min(max(allx) + 6, L + 2)
        if hi - lo < 50:
            mid = (hi + lo) / 2
            lo, hi = max(mid - 25, -L - 2), min(mid + 25, L + 2)
        ticks = [v for v in (-L + 16.5, -L / 3, 0, L / 3, L - 16.5) if lo <= v <= hi]
        fig.update_xaxes(range=[lo, hi], tickvals=ticks, ticktext=[f"{v:+.0f} m" if v else "halfway" for v in ticks],
                         constrain="domain")
        fig.update_yaxes(range=[-band, band], tickvals=ypos, ticktext=shown, scaleanchor="x",
                         scaleratio=1, constrain="domain")
        y_of = dict(zip(shown, ypos))
        plot_w = 330                                       # a half-width card's plot area after labels, px
        height = int(plot_w * 2 * band / (hi - lo)) + 175   # + title block and axis
    else:
        y_of = {s_: s_ for s_ in shown}
        height = 90 + 40 * max(n, 1)
    for k, s_ in zip(rows, shown):
        lg = league[(league.key == k) & (league.team_id != team_id)][metric]
        fig.add_trace(go.Scatter(x=lg, y=[y_of[s_]] * len(lg), mode="markers",
                                 marker=dict(size=9, color=faded(GREY, 0.85)),
                                 hovertemplate="another team: %{x:.0f} m<extra></extra>", showlegend=False))
    vals = [team_vals[k] for k in rows]
    ranks = []
    for k, v in zip(rows, vals):
        allv = league[league.key == k][metric].to_numpy(float)
        ranks.append(f"{1 + int((allv > v + 1e-9).sum())}/{len(allv)}")
    fig.add_trace(go.Scatter(x=vals, y=[y_of[s_] for s_ in shown], mode="markers",
                             marker=dict(size=15, color=colour, line=dict(color=TEXT, width=1.5)),
                             hovertext=[f"{s_}: {v:+.0f} m" if length else f"{s_}: {v:.0f} m"
                                        for s_, v in zip(shown, vals)], hoverinfo="text", showlegend=False))
    for s_, r_ in zip(shown, ranks):
        fig.add_annotation(x=1.0, y=y_of[s_], xref="paper", yref="y", text=f"<b>{r_}</b>", showarrow=False,
                           xanchor="left", font=dict(size=14, color=TEXT))
    if not length:
        fig.update_yaxes(autorange="reversed")
    fig.update_yaxes(fixedrange=True, tickfont=dict(size=14), showgrid=False, zeroline=False)
    fig.update_xaxes(fixedrange=True, ticksuffix=" m", showgrid=not length, gridcolor="rgba(150,160,180,0.15)",
                     zeroline=False)
    base_layout(fig, title, sub + f" | right: rank, 1 = {higher}", height=height)
    fig.update_layout(margin=dict(r=52), plot_bgcolor="rgba(0,0,0,0)" if length else None)
    return fig


def _short(k: str) -> str:
    if k in ("In possession", "Out of possession"):
        return "All"
    return "Ball in " + k.split("ball in ")[-1] if "ball in " in k else k


short_key = _short


def _strip_label(k: str) -> str:
    """Row names that stay distinct when with- and without-the-ball rows share a chart."""
    if k == "In possession":
        return "With ball: all"
    if k == "Out of possession":
        return "Without ball: all"
    if "ball in " in k:
        return ("With ball: " if k.startswith("In") else "Without ball: ") + k.split("ball in ")[-1]
    return k
FOCUS = "#FFD166"


def role_pitch(shape: pd.DataFrame, who: pd.DataFrame, names: dict, numbers: dict, colour: str, title: str,
               sub: str, length: float, width: float, band: tuple[float, float] | None = None,
               focus: int | None = None, label_by: str = "role") -> go.Figure:
    """The team's ten roles where they stood on average in one context (`shape` from `formation_detect.read_shape`):
    each dot is a role that keeps its name on every pitch (Ben, 16 Nov), with the place it takes in this shape under
    it (grid name, e.g. the RB as RWB in build-up). `label_by` "player": the dot shows the shirt number of whoever
    played the role most instead (Ben, 16 Nov: an id per player as an alternative). `focus`: a player ringed in gold in the role he filled most here. Hover: who filled the role."""
    p = Pitch(length, width)
    if band is not None:
        a, b = band
        p.fig.add_shape(type="rect", x0=a, x1=b, y0=-width / 2, y1=width / 2, layer="below",
                        fillcolor="rgba(231,234,241,0.06)", line=dict(width=0))
        p.fig.add_annotation(x=(a + b) / 2, y=width / 2 + 1.5, text="ball here", showarrow=False,
                             font=dict(size=12, color=MUTED))
    p.hull(shape.x, shape.y, colour, 0.10)
    p.ellipses(shape.x, shape.y, shape.sd_x, shape.sd_y, colour, 0.06)
    froles = set()
    if focus is not None and (who.player_id == focus).any():
        froles = {who[who.player_id == focus].sort_values("n", ascending=False).role.iloc[0]}
    hover, under, inside = [], [], []
    for r in shape.itertuples():
        w = who[who.role == r.role].head(6)
        lines = "<br>".join(f"{names.get(int(pid), str(pid))}: {100 * s:.0f}%" for pid, s in zip(w.player_id, w.share))
        hover.append(f"<b>{r.role}</b>, here as <b>{r.label}</b><br>average spot {r.x:+.0f} m from halfway<br>"
                     f"<b>Who played it</b> (share of its time)<br>{lines}")
        num = numbers.get(int(w.player_id.iloc[0])) if len(w) else None
        inside.append(r.role if label_by == "role" else ("" if num is None else str(num)))
        under.append(r.label if label_by == "role" else f"{r.role} · {r.label}" if r.role != r.label else r.role)
    X, Y = p.xy(*spread(shape.x, shape.y, 30))
    rr = list(shape.role)
    p.fig.add_trace(go.Scatter(
        x=X, y=Y, mode="markers+text", text=inside, textposition="middle center",
        textfont=dict(color=BG, size=11 if label_by == "role" else 14, family="Barlow Semi Condensed"),
        marker=dict(size=32, color=colour, line=dict(color=[FOCUS if q in froles else TEXT for q in rr],
                                                     width=[4 if q in froles else 1.4 for q in rr]),
                    opacity=[1.0 if not froles or q in froles else 0.55 for q in rr]),
        hovertext=hover, hoverinfo="text", showlegend=False,
        customdata=[["player", int(who[who.role == q].player_id.iloc[0])] if (who.role == q).any() else None
                    for q in rr]))
    p.fig.add_trace(go.Scatter(x=X, y=np.asarray(Y) - 3.8, mode="text", text=under, hoverinfo="skip",
                               textfont=dict(color=TEXT, size=12, family="Barlow Semi Condensed"), showlegend=False))
    L, half = length / 2 + 2.5, 35.0
    mid = float(np.clip((np.min(X) + np.max(X)) / 2, -L + half, L - half))
    p.fig.update_xaxes(range=[mid - half, mid + half])
    return p.finish(title, sub, width_px=420)


def role_colours(roles: list[str]) -> dict[str, str]:
    """One colour per role, in the order given (most played first), the same on every chart of the page."""
    return {r: LIGHT[i % len(LIGHT)] for i, r in enumerate(roles)}


def role_timeline(windows: pd.DataFrame, labels: dict, colours: dict, title: str, sub: str) -> go.Figure:
    """His role through each match, window by window (after Sotudeh's colour-coded time series): one row per match,
    a bar per window coloured by role; a window changed by smoothing is outlined."""
    fig = go.Figure()
    mids = list(dict.fromkeys(windows.match_id))
    ylab = {m: labels.get(int(m), str(m)) for m in mids}
    for role in colours:
        d = windows[windows.role == role]
        if d.empty:
            continue
        fig.add_trace(go.Bar(
            y=[ylab[m] for m in d.match_id], x=d.end_min - d.start_min + 0.2, base=d.start_min, orientation="h",
            name=role, marker=dict(color=colours[role], line=dict(color=[TEXT if a != b else BG for a, b in
                                                                         zip(d.role, d.raw_role)], width=1.5)),
            text=[role if (e - s) >= 3 else "" for s, e in zip(d.start_min, d.end_min)], textposition="inside",
            insidetextanchor="middle", textfont=dict(color=BG, size=13), textangle=0,
            hovertext=[f"<b>{ylab[m]}</b><br>{s:.0f}'-{e:.0f}': <b>{r}</b>"
                       + (f" (read as {raw}, smoothed)" if raw != r else f" (next: {sec})")
                       for m, s, e, r, raw, sec in zip(d.match_id, d.start_min, d.end_min, d.role, d.raw_role,
                                                       d.second)], hoverinfo="text"))
    fig.update_layout(barmode="overlay", bargap=0.35)
    fig.update_xaxes(range=[0, max(95.0, float(windows.end_min.max()) + 2)], ticksuffix="'", fixedrange=True,
                     gridcolor="rgba(150,160,180,0.15)", dtick=15)
    fig.update_yaxes(autorange="reversed", fixedrange=True, tickfont=dict(size=14))
    base_layout(fig, title, sub, height=110 + 44 * len(mids), legend=True)
    fig.update_layout(legend=dict(y=-0.2))
    return fig


cache_figures(globals(), ["position_grid", "progression_table", "line_strips", "role_pitch", "role_timeline"])

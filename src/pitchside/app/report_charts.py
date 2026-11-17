"""Plotly charts for the player and team report pages.

Conventions (Ben, 16 Nov): metric categories keep one colour everywhere (pizza, role scores, the square before each
row label); on percentile rows the dots are the player's own colour (cyan for the main player, orange etc. for compared
ones), since category-coloured dots made comparisons hard to read (Ben, 16 Nov, second round);
values sit in a column to the right of the plot, never on top of a dot or line; a noisy value is drawn grey (still
clearly visible against the grey crowd: lighter, larger, outlined) and marked ⚠; players are circles of one size;
every player/team point carries click-through customdata.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from pitchside.app import labels as L
from pitchside.app.pitch import BG, HOME, MUTED, PANEL, TEXT, base_layout, cache_figures, faded
from pitchside.football import stats as S
from pitchside.football.frames import label as plabel

MAIN = HOME
COMPARE = ["#EE7733", "#EE3377", "#CCBB44", "#009988"]
CROWD = "#4a5368"            # everyone else in the comparison group
NOISY = "#aab2c4"            # a noisy value: light grey, outlined, so it stands out from the crowd
WARN = "⚠"
# Paul Tol's "light" scheme, readable on the navy background; one colour per metric category
CATEGORY = {"Passing": "#77AADD", "Progression": "#99DDFF", "Chance creation": "#44BB99", "Movement": "#EEDD88",
            "Defending": "#EE8866", "Ball security": "#FFAABB", "Physical": "#BBCC33"}
TEAM_CATEGORY = {"In possession": "#77AADD", "Chance creation": "#44BB99", "Out of possession": "#EE8866",
                 "Results": "#EEDD88", "Physical": "#BBCC33"}


def player_colour(i: int) -> str:
    return MAIN if i == 0 else COMPARE[(i - 1) % len(COMPARE)]


def _unit(m: S.Metric) -> str:
    return "%" if m.kind == "share" else "km/h" if m.kind == "max" else "p90"


def _v(x) -> str:
    return "-" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.2f}" if abs(x) < 10 else f"{x:.1f}"


def _legend_top(fig: go.Figure) -> None:
    """Legend in one row above the plot, right-aligned, with its own strip of top margin: it used to sit over the
    subtitle when it wrapped (Ben, 16 Nov)."""
    fig.update_layout(legend=dict(orientation="h", y=1.0, x=1, xanchor="right", yanchor="bottom"),
                      margin=dict(t=(fig.layout.margin.t or 60) + 26))
    fig.update_layout(height=(fig.layout.height or 400) + 26)


def _rows_layout(fig, labels: list[str], title: str, sub: str, n_rows: int, right: int = 150):
    fig.update_yaxes(categoryorder="array", categoryarray=labels[::-1], showgrid=False, tickfont=dict(size=15),
                     fixedrange=True)
    fig.update_xaxes(range=[-3, 103], tickvals=[0, 25, 50, 75, 100], showgrid=True, gridcolor="#2a3142",
                     zeroline=False, color=MUTED, title="percentile in the comparison group", fixedrange=True)
    fig = base_layout(fig, title, sub, height=40 + 36 * n_rows + 110, legend=True)
    fig.update_layout(margin=dict(r=right + 24), legend=dict(orientation="h", y=1.0, x=1, xanchor="right",
                                                        yanchor="bottom"))
    return fig


# -- percentile rows --------------------------------------------------------------------------------------------------
def percentile_rows(rows: list[tuple[str, pd.Series, pd.Series]], metrics: list[S.Metric], n_group: int,
                    group_label: str, title: str = "Percentiles with 90% intervals") -> go.Figure:
    """One row per metric. Main player: dot = percentile, line = 90% interval as a percentile range, coloured by
    category (grey and ⚠ when noisy). Compared players: smaller circles in their colour. Right-hand column: the main
    player's value (per 90 / % / km/h) and percentile. rows = [(name, values row, percentile row)]."""
    # higher percentile is always better: a lower-is-better metric is flipped, and its label says so (Ben, 16 Nov)
    labels = [f"<span style='color:{CATEGORY.get(m.group, TEXT)}'>■</span> {m.label}"
              + (f" <span style='color:{MUTED}'>(fewer = better)</span>" if m.better < 0 else "") for m in metrics]
    fig = go.Figure()
    fig.add_vrect(x0=35, x1=65, fillcolor="#ffffff", opacity=0.035, line_width=0)
    name0, v0, p0 = rows[0]
    comparing = len(rows) > 1
    for lab, m in zip(labels, metrics):
        noisy = bool(p0[m.key + "_noisy"])
        c = NOISY if noisy else MAIN
        lo, hi = p0[m.key + "_plo"], p0[m.key + "_phi"]
        if not (np.isnan(lo) or np.isnan(hi)):
            # with a comparison the interval steps back (thin, faint) so the joining lines read first
            fig.add_trace(go.Scatter(x=[lo, hi], y=[lab, lab], mode="lines",
                                     line=dict(color=c, width=2 if comparing else 4),
                                     opacity=0.3 if comparing else 0.55, showlegend=False, hoverinfo="skip"))
    # Compared players: a line from the main player's dot to each compared player's, in the colour of whichever
    # ranks higher on that metric (Ben, 16 Nov), so who leads where shows at a glance
    for i, (name, vals, pct) in enumerate(rows[1:], start=1):
        for lab, m in zip(labels, metrics):
            a, b = p0[m.key], pct[m.key]
            if np.isnan(a) or np.isnan(b) or a == b:
                continue
            fig.add_trace(go.Scatter(x=[a, b], y=[lab, lab], mode="lines", showlegend=False, hoverinfo="skip",
                                     line=dict(color=MAIN if a > b else player_colour(i), width=5), opacity=0.85))
    for i, (name, vals, pct) in enumerate(rows):
        x = [pct[m.key] for m in metrics]
        noisy = [bool(pct[m.key + "_noisy"]) for m in metrics]
        hover = [f"<b>{name}</b><br>{m.label}: {_v(vals[m.key])} {_unit(m)}<br>percentile {pct[m.key]:.0f} "
                 f"(90% range {pct[m.key + '_plo']:.0f}-{pct[m.key + '_phi']:.0f})"
                 f"{'<br>' + WARN + ' noisy: interval too wide or too few minutes' if nz else ''}"
                 f"<br><i>{m.note or ''}</i>" for m, nz in zip(metrics, noisy)]
        if i == 0:
            colours = [NOISY if nz else MAIN for nz in noisy]
            marker = dict(size=16, color=colours, line=dict(width=[2.5 if nz else 1 for nz in noisy],
                                                           color=[TEXT if nz else BG for nz in noisy]))
        else:
            marker = dict(size=12, color=player_colour(i), line=dict(width=1.5, color=BG), opacity=0.95)
        fig.add_trace(go.Scatter(x=x, y=labels, mode="markers", name=name, marker=marker, hovertext=hover,
                                 hoverinfo="text"))
    for lab, m in zip(labels, metrics):
        nz = bool(p0[m.key + "_noisy"])
        fig.add_annotation(x=1, xref="paper", xshift=16, y=lab, yref="y", xanchor="left", showarrow=False,
                           text=f"<b>{_v(v0[m.key])}</b> {_unit(m)}  <span style='color:{MUTED}'>"
                                f"{'' if np.isnan(p0[m.key]) else f'{p0[m.key]:.0f}th'}</span>{' ' + WARN if nz else ''}",
                           font=dict(size=14, color=NOISY if nz else TEXT))
    sub = (f"vs {n_group} {group_label} | right is always better | dot: {name0}'s percentile, line: its 90% "
           "interval | grey ⚠: noisy | right: his value and percentile"
           + (" | joining line: colour of whoever ranks higher" if comparing else ""))
    return _rows_layout(fig, labels, title, sub, len(metrics))


def group_rows(gs: pd.DataFrame) -> go.Figure:
    """Metric groups: average percentile (dot) and lowest to highest metric (line), coloured by category; hovering
    anywhere on a row shows what the group measures."""
    labels = [f"<span style='color:{CATEGORY.get(g, TEXT)}'>■</span> {g}" for g in gs.group]
    fig = go.Figure()
    fig.add_trace(go.Bar(x=[100] * len(gs), y=labels, orientation="h", marker=dict(color="rgba(0,0,0,0)"),
                         hovertext=[f"<b>{g}</b><br>{S.GROUP_NOTES.get(g, '')}" for g in gs.group],
                         hoverinfo="text", showlegend=False, width=0.9))
    for lab, r in zip(labels, gs.itertuples()):
        c = CATEGORY.get(r.group, MAIN)
        fig.add_trace(go.Scatter(x=[r.lo, r.hi], y=[lab, lab], mode="lines", line=dict(color=c, width=5),
                                 opacity=0.5, showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=gs.avg, y=labels, mode="markers", showlegend=False, hoverinfo="skip",
                             marker=dict(size=17, color=[CATEGORY.get(g, MAIN) for g in gs.group],
                                         line=dict(color=BG, width=1))))
    for lab, r in zip(labels, gs.itertuples()):
        fig.add_annotation(x=1, xref="paper", xshift=16, y=lab, yref="y", xanchor="left", showarrow=False,
                           text=f"<b>{r.avg:.0f}</b> <span style='color:{MUTED}'>{r.balance}"
                                f"{'  ' + WARN + str(r.noisy) if r.noisy else ''}</span>", font=dict(size=14))
    fig = _rows_layout(fig, labels, "Metric groups", "Dot: average percentile | line: lowest to highest metric | "
                       f"Uneven: range over 50 | {WARN}n: noisy metrics | hover a row for what it measures",
                       len(gs), right=150)
    fig.update_layout(showlegend=False, barmode="overlay")
    return fig


# -- role scores ------------------------------------------------------------------------------------------------------
def role_rows(scores: pd.Series, roles: list[str], n: int, played: str,
              reliability: dict[str, float] | None = None) -> go.Figure:
    """Every role, best fit first, coloured by the category carrying most of its weight; ranks on the right. Roles
    within S.ROLE_TIE points of the best are marked "≈ best fit": a gap that small is within the noise here."""
    roles = sorted([r for r in roles if not np.isnan(scores.get(r, np.nan))], key=lambda r: -scores[r])
    best = scores[roles[0]] if roles else np.nan
    tied = {r for r in roles[1:] if best - scores[r] < S.ROLE_TIE}
    cols = [CATEGORY.get(S.role_category(r), MAIN) for r in roles]
    fig = go.Figure(go.Bar(x=[scores[r] for r in roles], y=roles, orientation="h",
                           marker=dict(color=cols, line=dict(color=[TEXT if (r in tied or i == 0) else "rgba(0,0,0,0)"
                                                                    for i, r in enumerate(roles)], width=1.5)),
                           hovertext=[f"<b>{r}</b><br>score {scores[r]:.0f}, rank {int(scores[r + '_rank'])}/{n}<br>"
                                      + "<br>".join(f"{S.METRIC[k].label} ×{w:g}"
                                                    + (f" (repeats {reliability.get(k, 1):.2f})" if reliability else "")
                                                    for k, w in S.ALL_ROLES[r].items())
                                      for r in roles], hoverinfo="text"))
    for r in roles:
        fig.add_annotation(x=1, xref="paper", xshift=16, y=r, yref="y", xanchor="left", showarrow=False,
                           text=f"<b>{scores[r]:.0f}</b> <span style='color:{MUTED}'>#{int(scores[r + '_rank'])}/{n}"
                                f"{'  ≈ best fit' if r in tied else ''}</span>", font=dict(size=14))
    for x in (25, 50, 75):
        fig.add_vline(x=x, line=dict(color=MUTED, width=1, dash="dot" if x != 50 else "solid"), opacity=0.6)
    fig = _rows_layout(fig, roles, "Role scores, best fit first",
                       f"Roles for the positions he played (15%+ of his minutes): {played} | weighted mean "
                       f"percentile; each metric weighted by how well it repeats match to match | rank among {n} | "
                       f"outlined: best fit and roles within {S.ROLE_TIE:.0f} points of it (≈ best fit: too close to "
                       "call at this sample)", len(roles), right=170)
    fig.update_xaxes(title="role score")
    fig.update_layout(showlegend=False)
    return fig


# -- where he sits ----------------------------------------------------------------------------------------------------
def _group_hover(group: pd.DataFrame) -> list[str]:
    return [f"<b>{plabel(n, s)}</b> ({t})<br>{m:.0f} min<br><i>click: open or compare</i>"
            for n, s, t, m in zip(group.get("number", [None] * len(group)), group.short_name,
                                  group.get("team", [""] * len(group)), group.minutes)]


def beeswarm(group: pd.DataFrame, metric: S.Metric, highlight: list[tuple[str, pd.Series]],
             group_label: str, height: int = 290) -> go.Figure:
    """Every player in the group on one metric (jittered strip); each chosen player on a lane of his own under the
    strip, his dot sitting on his 90% interval line (Ben, 16 Nov: an interval drawn apart from the dot read as not
    passing through it). The axis fits the group and stretches a little for the intervals."""
    rng = np.random.default_rng(7)
    ids = {int(r.player_id) for _, r in highlight}
    rest = group[~group.player_id.isin(ids)]
    fig = go.Figure(go.Scatter(
        x=rest[metric.key], y=rng.uniform(-0.26, 0.26, len(rest)), mode="markers", name="rest of group",
        marker=dict(size=11, color=CROWD, line=dict(color="#5d6780", width=1)), hovertext=_group_hover(rest),
        hoverinfo="text+x", customdata=[["player", int(p)] for p in rest.player_id]))
    ends = []
    for i, (name, row) in enumerate(highlight):
        c = player_colour(i)
        lo, hi = row.get(metric.key + "_lo", np.nan), row.get(metric.key + "_hi", np.nan)
        y = -0.5 - 0.22 * i
        if not (np.isnan(lo) or np.isnan(hi)):
            ends += [lo, hi]
            fig.add_trace(go.Scatter(x=[lo, hi], y=[y, y], mode="lines", line=dict(color=c, width=3), opacity=0.7,
                                     showlegend=False, hoverinfo="skip", legendgroup=name))
        fig.add_trace(go.Scatter(x=[row[metric.key]], y=[y], mode="markers", name=name, legendgroup=name,
                                 marker=dict(size=12, color=c, line=dict(width=2, color=TEXT)),
                                 hovertext=[f"<b>{name}</b>: {_v(row[metric.key])} {_unit(metric)}<br>90% interval "
                                            f"{_v(lo)}-{_v(hi)}"], hoverinfo="text",
                                 customdata=[["player", int(row.player_id)]]))
    fig.add_hline(y=-0.36, line=dict(color="#2a3142", width=1))
    fig.add_vline(x=group[metric.key].median(), line_dash="dot", line_color=TEXT, opacity=0.5,
                  annotation_text="median", annotation_font_color=MUTED, annotation_position="top right")
    fig.update_yaxes(visible=False, range=[-0.68 - 0.22 * max(len(highlight) - 1, 0), 0.34], fixedrange=True)
    xr = L.axis_range(list(group[metric.key]) + [row[metric.key] for _, row in highlight], 0.05, extra=ends)
    fig.update_xaxes(title=f"{metric.label} ({_unit(metric)})", color=MUTED, gridcolor="#2a3142", fixedrange=True,
                     range=xr)
    fig = base_layout(fig, f"{metric.label}: where they sit", f"{len(group)} {group_label} | chosen players below "
                      "the line, dot on their 90% interval | dotted: median", height=height, legend=True)
    _legend_top(fig)
    return fig


def quadrant(group: pd.DataFrame, mx: S.Metric, my: S.Metric, highlight: list[tuple[str, pd.Series]],
             group_label: str, height: int = 520) -> go.Figure:
    """Everyone in the group on two metrics; chosen players in their colour with 90% whiskers. Axes fit the points,
    not the whiskers (a wide interval would squeeze everyone into the middle); names placed so none overlap, the
    rest on hover."""
    ids = {int(r.player_id) for _, r in highlight}
    rest = group[~group.player_id.isin(ids)]
    hx = [row[mx.key] for _, row in highlight]
    hy = [row[my.key] for _, row in highlight]
    xr = L.axis_range(list(group[mx.key]) + hx, extra=[row.get(mx.key + s) for _, row in highlight
                                                        for s in ("_lo", "_hi")])
    yr = L.axis_range(list(group[my.key]) + hy, extra=[row.get(my.key + s) for _, row in highlight
                                                        for s in ("_lo", "_hi")])
    xs = list(hx) + list(rest[mx.key])
    ys = list(hy) + list(rest[my.key])
    names = [n for n, _ in highlight] + list(rest.short_name)
    prio = [1e9] * len(hx) + list(L.outlying(rest[mx.key], rest[my.key]))
    pos = L.place(xs, ys, names, xr, yr, height_px=height - 170, priority=prio,
                  whiskered=[True] * len(hx) + [False] * len(rest)) if xr and yr else [None] * len(xs)
    rpos = pos[len(hx):]
    fig = go.Figure(go.Scatter(
        x=rest[mx.key], y=rest[my.key], mode="markers+text", text=[t if q else "" for t, q in zip(rest.short_name, rpos)],
        textposition=[q or "top center" for q in rpos], textfont=dict(size=11, color="#8d96a9"),
        marker=dict(size=12, color=CROWD, line=dict(color="#5d6780", width=1)),
        name="rest of group", hovertext=_group_hover(rest), hoverinfo="text+x+y",
        customdata=[["player", int(p)] for p in rest.player_id], cliponaxis=False))
    for i, (name, row) in enumerate(highlight):
        c = player_colour(i)
        fig.add_trace(go.Scatter(
            x=[row[mx.key]], y=[row[my.key]], mode="markers+text", name=name, text=[name if pos[i] else ""],
            textposition=pos[i] or "top center", textfont=dict(size=13, color=c),
            error_x=dict(type="data", symmetric=False, array=[row.get(mx.key + "_hi", np.nan) - row[mx.key]],
                         arrayminus=[row[mx.key] - row.get(mx.key + "_lo", np.nan)], color=c, thickness=1.5),
            error_y=dict(type="data", symmetric=False, array=[row.get(my.key + "_hi", np.nan) - row[my.key]],
                         arrayminus=[row[my.key] - row.get(my.key + "_lo", np.nan)], color=c, thickness=1.5),
            marker=dict(size=12, color=c, line=dict(width=2, color=TEXT)), customdata=[["player", int(row.player_id)]],
            hovertext=[f"<b>{name}</b><br>{mx.label}: {_v(row[mx.key])}<br>{my.label}: {_v(row[my.key])}<br>90% "
                       f"interval: {_v(row.get(mx.key + '_lo'))}-{_v(row.get(mx.key + '_hi'))} | "
                       f"{_v(row.get(my.key + '_lo'))}-{_v(row.get(my.key + '_hi'))}"],
            hoverinfo="text"))
    fig.add_vline(x=group[mx.key].median(), line_dash="dot", line_color=TEXT, opacity=0.4)
    fig.add_hline(y=group[my.key].median(), line_dash="dot", line_color=TEXT, opacity=0.4)
    fig.update_xaxes(title=f"{mx.label} ({_unit(mx)})", color=MUTED, gridcolor="#2a3142", fixedrange=True, range=xr)
    fig.update_yaxes(title=f"{my.label} ({_unit(my)})", color=MUTED, gridcolor="#2a3142", fixedrange=True, range=yr)
    fig = base_layout(fig, f"{my.label} vs {mx.label}", f"{len(group)} {group_label} | dotted: medians | "
                      "whiskers: 90% intervals, cut at the axis edge | names that would overlap: on hover",
                      height=height, legend=True)
    _legend_top(fig)
    return fig


def history(pm: pd.DataFrame, metric: S.Metric, group_median: float, names: dict[int, str]) -> go.Figure:
    """The metric per match (per 90 for counts and sums), in date order, per player; dotted line: group median.
    Points carry the match id: click to open that match."""
    fig = go.Figure()
    for i, (pid, g) in enumerate(pm.sort_values("date").groupby("player_id", sort=False)):
        c = player_colour(i)
        if metric.kind == "share":
            y = 100 * g[metric.num] / g[metric.den].replace(0, np.nan)
        elif metric.kind == "max":
            y = g[metric.num]
        else:
            y = g[metric.num] * 90 / g.minutes.clip(lower=1)
        fig.add_trace(go.Scatter(
            x=g.date, y=y, mode="lines+markers", name=names.get(pid, str(pid)), line=dict(color=c, width=2.5),
            marker=dict(size=8 + g.minutes / 10, color=c, opacity=0.9, line=dict(color=BG, width=1)),
            customdata=[["match", int(m)] for m in g.match_id],
            hovertext=[f"<b>{lb}</b><br>{mn:.0f} min | {_v(v)} {_unit(metric)}<br><i>click: open the match</i>"
                       for lb, mn, v in zip(g.label, g.minutes, y)], hoverinfo="text"))
    fig.add_hline(y=group_median, line_dash="dot", line_color=TEXT, opacity=0.5, annotation_text="group median",
                  annotation_font_color=MUTED)
    fig.update_yaxes(title=f"{metric.label} ({_unit(metric)})", color=MUTED, gridcolor="#2a3142", fixedrange=True)
    fig.update_xaxes(color=MUTED, showgrid=False, fixedrange=True)
    fig = base_layout(fig, f"{metric.label} match by match", "Marker size: minutes played (short appearances swing "
                      "per-90 values most) | click a match to open it", height=380, legend=True)
    _legend_top(fig)
    return fig


# -- team ---------------------------------------------------------------------------------------------------------------
def team_rows(t: pd.DataFrame, ranks: pd.DataFrame, team_ids: list[int], keys: list[str] | None = None,
              title: str = "Team profile vs the league") -> go.Figure:
    """Like percentile_rows for teams: each metric scaled to the league range (0 worst, 100 best); the main team's
    dot and 90% interval coloured by category (grey ⚠ when its interval includes the league median); other teams as
    small dots; compared teams as circles; value and rank on the right."""
    metrics = [m for m in S.TEAM_METRICS if keys is None or m[0] in keys]
    cat = {k: c for k, c in S.TEAM_METRIC_GROUP.items()}
    labels = [f"<span style='color:{TEAM_CATEGORY.get(cat.get(k), TEXT)}'>■</span> {lab}" for k, lab, *_ in metrics]

    def scale(key, v, better):
        lo, hi = t[key].min(), t[key].max()
        s = 100 * (v - lo) / (hi - lo) if hi > lo else 50
        return s if better > 0 else 100 - s
    fig = go.Figure()
    xs, ys, hv, cd = [], [], [], []
    for (key, lab, better, _), yl in zip(metrics, labels):
        for tid, tn, v in zip(t.team_id, t.team, t[key]):
            if tid in team_ids:
                continue
            xs.append(scale(key, v, better)); ys.append(yl); hv.append(f"{tn}: {_v(v)}"); cd.append(["team", int(tid)])
    fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers", marker=dict(size=10, color=CROWD,
                             line=dict(color="#5d6780", width=1)), name="other teams", hovertext=hv,
                             hoverinfo="text", customdata=cd))
    main = ranks[ranks.team_id == team_ids[0]].iloc[0]
    row0 = t[t.team_id == team_ids[0]].iloc[0]
    comparing = len(team_ids) > 1
    # compared teams: a line from the main team's dot to theirs, coloured by whichever is better (Ben, 16 Nov)
    for i, tid in enumerate(team_ids[1:], start=1):
        rowc = t[t.team_id == tid].iloc[0]
        for (key, lab, better, _), yl in zip(metrics, labels):
            a, b = scale(key, row0[key], better), scale(key, rowc[key], better)
            if np.isnan(a) or np.isnan(b) or a == b:
                continue
            fig.add_trace(go.Scatter(x=[a, b], y=[yl, yl], mode="lines", showlegend=False, hoverinfo="skip",
                                     line=dict(color=MAIN if a > b else player_colour(i), width=5), opacity=0.85))
    for i, tid in enumerate(team_ids):
        row = t[t.team_id == tid].iloc[0]
        rk = ranks[ranks.team_id == tid].iloc[0]
        x, hover, colours = [], [], []
        for (key, lab, better, note), yl in zip(metrics, labels):
            nz = bool(rk[key + "_noisy"])
            c = (NOISY if nz else MAIN) if i == 0 else player_colour(i)
            x.append(scale(key, row[key], better))
            colours.append(c)
            if i == 0:
                lo, hi = scale(key, row[key + "_lo"], better), scale(key, row[key + "_hi"], better)
                if not (np.isnan(lo) or np.isnan(hi)):
                    fig.add_trace(go.Scatter(x=[max(min(lo, hi), 0), min(max(lo, hi), 100)], y=[yl, yl],
                                             mode="lines", line=dict(color=c, width=2 if comparing else 4),
                                             opacity=0.3 if comparing else 0.55, showlegend=False,
                                             hoverinfo="skip"))
            hover.append(f"<b>{row.team}</b><br>{lab}: {_v(row[key])} per match<br>rank {int(rk[key + '_rank'])}/"
                         f"{len(t)}{'<br>' + WARN + ' not clearly different from the league median' if nz else ''}"
                         f"{'<br><i>' + note + '</i>' if note else ''}")
        fig.add_trace(go.Scatter(
            x=x, y=labels, mode="markers", name=f"{row.team} ({row.matches} matches)", hovertext=hover,
            hoverinfo="text", customdata=[["team", int(tid)]] * len(x),
            marker=dict(size=16 if i == 0 else 12, color=colours, line=dict(width=1.5, color=BG if i else TEXT))))
    for (key, lab, *_), yl in zip(metrics, labels):
        nz = bool(main[key + "_noisy"])
        fig.add_annotation(x=1, xref="paper", xshift=16, y=yl, yref="y", xanchor="left", showarrow=False,
                           text=f"<b>{_v(row0[key])}</b> <span style='color:{MUTED}'>#{int(main[key + '_rank'])}"
                                f"/{len(t)}</span>{' ' + WARN if nz else ''}", font=dict(size=14,
                                                                                  color=NOISY if nz else TEXT))
    fig = _rows_layout(fig, labels, title, f"{len(t)} teams, per-match means | 0 = league's worst, 100 = best | "
                       f"line: 90% interval | grey ⚠: interval includes the league median, or one match | right: "
                       f"value per match and rank", len(metrics), right=130)
    fig.update_xaxes(title="position in the league range", range=[-4, 104])  # the best and worst teams sit at
    # exactly 0 and 100: without the margin their dots were cut in half by the axis edge
    return fig


def team_form(tm: pd.DataFrame, key: str, label: str, team_ids: list[int], names: dict[int, str]) -> go.Figure:
    fig = go.Figure()
    for i, tid in enumerate(team_ids):
        c = player_colour(i)
        g = tm[tm.team_id == tid].sort_values("date")
        fig.add_trace(go.Scatter(x=g.date, y=g[key], mode="lines+markers", name=names.get(tid, str(tid)),
                                 line=dict(color=c, width=2.5), marker=dict(size=12, color=c, line=dict(color=BG,
                                                                                                       width=1)),
                                 customdata=[["match", int(m)] for m in g.match_id],
                                 hovertext=[f"<b>{r} v {o}</b><br>{label}: {_v(v)}<br><i>click: open the match</i>"
                                            for r, o, v in zip(g.result, g.opponent, g[key])], hoverinfo="text"))
    fig.add_hline(y=tm[key].mean(), line_dash="dot", line_color=TEXT, opacity=0.5, annotation_text="league average",
                  annotation_font_color=MUTED)
    fig.update_yaxes(title=label, color=MUTED, gridcolor="#2a3142", fixedrange=True)
    fig.update_xaxes(color=MUTED, showgrid=False, fixedrange=True)
    fig = base_layout(fig, f"{label} match by match", "Hover for result and opponent | click a match to open it",
                      height=360, legend=True)
    _legend_top(fig)
    return fig


def team_quadrant(t: pd.DataFrame, kx: str, ky: str, lx: str, ly: str, team_ids: list[int]) -> go.Figure:
    """Every team on two measures; chosen teams in their colour with 90% whiskers. Axes fit the points, not the
    whiskers: possession's intervals span most of the league and squeezed every team into the middle (Ben, 16 Nov)."""
    height = 520
    xr, yr = L.axis_range(t[kx], 0.12), L.axis_range(t[ky], 0.12)
    chosen = t.team_id.isin(team_ids)
    prio = [1e9 if c else 0 for c in chosen]
    pos = L.place(t[kx], t[ky], list(t.team), xr, yr, height_px=height - 150, priority=prio, font=12,
                  point_px=(10 + 3 * t.matches.to_numpy()) / 2 + 1, whiskered=list(chosen)) \
        if xr and yr else [None] * len(t)
    colours = [player_colour(team_ids.index(tid)) if tid in team_ids else CROWD for tid in t.team_id]
    whisk = t[chosen]
    fig = go.Figure(go.Scatter(
        x=t[kx], y=t[ky], mode="markers+text", text=[n if q else "" for n, q in zip(t.team, pos)],
        textposition=[q or "top center" for q in pos], textfont=dict(size=12), cliponaxis=False,
        marker=dict(size=10 + 3 * t.matches, color=colours, line=dict(color=TEXT, width=1)),
        customdata=[["team", int(x)] for x in t.team_id], showlegend=False,
        hovertext=[f"<b>{n}</b> ({m} matches)<br>{lx}: {_v(a)} (90%: {_v(alo)}-{_v(ahi)})<br>{ly}: {_v(b)} "
                   f"(90%: {_v(blo)}-{_v(bhi)})<br><i>click: open the team</i>"
                   for n, m, a, b, alo, ahi, blo, bhi in zip(t.team, t.matches, t[kx], t[ky], t[kx + "_lo"],
                                                             t[kx + "_hi"], t[ky + "_lo"], t[ky + "_hi"])],
        hoverinfo="text"))
    for tid, r in zip(whisk.team_id, whisk.itertuples()):
        c = player_colour(team_ids.index(tid))
        fig.add_trace(go.Scatter(
            x=[getattr(r, kx)], y=[getattr(r, ky)], mode="markers", marker=dict(size=1, color=c), showlegend=False,
            hoverinfo="skip",
            error_x=dict(type="data", symmetric=False, array=[getattr(r, kx + "_hi") - getattr(r, kx)],
                         arrayminus=[getattr(r, kx) - getattr(r, kx + "_lo")], color=c, thickness=1.5),
            error_y=dict(type="data", symmetric=False, array=[getattr(r, ky + "_hi") - getattr(r, ky)],
                         arrayminus=[getattr(r, ky) - getattr(r, ky + "_lo")], color=c, thickness=1.5)))
    fig.add_vline(x=t[kx].median(), line_dash="dot", line_color=TEXT, opacity=0.4)
    fig.add_hline(y=t[ky].median(), line_dash="dot", line_color=TEXT, opacity=0.4)
    fig.update_xaxes(title=lx, color=MUTED, gridcolor="#2a3142", fixedrange=True, range=xr)
    fig.update_yaxes(title=ly, color=MUTED, gridcolor="#2a3142", fixedrange=True, range=yr)
    return base_layout(fig, f"{ly} vs {lx}", "Per-match means | size: matches | whiskers (chosen teams): 90% "
                       "intervals, cut at the axis edge | dotted: medians | hover any team for its interval",
                       height=height)


# every chart above is a pure function of its tables and options: remember built figures (pitch.figcache)
cache_figures(globals(), ["percentile_rows", "group_rows", "role_rows", "beeswarm", "quadrant", "history",
                          "team_rows", "team_form", "team_quadrant"])


BLOCK_COLOURS = {"high_block": "#EE6677", "defending_transition": "#EE8866", "medium_block": "#EEDD88",
                 "low_block": "#77AADD", "defending_quick_break": "#AA8866", "defending_direct": "#8E8E8E",
                 "defending_set_play": "#6E6E6E", "chaotic": "#4F4F4F"}
BLOCK_LABELS = {"high_block": "High block", "defending_transition": "Defending transition", "medium_block":
                "Medium block", "low_block": "Low block", "defending_quick_break": "Defending quick break",
                "defending_direct": "Defending direct", "defending_set_play": "Defending set play",
                "chaotic": "Chaotic"}


def block_shares(shares: pd.DataFrame, names: dict, highlight: list[int], title: str, sub: str) -> go.Figure:
    """Every team's time without the ball by SkillCorner phase, one 100% bar each, the pressing end (high block,
    defending transition) on the left, sorted by it; the league average on top; chosen teams in bold (Ben, 16 Nov:
    does a team counter-press or regroup at once?)."""
    order = ["high_block", "defending_transition", "medium_block", "low_block", "defending_quick_break",
             "defending_direct", "defending_set_play", "chaotic"]
    s = shares.copy()
    s["press"] = s.high_block + s.defending_transition
    s = s.sort_values("press", ascending=False)
    avg = s[order].mean()
    rows = [("League average", avg)] + [(names.get(int(t), str(t)), r[order]) for t, (_, r) in
                                         zip(s.team_id, s.iterrows())]
    bold = {names.get(int(t), str(t)) for t in highlight}
    ylab = [f"<b>{n}</b>" if n in bold or n == "League average" else n for n, _ in rows]
    fig = go.Figure()
    for ph in order:
        vals = [float(r[ph]) for _, r in rows]
        fig.add_trace(go.Bar(
            y=ylab, x=vals, orientation="h", name=BLOCK_LABELS[ph], marker=dict(color=BLOCK_COLOURS[ph],
                                                                                 line=dict(color=BG, width=1)),
            text=[f"{v:.0f}%" if v >= 8 else "" for v in vals], textposition="inside", insidetextanchor="middle",
            textangle=0, textfont=dict(color=BG, size=13),
            hovertext=[f"<b>{n}</b><br>{BLOCK_LABELS[ph]}: {v:.1f}% of the time without the ball"
                       for (n, _), v in zip(rows, vals)], hoverinfo="text"))
    fig.update_layout(barmode="stack", bargap=0.25)
    fig.update_xaxes(range=[0, 100], ticksuffix="%", fixedrange=True, gridcolor="rgba(150,160,180,0.15)")
    fig.update_yaxes(autorange="reversed", fixedrange=True, tickfont=dict(size=14))
    base_layout(fig, title, sub, height=120 + 30 * len(rows), legend=True)
    fig.update_layout(legend=dict(y=-0.08, font=dict(size=13)))
    return fig

"""Plotly charts for the player and team report pages. Large type (Ben, 13 Nov: the report text was too small);
every chart says its comparison group and sample, and marks values whose interval is too wide to read (checklist
§3 "signal or noise", §6)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from pitchside.football import stats as S

MAIN = "#33BBEE"
COMPARE = ["#EE7733", "#EE3377", "#CCBB44", "#009988"]
GREY = "#6b7385"
TEXT = "#e7eaf1"
WARN = "⚠"
FONT = 15


def _layout(fig: go.Figure, title: str, sub: str = "", height: int = 500) -> go.Figure:
    fig.update_layout(title={"text": f"{title}<br><sup style='color:#8d96ab'>{sub}</sup>", "font": {"size": 20}},
                      height=height, font={"size": FONT}, margin={"l": 10, "r": 20, "t": 80, "b": 40},
                      legend={"orientation": "h", "y": -0.08, "font": {"size": FONT}})
    return fig


# -- player -----------------------------------------------------------------------------------------------------------
def percentile_bars(rows: list[tuple[str, pd.Series, pd.Series]], metrics: list[S.Metric], n_group: int,
                    group_label: str) -> go.Figure:
    """One row per metric: the player's percentile (dot) and its 90% interval as a percentile range (line), with
    compared players as extra markers. rows = [(name, per-90 row, percentile row)], the first is the main player."""
    labels = [f"{m.group}: {m.label}" for m in metrics]
    fig = go.Figure()
    fig.add_vrect(x0=35, x1=65, fillcolor="#ffffff", opacity=0.04, line_width=0)
    for i, (name, prow, pct) in enumerate(rows):
        c = MAIN if i == 0 else COMPARE[(i - 1) % len(COMPARE)]
        x = [pct[m.key] for m in metrics]
        noisy = [bool(pct[m.key + "_noisy"]) for m in metrics]
        text = [f"{prow[m.key]:.2f}" if not np.isnan(prow[m.key]) else "-" for m in metrics]
        hover = [f"{name}<br>{m.label}: {prow[m.key]:.2f} per 90{' (%)' if m.kind == 'share' else ''}"
                 f"<br>percentile {pct[m.key]:.0f} (range {pct[m.key + '_plo']:.0f}-{pct[m.key + '_phi']:.0f})"
                 f"{'<br>' + WARN + ' noisy' if nz else ''}" for m, nz in zip(metrics, noisy)]
        if i == 0:
            for lab, m in zip(labels, metrics):
                lo, hi = pct[m.key + "_plo"], pct[m.key + "_phi"]
                if not (np.isnan(lo) or np.isnan(hi)):
                    fig.add_trace(go.Scatter(x=[lo, hi], y=[lab, lab], mode="lines", line={"color": c, "width": 3},
                                             opacity=0.45, showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(
            x=x, y=labels, mode="markers+text" if i == 0 else "markers", name=name, text=text,
            textposition="middle right", textfont={"size": 12, "color": TEXT}, hovertext=hover, hoverinfo="text",
            marker={"size": 15 if i == 0 else 12, "color": c, "symbol": ["circle-open" if nz else "circle"
                                                                          for nz in noisy] if i == 0 else "diamond",
                    "line": {"width": 2.5, "color": c}}))
    ticks = [f"{lab} {WARN}" if bool(rows[0][2][m.key + "_noisy"]) else lab for lab, m in zip(labels, metrics)]
    fig.update_yaxes(categoryorder="array", categoryarray=labels[::-1], tickvals=labels, ticktext=ticks)
    fig.update_xaxes(range=[-2, 108], title="percentile in comparison group", dtick=10)
    return _layout(fig, "Percentiles with 90% intervals",
                   f"vs {n_group} {group_label} | line: interval as a percentile range | hollow dot and {WARN}: noisy "
                   f"(range over {S.NOISY_RANGE:.0f} points, or under the minutes threshold) | labels: per-90 values",
                   height=max(500, 34 * len(metrics) + 140))


def group_ranges(gs: pd.DataFrame) -> go.Figure:
    """Metric groups: average percentile (dot) and the range of the group's metrics (line), balance labels."""
    fig = go.Figure()
    for _, r in gs.iloc[::-1].iterrows():
        fig.add_trace(go.Scatter(x=[r.lo, r.hi], y=[r.group, r.group], mode="lines", line={"color": GREY, "width": 3},
                                 showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=gs.avg, y=gs.group, mode="markers+text", marker={"size": 16, "color": MAIN},
                             text=[f"{a:.0f}  {b}{'  ' + WARN + str(n) if n else ''}"
                                   for a, b, n in zip(gs.avg, gs.balance, gs.noisy)],
                             textposition="middle right", showlegend=False))
    fig.update_xaxes(range=[0, 135], title="percentile")
    return _layout(fig, "Metric groups", f"Dot: average percentile | line: lowest to highest metric | Uneven: range "
                   f"over 50 | {WARN}n: noisy metrics in the group", height=60 * len(gs) + 140)


def role_bars(scores: pd.Series, roles: list[str], n: int) -> go.Figure:
    vals = [scores[r] for r in roles]
    ranks = [f"#{int(scores[r + '_rank'])}/{n}" if not np.isnan(scores[r + "_rank"]) else "" for r in roles]
    fig = go.Figure(go.Bar(x=vals, y=roles, orientation="h", marker_color=MAIN,
                           text=[f"{v:.0f}  {k}" for v, k in zip(vals, ranks)], textposition="outside"))
    fig.update_xaxes(range=[0, 130], title="role score (weighted mean percentile)")
    fig.update_yaxes(categoryorder="array", categoryarray=roles[::-1])
    return _layout(fig, "Role scores", f"Weights are a first draft, not fitted (stats.ROLES) | rank among {n}",
                   height=70 * len(roles) + 140)


def beeswarm(group: pd.DataFrame, metric: S.Metric, highlight: list[tuple[str, pd.Series]],
             group_label: str) -> go.Figure:
    """Every player in the group on one metric (jittered strip), the chosen players marked with their interval."""
    rng = np.random.default_rng(7)
    fig = go.Figure(go.Scatter(x=group[metric.key], y=rng.uniform(-0.35, 0.35, len(group)), mode="markers",
                               marker={"size": 11, "color": GREY, "opacity": 0.7}, name=group_label,
                               hovertext=group.short_name + " (" + group.minutes.round().astype(int).astype(str)
                               + " min)", hoverinfo="text+x"))
    for i, (name, row) in enumerate(highlight):
        c = MAIN if i == 0 else COMPARE[(i - 1) % len(COMPARE)]
        lo, hi = row.get(metric.key + "_lo", np.nan), row.get(metric.key + "_hi", np.nan)
        if not (np.isnan(lo) or np.isnan(hi)):
            fig.add_trace(go.Scatter(x=[lo, hi], y=[0.55 + 0.12 * i] * 2, mode="lines", line={"color": c, "width": 4},
                                     showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=[row[metric.key]], y=[0.55 + 0.12 * i], mode="markers", name=name,
                                 marker={"size": 18, "color": c, "symbol": "diamond", "line": {"width": 1,
                                                                                              "color": TEXT}}))
    fig.add_vline(x=group[metric.key].median(), line_dash="dot", line_color=TEXT, opacity=0.5)
    fig.update_yaxes(visible=False, range=[-0.6, 0.6 + 0.12 * len(highlight)])
    unit = "%" if metric.kind == "share" else "max" if metric.kind == "max" else "per 90"
    fig.update_xaxes(title=f"{metric.label} ({unit})")
    return _layout(fig, f"{metric.label}: where they sit", f"Grey: {len(group)} {group_label} | diamond and line: "
                   "value and 90% interval | dotted: group median", height=380)


def quadrant(group: pd.DataFrame, mx: S.Metric, my: S.Metric, highlight: list[tuple[str, pd.Series]],
             group_label: str) -> go.Figure:
    fig = go.Figure(go.Scatter(
        x=group[mx.key], y=group[my.key], mode="markers+text", text=group.short_name, textposition="top center",
        textfont={"size": 11, "color": "#8d96ab"}, marker={"size": 8 + group.minutes / group.minutes.max() * 14,
                                                           "color": GREY, "opacity": 0.75},
        name=f"{group_label} (size: minutes)", hovertext=group.short_name, hoverinfo="text+x+y"))
    for i, (name, row) in enumerate(highlight):
        c = MAIN if i == 0 else COMPARE[(i - 1) % len(COMPARE)]
        fig.add_trace(go.Scatter(
            x=[row[mx.key]], y=[row[my.key]], mode="markers", name=name,
            error_x={"type": "data", "symmetric": False, "array": [row.get(mx.key + "_hi", np.nan) - row[mx.key]],
                     "arrayminus": [row[mx.key] - row.get(mx.key + "_lo", np.nan)], "color": c, "thickness": 1.5},
            error_y={"type": "data", "symmetric": False, "array": [row.get(my.key + "_hi", np.nan) - row[my.key]],
                     "arrayminus": [row[my.key] - row.get(my.key + "_lo", np.nan)], "color": c, "thickness": 1.5},
            marker={"size": 20, "color": c, "symbol": "diamond", "line": {"width": 1, "color": TEXT}}))
    fig.add_vline(x=group[mx.key].median(), line_dash="dot", line_color=TEXT, opacity=0.4)
    fig.add_hline(y=group[my.key].median(), line_dash="dot", line_color=TEXT, opacity=0.4)
    fig.update_xaxes(title=mx.label)
    fig.update_yaxes(title=my.label)
    return _layout(fig, f"{my.label} vs {mx.label}", "Dotted: group medians | whiskers: 90% intervals", height=620)


def history(pm: pd.DataFrame, metric: S.Metric, group_median: float, names: dict[int, str]) -> go.Figure:
    """The metric per match (per 90 for counts and sums), in date order, per player; dotted line: group median."""
    fig = go.Figure()
    for i, (pid, g) in enumerate(pm.sort_values("date").groupby("player_id", sort=False)):
        c = MAIN if i == 0 else COMPARE[(i - 1) % len(COMPARE)]
        if metric.kind == "share":
            y = 100 * g[metric.num] / g[metric.den].replace(0, np.nan)
        elif metric.kind == "max":
            y = g[metric.num]
        else:
            y = g[metric.num] * 90 / g.minutes.clip(lower=1)
        fig.add_trace(go.Scatter(
            x=g.date, y=y, mode="lines+markers", name=names.get(pid, str(pid)), line={"color": c, "width": 2.5},
            marker={"size": 8 + g.minutes / 10, "color": c, "opacity": 0.85},
            hovertext=g.label + "<br>" + g.minutes.round().astype(int).astype(str) + " min", hoverinfo="text+y"))
    fig.add_hline(y=group_median, line_dash="dot", line_color=TEXT, opacity=0.5, annotation_text="group median")
    fig.update_yaxes(title=metric.label + (" per 90" if metric.kind in ("count", "sum") else ""))
    return _layout(fig, f"{metric.label} match by match", "Marker size: minutes played (short appearances swing "
                   "per-90 values most)", height=420)


# -- team -------------------------------------------------------------------------------------------------------------
def team_dots(t: pd.DataFrame, ranks: pd.DataFrame, team_ids: list[int]) -> go.Figure:
    """Each team metric scaled to its league range (0 = worst, 100 = best): all teams grey, chosen teams coloured
    with their 90% interval; ⚠ when the interval includes the league median."""
    labels = [lab for _, lab, _, _ in S.TEAM_METRICS]
    fig = go.Figure()
    def scale(key, v, better):
        lo, hi = t[key].min(), t[key].max()
        s = 100 * (v - lo) / (hi - lo) if hi > lo else 50
        return s if better > 0 else 100 - s
    xs, ys = [], []
    for key, lab, better, _ in S.TEAM_METRICS:
        for v in t[key]:
            xs.append(scale(key, v, better)); ys.append(lab)
    fig.add_trace(go.Scatter(x=xs, y=ys, mode="markers", marker={"size": 10, "color": GREY, "opacity": 0.6},
                             name="all teams", hoverinfo="skip"))
    for i, tid in enumerate(team_ids):
        c = MAIN if i == 0 else COMPARE[(i - 1) % len(COMPARE)]
        row = t[t.team_id == tid].iloc[0]
        rk = ranks[ranks.team_id == tid].iloc[0]
        x, hover = [], []
        for key, lab, better, _ in S.TEAM_METRICS:
            x.append(scale(key, row[key], better))
            lo, hi = scale(key, row[key + "_lo"], better), scale(key, row[key + "_hi"], better)
            if not (np.isnan(lo) or np.isnan(hi)):
                fig.add_trace(go.Scatter(x=[lo, hi], y=[lab, lab], mode="lines", line={"color": c, "width": 3},
                                         opacity=0.45, showlegend=False, hoverinfo="skip"))
            hover.append(f"{row.team}<br>{lab}: {row[key]:.2f} per match<br>rank {int(rk[key + '_rank'])}/{len(t)}"
                         f"{'<br>' + WARN + ' not clearly different from the league median' if rk[key + '_noisy'] else ''}")
        fig.add_trace(go.Scatter(
            x=x, y=labels, mode="markers+text" if i == 0 else "markers", name=f"{row.team} ({row.matches} matches)",
            text=[f"{row[k]:.1f} #{int(rk[k + '_rank'])}" for k, *_ in S.TEAM_METRICS], textposition="middle right",
            textfont={"size": 12}, hovertext=hover, hoverinfo="text",
            marker={"size": 16 if i == 0 else 13, "color": c, "symbol": "circle" if i == 0 else "diamond"}))
    main = ranks[ranks.team_id == team_ids[0]].iloc[0]
    ticks = [f"{lab} {WARN}" if main[k + "_noisy"] else lab for k, lab, *_ in S.TEAM_METRICS]
    fig.update_yaxes(categoryorder="array", categoryarray=labels[::-1], tickvals=labels, ticktext=ticks)
    fig.update_xaxes(range=[-3, 118], title="position in the league range (0 worst, 100 best), per-match means")
    return _layout(fig, "Team profile vs the league",
                   f"{len(t)} teams | label: value per match and rank | line: 90% interval | {WARN}: interval includes "
                   "the league median, or one match only", height=34 * len(labels) + 160)


def team_form(tm: pd.DataFrame, key: str, label: str, team_ids: list[int], names: dict[int, str]) -> go.Figure:
    fig = go.Figure()
    for i, tid in enumerate(team_ids):
        c = MAIN if i == 0 else COMPARE[(i - 1) % len(COMPARE)]
        g = tm[tm.team_id == tid].sort_values("date")
        fig.add_trace(go.Scatter(x=g.date, y=g[key], mode="lines+markers+text", name=names.get(tid, str(tid)),
                                 text=g.result + " v " + g.opponent, textposition="top center", textfont={"size": 11},
                                 line={"color": c, "width": 2.5}, marker={"size": 11, "color": c}))
    fig.add_hline(y=tm[key].mean(), line_dash="dot", line_color=TEXT, opacity=0.5, annotation_text="league average")
    fig.update_yaxes(title=label)
    return _layout(fig, f"{label} match by match", "Labels: result and opponent", height=420)


def team_quadrant(t: pd.DataFrame, kx: str, ky: str, lx: str, ly: str, team_ids: list[int]) -> go.Figure:
    colours = [MAIN if tid == team_ids[0] else COMPARE[(team_ids.index(tid) - 1) % len(COMPARE)]
               if tid in team_ids else GREY for tid in t.team_id]
    fig = go.Figure(go.Scatter(x=t[kx], y=t[ky], mode="markers+text", text=t.team, textposition="top center",
                               marker={"size": 10 + 3 * t.matches, "color": colours},
                               error_x={"type": "data", "symmetric": False, "array": t[kx + "_hi"] - t[kx],
                                        "arrayminus": t[kx] - t[kx + "_lo"], "color": GREY, "thickness": 1},
                               error_y={"type": "data", "symmetric": False, "array": t[ky + "_hi"] - t[ky],
                                        "arrayminus": t[ky] - t[ky + "_lo"], "color": GREY, "thickness": 1}))
    fig.add_vline(x=t[kx].median(), line_dash="dot", line_color=TEXT, opacity=0.4)
    fig.add_hline(y=t[ky].median(), line_dash="dot", line_color=TEXT, opacity=0.4)
    fig.update_xaxes(title=lx)
    fig.update_yaxes(title=ly)
    return _layout(fig, f"{ly} vs {lx}", "Per-match means | size: matches | whiskers: 90% intervals | dotted: "
                   "medians", height=600)

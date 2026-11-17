"""Player and team report figures drawn with mplsoccer: the percentile pizza, and team pitch maps across matches.
(The interactive charts, percentile bars, beeswarm, scatter and history, are plotly, in `app/report_charts.py`.)"""
from __future__ import annotations

import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Patch
from mplsoccer import PyPizza

from . import report as R
from . import report_fig as F
from . import stats as S
from ..style import AWAY, HOME, MUTED

# The pizza shows 18 metrics (more and the labels collide); every metric is in the bars and the table.
PIZZA_KEYS = ["passes", "pass_pct", "pass_oe", "final_third", "line_breaks", "carries", "xthreat", "box_passes",
              "shots", "runs", "runs_behind", "options", "pressures", "eng_regains", "regains", "losses", "distance",
              "hsr"]
TIERS = [(90, "#0077BB", "Elite (90+)"), (65, "#009988", "Above average (65-90)"),
         (35, "#CCBB44", "Average (35-65)"), (0, "#CC3311", "Below average (<35)")]


def tier(p: float) -> str:
    for lo, c, _ in TIERS:
        if p >= lo:
            return c
    return TIERS[-1][1]


def _fmt90(v: float) -> str:
    return "-" if np.isnan(v) else (f"{v:.2f}" if abs(v) < 10 else f"{v:.0f}")


CATEGORY = {"Passing": "#77AADD", "Progression": "#99DDFF", "Chance creation": "#44BB99", "Movement": "#EEDD88",
            "Defending": "#EE8866", "Ball security": "#FFAABB", "Physical": "#BBCC33"}   # = app/report_charts.py
NOISY = MUTED
VALUE_RING = 100   # radius (of 100) of the value labels: the outer circle
MAIN, COMPARE = HOME, AWAY   # = app/report_charts.py player colours


def _wrap(text: str, width: int = 13) -> str:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return "\n".join(lines + [cur])


def pizza(player: pd.Series, pct: pd.Series, metrics: list[S.Metric], n_group: int, group_label: str,
          compare: tuple[pd.Series, pd.Series] | None = None):
    """Percentile pizza (Ben's "waffle"): slice length = percentile in the comparison group, colour = metric
    category, label = the value (per 90 for counts and distances, % for shares, km/h for top speed). Noisy metrics
    (interval too wide, or under the minutes threshold) are hatched and faded, with "!" on the name."""
    noisy = [bool(pct[m.key + "_noisy"]) for m in metrics]
    # slice size is always "better" (a lower-is-better metric is flipped); its name says so (Ben, 16 Nov)
    params = [_wrap(m.label + (" (fewer = better)" if m.better < 0 else "") + (" !" if nz else ""))
              for m, nz in zip(metrics, noisy)]
    vals = [0 if np.isnan(pct[m.key]) else round(float(pct[m.key])) for m in metrics]
    alt = [_fmt90(player[m.key]) for m in metrics]
    baker = PyPizza(params=params, background_color=F.BG, straight_line_color=F.LINE, straight_line_lw=1,
                    last_circle_color=F.LINE, last_circle_lw=1.5, other_circle_lw=0.8, other_circle_color=F.LINE,
                    inner_circle_size=12)
    # Comparing (Ben, 16 Nov: "find a better way to compare"): one colour per player, the compared player's slices
    # translucent orange over the main player's cyan, both values on the outer rings; categories stay in the names.
    # Alone, slices take their category colour.
    colours = [MAIN] * len(metrics) if compare is not None else [CATEGORY.get(m.group, MAIN) for m in metrics]
    kw = dict(values=vals, alt_text_values=alt, figsize=(12, 15.4), param_location=125, slice_colors=colours,
              value_colors=[F.BG] * len(vals), value_bck_colors=colours, blank_alpha=0.22,
              kwargs_slices=dict(edgecolor=F.BG, zorder=2, linewidth=1.5),
              kwargs_params=dict(color=F.TEXT, fontsize=20, va="center", linespacing=0.95),
              kwargs_values=dict(color=F.BG, fontsize=18, fontweight="bold", zorder=3,
                                 bbox=dict(edgecolor=F.BG, boxstyle="round,pad=0.25", lw=1)))
    fig, ax = baker.make_pizza(**kw)
    # Value labels all sit on one ring at the outer edge (Ben, 16 Nov: at the slice tips short slices crowded the
    # centre and overlapped; pushed out to a minimum radius they floated mid-air). The slice length shows the
    # percentile; the ring is where to read the value.
    for t in baker.get_value_texts():
        t.set_position((t.get_position()[0], VALUE_RING))
    for txt, m in zip(baker.get_param_texts(), metrics):   # names in their category colour
        txt.set_color(CATEGORY.get(m.group, F.TEXT))
    slices = [p for p in ax.patches if p.get_zorder() == 2][:len(metrics)]
    if compare is not None:
        # Side by side (Ben, 16 Nov: "find a better way to compare"; an overlay blended the two colours into mud):
        # each slice splits in two, the main player's half in cyan and the compared player's in orange (clockwise),
        # each with its value above it on the outer ring.
        cpct = compare[1]
        for sl, t, m, v in zip(slices, baker.get_value_texts(), metrics, vals):
            x0, w, bottom, h = sl.get_x(), sl.get_width(), sl.get_y(), sl.get_height()
            per = h / v if v else 1.0
            sl.set_width(w / 2)
            cv = cpct[m.key]
            cv = 0.0 if np.isnan(cv) else float(cv)
            bar = ax.bar(x0 + w * 0.75, cv * per, width=w / 2, bottom=bottom, color=COMPARE, edgecolor=F.BG,
                         linewidth=1.5, zorder=2)[0]
            if bool(cpct[m.key + "_noisy"]):
                bar.set_hatch("///")
                bar.set_alpha(0.5)
            t.set_position((x0 + w * 0.25, VALUE_RING))
            t.set_fontsize(15)
            ax.text(x0 + w * 0.75, VALUE_RING, _fmt90(compare[0][m.key]), ha="center", va="center", fontsize=15,
                    fontweight="bold", color=F.BG, zorder=3,
                    bbox=dict(facecolor=COMPARE, edgecolor=F.BG, boxstyle="round,pad=0.25", lw=1))
    # noisy slices: hatched and faded, keeping their colour (Ben, 16 Nov)
    for slice_, nz in zip(slices, noisy):
        if nz:
            slice_.set_hatch("///")
            slice_.set_alpha(0.5)
    num = f"#{int(player['number'])} " if pd.notna(player.get("number")) else ""
    fig.text(0.5, 0.977, f"{num}{player['name']}".upper(), ha="center", color=F.TEXT, fontsize=26, fontweight="bold")
    fig.text(0.5, 0.95, f"{player['roles']} | {player['matches']} matches, {player['minutes']:.0f} min | "
             f"vs {n_group} {group_label}", ha="center", color=F.MUTED, fontsize=16)
    groups = list(dict.fromkeys(m.group for m in metrics))
    if compare is not None:
        cnum = f"#{int(compare[0]['number'])} " if pd.notna(compare[0].get("number")) else ""
        handles = [Patch(color=MAIN, label=f"{num}{player['short_name']}"),
                   Patch(color=COMPARE, label=f"{cnum}{compare[0]['short_name']}")]
        ncol = 3
    else:
        handles = [Patch(color=CATEGORY[g], label=g) for g in groups]
        ncol = 4
    handles.append(Patch(facecolor="none", edgecolor=F.TEXT, hatch="///", label="! noisy (interval too wide)"))
    # the pizza sits higher and the legend and caption lower, so the bottom names never run into them (Ben, 16 Nov)
    ax.set_position([0.06, 0.135, 0.88, 0.76])
    fig.legend(handles=handles, loc="lower center", ncol=ncol, frameon=False, labelcolor=F.TEXT, fontsize=15,
               bbox_to_anchor=(0.5, 0.0))
    fig.text(0.5, 0.058, "Slice: percentile in the comparison group (longer = better). Label: per 90 (counts, "
             "distances), % (shares), km/h (top speed). Names coloured by category.", ha="center", color=F.MUTED,
             fontsize=14)
    return fig


def pizza_png(*args, **kwargs) -> bytes:
    return F._to_png(pizza(*args, **kwargs), dpi=90)


# -- team maps across matches ---------------------------------------------------------------------------------------
def _team_matches(db, team_id: int) -> list[int]:
    return [int(m) for m in db.df(f"""SELECT match_id FROM matches WHERE {int(team_id)} IN (home_team_id,
                                     away_team_id) ORDER BY date""").match_id]


def _team_passes(db, team_id: int) -> pd.DataFrame:
    parts = [R.passes(db, m) for m in _team_matches(db, team_id)]
    p = pd.concat(parts) if parts else pd.DataFrame()
    return p[p.team_id == team_id]


def _dims(db) -> tuple[float, float]:
    d = db.df("SELECT avg(pitch_length) l, avg(pitch_width) w FROM matches")
    return float(d.l.iloc[0]), float(d.w.iloc[0])


def _pitch_all(db, half: bool = False):
    return F._pitch(_dims(db), half=half)


def team_flow(ax, db, team_id, colour, name) -> None:
    """Ben's flow field: where completed passes start (shading) and their average direction in each zone (arrows)."""
    pitch = _pitch_all(db)
    pitch.draw(ax=ax)
    p = _team_passes(db, team_id)
    p = p[p.complete]
    n = len(_team_matches(db, team_id))
    st = pitch.bin_statistic(p.x0, p.y0, statistic="count", bins=(6, 4))
    pitch.heatmap(st, ax=ax, cmap=LinearSegmentedColormap.from_list("f", [F.PANEL, colour]), edgecolors=F.BG,
                  alpha=0.75)
    p = p.assign(dx=p.x1 - p.x0, dy=p.y1 - p.y0, bx=np.clip(np.digitize(p.x0, st["x_grid"][0][1:-1]), 0, 5),
                 by=np.clip(np.digitize(p.y0, st["y_grid"][:, 0][1:-1]), 0, 3))
    # Arrows (Ben, 16 Nov: "make arrows better"): a filled head and a dark outline so they read on any shade; the
    # direction is the zone's average pass direction, the length how consistent it is (all passes one way = full
    # length), the width how many passes start there.
    from matplotlib import patheffects
    cell_w = float(np.diff(st["x_grid"][0])[0])
    cell_h = float(abs(np.diff(st["y_grid"][:, 0])[0]))
    top = p.groupby(["bx", "by"]).size().max() or 1
    for (bx, by), g in p.groupby(["bx", "by"]):
        cx, cy = st["cx"][by, bx], st["cy"][by, bx]
        num_y = cy - 0.36 * cell_h    # the number sits at the zone's lower edge, the arrow above it
        cy = cy + 0.08 * cell_h
        dx, dy = g.dx.mean(), g.dy.mean()
        mag = float(np.hypot(dx, dy))
        if mag < 1e-6:
            continue
        consistency = mag / max(float(np.hypot(g.dx, g.dy).mean()), 1e-6)
        half = min(0.42 * cell_w, 0.3 * cell_h) * float(np.clip(consistency, 0.45, 1.0)) * 1.25
        ux, uy = dx / mag, dy / mag
        lw = 1.0 + 6.0 * len(g) / top   # 1 to 7 pt: thickness must read at a glance (Ben, 16 Nov)
        ax.annotate("", xy=(cx + ux * half, cy + uy * half), xytext=(cx - ux * half, cy - uy * half), zorder=3,
                    arrowprops=dict(arrowstyle=f"-|>,head_length={0.35 + 0.05 * lw:.2f},head_width={0.2 + 0.035 * lw:.2f}",
                                    color=F.TEXT, lw=lw, shrinkA=0, shrinkB=0,
                                    path_effects=[patheffects.withStroke(linewidth=lw + 2.5, foreground=F.BG)]))
        pitch.annotate(f"{len(g) / n:.0f}", (cx, num_y), color=F.MUTED, fontsize=F.FS_SMALL, ha="center", ax=ax,
                       va="center",
                       path_effects=[patheffects.withStroke(linewidth=3, foreground=F.BG)])
    F._title(ax, f"{name}: pass flow", f"Shading, number: completed passes started per zone, per match ({n}) | "
             "arrow: average direction; longer = more one-way, thicker = busier")
    F._arrow_hint(ax)


def team_xthreat(ax, db, team_id, colour, name) -> None:
    pitch = _pitch_all(db)
    pitch.draw(ax=ax)
    p = _team_passes(db, team_id)
    p = p[p.complete & p.xthreat.notna()]
    n = len(_team_matches(db, team_id))
    st = pitch.bin_statistic(p.x0, p.y0, values=p.xthreat / max(n, 1), statistic="sum", bins=(6, 4))
    st["statistic"] = np.nan_to_num(st["statistic"])
    pitch.heatmap(st, ax=ax, cmap=LinearSegmentedColormap.from_list("t", [F.PANEL, colour]), edgecolors=F.BG,
                  vmin=0)
    pitch.label_heatmap(st, color=F.TEXT, fontsize=F.FS_TEXT, ax=ax, ha="center", va="center", str_format="{:.2f}",
                        exclude_zeros=True)
    F._title(ax, f"{name}: where xThreat came from", f"Per match, by where the completed pass started | {n} matches")
    F._arrow_hint(ax)


def team_shots(ax, db, team_id, colour, name, against: bool = False) -> None:
    pitch = _pitch_all(db, half=True)
    pitch.draw(ax=ax)
    rows = []
    for mid in _team_matches(db, team_id):
        s = R.shots(db, mid)
        rows.append(s[(s.team_id != team_id) if against else (s.team_id == team_id)])
    s = pd.concat(rows) if rows else pd.DataFrame(columns=["x", "y", "goal"])
    c = F.GREY if against else colour
    pitch.scatter(s[~s.goal].x, s[~s.goal].y, s=90, color=c, alpha=0.55, edgecolors=F.TEXT, linewidth=0.5, ax=ax)
    pitch.scatter(s[s.goal].x, s[s.goal].y, s=300, marker="football", ax=ax, zorder=4)
    n = len(_team_matches(db, team_id))
    F._title(ax, f"{name}: shots {'against' if against else 'for'}",
                 f"{len(s)} shots in {n} matches ({len(s) / max(n, 1):.1f} per match), {int(s.goal.sum())} scored "
                 "(events) | no xG")


def team_shape(ax, db, team_id, colour, name, state: str) -> None:
    """Average position by role across the team's matches (in or out of possession), from tracking."""
    pitch = _pitch_all(db)
    pitch.draw(ax=ax)
    d = R._DIR.format(t="p.team_id", p="p.period")
    poss = "=" if state == "in" else "<>"
    s = db.df(f"""
        SELECT l.role_acronym, avg(p.x_s * {d}) AS x, avg(p.y_s * {d}) AS y, count(DISTINCT p.match_id) AS matches,
               avg(p.detected::INT) AS seen
        FROM positions p JOIN matches m USING (match_id)
        JOIN frames f ON f.match_id = p.match_id AND f.frame = p.frame
        JOIN lineups l ON l.match_id = p.match_id AND l.player_id = p.player_id
        WHERE p.team_id = {int(team_id)} AND f.possession_team_id IS NOT NULL
          AND f.possession_team_id {poss} {int(team_id)} AND p.frame % 5 = 0
        GROUP BY 1 HAVING count(*) > 600""")
    out = s[s.role_acronym != "GK"]
    if len(out) >= 3:
        pitch.polygon(pitch.convexhull(out.x, out.y), ax=ax, edgecolor=colour, facecolor=colour, alpha=0.12)
    pitch.scatter(s.x, s.y, s=700, color=colour, edgecolors=F.TEXT, linewidth=1.2, ax=ax, zorder=3)
    for _, r in s.iterrows():
        pitch.annotate(r.role_acronym, (r.x, r.y), ha="center", va="center", color=F.BG, fontsize=F.FS_SMALL,
                       fontweight="bold", ax=ax, zorder=4)
    label = "in possession" if state == "in" else "out of possession"
    F._title(ax, f"{name}: average shape {label}",
             f"By SkillCorner role, all matches (roles with 1+ min) | {100 * s.seen.mean():.0f}% seen")
    F._arrow_hint(ax)


TEAM_MAPS = {"flow": team_flow, "xthreat": team_xthreat, "shots_for": team_shots,
             "shots_against": lambda ax, db, t, c, n: team_shots(ax, db, t, c, n, against=True),
             "shape_in": lambda ax, db, t, c, n: team_shape(ax, db, t, c, n, "in"),
             "shape_out": lambda ax, db, t, c, n: team_shape(ax, db, t, c, n, "out")}


def team_png(kind: str, db, team_id: int, colour: str, name: str) -> bytes:
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6.4, 5.0) if kind.startswith("shots") else (10, 7.2), facecolor=F.BG)
    TEAM_MAPS[kind](ax, db, team_id, colour, name)
    return F._to_png(fig)

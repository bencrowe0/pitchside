"""The match report as one shareable figure (mplsoccer on matplotlib): header, summary table, and pitch panels for
both teams (pass network, passes into the final third and box, xThreat zones, defensive engagements, shots) plus a
game-control timeline. Each team is drawn attacking left to right.

Colours are a fixed colour-blind-safe pair (Paul Tol's "vibrant" cyan and orange), not kit colours: several kits
(black, navy, white) vanish on the dark background or clash with each other.
"""
from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.gridspec import GridSpec  # noqa: E402
from mplsoccer import Pitch  # noqa: E402

from . import report as R  # noqa: E402

BG = "#141821"
PANEL = "#1c2230"
LINE = "#5a6478"
TEXT = "#e7eaf1"
MUTED = "#8d96ab"
HOME = "#33BBEE"
AWAY = "#EE7733"
GREY = "#6b7385"
SOURCE = "Data: SkillCorner open data, A-League 2024/25 (cleaned in analytics-cup-2). Made with pitchside."


def _pitch(m: R.MatchInfo, half: bool = False) -> Pitch:
    return Pitch(pitch_type="skillcorner", pitch_length=m.length, pitch_width=m.width, half=half,
                 pitch_color=PANEL, line_color=LINE, linewidth=1, goal_type="box", pad_top=2, pad_bottom=2)


def _title(ax, text: str, sub: str = "") -> None:
    ax.set_title(text.upper(), color=TEXT, fontsize=11, fontweight="bold", loc="left", pad=14)
    if sub:
        ax.text(0, 1.01, sub, transform=ax.transAxes, color=MUTED, fontsize=8.5, va="bottom")


def _fmt(v) -> str:
    if isinstance(v, str):
        return v
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "-"
    if isinstance(v, (int, np.integer)):
        return str(int(v))
    return f"{v:.2f}" if abs(v) < 10 else f"{v:.1f}"


def _arrow_hint(ax) -> None:
    ax.annotate("", xy=(0.62, -0.035), xytext=(0.38, -0.035), xycoords="axes fraction",
                arrowprops={"arrowstyle": "->", "color": MUTED, "lw": 1})
    ax.text(0.5, -0.075, "attacking", transform=ax.transAxes, ha="center", color=MUTED, fontsize=7.5)


# -- panels ---------------------------------------------------------------------------------------------------------
def pass_network(ax, db, m, team_id, colour) -> None:
    pitch = _pitch(m)
    pitch.draw(ax=ax)
    nodes, edges, meta = R.pass_network(db, m.match_id, team_id)
    edges = edges[edges.n >= 3].merge(nodes[["player_id", "x", "y"]], on="player_id") \
        .merge(nodes[["player_id", "x", "y"]].rename(columns={"player_id": "target_id", "x": "x2", "y": "y2"}),
               on="target_id")
    if len(edges):
        w = 1 + 7 * edges.n / edges.n.max()
        alpha = 0.25 + 0.6 * edges.n / edges.n.max()
        for (_, e), lw, a in zip(edges.iterrows(), w, alpha):
            pitch.lines(e.x, e.y, e.x2, e.y2, lw=lw, color=colour, alpha=float(a), zorder=2, ax=ax)
    size = 120 + 900 * nodes.touches / max(nodes.touches.max(), 1)
    pitch.scatter(nodes.x, nodes.y, s=size, color=colour, edgecolors=TEXT, linewidth=1, zorder=3, ax=ax)
    for _, n in nodes.iterrows():
        pitch.annotate(str(int(n.number)) if pd.notna(n.number) else "", (n.x, n.y), ha="center", va="center",
                       color=BG, fontsize=8, fontweight="bold", zorder=4, ax=ax)
    seen = 100 * nodes.seen_share.mean() if len(nodes) else np.nan
    _title(ax, f"{m.name(team_id)}: pass network",
           f"{meta['from_min']:.0f}'-{meta['to_min']:.0f}' (longest spell, same XI) | {meta['passes']} passes | "
           f"lines 3+ | size: touches | {seen:.0f}% seen")
    _arrow_hint(ax)


def final_third(ax, db, m, team_id, colour) -> None:
    pitch = _pitch(m)
    pitch.draw(ax=ax)
    p = R.passes(db, m.match_id)
    p = p[(p.team_id == team_id) & (p.into_final_third | p.into_box)]
    for done, a, lw in ((False, 0.35, 1), (True, 0.9, 1.5)):
        q = p[p.complete == done]
        pitch.arrows(q.x0, q.y0, q.x1, q.y1, width=lw, headwidth=4, headlength=4,
                     color=colour if done else GREY, alpha=a, zorder=2, ax=ax)
    ft, bx = p[p.into_final_third], p[p.into_box]
    _title(ax, f"{m.name(team_id)}: passes into final third and box",
           f"Final third {int(ft.complete.sum())}/{len(ft)} | box {int(bx.complete.sum())}/{len(bx)} "
           f"(completed in colour, incomplete grey)")
    _arrow_hint(ax)


def xthreat_zones(ax, db, m, team_id, colour) -> None:
    pitch = _pitch(m)
    pitch.draw(ax=ax)
    p = R.passes(db, m.match_id)
    p = p[(p.team_id == team_id) & p.complete & p.xthreat.notna()]
    stats = pitch.bin_statistic(p.x0, p.y0, values=p.xthreat, statistic="sum", bins=(6, 4))
    stats["statistic"] = np.nan_to_num(stats["statistic"])
    cmap = LinearSegmentedColormap.from_list("t", [PANEL, colour])
    pitch.heatmap(stats, ax=ax, cmap=cmap, edgecolors=BG, vmin=0, vmax=max(stats["statistic"].max(), 1e-9))
    pitch.label_heatmap(stats, color=TEXT, fontsize=8, ax=ax, ha="center", va="center", str_format="{:.2f}",
                        exclude_zeros=True)
    _title(ax, f"{m.name(team_id)}: where xThreat came from",
           f"SkillCorner xThreat of completed passes, summed by where the pass started | total {p.xthreat.sum():.2f}")
    _arrow_hint(ax)


def defending(ax, db, m, team_id, colour) -> None:
    pitch = _pitch(m)
    pitch.draw(ax=ax)
    e = R.engagements(db, m.match_id)
    e = e[e.team_id == team_id]
    styles = {"none": dict(s=10, color=GREY, alpha=0.35), "disruption": dict(s=26, facecolors="none",
                                                                            edgecolors=colour, linewidth=1),
              "foul": dict(s=30, marker="x", color=TEXT), "regain": dict(s=30, color=colour, edgecolors=TEXT,
                                                                       linewidth=0.5)}
    for k, st in styles.items():
        q = e[e.outcome == k]
        pitch.scatter(q.x, q.y, ax=ax, zorder=3, label=f"{k} ({len(q)})", **st)
    x_hr = m.length / 2 - R.HIGH_REGAIN_M
    ax.axvline(x_hr, color=MUTED, lw=0.8, ls="--", zorder=1)
    r = R.regains(db, m.match_id)
    hr = int(((r.team_id == team_id) & (r.x >= x_hr)).sum())
    ax.legend(loc="lower left", fontsize=7, frameon=False, labelcolor=TEXT, ncol=4, bbox_to_anchor=(0, -0.13))
    _title(ax, f"{m.name(team_id)}: on-ball engagements",
           f"{len(e)} engagements by outcome | dashed: {R.HIGH_REGAIN_M:.0f} m from goal, {hr} high regains")


def shot_map(ax, db, m, team_id, colour) -> None:
    pitch = _pitch(m, half=True)
    pitch.draw(ax=ax)
    s = R.shots(db, m.match_id)
    s = s[s.team_id == team_id]
    miss, goal = s[~s.goal], s[s.goal]
    pitch.scatter(miss.x, miss.y, s=70, color=colour, alpha=0.55, edgecolors=TEXT, linewidth=0.5, ax=ax, zorder=3)
    pitch.scatter(goal.x, goal.y, s=260, marker="football", ax=ax, zorder=4)
    for _, g in goal.iterrows():
        pitch.annotate(f"{g.player} {int(g.minute)}'", (g.x, g.y - 3), color=TEXT, fontsize=8, ha="center",
                       va="top", ax=ax, zorder=5)
    _title(ax, f"{m.name(team_id)}: shots",
           f"{len(s)} shots, {len(goal)} scored (events) | no xG in this data, so shots are unweighted")


def timeline(ax, db, m) -> None:
    t = R.timeline(db, m.match_id)
    h = t[t.team_id == m.home_id].set_index("minute")["rolling"]
    a = t[t.team_id == m.away_id].set_index("minute")["rolling"]
    diff = (h - a).fillna(0)
    x = diff.index.values
    ax.set_facecolor(PANEL)
    ax.fill_between(x, 0, diff.clip(lower=0), color=HOME, alpha=0.75, step="mid", lw=0)
    ax.fill_between(x, 0, diff.clip(upper=0), color=AWAY, alpha=0.75, step="mid", lw=0)
    ax.axhline(0, color=LINE, lw=0.8)
    ax.axvline(45, color=MUTED, lw=0.6, ls=":")
    top = max(abs(diff).max(), 0.05) * 1.15
    ax.set_ylim(-top, top)
    for _, g in R.goals(db, m.match_id).iterrows():
        c = HOME if g.team_id == m.home_id else AWAY
        ax.axvline(g.minute, color=c, lw=1.5)
        who = "own goal" if g.own_goal else (g.player if isinstance(g.player, str) else "goal")
        ax.text(g.minute, top * (0.85 if g.team_id == m.home_id else -0.85), f" {who} {int(g.minute)}'",
                color=TEXT, fontsize=7.5, va="center", ha="left")
    ax.tick_params(colors=MUTED, labelsize=8)
    for sp in ax.spines.values():
        sp.set_color(LINE)
    ax.set_xlabel("minute", color=MUTED, fontsize=8)
    ax.set_xlim(0, max(x.max(), 90))
    ax.text(1.005, 0.95, m.home, color=HOME, transform=ax.transAxes, fontsize=9, fontweight="bold", va="top",
            rotation=90, ha="left")
    ax.text(1.005, 0.05, m.away, color=AWAY, transform=ax.transAxes, fontsize=9, fontweight="bold", va="bottom",
            rotation=90, ha="left")
    _title(ax, "Game control: who was creating",
           "Rolling 5-minute xThreat of completed passes, home minus away | lines: goals found in the events")


def summary_table(ax, s: pd.DataFrame, m: R.MatchInfo) -> None:
    ax.set_facecolor(BG)
    ax.axis("off")
    show = s[~s.measure.isin(["Goals (official)"])].reset_index(drop=True)
    half = (len(show) + 1) // 2
    for block, part in enumerate((show.iloc[:half], show.iloc[half:])):
        x0 = 0.0 + block * 0.5
        ax.text(x0 + 0.12, 1.0, m.home.upper(), color=HOME, fontsize=9, fontweight="bold", ha="right",
                transform=ax.transAxes)
        ax.text(x0 + 0.38, 1.0, m.away.upper(), color=AWAY, fontsize=9, fontweight="bold", ha="left",
                transform=ax.transAxes)
        for i, (_, r) in enumerate(part.iterrows()):
            y = 0.92 - i * (0.92 / half)
            ax.text(x0 + 0.12, y, _fmt(r.home), color=TEXT, fontsize=10, ha="right", transform=ax.transAxes,
                    fontweight="bold")
            ax.text(x0 + 0.25, y, r.measure, color=MUTED, fontsize=9, ha="center", transform=ax.transAxes)
            ax.text(x0 + 0.38, y, _fmt(r.away), color=TEXT, fontsize=10, ha="left", transform=ax.transAxes,
                    fontweight="bold")


# -- the figure -----------------------------------------------------------------------------------------------------
def figure(db, mid: int) -> plt.Figure:
    m = R.info(db, mid)
    s = R.summary(db, mid)
    check = R.goal_check(db, mid)
    plt.rcParams["font.family"] = ["Arial Narrow", "DejaVu Sans"]
    fig = plt.figure(figsize=(22, 19), facecolor=BG)
    gs = GridSpec(5, 4, figure=fig, height_ratios=[0.55, 2.6, 3.4, 3.4, 3.4], hspace=0.42, wspace=0.08,
                  left=0.03, right=0.97, top=0.97, bottom=0.05)
    head = fig.add_subplot(gs[0, :])
    head.axis("off")
    score = f"{m.home_score}-{m.away_score}" if m.home_score is not None else "v"
    big = {"fontsize": 26, "fontweight": "bold", "transform": head.transAxes}
    head.text(0.465, 0.75, m.home.upper(), color=HOME, ha="right", **big)
    head.text(0.5, 0.75, score, color=TEXT, ha="center", **big)
    head.text(0.535, 0.75, m.away.upper(), color=AWAY, ha="left", **big)
    g = check["found"]
    note = "" if check["match"] else (f" | goals found in the events: {g[m.home_id]}-{g[m.away_id]} "
                                      "(the events stop before a goal)")
    head.text(0.5, 0.05, f"{m.date:%A %d %B %Y} | A-League 2024/25 | match {m.match_id}{note}", color=MUTED,
              fontsize=11, ha="center", transform=head.transAxes)

    summary_table(fig.add_subplot(gs[1, :2]), s, m)
    timeline(fig.add_subplot(gs[1, 2:]), db, m)
    panels = [(pass_network, 2, 0), (final_third, 2, 2), (xthreat_zones, 3, 0), (defending, 3, 2)]
    for fn, row, col in panels:
        fn(fig.add_subplot(gs[row, col]), db, m, m.home_id, HOME)
        fn(fig.add_subplot(gs[row, col + 1]), db, m, m.away_id, AWAY)
    shot_map(fig.add_subplot(gs[4, 0]), db, m, m.home_id, HOME)
    shot_map(fig.add_subplot(gs[4, 1]), db, m, m.away_id, AWAY)
    notes = fig.add_subplot(gs[4, 2:])
    notes.axis("off")
    notes.text(0, 0.95, "HOW TO READ THIS", color=TEXT, fontsize=11, fontweight="bold", va="top",
               transform=notes.transAxes)
    notes.text(0, 0.82, "\n".join([
        "- Every team attacks left to right; numbers on the network are shirt numbers.",
        "- Tracking measures (possession, field tilt, distance, average positions) include SkillCorner's estimated",
        "  positions for players off camera; the seen share is given with them.",
        "- Passes come from player possessions: passes without a recorded possession are missing.",
        "- xThreat is SkillCorner's value of the pass target, not xG. There is no xG in this data.",
        "- PPDA uses SkillCorner's on-ball engagements (pressure included), so it runs lower than event-data PPDA.",
        "- Definitions of every number: the table under the figure in pitchside.",
    ]), color=MUTED, fontsize=9.5, va="top", linespacing=1.6, transform=notes.transAxes)
    fig.text(0.03, 0.012, SOURCE, color=MUTED, fontsize=9)
    return fig


def png(db, mid: int, dpi: int = 110) -> bytes:
    fig = figure(db, mid)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, facecolor=BG)
    plt.close(fig)
    return buf.getvalue()

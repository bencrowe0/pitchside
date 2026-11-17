"""Match report drawing (mplsoccer on matplotlib).

Two outputs:
- `panel_png(kind, db, mid, team_id)`: one panel as its own image, sized to read on screen (the page shows these, two
  teams side by side);
- `png(db, mid)`: everything in one figure, for sharing.
Plus player panels (`player_png`) used by the match report's player focus and the player report.

Each team is drawn attacking left to right. Colours are a fixed colour-blind-safe pair (Paul Tol's "vibrant" cyan and
orange), not kit colours: several kits (black, navy, white) vanish on the dark background or clash with each other.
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
from scipy.ndimage import gaussian_filter  # noqa: E402

from . import report as R  # noqa: E402

from pitchside.style import AWAY, BG, GREY, HOME, MUTED, PANEL, TEXT  # noqa: E402,F401 (re-exported)
from pitchside.style import FIG_LINE as LINE  # noqa: E402
# player maps: passes (green) and carries (blue), as in Ben's progression heatmaps
from pitchside.style import ACCENT as PASS  # noqa: E402
from pitchside.style import HOME as CARRY  # noqa: E402
SOURCE = "Data: SkillCorner open data, A-League 2024/25 (cleaned in analytics-cup-2). Made with pitchside."
FS_TITLE, FS_SUB, FS_TEXT, FS_SMALL = 17, 12.5, 12.5, 11
plt.rcParams["font.family"] = ["Arial Narrow", "DejaVu Sans"]


def _pitch(m_or_len, half: bool = False) -> Pitch:
    length, width = (m_or_len.length, m_or_len.width) if isinstance(m_or_len, R.MatchInfo) else m_or_len
    return Pitch(pitch_type="skillcorner", pitch_length=length, pitch_width=width, half=half,
                 pitch_color=PANEL, line_color=LINE, linewidth=1.2, goal_type="box", pad_top=2, pad_bottom=2)


def _title(ax, text: str, sub: str = "") -> None:
    ax.set_title(text.upper(), color=TEXT, fontsize=FS_TITLE, fontweight="bold", loc="left", pad=26 if sub else 10)
    if sub:
        ax.text(0, 1.015, sub, transform=ax.transAxes, color=MUTED, fontsize=FS_SUB, va="bottom")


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
                arrowprops={"arrowstyle": "->", "color": MUTED, "lw": 1.2})
    ax.text(0.5, -0.085, "attacking", transform=ax.transAxes, ha="center", color=MUTED, fontsize=FS_SMALL)


def _to_png(fig, dpi=110) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, facecolor=BG, bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)
    return buf.getvalue()


def _colour(m, team_id) -> str:
    return HOME if team_id == m.home_id else AWAY


# -- team panels (ax, db, m, team_id) -------------------------------------------------------------------------------
def pass_network(ax, db, m, team_id) -> None:
    colour = _colour(m, team_id)
    pitch = _pitch(m)
    pitch.draw(ax=ax)
    nodes, edges, meta = R.pass_network(db, m.match_id, team_id)
    edges = edges[edges.n >= 3].merge(nodes[["player_id", "x", "y"]], on="player_id") \
        .merge(nodes[["player_id", "x", "y"]].rename(columns={"player_id": "target_id", "x": "x2", "y": "y2"}),
               on="target_id")
    if len(edges):
        w = 1.5 + 8 * edges.n / edges.n.max()
        alpha = 0.25 + 0.6 * edges.n / edges.n.max()
        for (_, e), lw, a in zip(edges.iterrows(), w, alpha):
            pitch.lines(e.x, e.y, e.x2, e.y2, lw=lw, color=colour, alpha=float(a), zorder=2, ax=ax)
    size = 250 + 1300 * nodes.touches / max(nodes.touches.max(), 1)
    pitch.scatter(nodes.x, nodes.y, s=size, color=colour, edgecolors=TEXT, linewidth=1.2, zorder=3, ax=ax)
    for _, n in nodes.iterrows():
        pitch.annotate(str(int(n.number)) if pd.notna(n.number) else "", (n.x, n.y), ha="center", va="center",
                       color=BG, fontsize=FS_TEXT, fontweight="bold", zorder=4, ax=ax)
    seen = 100 * nodes.seen_share.mean() if len(nodes) else np.nan
    _title(ax, f"{m.name(team_id)}: pass network",
           f"{meta['from_min']:.0f}'-{meta['to_min']:.0f}' (longest spell, same XI) | {meta['passes']} passes | "
           f"lines 3+ | size: touches | {seen:.0f}% seen")
    _arrow_hint(ax)


def final_third(ax, db, m, team_id) -> None:
    colour = _colour(m, team_id)
    pitch = _pitch(m)
    pitch.draw(ax=ax)
    p = R.passes(db, m.match_id)
    p = p[(p.team_id == team_id) & (p.into_final_third | p.into_box)]
    for done, a, w in ((False, 0.4, 1.5), (True, 0.9, 2.2)):
        q = p[p.complete == done]
        pitch.arrows(q.x0, q.y0, q.x1, q.y1, width=w, headwidth=4, headlength=4,
                     color=colour if done else GREY, alpha=a, zorder=2, ax=ax)
    ft, bx = p[p.into_final_third], p[p.into_box]
    _title(ax, f"{m.name(team_id)}: into final third and box",
           f"Final third {int(ft.complete.sum())}/{len(ft)} | box {int(bx.complete.sum())}/{len(bx)} "
           "| completed in colour, incomplete grey")
    _arrow_hint(ax)


def xthreat_zones(ax, db, m, team_id) -> None:
    colour = _colour(m, team_id)
    pitch = _pitch(m)
    pitch.draw(ax=ax)
    p = R.passes(db, m.match_id)
    p = p[(p.team_id == team_id) & p.complete & p.xthreat.notna()]
    stats = pitch.bin_statistic(p.x0, p.y0, values=p.xthreat, statistic="sum", bins=(6, 4))
    stats["statistic"] = np.nan_to_num(stats["statistic"])
    cmap = LinearSegmentedColormap.from_list("t", [PANEL, colour])
    pitch.heatmap(stats, ax=ax, cmap=cmap, edgecolors=BG, vmin=0, vmax=max(stats["statistic"].max(), 1e-9))
    pitch.label_heatmap(stats, color=TEXT, fontsize=FS_TEXT, ax=ax, ha="center", va="center", str_format="{:.2f}",
                        exclude_zeros=True)
    _title(ax, f"{m.name(team_id)}: where xThreat came from",
           f"SkillCorner xThreat of completed passes, by where the pass started | total {p.xthreat.sum():.2f}")
    _arrow_hint(ax)


def defending(ax, db, m, team_id) -> None:
    colour = _colour(m, team_id)
    pitch = _pitch(m)
    pitch.draw(ax=ax)
    e = R.engagements(db, m.match_id)
    e = e[e.team_id == team_id]
    _engagement_scatter(pitch, ax, e, colour)
    x_hr = m.length / 2 - R.HIGH_REGAIN_M
    ax.axvline(x_hr, color=MUTED, lw=1, ls="--", zorder=1)
    r = R.regains(db, m.match_id)
    hr = int(((r.team_id == team_id) & (r.x >= x_hr)).sum())
    _title(ax, f"{m.name(team_id)}: on-ball engagements",
           f"{len(e)} engagements by outcome | dashed: {R.HIGH_REGAIN_M:.0f} m from goal, {hr} high regains")


def _engagement_scatter(pitch, ax, e, colour, big: bool = False) -> None:
    k = 1.6 if big else 1.0
    styles = {"none": dict(s=16 * k, color=GREY, alpha=0.4),
              "disruption": dict(s=45 * k, facecolors="none", edgecolors=colour, linewidth=1.3),
              "foul": dict(s=50 * k, marker="x", color=TEXT, linewidth=1.5),
              "regain": dict(s=50 * k, color=colour, edgecolors=TEXT, linewidth=0.6)}
    for key, st in styles.items():
        q = e[e.outcome == key]
        pitch.scatter(q.x, q.y, ax=ax, zorder=3, label=f"{key} ({len(q)})", **st)
    ax.legend(loc="upper center", fontsize=FS_SMALL, frameon=False, labelcolor=TEXT, ncol=4,
              bbox_to_anchor=(0.5, -0.0), handletextpad=0.3)


def shot_map(ax, db, m, team_id) -> None:
    colour = _colour(m, team_id)
    pitch = _pitch(m, half=True)
    pitch.draw(ax=ax)
    s = R.shots(db, m.match_id)
    s = s[s.team_id == team_id]
    miss, goal = s[~s.goal], s[s.goal]
    pitch.scatter(miss.x, miss.y, s=130, color=colour, alpha=0.6, edgecolors=TEXT, linewidth=0.6, ax=ax, zorder=3)
    pitch.scatter(goal.x, goal.y, s=420, marker="football", ax=ax, zorder=4)
    for _, g in goal.iterrows():
        pitch.annotate(f"{g.player} {int(g.minute)}'", (g.x, g.y - 3.2), color=TEXT, fontsize=FS_SMALL,
                       ha="center", va="top", ax=ax, zorder=5)
    _title(ax, f"{m.name(team_id)}: shots", f"{len(s)} shots, {len(goal)} scored | no xG in this data: unweighted")


def shape(ax, db, m, team_id, state: str) -> None:
    """Average positions in ('in') or out of ('out') possession, with the other state faint for comparison."""
    colour = _colour(m, team_id)
    pitch = _pitch(m)
    pitch.draw(ax=ax)
    s = R.average_shape(db, m.match_id, team_id)
    other = "out" if state == "in" else "in"
    a, b = s[s.state == state].set_index("player_id"), s[s.state == other].set_index("player_id")
    both = a.join(b[["x", "y"]], rsuffix="_o", how="inner")
    pitch.scatter(b.x, b.y, s=260, facecolors="none", edgecolors=GREY, linewidth=1.2, ax=ax, zorder=2)
    for _, r in both.iterrows():
        pitch.lines(r.x_o, r.y_o, r.x, r.y, color=GREY, lw=1, alpha=0.6, ax=ax, zorder=1)
    outfield = a[a.role_acronym != "GK"]
    if len(outfield) >= 3:
        hull = pitch.convexhull(outfield.x, outfield.y)
        pitch.polygon(hull, ax=ax, edgecolor=colour, facecolor=colour, alpha=0.12, zorder=1)
    pitch.scatter(a.x, a.y, s=420, color=colour, edgecolors=TEXT, linewidth=1.2, ax=ax, zorder=3)
    for _, r in a.iterrows():
        pitch.annotate(str(int(r.number)) if pd.notna(r.number) else "", (r.x, r.y), ha="center", va="center",
                       color=BG, fontsize=FS_TEXT, fontweight="bold", ax=ax, zorder=4)
    out = outfield.x
    depth = f"outfield block {out.max() - out.min():.0f} m deep, centre {out.mean():+.0f} m" if len(out) else ""
    label = "in possession" if state == "in" else "out of possession"
    _title(ax, f"{m.name(team_id)}: average shape {label}",
           f"{s.attrs.get('from_min', 0):.0f}'-{s.attrs.get('to_min', 0):.0f}' same XI | {depth} | grey: {other} "
           f"of possession")
    _arrow_hint(ax)


# -- match-wide panels (ax, db, m) ----------------------------------------------------------------------------------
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
    top = max(abs(diff).max(), 0.05) * 1.2
    ax.set_ylim(-top, top)
    _goal_lines(ax, db, m, top)
    _axes_style(ax)
    ax.set_xlim(0, max(x.max(), 90))
    ax.text(1.005, 0.95, m.home, color=HOME, transform=ax.transAxes, fontsize=FS_TEXT, fontweight="bold",
            va="top", rotation=90, ha="left")
    ax.text(1.005, 0.05, m.away, color=AWAY, transform=ax.transAxes, fontsize=FS_TEXT, fontweight="bold",
            va="bottom", rotation=90, ha="left")
    _title(ax, "Game control: who was creating",
           "Rolling 5-minute xThreat of completed passes, home minus away | lines: goals")


def xthreat_flow(ax, db, m) -> None:
    """Cumulative xThreat by minute per team (Ben's xG flow chart, on xThreat because there is no xG)."""
    t = R.timeline(db, m.match_id)
    ax.set_facecolor(PANEL)
    top = 0.0
    for tid, c in ((m.home_id, HOME), (m.away_id, AWAY)):
        s = t[t.team_id == tid].set_index("minute").xthreat.cumsum()
        ax.step(s.index, s.values, where="post", color=c, lw=2.5, label=f"{m.name(tid)} {s.iloc[-1]:.2f}")
        top = max(top, s.max())
    ax.axvline(45, color=MUTED, lw=0.6, ls=":")
    ax.set_ylim(0, top * 1.15 + 1e-6)
    _goal_lines(ax, db, m, top * 1.1, symmetric=False)
    _axes_style(ax)
    ax.legend(loc="upper left", fontsize=FS_TEXT, frameon=False, labelcolor=TEXT)
    _title(ax, "xThreat flow", "Cumulative SkillCorner xThreat of completed passes | lines: goals")


def threat_leaders(ax, db, m) -> None:
    d = R.threat_leaders(db, m.match_id).iloc[::-1]
    ax.set_facecolor(PANEL)
    ax.barh(d.short_name, d.xthreat, color=[_colour(m, t) for t in d.team_id])
    for i, v in enumerate(d.xthreat):
        ax.text(v, i, f" {v:.2f}", va="center", color=TEXT, fontsize=FS_SMALL)
    _axes_style(ax, xlabel="xThreat of completed passes")
    ax.tick_params(axis="y", labelsize=FS_TEXT, colors=TEXT)
    _title(ax, "Threat leaders", "Players by SkillCorner xThreat of their completed passes")


def _goal_lines(ax, db, m, top, symmetric=True) -> None:
    for i, (_, g) in enumerate(R.goals(db, m.match_id).iterrows()):
        c = _colour(m, g.team_id)
        ax.axvline(g.minute, color=c, lw=1.6)
        who = "own goal" if g.own_goal else (g.player if isinstance(g.player, str) else "goal")
        level = 0.88 - 0.14 * (i % 3)   # stagger so close goals don't overlap
        y = top * (level if (g.team_id == m.home_id or not symmetric) else -level)
        ax.text(g.minute, y, f" {who} {int(g.minute)}'", color=TEXT, fontsize=FS_SMALL, va="center", ha="left")


def _axes_style(ax, xlabel="minute") -> None:
    ax.tick_params(colors=MUTED, labelsize=FS_SMALL)
    for sp in ax.spines.values():
        sp.set_color(LINE)
    ax.set_xlabel(xlabel, color=MUTED, fontsize=FS_SMALL)


TEAM_PANELS = {"network": pass_network, "final_third": final_third, "xthreat": xthreat_zones,
               "defending": defending, "shots": shot_map,
               "shape_in": lambda ax, db, m, t: shape(ax, db, m, t, "in"),
               "shape_out": lambda ax, db, m, t: shape(ax, db, m, t, "out")}
MATCH_PANELS = {"timeline": timeline, "flow": xthreat_flow, "leaders": threat_leaders}


def panel_png(kind: str, db, mid: int, team_id: int | None = None) -> bytes:
    m = R.info(db, mid)
    if kind in TEAM_PANELS:
        fig, ax = plt.subplots(figsize=(6.4, 5.0) if kind == "shots" else (10, 7.2), facecolor=BG)
        TEAM_PANELS[kind](ax, db, m, team_id)
    else:
        fig, ax = plt.subplots(figsize=(12, 4.6) if kind != "leaders" else (8, 6.2), facecolor=BG)
        MATCH_PANELS[kind](ax, db, m)
    return _to_png(fig)


# -- player panels --------------------------------------------------------------------------------------------------
def _player_pitch(db, mids):
    d = db.df("SELECT avg(pitch_length) l, avg(pitch_width) w FROM matches" +
              ("" if mids is None else f" WHERE match_id IN ({', '.join(map(str, mids))})"))
    return _pitch((float(d.l.iloc[0]), float(d.w.iloc[0])))


def player_heatmap(ax, db, pid, mids, colour, state="all", name="") -> None:
    pitch = _player_pitch(db, mids)
    pitch.draw(ax=ax)
    p = R.player_positions(db, pid, mids)
    if state == "in":
        p = p[p.in_possession.fillna(False)]
    elif state == "out":
        p = p[~p.in_possession.fillna(True) & ~p.no_possession]
    if len(p):
        st = pitch.bin_statistic(p.x, p.y, statistic="count", bins=(42, 28), normalize=True)
        st["statistic"] = gaussian_filter(st["statistic"], 1.2)
        cmap = LinearSegmentedColormap.from_list("h", [PANEL, colour, "#ffffff"])
        pitch.heatmap(st, ax=ax, cmap=cmap, zorder=0.5)
        pitch.scatter(p.x.mean(), p.y.mean(), s=260, color=BG, edgecolors=TEXT, linewidth=2, ax=ax, zorder=3)
    label = {"all": "all frames", "in": "team in possession", "out": "team out of possession"}[state]
    seen = 100 * p.detected.mean() if len(p) else np.nan
    _title(ax, f"{name}: heatmap, {label}", f"{len(p) / 2 / 60:.0f} min of tracking | {seen:.0f}% seen by the camera "
           f"| ring: average position")
    _arrow_hint(ax)


def player_progression(ax, db, pid, mids, colour, name="") -> None:
    """Ben's progression map: touches as a shaded density, passes (green) and carries (blue) as arrows."""
    pitch = _player_pitch(db, mids)
    pitch.draw(ax=ax)
    e = R.player_events(db, pid, mids)
    pos = e[e.type == "player_possession"]
    if len(pos) >= 5:
        st = pitch.bin_statistic(pos.x0, pos.y0, statistic="count", bins=(24, 16), normalize=True)
        st["statistic"] = gaussian_filter(st["statistic"], 1.0)
        pitch.heatmap(st, ax=ax, cmap=LinearSegmentedColormap.from_list("t", [PANEL, "#3a4560"]), zorder=0.5)
    passes = pos[pos.end_type == "pass"]
    good, bad = passes[passes.pass_outcome == "successful"], passes[passes.pass_outcome != "successful"]
    pitch.arrows(bad.xe, bad.ye, bad.x1, bad.y1, width=1.4, headwidth=4, headlength=4, color=GREY, alpha=0.5,
                 ax=ax, zorder=2)
    pitch.arrows(good.xe, good.ye, good.x1, good.y1, width=2, headwidth=4, headlength=4, color=PASS, alpha=0.8,
                 ax=ax, zorder=3)
    car = pos[pos.carry.fillna(False) & ((pos.xe - pos.x0) > 5)]
    pitch.arrows(car.x0, car.y0, car.xe, car.ye, width=2, headwidth=4, headlength=4, color=CARRY, alpha=0.85,
                 ax=ax, zorder=3)
    _title(ax, f"{name}: passes and carries",
           f"Completed passes green ({len(good)}), incomplete grey ({len(bad)}), carries 5 m+ forward blue "
           f"({len(car)}) | shading: where possessions began")
    _arrow_hint(ax)


RUN_COLOURS = {"behind": "#EE3377", "run_ahead_of_the_ball": "#EE7733", "cross_receiver": "#CCBB44",
               "coming_short": "#33BBEE", "dropping_off": "#0077BB", "support": "#999999", "overlap": "#009988",
               "underlap": "#44AA99", "pulling_wide": "#AA4499", "pulling_half_space": "#882255"}


def player_runs(ax, db, pid, mids, colour, name="") -> None:
    pitch = _player_pitch(db, mids)
    pitch.draw(ax=ax)
    e = R.player_events(db, pid, mids)
    r = e[e.type == "off_ball_run"]
    for sub, g in r.groupby("subtype"):
        c = RUN_COLOURS.get(sub, GREY)
        pitch.arrows(g.x0, g.y0, g.x1, g.y1, width=1.8, headwidth=4, headlength=4, color=c, alpha=0.85, ax=ax,
                     zorder=2, label=f"{sub.replace('_', ' ')} ({len(g)})")
        rec = g[g.received.fillna(False)]
        pitch.scatter(rec.x1, rec.y1, s=50, color=c, edgecolors=TEXT, linewidth=0.8, ax=ax, zorder=3)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 0.0), ncol=4, fontsize=FS_SMALL - 1, frameon=False,
              labelcolor=TEXT)
    _title(ax, f"{name}: off-ball runs",
           f"{len(r)} runs by type | {int(r.targeted.fillna(False).sum())} targeted, "
           f"{int(r.received.fillna(False).sum())} received (dots)")


def player_defending(ax, db, pid, mids, colour, name="") -> None:
    pitch = _player_pitch(db, mids)
    pitch.draw(ax=ax)
    e = R.player_events(db, pid, mids)
    eng = e[e.type == "on_ball_engagement"].copy()
    eng["outcome"] = np.select([eng.end_type.fillna("").str.endswith("regain"),
                                eng.end_type.fillna("").str.endswith("disruption"),
                                eng.end_type.eq("foul_committed")], ["regain", "disruption", "foul"], "none")
    eng["x"], eng["y"] = eng.x0, eng.y0
    _engagement_scatter(pitch, ax, eng, colour, big=True)
    reg = e[(e.type == "player_possession") & e.start_type.isin(R.REGAIN_STARTS)]
    pitch.scatter(reg.x0, reg.y0, s=110, marker="D", color="#CCBB44", edgecolors=BG, ax=ax, zorder=4)
    _title(ax, f"{name}: defending",
           f"{len(eng)} on-ball engagements by outcome | gold diamonds: {len(reg)} ball recoveries")


PLAYER_PANELS = {"heat_all": lambda *a, **k: player_heatmap(*a, state="all", **k),
                 "heat_in": lambda *a, **k: player_heatmap(*a, state="in", **k),
                 "heat_out": lambda *a, **k: player_heatmap(*a, state="out", **k),
                 "progression": player_progression, "runs": player_runs, "defending": player_defending}


def player_png(kind: str, db, pid: int, mids: tuple | None, colour: str = HOME, name: str = "") -> bytes:
    fig, ax = plt.subplots(figsize=(10, 7.4), facecolor=BG)
    PLAYER_PANELS[kind](ax, db, pid, mids, colour, name=name)
    return _to_png(fig)


# -- the one-figure report ------------------------------------------------------------------------------------------
def summary_table(ax, s: pd.DataFrame, m: R.MatchInfo) -> None:
    ax.set_facecolor(BG)
    ax.axis("off")
    show = s[~s.measure.isin(["Goals (official)"])].reset_index(drop=True)
    half = (len(show) + 1) // 2
    for block, part in enumerate((show.iloc[:half], show.iloc[half:])):
        x0 = block * 0.5
        ax.text(x0 + 0.12, 1.0, m.home.upper(), color=HOME, fontsize=FS_TEXT, fontweight="bold", ha="right",
                transform=ax.transAxes)
        ax.text(x0 + 0.38, 1.0, m.away.upper(), color=AWAY, fontsize=FS_TEXT, fontweight="bold", ha="left",
                transform=ax.transAxes)
        for i, (_, r) in enumerate(part.iterrows()):
            y = 0.92 - i * (0.92 / half)
            ax.text(x0 + 0.12, y, _fmt(r.home), color=TEXT, fontsize=FS_TEXT + 1, ha="right", transform=ax.transAxes,
                    fontweight="bold")
            ax.text(x0 + 0.25, y, r.measure, color=MUTED, fontsize=FS_SMALL, ha="center", transform=ax.transAxes)
            ax.text(x0 + 0.38, y, _fmt(r.away), color=TEXT, fontsize=FS_TEXT + 1, ha="left", transform=ax.transAxes,
                    fontweight="bold")


def figure(db, mid: int) -> plt.Figure:
    m = R.info(db, mid)
    s = R.summary(db, mid)
    check = R.goal_check(db, mid)
    fig = plt.figure(figsize=(26, 33), facecolor=BG)
    gs = GridSpec(7, 4, figure=fig, height_ratios=[0.5, 3.0, 3.4, 3.4, 3.4, 3.4, 3.4], hspace=0.5, wspace=0.1,
                  left=0.03, right=0.97, top=0.98, bottom=0.03)
    head = fig.add_subplot(gs[0, :])
    head.axis("off")
    score = f"{m.home_score}-{m.away_score}" if m.home_score is not None else "v"
    big = {"fontsize": 34, "fontweight": "bold", "transform": head.transAxes}
    head.text(0.465, 0.75, m.home.upper(), color=HOME, ha="right", **big)
    head.text(0.5, 0.75, score, color=TEXT, ha="center", **big)
    head.text(0.535, 0.75, m.away.upper(), color=AWAY, ha="left", **big)
    g = check["found"]
    note = "" if check["match"] else (f" | goals found in the events: {g[m.home_id]}-{g[m.away_id]} "
                                      "(the events stop before a goal)")
    head.text(0.5, 0.0, f"{m.date:%A %d %B %Y} | A-League 2024/25 | match {m.match_id}{note}", color=MUTED,
              fontsize=FS_TITLE, ha="center", transform=head.transAxes)
    summary_table(fig.add_subplot(gs[1, :2]), s, m)
    timeline(fig.add_subplot(gs[1, 2:]), db, m)
    rows = [("network", "final_third"), ("shape_in", "shape_out"), ("xthreat", "defending")]
    for r, (k1, k2) in enumerate(rows, start=2):
        for c, (k, t) in enumerate([(k1, m.home_id), (k1, m.away_id), (k2, m.home_id), (k2, m.away_id)]):
            TEAM_PANELS[k](fig.add_subplot(gs[r, c]), db, m, t)
    shot_map(fig.add_subplot(gs[5, 0]), db, m, m.home_id)
    shot_map(fig.add_subplot(gs[5, 1]), db, m, m.away_id)
    threat_leaders(fig.add_subplot(gs[5, 2:]), db, m)
    xthreat_flow(fig.add_subplot(gs[6, :2]), db, m)
    notes = fig.add_subplot(gs[6, 2:])
    notes.axis("off")
    notes.text(0, 0.95, "HOW TO READ THIS", color=TEXT, fontsize=FS_TITLE, fontweight="bold", va="top",
               transform=notes.transAxes)
    notes.text(0, 0.8, "\n".join([
        "- Every team attacks left to right; numbers on pitches are shirt numbers.",
        "- Tracking measures (possession, tilt, distance, average positions) include SkillCorner's estimated",
        "  positions for players off camera; the seen share is given with them.",
        "- Passes come from player possessions: passes without a recorded possession are missing.",
        "- xThreat is SkillCorner's value of the pass target, not xG. There is no xG in this data.",
        "- PPDA uses SkillCorner's on-ball engagements (pressure included), so it runs lower than usual.",
    ]), color=MUTED, fontsize=FS_TEXT, va="top", linespacing=1.7, transform=notes.transAxes)
    fig.text(0.03, 0.008, SOURCE, color=MUTED, fontsize=FS_SMALL)
    return fig


def png(db, mid: int, dpi: int = 90) -> bytes:
    fig = figure(db, mid)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, facecolor=BG)
    plt.close(fig)
    return buf.getvalue()

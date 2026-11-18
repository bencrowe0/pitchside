"""Interactive match charts (plotly), drawn from frames that meet `football/frames.py` contracts. No data queries.

Each function returns a plotly figure; hover text names players as "#9 Name"; player-bearing traces carry
("player", id) customdata for click-through. Event points (shots, goals, passes, carries, runs, engagements) carry
("player", id, "event", match, event id) instead (`moments`), so a click also offers "Play this moment"
(`nav.moment_of`); the match comes from the frame's `match_id` column, else the chart's `match_id` argument.
`highlight` (a player id) fades everyone else, for the player focus.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from pitchside.app.pitch import (AWAY, BG, CARRY, GREY, HOME, MUTED, PANEL, TEXT, Pitch, base_layout, cache_figures,
                                 PX_PER_M, faded, spread,
                                 hover_lines)
from pitchside.football.frames import OUTCOMES, label

INCOMPLETE = "#EE3377"   # Paul Tol magenta: incomplete passes, visible on navy without competing with team colours
BOX_DEPTH, BOX_HALF = 16.5, 20.16


def _lab(df: pd.DataFrame, num="number", name="player") -> list[str]:
    return [label(n, p) for n, p in zip(df[num], df[name])]


PLAY_HINT = f"<br><span style='color:{MUTED}'>click to play this moment</span>"


def moments(df: pd.DataFrame, match_id: int | None = None) -> list[list]:
    """Click-through customdata per row: ["player", id], plus ["event", match, event id] when the row is an event of
    a known match (its `match_id` column, else `match_id`). Rows without a player get "none" in the player's place,
    so `nav.clicked` skips them while `nav.moment_of` still reads the moment."""
    mids = df["match_id"] if "match_id" in df.columns else pd.Series(match_id, index=df.index)
    eids = df["event_id"] if "event_id" in df.columns else pd.Series(None, index=df.index)
    out = []
    for pid, mid, eid in zip(df["player_id"], mids, eids):
        row = ["player", int(pid)] if pd.notna(pid) else ["none", 0]
        if mid is not None and pd.notna(mid) and isinstance(eid, str) and eid:
            row += ["event", int(mid), eid]
        out.append(row)
    return out


def _hinted(hover: list[str], custom: list[list]) -> list[str]:
    """Hover text with "click to play this moment" where the point carries a moment."""
    return [h + (PLAY_HINT if len(c) >= 5 else "") for h, c in zip(hover, custom)]


def _fade(pids: pd.Series, highlight: int | None, on: float = 1.0, off: float = 0.25) -> list[float]:
    return [on if highlight is None or int(p) == highlight else off for p in pids]


# -- pass network ---------------------------------------------------------------------------------------------------
def network(nodes: pd.DataFrame, links: pd.DataFrame, meta: dict, colour: str, team: str, length: float,
            width: float, min_passes: int = 3, highlight: int | None = None,
            scale: tuple[float, float] | None = None, directed: bool = False) -> go.Figure:
    """`scale` = (most passes on one link, most touches by one player) to size lines and circles against: give both
    teams the same (the match's maxima) so a width means the same number on both (Ben, 16 Nov). `directed`: one
    arrow per direction (side by side, each on its right-hand side of travel, width = passes that way) instead of
    one line per pair (Ben, 16 Nov)."""
    p = Pitch(length, width)
    top_n, top_t = scale if scale else (None, None)
    # smaller circles with arrows each way, so short links between neighbours stay visible (Ben, 16 Nov)
    base, extra = (16, 16) if directed else (22, 22)
    size = base + extra * nodes.touches / max(top_t or nodes.touches.max(), 1)
    shown = nodes.copy()   # circles nudged apart where they'd overlap; hover keeps the true average spot
    shown["x"], shown["y"] = spread(nodes.x, nodes.y, size.values)
    pos = shown.set_index("player_id")
    nm = dict(zip(nodes.player_id.astype(int), _lab(nodes)))
    lk = links[(links.n >= min_passes) & links.a.isin(pos.index) & links.b.isin(pos.index)]
    if len(lk) and directed:
        # Each direction is a curve bowing to its own right-hand side, so a->b and b->a never overlap (Ben, 16 Nov:
        # straight arrows 1 m apart sat on top of each other and their heads crowded the circles). Weakest drawn
        # first so the strongest sit on top.
        top = top_n or lk.n.max()
        rad = dict(zip(shown.player_id.astype(int), size.values / 2 / PX_PER_M))   # circle radius, metres
        arrows = [(s_, t_, n) for a, b, ab, ba in zip(lk.a.astype(int), lk.b.astype(int), lk.n_ab, lk.n_ba)
                  for s_, t_, n in ((a, b, ab), (b, a, ba)) if n >= min_passes]
        mids, mid_hover = [], []
        for s_, t_, n in sorted(arrows, key=lambda z: z[2]):
            x0, y0, x1, y1 = pos.at[s_, "x"], pos.at[s_, "y"], pos.at[t_, "x"], pos.at[t_, "y"]
            d = float(np.hypot(x1 - x0, y1 - y0))
            if d < rad[s_] + rad[t_] + 1:
                continue
            ux, uy = (x1 - x0) / d, (y1 - y0) / d
            nx, ny = uy, -ux                                   # right of travel
            bow = float(np.clip(0.18 * d, 2.0, 6.0))
            cx, cy = (x0 + x1) / 2 + nx * bow, (y0 + y1) / 2 + ny * bow
            t = np.linspace(0, 1, 24)
            bx = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t ** 2 * x1
            by = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * y1
            dist_s = np.hypot(bx - x0, by - y0)
            dist_e = np.hypot(bx - x1, by - y1)
            keep = (dist_s >= rad[s_] + 0.2) & (dist_e >= rad[t_] + 1.2)   # off the circles, room for the head
            if keep.sum() < 2:
                continue
            bx, by = bx[keep], by[keep]
            wd = 1.0 + 4.5 * n / top
            on = highlight is None or highlight in (s_, t_)
            op = (0.4 + 0.55 * n / top) if on else 0.08
            X, Y = p.xy(bx, by)
            p.fig.add_trace(go.Scatter(x=X, y=Y, mode="lines", line=dict(color=colour, width=wd), opacity=op,
                                       hoverinfo="skip", showlegend=False))
            ang = float(np.degrees(np.arctan2(X[-1] - X[-2], Y[-1] - Y[-2])))
            p.fig.add_trace(go.Scatter(x=[X[-1]], y=[Y[-1]], mode="markers", opacity=op, showlegend=False,
                                       marker=dict(symbol="triangle-up", size=8 + 1.6 * wd, color=colour,
                                                   angle=ang, line=dict(width=0)), hoverinfo="skip"))
            k = len(X) // 2
            mids.append((X[k], Y[k]))
            mid_hover.append(f"<b>{nm[s_]} → {nm[t_]}</b><br>{int(n)} completed passes this way")
        if mids:
            p.fig.add_trace(go.Scatter(x=[m[0] for m in mids], y=[m[1] for m in mids], mode="markers",
                                       marker=dict(size=14, color="rgba(0,0,0,0)"), hovertext=mid_hover,
                                       hoverinfo="text", showlegend=False))
    elif len(lk):
        top = top_n or lk.n.max()
        w = 1.5 + 9 * lk.n / top
        op = [0.25 + 0.6 * n / top if highlight is None or highlight in (int(a), int(b)) else 0.08
              for n, a, b in zip(lk.n, lk.a, lk.b)]
        hover = [f"<b>{nm[int(a)]} ↔ {nm[int(b)]}</b><br>{int(n)} completed passes<br>"
                 f"{nm[int(a)].split(' ', 1)[-1]} → {nm[int(b)].split(' ', 1)[-1]}: {int(ab)}<br>"
                 f"{nm[int(b)].split(' ', 1)[-1]} → {nm[int(a)].split(' ', 1)[-1]}: {int(ba)}"
                 for a, b, n, ab, ba in zip(lk.a, lk.b, lk.n, lk.n_ab, lk.n_ba)]
        p.links(pos.loc[lk.a, "x"].values, pos.loc[lk.a, "y"].values, pos.loc[lk.b, "x"].values,
                pos.loc[lk.b, "y"].values, w.values, colour, hover, op)
    hover = [f"<b>{nm[int(r.player_id)]}</b> ({r.role})<br>{int(r.touches)} touches<br>"
             f"{int(r.made)} passes made, {int(r.received)} received<br>"
             f"average spot {r.x:+.0f} m from halfway | {100 * r.seen_share:.0f}% seen<br><i>click: open or compare</i>"
             for r in nodes.itertuples()]
    p.players(shown, colour, size=size.values, hover=hover, opacity=_fade(nodes.player_id, highlight))
    sub = (f"{meta['from_min']:.0f}'-{meta['to_min']:.0f}' (longest spell with the same XI) | {meta['passes']} "
           + (f"passes | arrows: {min_passes}+ passes one way, each curving to its right, width = passes that way" if directed else
              f"passes | lines: {min_passes}+ between two players") + " | size: touches"
           + (" | widths and sizes on one scale for both teams" if scale else ""))
    return p.finish(f"{team}: pass network", sub)


# -- average shape --------------------------------------------------------------------------------------------------
def shape(s: pd.DataFrame, state: str, colour: str, team: str, length: float, width: float,
          highlight: int | None = None, span: str = "") -> go.Figure:
    p = Pitch(length, width)
    a = s[s.state == state]
    o = s[s.state != state]
    out_f = a[a.role.ne("GK")]
    p.hull(out_f.x, out_f.y, colour, 0.10)
    p.ellipses(a.x, a.y, a.sd_x, a.sd_y, colour, 0.06)
    if len(o):
        j = a.set_index("player_id")[["x", "y"]].join(o.set_index("player_id")[["x", "y"]], rsuffix="_o",
                                                       how="inner")
        for r in j.itertuples():
            p.fig.add_trace(go.Scatter(x=[r.x_o, r.x], y=[r.y_o, r.y], mode="lines", hoverinfo="skip",
                                       line=dict(color=faded(GREY, 0.6), width=1), showlegend=False))
        oo = o.copy()
        p.points(oo.x, oo.y, GREY, size=16, fill=False, legend=False, opacity=0.8,
                 hover=[f"{label(n, q)}: {'out of' if state == 'in' else 'in'} possession spot" for n, q in
                        zip(oo.number, oo.player)])
    team_x, team_y = out_f.x.mean(), out_f.y.mean()
    other = o.set_index("player_id")
    hover = []
    for r in a.itertuples():
        bits = [f"<b>{label(r.number, r.player)}</b> ({r.role})",
                f"average spot {r.x:+.0f} m from halfway, {abs(r.y):.0f} m {'left' if r.y > 0 else 'right'} of centre",
                f"{r.x - team_x:+.0f} m vs the team's centre"]
        if pd.notna(getattr(r, "sd_x", np.nan)):
            bits.append(f"spread ±{r.sd_x:.0f} m long, ±{r.sd_y:.0f} m wide (ellipse)")
        if r.player_id in other.index:
            ox, oy = other.loc[r.player_id, ["x", "y"]]
            bits.append(f"moves {np.hypot(r.x - ox, r.y - oy):.0f} m between phases")
        bits.append("<i>click: open or compare</i>")
        hover.append("<br>".join(bits))
    shown = a.copy()   # circles nudged apart where they'd overlap; hover keeps the true average spot
    shown["x"], shown["y"] = spread(a.x, a.y, 30)
    p.players(shown, colour, size=30, hover=hover, opacity=_fade(a.player_id, highlight))
    lab = "in possession" if state == "in" else "out of possession"
    return p.finish(f"{team}: average shape {lab}",
                    f"{span} | dotted ellipse: his usual area (±½ SD) | grey rings: "
                    f"{'out of' if state == 'in' else 'in'} possession")


# -- entries into the final third / box -----------------------------------------------------------------------------
def entries(passes: pd.DataFrame, carries: pd.DataFrame, colour: str, team: str, length: float, width: float,
            highlight: int | None = None, match_id: int | None = None) -> go.Figure:
    p = Pitch(length, width)
    third = length / 2 - length / 3
    p.line(third, -width / 2, third, width / 2, label="final third")
    ps = passes[passes.into_final_third.fillna(False) | passes.into_box.fillna(False)]
    cs = carries[carries.into_final_third.fillna(False) | carries.into_box.fillna(False)]
    if highlight is not None:
        ps, cs = ps[ps.player_id == highlight], cs[cs.player_id == highlight]

    def hov(df, what):
        tgt = [f" → {label(n, t)}" if isinstance(t, str) else "" for n, t in
               zip(df.get("target_number", [None] * len(df)), df.get("target", [None] * len(df)))]
        return [f"<b>{lb}</b> {int(mn)}'<br>{what}{tg}" for lb, mn, tg in zip(_lab(df), df.minute, tgt)]
    good, bad = ps[ps.complete], ps[~ps.complete]
    mb, mg, mc = moments(bad, match_id), moments(good, match_id), moments(cs, match_id)
    p.arrows(bad.x0, bad.y0, bad.x1, bad.y1, INCOMPLETE, width=2, dash="dot", opacity=0.85,
             hover=_hinted(hov(bad, "pass, incomplete"), mb), name=f"Pass, incomplete ({len(bad)})", custom=mb)
    p.arrows(good.x0, good.y0, good.x1, good.y1, colour, width=2.6, hover=_hinted(hov(good, "pass, completed"), mg),
             name=f"Pass, completed ({len(good)})", custom=mg)
    p.arrows(cs.x0, cs.y0, cs.x1, cs.y1, TEXT, width=1.8, opacity=0.8, hover=_hinted(hov(cs, "carry"), mc),
             name=f"Carry ({len(cs)})", custom=mc)  # solid (Ben)
    who = f"{team}" if highlight is None else (_lab(ps)[0] if len(ps) else _lab(cs)[0] if len(cs) else team)
    return p.finish(f"{who}: into the final third and box",
                    "Passes and carries that entered the final third or the box | click the legend to hide a kind",
                    legend=True)


# -- xThreat zones --------------------------------------------------------------------------------------------------
def threat_passes(passes: pd.DataFrame, colour: str, team: str, length: float, width: float,
                  highlight: int | None = None, top: int = 12, match_id: int | None = None) -> go.Figure:
    """The completed passes that added the most xThreat, as arrows (width: xThreat), passer's number at the start.
    Replaced a zone grid of summed xThreat that Ben found hard to read (16 Nov)."""
    p = Pitch(length, width)
    q = passes[passes.complete & passes.xthreat.notna()]
    if highlight is not None:
        q = q[q.player_id == highlight]
    total = q.xthreat.sum()
    best = q.sort_values("xthreat", ascending=False).head(top)
    if len(best):
        w = best.xthreat.to_numpy()
        widths = 1.5 + 4 * (w - w.min()) / ((w.max() - w.min()) or 1)
        moms = moments(best, match_id)
        for (_, r), wd, mo in zip(best.iterrows(), widths, moms):
            tgt = r.get("target")
            hov = [f"<b>{label(r.get('number'), r.player)}</b>"
                   + (f" → {label(r.get('target_number'), tgt)}" if isinstance(tgt, str) else "")
                   + f" {int(r.minute)}'<br>xThreat {r.xthreat:.3f}"]
            p.arrows([r.x0], [r.y0], [r.x1], [r.y1], colour, width=float(wd), opacity=0.9, hover=_hinted(hov, [mo]),
                     legend=False, head=8 + wd, custom=[mo])
        X, Y = p.xy(best.x0, best.y0)
        shown: list[tuple[float, float]] = []   # one numbered circle per spot: a start within 4 m of a bigger one
        keep = []                               # is drawn as a small dot, its number on hover
        for x0, y0 in zip(X, Y):
            ok = all(np.hypot(x0 - a, y0 - b) >= 4 for a, b in shown)
            keep.append(ok)
            if ok:
                shown.append((x0, y0))
        nums = best.get("number", pd.Series([None] * len(best)))
        p.fig.add_trace(go.Scatter(x=X[~np.array(keep)], y=Y[~np.array(keep)], mode="markers",
                                   marker=dict(size=8, color=colour, line=dict(color=TEXT, width=1)),
                                   hovertext=_hinted([lb for lb, k in zip(_lab(best), keep) if not k],
                                                     [mo for mo, k in zip(moms, keep) if not k]), hoverinfo="text",
                                   showlegend=False, customdata=[mo for mo, k in zip(moms, keep) if not k]))
        X, Y = X[np.array(keep)], Y[np.array(keep)]
        lead = best[np.array(keep)]
        p.fig.add_trace(go.Scatter(x=X, y=Y, mode="markers+text", text=[str(int(n)) if pd.notna(n) else ""
                                                                        for n in nums[np.array(keep)]],
                                   textfont=dict(size=11, color=BG), marker=dict(size=19, color=colour,
                                                                                 line=dict(color=TEXT, width=1)),
                                   hovertext=_hinted(_lab(lead), [mo for mo, k in zip(moms, keep) if k]),
                                   hoverinfo="text", showlegend=False,
                                   customdata=[mo for mo, k in zip(moms, keep) if k]))
    share = 100 * best.xthreat.sum() / total if total else 0
    return p.finish(f"{team}: most threatening passes",
                    f"The {len(best)} completed passes that added the most xThreat (SkillCorner's estimate of how much "
                    f"a pass raised the chance of a goal soon after) | {share:.0f}% of the {total:.2f} total | width: "
                    "xThreat | circle: passer's number")


# -- engagements ----------------------------------------------------------------------------------------------------
ENG = {"none": ("No change", GREY, "circle", 8, True), "disruption": ("Disrupted", None, "circle-open", 11, False),
       "foul": ("Foul", TEXT, "x", 10, True), "regain": ("Won the ball", None, "circle", 12, True)}


def engagements(e: pd.DataFrame, colour: str, team: str, length: float, width: float, high_m: float = 40.0,
                highlight: int | None = None, match_id: int | None = None) -> go.Figure:
    p = Pitch(length, width)
    if highlight is not None:
        e = e[e.player_id == highlight]
    x_hr = length / 2 - high_m
    p.line(x_hr, -width / 2, x_hr, width / 2, label=f"{high_m:.0f} m from goal")
    for key, (name, c, sym, size, fill) in ENG.items():
        q = e[e.outcome == key]
        hover = [f"<b>{lb}</b> {int(mn)}'<br>{str(st).replace('_', ' ')}: {name.lower()}"
                 for lb, mn, st in zip(_lab(q), q.minute, q.subtype)]
        mo = moments(q, match_id)
        p.points(q.x, q.y, c or colour, size=size, symbol=sym, hover=_hinted(hover, mo), name=f"{name} ({len(q)})",
                 line_colour=TEXT if key == "regain" else None, line_width=1 if key == "regain" else 0,
                 opacity=0.75 if key == "none" else 1, custom=mo)
    return p.finish(f"{team}: on-ball engagements", f"{len(e)} engagements | pressure, pressing and "
                    "counter-press, by outcome", legend=True)


# -- shots ------------------------------------------------------------------------------------------------------------
SHOT_STYLE = {  # outcome -> (symbol, filled, size factor)
    "blocked_or_play_on": ("circle-open", False, 0.8),
    "off_target": ("x-thin-open", False, 0.8),
    "saved_out": ("circle", True, 0.9),
    "goal": ("circle", True, 1.15),
}


def shots(s: pd.DataFrame, colour: str, team: str, length: float, width: float,
          highlight: int | None = None, title: str | None = None, label_goals: bool = True,
          match_id: int | None = None) -> go.Figure:
    """Half pitch, attacking upwards. `label_goals=False` (team page, many matches): goals unlabelled. Size: xG when the frame has it, else one size. Outcome by fill: goals filled
    with a white ring and labelled, saved/deflected filled, blocked or play-on hollow, off target a cross."""
    lo = float(np.nanmin(s.x)) - 4 if len(s) and np.isfinite(s.x).any() else 0.0
    p = Pitch(length, width, half=True, vertical=True, x_from=min(max(lo, 0.0), length / 2 - 30))
    has_xg = s.xg.notna().any()
    # zones under the shots, cut at the box lines, so the busiest areas show at a glance (Ben, 16 Nov)
    L = length / 2
    xe = [p.x_from if p.x_from is not None else 0.0, L - BOX_DEPTH, L - 11.0, L - 5.5, L]
    xe = sorted(set(e for e in xe if e >= xe[0]))
    ye = [-width / 2, -BOX_HALF, -9.16, 9.16, BOX_HALF, width / 2]
    zone_shots = s if highlight is None else s[s.player_id == highlight]
    p.grid(zone_shots.x, zone_shots.y, None, colour=colour, label="shots", hover_fmt="{:.0f}", edges=(xe, ye),
           statistic="count", show_text=False, max_alpha=0.38, line_colour=faded(TEXT, 0.12))
    if highlight is not None:
        s = s[s.player_id == highlight]
    for key, (sym, filled, k) in SHOT_STYLE.items():
        q = s[s.outcome == key]
        size = (8 + 34 * np.sqrt(q.xg.fillna(0.02))) if has_xg else np.full(len(q), 15 * k)
        hover = [f"<b>{lb}</b> {int(mn)}'<br>{OUTCOMES[key]}<br>{d:.0f} m from goal"
                 + (f"<br>xG {xg:.2f}" if has_xg and pd.notna(xg) else "")
                 for lb, mn, d, xg in zip(_lab(q), q.minute, q.distance, q.xg)]
        c = colour if key != "blocked_or_play_on" else faded(colour, 0.9)
        mo = moments(q, match_id)
        p.points(q.x, q.y, c, size=size, symbol=sym, fill=filled or sym.startswith("x"), hover=_hinted(hover, mo),
                 name=f"{OUTCOMES[key]} ({len(q)})", line_colour=TEXT if key == "goal" else c,
                 line_width=2.5 if key == "goal" else (2 if not filled else 0), custom=mo)
        if key == "goal" and len(q) and label_goals:
            X, Y = p.xy(q.x, q.y)
            taken: list[tuple[float, float]] = []   # label centres already used (data units, metres)
            for xx, yy, lb, mn in sorted(zip(X, Y, _lab(q), q.minute), key=lambda r: -r[1]):
                ly = yy - 2.6
                while any(abs(xx - tx) < 0.55 * (len(lb) + 5) and abs(ly - ty) < 2.4 for tx, ty in taken):
                    ly -= 2.4
                taken.append((xx, ly))
                if ly < yy - 2.7:
                    p.fig.add_trace(go.Scatter(x=[xx, xx], y=[yy, ly + 0.9], mode="lines", hoverinfo="skip",
                                               line=dict(color=faded(TEXT, 0.4), width=1), showlegend=False))
                p.fig.add_annotation(x=xx, y=ly, text=f"{lb} {int(mn)}'", showarrow=False,
                                     font=dict(size=12, color=TEXT), bgcolor="rgba(20,24,33,0.75)")
    n, g = len(s), int((s.outcome == "goal").sum())
    inside = ((s.x >= length / 2 - BOX_DEPTH) & (s.y.abs() <= BOX_HALF)).mean() if n else 0
    sub = f"{n} shots | {g} goals | {100 * inside:.0f}% in the box | median {s.distance.median() if n else 0:.0f} m" + \
          (f" | xG {s.xg.sum():.2f}" if has_xg else " | no xG in this data: one size")
    fig = p.finish(title or f"{team}: shots", sub, width_px=520, legend=True)
    fig.update_layout(legend=dict(font=dict(size=13)))
    return fig


# -- flow charts with goal markers ----------------------------------------------------------------------------------
def place_labels(items: list[dict], x_per_char: float, height: float, clear=None) -> list[dict]:
    """Greedy placement so labels never overlap each other or the data: each item has x (icon minute), y (icon
    height, just beyond the data at that minute), dir (+1 up / -1 down) and text. The label box starts at x, is
    (len(text) + 3) * x_per_char wide and `height` tall. `clear(x0, x1, dir)` gives the data's extreme over a span,
    so the label sits beyond everything it covers, not only the peak under the icon. An overlapping label then moves
    outward by one height until it's clear. Returns items with `ly` (label height) and `x1` (label end)."""
    placed: list[tuple[float, float, float]] = []   # x0, x1, label y
    out = []
    for it in sorted(items, key=lambda d: d["x"]):
        w = (len(it["text"]) + 3) * x_per_char
        y = it["y"]
        if clear is not None:
            edge = clear(it["x"], it["x"] + w, it["dir"])
            y = max(y, edge + height * 0.7) if it["dir"] > 0 else min(y, edge - height * 0.7)
        while any(not (it["x"] + w <= x0 or it["x"] >= x1) and abs(y - yy) < height for x0, x1, yy in placed):
            y += it["dir"] * height
        placed.append((it["x"], it["x"] + w, y))
        out.append({**it, "ly": y, "x1": it["x"] + w})
    return out


def _goal_items(goals: pd.DataFrame, home_id: int, base, up_for_home=True, match_id: int | None = None) -> list[dict]:
    items = []
    for g in goals.itertuples():
        who = "own goal" if g.own_goal else label(g.number, g.player) if isinstance(g.player, str) else "goal"
        home = int(g.team_id) == home_id
        d = 1 if (home or not up_for_home) else -1
        # the goal's moment: its event (the shot it's credited to), else its frame (no event found for it)
        mo = (["player", int(g.player_id)] if pd.notna(g.player_id) else ["none", 0])
        if match_id is not None:
            eid = getattr(g, "event_id", None)
            mo += ["event", int(match_id), eid] if isinstance(eid, str) and eid else \
                ["frame", int(match_id), int(g.frame)] if pd.notna(getattr(g, "frame", None)) else []
        items.append({"x": float(g.minute), "y": base(g, d), "dir": d, "text": f"{who} {int(g.minute)}'",
                      "team_id": int(g.team_id), "pid": g.player_id, "custom": mo})
    return items


def _draw_goals(fig: go.Figure, placed: list[dict], colours: dict, stem_from: float | None = None) -> None:
    """A small ⚽ just beyond the data at the goal minute; the label beside it, or lifted clear of the data with a
    thin leader line when the bars or lines it would cross are taller. `stem_from`: also draw the line from this
    height (game control: the zero line), so every goal has its own line (Ben, 16 Nov)."""
    for it in placed:
        c = colours[it["team_id"]]
        y0 = it["y"] if stem_from is None else stem_from
        if abs(it["ly"] - y0) > 1e-9:
            fig.add_trace(go.Scatter(x=[it["x"], it["x"]], y=[y0, it["ly"]], mode="lines", hoverinfo="skip",
                                     line=dict(color=faded(c, 0.75), width=1.2), showlegend=False))
        fig.add_trace(go.Scatter(
            x=[it["x"]], y=[it["y"]], mode="text", text=["⚽"], textfont=dict(size=11), showlegend=False,
            hovertext=_hinted([it["text"]], [it["custom"]]), hoverinfo="text", customdata=[it["custom"]]))
        fig.add_annotation(x=it["x"], y=it["ly"], text=it["text"], showarrow=False, xanchor="left", xshift=12,
                           font=dict(size=13, color=c), bgcolor="rgba(20,24,33,0.85)")


def _minute_axis(fig: go.Figure, top_min: float) -> None:
    fig.update_xaxes(range=[0, max(top_min, 90) + 9], showgrid=False, color=MUTED, title="minute",
                     tickvals=list(range(0, int(max(top_min, 90)) + 1, 15)), fixedrange=True)
    fig.add_vline(x=45, line=dict(color=MUTED, width=1, dash="dot"))


def game_control(t: pd.DataFrame, goals: pd.DataFrame, home_id: int, away_id: int, home: str, away: str,
                 colours: dict, match_id: int | None = None) -> go.Figure:
    h = t[t.team_id == home_id].set_index("minute")["rolling"]
    a = t[t.team_id == away_id].set_index("minute")["rolling"]
    d = (h - a).fillna(0)
    fig = go.Figure()
    for sign, tid, nm in ((1, home_id, home), (-1, away_id, away)):
        v = d.clip(lower=0) if sign > 0 else d.clip(upper=0)
        fig.add_trace(go.Bar(x=d.index, y=v, marker_color=colours[tid], name=nm, width=1.0,
                             hovertemplate=f"{nm} ahead by %{{y:.2f}} xThreat (rolling 5 min), minute %{{x}}"
                             "<extra></extra>" if sign > 0 else
                             f"{nm} ahead by %{{customdata:.2f}} xThreat (rolling 5 min), minute %{{x}}<extra></extra>",
                             customdata=-v))
    top = max(d.abs().max(), 0.05)
    gap = 0.18 * top

    def base(g, direction):
        lo, hi = int(g.minute) - 2, int(g.minute) + 2
        win = d.loc[(d.index >= lo) & (d.index <= hi)]
        peak = (win.clip(lower=0).max() if direction > 0 else win.clip(upper=0).min()) if len(win) else 0
        return peak + direction * gap
    items = _goal_items(goals, home_id, base, match_id=match_id)

    def clear(x0, x1, direction):
        win = d.loc[(d.index >= x0 - 1) & (d.index <= x1)]
        return (win.clip(lower=0).max() if direction > 0 else win.clip(upper=0).min()) if len(win) else 0.0
    placed = place_labels(items, x_per_char=1.0, height=0.17 * top, clear=clear)
    _draw_goals(fig, placed, colours, stem_from=0.0)
    ys = [it["ly"] for it in placed] + [top, -top]
    span = max(abs(min(ys)), abs(max(ys))) * 1.12
    _minute_axis(fig, float(d.index.max()))
    fig.update_yaxes(range=[-span, span], showgrid=False, zeroline=True, zerolinecolor=MUTED, color=MUTED,
                     title="", tickformat=".1f", fixedrange=True)
    fig.update_layout(barmode="relative", bargap=0)
    return base_layout(fig, "Game control: who was creating",
                       f"Rolling 5-minute xThreat of completed passes: <span style='color:{colours[home_id]}'>{home}"
                       f"</span> above, <span style='color:{colours[away_id]}'>{away}</span> below | ⚽ goals",
                       height=380, legend=False)


def xthreat_flow(t: pd.DataFrame, goals: pd.DataFrame, home_id: int, away_id: int, home: str, away: str,
                 colours: dict, shots: pd.DataFrame | None = None, match_id: int | None = None) -> go.Figure:
    """Ben's xG flow chart on xThreat (no xG here): cumulative steps, filled beneath, goals as ⚽ just above the
    scoring team's line. With an `xg` column in `shots`, xG lines are added (dashed)."""
    fig = go.Figure()
    cum = {}
    for tid, nm in ((home_id, home), (away_id, away)):
        s = t[t.team_id == tid].set_index("minute").xthreat.cumsum()
        cum[tid] = s
        fig.add_trace(go.Scatter(x=s.index, y=s.values, mode="lines", line=dict(color=colours[tid], width=2.6,
                                 shape="hv"), fill="tozeroy", fillcolor=faded(colours[tid], 0.14),
                                 name=f"{nm} {s.iloc[-1]:.2f}",
                                 hovertemplate=f"{nm}: %{{y:.2f}} xThreat by minute %{{x}}<extra></extra>"))
    if shots is not None and shots.xg.notna().any():
        for tid, nm in ((home_id, home), (away_id, away)):
            q = shots[shots.team_id == tid].sort_values("minute")
            fig.add_trace(go.Scatter(x=q.minute, y=q.xg.cumsum(), mode="lines", line=dict(color=colours[tid],
                                     dash="dash", shape="hv"), name=f"{nm} xG {q.xg.sum():.2f}"))
    top = max(max(s.max() for s in cum.values()), 0.05)
    gap = 0.08 * top

    def base(g, direction):
        s = cum.get(int(g.team_id))
        v = float(s.loc[:int(g.minute)].iloc[-1]) if s is not None and len(s.loc[:int(g.minute)]) else 0.0
        return v + gap
    items = _goal_items(goals, home_id, base, up_for_home=False, match_id=match_id)
    both = pd.concat(cum.values(), axis=1).ffill().fillna(0).max(axis=1)

    def clear(x0, x1, direction):
        win = both.loc[(both.index >= x0 - 1) & (both.index <= x1)]
        return float(win.max()) if len(win) else 0.0
    placed = place_labels(items, x_per_char=1.0, height=0.09 * top, clear=clear)
    _draw_goals(fig, placed, colours)
    _minute_axis(fig, float(max(s.index.max() for s in cum.values())))
    ymax = max([top] + [it["ly"] for it in placed]) * 1.1
    fig.update_yaxes(range=[0, ymax], showgrid=True, gridcolor="#2a3142", color=MUTED, title="xThreat",
                     fixedrange=True)
    fig = base_layout(fig, "xThreat flow", "Cumulative SkillCorner xThreat of completed passes | ⚽ goals",
                      height=380, legend=True)
    fig.update_layout(legend=dict(orientation="v", x=0.01, y=0.98, xanchor="left", yanchor="top",
                                  bgcolor="rgba(20,24,33,0.7)"))
    return fig


def threat_leaders(d: pd.DataFrame, colours: dict, highlight: int | None = None) -> go.Figure:
    d = d.iloc[::-1]
    labs = _lab(d)
    cols = [colours[int(t)] if highlight is None or int(p) == highlight else faded(colours[int(t)], 0.3)
            for t, p in zip(d.team_id, d.player_id)]
    fig = go.Figure(go.Bar(x=d.xthreat, y=labs, orientation="h", marker_color=cols, text=[f"{v:.2f}" for v in
                           d.xthreat], textposition="outside", textfont=dict(size=14),
                           customdata=[["player", int(p)] for p in d.player_id],
                           hovertemplate="%{y}: %{x:.2f} xThreat<br><i>click: open or compare</i><extra></extra>"))
    fig.update_xaxes(showgrid=False, visible=False, range=[0, d.xthreat.max() * 1.25 if len(d) else 1])
    fig.update_yaxes(tickfont=dict(size=14), color=TEXT)
    return base_layout(fig, "Threat leaders", "xThreat of each player's completed passes", height=60 + 30 * len(d))


# -- player maps across matches -------------------------------------------------------------------------------------
RUN_COLOURS = {"behind": "#EE3377", "run_ahead_of_the_ball": "#EE7733", "cross_receiver": "#CCBB44",
               "coming_short": "#33BBEE", "dropping_off": "#0077BB", "support": "#BBBBBB", "overlap": "#009988",
               "underlap": "#44AA99", "pulling_wide": "#AA4499", "pulling_half_space": "#882255"}


def pass_map(passes: pd.DataFrame, colour: str, title: str, length: float, width: float,
             only: str = "all") -> go.Figure:
    """A player's passes: completed in colour, incomplete magenta dotted; `only` = all / progressive (10 m+ forward)
    / line-breaking / into the final third or box."""
    p = Pitch(length, width)
    q = passes
    if only == "progressive":
        q = q[(q.x1 - q.x0) >= 10]
    elif only == "line-breaking":
        q = q[q.line_break.fillna(False).astype(bool)]
    elif only == "entries":
        q = q[q.into_final_third.fillna(False) | q.into_box.fillna(False)]
    good, bad = q[q.complete], q[~q.complete]

    def hov(df, what):
        return [f"{int(mn)}' {what}" + (f" → {label(n, t)}" if isinstance(t, str) else "")
                + (f"<br>xThreat {x:.3f}" if pd.notna(x) else "")
                for mn, n, t, x in zip(df.minute, df.get("target_number", [None] * len(df)),
                                       df.get("target", [None] * len(df)), df.xthreat)]
    mb, mg = moments(bad), moments(good)
    p.arrows(bad.x0, bad.y0, bad.x1, bad.y1, INCOMPLETE, width=1.6, dash="dot", opacity=0.75,
             hover=_hinted(hov(bad, "incomplete"), mb), name=f"Incomplete ({len(bad)})", head=7, custom=mb)
    p.arrows(good.x0, good.y0, good.x1, good.y1, colour, width=2, opacity=0.85,
             hover=_hinted(hov(good, "completed"), mg), name=f"Completed ({len(good)})", head=7, custom=mg)
    pct = 100 * len(good) / len(q) if len(q) else 0
    return p.finish(title, f"{len(q)} passes, {pct:.0f}% completed | filter: {only} | click the legend to hide a kind",
                    legend=True)


def runs_map(runs: pd.DataFrame, title: str, length: float, width: float) -> go.Figure:
    p = Pitch(length, width)
    for sub, g in runs.groupby("subtype"):
        c = RUN_COLOURS.get(sub, GREY)
        hov = [f"{int(mn)}' {str(sub).replace('_', ' ')}<br>{'targeted' if t else 'not targeted'}"
               f"{', received' if r else ''}{', dangerous' if d else ''}"
               for mn, t, r, d in zip(g.minute, g.targeted.fillna(False), g.received.fillna(False),
                                      g.dangerous.fillna(False))]
        nm = f"{str(sub).replace('_', ' ')} ({len(g)})"
        mo = moments(g)
        p.arrows(g.x0, g.y0, g.x1, g.y1, c, width=1.8, opacity=0.85, hover=_hinted(hov, mo), head=7, name=nm,
                 custom=mo)
        rec = g[g.received.fillna(False)]
        # same legend group as the arrows, so hiding or isolating a run type hides its dots too (Ben, 16 Nov)
        p.points(rec.x1, rec.y1, c, size=9, line_colour=TEXT, line_width=1, legend=False, group=nm,
                 hover=[f"received, {int(mn)}'" for mn in rec.minute])
    fig = p.finish(title, f"{len(runs)} runs by type | {int(runs.targeted.fillna(False).sum())} targeted, "
                   f"{int(runs.received.fillna(False).sum())} received (dots) | click a type to show only it, click "
                   "it again for all", legend=True)
    fig.update_layout(legend=dict(itemclick="toggleothers", itemdoubleclick="toggle"))   # one click (Ben, 16 Nov)
    return fig


def heatmap(x, y, colour: str, title: str, sub: str, length: float, width: float) -> go.Figure:
    p = Pitch(length, width)
    p.density(x, y, colour)
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if np.isfinite(x).any():
        p.points([np.nanmean(x)], [np.nanmean(y)], BG, size=16, line_colour=TEXT, line_width=2,
                 hover=["average position"], legend=False)
    return p.finish(title, sub)


def slot_shape(slots: pd.DataFrame, who: pd.DataFrame, state: str, colour: str, title: str, sub: str,
               length: float, width: float) -> go.Figure:
    """A team's average shape by slot across matches (one formation): dot per slot labelled by its football name
    (LCM, not SkillCorner's LM), dotted ±½ SD ellipse, hover: who played there, by share of the slot's minutes."""
    p = Pitch(length, width)
    out_f = slots[slots.slot.ne("GK")]
    p.hull(out_f.x, out_f.y, colour, 0.10)
    p.ellipses(slots.x, slots.y, slots.sd_x, slots.sd_y, colour, 0.06)
    hover = []
    for r in slots.itertuples():
        w = who[who.slot == r.slot].head(8)
        names = "<br>".join(f"{label(n, q)}: {100 * s:.0f}%" for n, q, s in zip(w.number, w.player, w.share))
        more = "" if (who.slot == r.slot).sum() <= 8 else "<br>…"
        hover.append(f"<b>{r.label}</b>{' (SkillCorner ' + r.slot + ')' if r.label != r.slot else ''}<br>"
                     f"average spot {r.x:+.0f} m from halfway | spread ±{r.sd_x:.0f} m long, ±{r.sd_y:.0f} m wide"
                     f"<br><b>Who played there</b> (share of its minutes)<br>{names}{more}")
    X, Y = p.xy(*spread(slots.x, slots.y, 36))   # nudged apart where circles would overlap
    top = who.sort_values("share", ascending=False).drop_duplicates("slot").set_index("slot")
    p.fig.add_trace(go.Scatter(
        x=X, y=Y, mode="markers+text", text=list(slots.label), textposition="middle center",
        textfont=dict(color=BG, size=11, family="Barlow Semi Condensed"),
        marker=dict(size=36, color=colour, line=dict(color=TEXT, width=1.6)), hovertext=hover, hoverinfo="text",
        customdata=[["player", int(top.loc[s, "player_id"])] if s in top.index else None for s in slots.slot],
        showlegend=False))
    return p.finish(title, sub)


def regain_zones(reg: pd.DataFrame, colour: str, title: str, length: float, width: float,
                 n_matches: int) -> go.Figure:
    """Where a team won the ball back (recoveries and interceptions), per match, in thirds by lane."""
    p = Pitch(length, width)
    L, W = length / 2, width / 2
    xe = [-L, -L + length / 3, L - length / 3, L]
    ye = [-W, -W / 3, W / 3, W]
    p.grid(reg.x, reg.y, np.full(len(reg), 1.0 / max(n_matches, 1)), colour=colour, label="regains per match",
           hover_fmt="{:.1f}", edges=(xe, ye))
    return p.finish(title, f"{len(reg)} recoveries and interceptions in {n_matches} matches, per match by third and "
                    "lane | attacking left to right")


def entry_zones(passes: pd.DataFrame, carries: pd.DataFrame, colour: str, title: str, length: float,
                width: float, n_matches: int) -> go.Figure:
    """Where completed passes and carries into the final third or box arrived, counted per zone (per match):
    across several matches the arrows themselves are too many to read."""
    p = Pitch(length, width)
    ps = passes[(passes.into_final_third.fillna(False) | passes.into_box.fillna(False)) & passes.complete]
    cs = carries[carries.into_final_third.fillna(False) | carries.into_box.fillna(False)]
    x = pd.concat([ps.x1, cs.x1])
    y = pd.concat([ps.y1, cs.y1])
    v = np.full(len(x), 1.0 / max(n_matches, 1))
    third = length / 2 - length / 3
    # zones start at the final-third line (Ben, 16 Nov: boxes before the line made no sense); the box edges split
    # the last zones, so "into the box" reads off the grid
    xe = [third, (third + length / 2 - BOX_DEPTH) / 2, length / 2 - BOX_DEPTH, length / 2 - 5.5, length / 2]
    ye = [-width / 2, -BOX_HALF, -9.16, 9.16, BOX_HALF, width / 2]
    p.grid(x, y, v, colour=colour, label="entries per match", hover_fmt="{:.1f}", edges=(xe, ye))
    p.line(third, -width / 2, third, width / 2, label="final third")
    short = int((x < third).sum())
    return p.finish(title, f"Completed passes ({len(ps)}) and carries ({len(cs)}) into the final third or box, "
                    f"by where they arrived | per match over {n_matches} | zones follow the box lines"
                    + (f" | {short} arrived just short of the line (not shown)" if short else ""))


# -- the Timeline (phase 4): each team's shape through the match ----------------------------------------------------
def timeline(pts: pd.DataFrame, goals: pd.DataFrame, changes: pd.DataFrame, axis: list[dict], home_id: int,
             away_id: int, home: str, away: str, colours: dict, title: str, sub: str, ytitle: str,
             means: dict | None = None, possession: pd.DataFrame | None = None, match_id: int | None = None,
             height: int = 380) -> go.Figure:
    """One measure over match time, a line per team (`timeline` contract). A bin with too few samples isn't drawn,
    and the line crosses it dashed (Ben, 18 Nov: "if there's a gap, connect with dashed line"), so a stretch with no
    reading never looks like one; mostly-estimated bins are hollow. Points carry ("none", 0, "from", match, frame): a
    click offers playing from the bin's first frame. `goals` need an `x` column (minutes on this axis): a ⚽ on a disc in
    the scoring team's colour with the score after it. `changes` (substitutions): a dotted line and ▼ in the team's
    colour; `means` (team -> value) a dashed line each; `possession` (x0, x1, team_id) shades who had the ball. The
    legend names each of these (Ben asked what the shading and the dotted lines were)."""
    fig = go.Figure()
    # shapes and annotations are collected and set once at the end: plotly's add_vrect/add_vline re-validate the
    # whole layout on every call, which took ~8 s for a match's 60-200 possession bins (18 Nov, cold Timeline)
    shapes, notes = [], []

    def vline(x, colour, dash):
        shapes.append(dict(type="line", xref="x", yref="paper", x0=x, x1=x, y0=0, y1=1,
                           line=dict(color=colour, width=1.4 if dash == "dot" and colour != MUTED else 1, dash=dash)))
    if possession is not None:
        for r in possession.itertuples():
            shapes.append(dict(type="rect", xref="x", yref="paper", x0=r.x0, x1=r.x1, y0=0, y1=1, line_width=0,
                               fillcolor=faded(colours[int(r.team_id)], 0.08), layer="below"))
    for a in axis[1:]:
        vline(a["x0"], MUTED, "dot")
        notes.append(dict(x=a["x0"], y=1.0, xref="x", yref="paper", text="HT", showarrow=False, yanchor="bottom",
                          font=dict(size=11, color=MUTED)))
    for tid, nm in ((home_id, home), (away_id, away)):
        d = pts[(pts.team_id == tid) & pts.drawn].sort_values("x")
        c = colours[tid]
        # solid between neighbouring bins of one half; a dashed link across anything else (an undrawn bin, a stretch
        # with no play, half-time)
        xs, ys, cd, hv, hollow = [], [], [], [], []
        dx, dy = [], []
        prev = None
        for r in d.itertuples():
            if prev is not None and (r.period != prev.period or r.bin != prev.bin + 1):
                xs.append(None); ys.append(None); cd.append(None); hv.append(""); hollow.append(False)  # noqa: E702
                dx += [prev.x, r.x, None]; dy += [prev.value, r.value, None]  # noqa: E702
            xs.append(r.x); ys.append(r.value)  # noqa: E702
            cd.append(["none", 0, "from", int(match_id) if match_id is not None else 0, int(r.frame)])
            hv.append(f"{nm}: {r.value:+.1f} m, {r.samples / 2:.0f} s of play, {100 * r.seen:.0f}% of positions seen"
                      + (" (mostly estimated)" if r.hollow else "")
                      + (PLAY_HINT.replace("this moment", "from here") if match_id is not None else ""))
            hollow.append(bool(r.hollow))
            prev = r
        if dx:
            fig.add_trace(go.Scatter(x=dx, y=dy, mode="lines", line=dict(color=faded(c, 0.75), width=1.4, dash="dash"),
                                     hoverinfo="skip", showlegend=False, connectgaps=False))
        fig.add_trace(go.Scatter(
            x=xs, y=ys, mode="lines+markers", name=nm, line=dict(color=c, width=2.2), connectgaps=False,
            marker=dict(size=7, color=[BG if h else c for h in hollow], line=dict(color=c, width=1.6),
                        symbol="circle"),
            customdata=cd, hovertext=hv, hoverinfo="text"))
        if means and means.get(tid) is not None and pd.notna(means[tid]):
            shapes.append(dict(type="line", xref="paper", yref="y", x0=0, x1=1, y0=means[tid], y1=means[tid],
                               line=dict(color=faded(c, 0.7), width=1.2, dash="dash")))
    for r in changes.itertuples():
        c = colours[int(r.team_id)]
        vline(r.x, faded(c, 0.8), "dot")
        fig.add_trace(go.Scatter(x=[r.x], y=[0], yaxis="y2", mode="markers", marker=dict(symbol="triangle-down",
                                 size=9, color=c), hovertext=[r.text], hoverinfo="text", showlegend=False))
    score = {home_id: 0, away_id: 0}
    for g in goals.dropna(subset=["x"]).sort_values("x").itertuples():
        tid = int(g.team_id)
        score[tid] = score.get(tid, 0) + 1
        sc = f"{score[home_id]}-{score[away_id]}"
        who = "own goal" if g.own_goal else label(g.number, g.player) if isinstance(g.player, str) else "goal"
        mo = ["player", int(g.player_id)] if pd.notna(g.player_id) else ["none", 0]
        if match_id is not None:
            eid = getattr(g, "event_id", None)
            mo += (["event", int(match_id), eid] if isinstance(eid, str) and eid else
                   ["frame", int(match_id), int(g.frame)] if pd.notna(getattr(g, "frame", None)) else [])
        text = f"{home if tid == home_id else away} goal, {sc}: {who} {int(g.minute)}'"
        fig.add_trace(go.Scatter(
            x=[g.x], y=[1], yaxis="y2", mode="markers+text", text=["⚽"], textposition="middle center",
            textfont=dict(size=11), marker=dict(size=19, color=colours[tid], line=dict(color=BG, width=1)),
            customdata=[mo], hovertext=_hinted([text], [mo]), hoverinfo="text", showlegend=False))
        notes.append(dict(x=g.x, y=1, xref="x", yref="y2", text=f"<b>{sc}</b>", showarrow=False, xanchor="left",
                          xshift=11, font=dict(size=11, color=colours[tid])))
    # what the marks mean, in the legend (entries with no data)
    for tid, nm in ((home_id, home), (away_id, away)):
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", name=f"{nm} had the ball (shading)",
                                 marker=dict(symbol="square", size=12, color=faded(colours[tid], 0.35))))
    fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines+markers", name="substitution",
                             line=dict(color=MUTED, dash="dot", width=1.4),
                             marker=dict(symbol="triangle-down", size=9, color=MUTED)))
    fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", name="across a gap (under 10 s of play)",
                             line=dict(color=MUTED, dash="dash", width=1.4)))
    # ticks every 15 minutes of match clock in each half; where two would touch (45' at the end of the first half
    # and 45' at the start of the second, Ben, 18 Nov) the later one stays
    ticks = []
    for a in axis:
        m0 = int(np.ceil(a["clock0"] / 15 - 1e-9)) * 15
        for mm in range(m0, int(a["clock0"] + (a["x1"] - a["x0"])) + 1, 15):
            ticks.append((a["x0"] + mm - a["clock0"], f"{mm}'"))
    kept = []
    for x, s in sorted(ticks):
        if kept and x - kept[-1][0] < 6:
            kept.pop()
        kept.append((x, s))
    x1 = max([a["x1"] for a in axis] or [90])
    fig.update_xaxes(range=[0, x1 + 1], tickvals=[k[0] for k in kept], ticktext=[k[1] for k in kept],
                     showgrid=False, color=MUTED, title="", fixedrange=True)
    fig.update_yaxes(showgrid=True, gridcolor="#2a3142", color=MUTED, title=ytitle, fixedrange=True,
                     zeroline=True, zerolinecolor=MUTED)
    fig.update_layout(yaxis2=dict(overlaying="y", range=[-0.2, 1.15], visible=False, fixedrange=True))
    fig.layout.shapes = shapes            # assigned, not update_layout(shapes=): that merges by position (16 Nov)
    fig.layout.annotations = notes
    fig = base_layout(fig, title, sub, height=height, legend=True)
    # the legend under the tick labels, not on them (Ben, 18 Nov: labels overlapped)
    fig.update_layout(legend=dict(orientation="h", yanchor="top", y=-0.1, x=0.5, xanchor="center", font=dict(size=12)),
                      margin=dict(b=90))
    return fig


# every chart above is a pure function of its frames and options: remember built figures (pitch.figcache)
cache_figures(globals(), ["network", "shape", "entries", "threat_passes", "engagements", "shots", "game_control",
                          "xthreat_flow", "timeline", "threat_leaders", "pass_map", "runs_map", "heatmap", "slot_shape",
                          "regain_zones", "entry_zones"])

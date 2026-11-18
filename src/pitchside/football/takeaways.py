"""Short takeaways for each report chart: at most four bullets, each a fact with its number, no adjectives without
one. Pure functions of the same frames the charts draw (football/frames.py contracts).

Lanes: the attacking frame has +y on the attacking team's left, so y > width/6 is the left lane, y < -width/6 the
right, and between them the centre.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .frames import label

MAX = 4


def _lane(y: pd.Series, width: float) -> pd.Series:
    return pd.Series(np.select([y > width / 6, y < -width / 6], ["left", "right"], "centre"), index=y.index)


def _lanes_text(y: pd.Series, width: float) -> str:
    if y.empty:
        return ""
    s = _lane(y, width).value_counts(normalize=True)
    return ", ".join(f"{k} {100 * s.get(k, 0):.0f}%" for k in ("left", "centre", "right"))


def _names(df: pd.DataFrame, pid_col="player_id") -> dict:
    return {int(r[pid_col]): label(r.get("number"), r.get("player")) for _, r in df.iterrows()
            if pd.notna(r[pid_col])}


def network(nodes: pd.DataFrame, links: pd.DataFrame, width: float) -> list[str]:
    if nodes.empty:
        return []
    nm = _names(nodes)
    out = []
    top = links.sort_values("n", ascending=False).head(3)
    if len(top):
        out.append("Top links: " + "; ".join(f"{nm.get(int(r.a), '?')} ↔ {nm.get(int(r.b), '?')} {int(r.n)}"
                                             for r in top.itertuples()))
    inv = nodes.assign(inv=nodes.made + nodes.received).sort_values("inv", ascending=False).head(3)
    out.append("Most involved: " + "; ".join(f"{nm[int(r.player_id)]} {int(r.inv)} passes" for r in inv.itertuples()))
    w = nodes.assign(w=nodes.touches)
    lane = _lane(w.y, width)
    share = w.groupby(lane).w.sum() / max(w.w.sum(), 1)
    out.append("Touches by lane: " + ", ".join(f"{k} {100 * share.get(k, 0):.0f}%" for k in ("left", "centre",
                                                                                             "right")))
    hi = nodes.loc[nodes.x.idxmax()]
    out.append(f"Highest on average: {nm[int(hi.player_id)]} ({hi.x:+.0f} m from halfway)")
    return out[:MAX]


def shape(s: pd.DataFrame, state: str, width: float) -> list[str]:
    a = s[s.state == state]
    o = s[s.state != state]
    if a.empty:
        return []
    nm = _names(a)
    out_f = a[a.role.ne("GK")]
    out = []
    if len(out_f):
        out.append(f"Outfield block {out_f.x.max() - out_f.x.min():.0f} m deep and {out_f.y.max() - out_f.y.min():.0f} "
                   f"m wide, centred {out_f.x.mean():+.0f} m from halfway")
    if len(o):
        j = a.set_index("player_id")[["x", "y"]].join(o.set_index("player_id")[["x", "y"]], rsuffix="_o", how="inner")
        j["move"] = np.hypot(j.x - j.x_o, j.y - j.y_o)
        j["dx"] = j.x - j.x_o
        if len(j):
            mv = j.move.idxmax()
            out.append(f"Moves most between phases: {nm.get(int(mv), '?')} ({j.move.max():.0f} m)")
            out.append(f"Whole team {abs(j.dx.mean()):.0f} m {'higher' if j.dx.mean() > 0 else 'deeper'} "
                       f"{'with' if state == 'in' else 'without'} the ball")
    if "sd_x" in a and a.sd_x.notna().any():
        roam = a.assign(r=np.hypot(a.sd_x, a.sd_y)).sort_values("r", ascending=False).iloc[0]
        out.append(f"Roams most: {nm.get(int(roam.player_id), '?')} (spread ±{roam.r:.0f} m)")
    return out[:MAX]


def positioning(s: pd.DataFrame, pid: int) -> list[str]:
    """One player's spot relative to his team's outfield centre, in and out of possession."""
    out = []
    for state, word in (("in", "With the ball"), ("out", "Without it")):
        a = s[s.state == state]
        me = a[a.player_id == pid]
        if me.empty:
            continue
        r = me.iloc[0]
        team = a[a.role.ne("GK")]
        dx, dy = r.x - team.x.mean(), r.y - team.y.mean()
        rank_h = int((team.x > r.x).sum()) + 1
        out.append(f"{word}: {abs(dx):.0f} m {'ahead of' if dx >= 0 else 'behind'} the team's centre, "
                   f"{abs(dy):.0f} m to its {'left' if dy > 0 else 'right'}; {rank_h}. highest of {len(team)}")
    both = s[s.player_id == pid].set_index("state")
    if {"in", "out"} <= set(both.index):
        d = np.hypot(both.loc["in", "x"] - both.loc["out", "x"], both.loc["in", "y"] - both.loc["out", "y"])
        out.append(f"Moves {d:.0f} m between his spots in and out of possession")
    return out[:MAX]


def entries(passes: pd.DataFrame, carries: pd.DataFrame, width: float) -> list[str]:
    p = passes[passes.into_final_third.fillna(False) | passes.into_box.fillna(False)]
    c = carries[carries.into_final_third.fillna(False) | carries.into_box.fillna(False)]
    if p.empty and c.empty:
        return ["No passes or carries into the final third or box"]
    out = [f"Entries: {int(p.complete.sum())} completed passes of {len(p)}, {len(c)} carries"]
    both = pd.concat([p[p.complete][["player_id", "number", "player", "y1"]],
                      c[["player_id", "number", "player", "y1"]]])
    if len(both):
        nm = _names(both)
        top = both.player_id.value_counts().head(3)
        out.append("Most entries: " + "; ".join(f"{nm[int(k)]} {v}" for k, v in top.items()))
        out.append("Where they arrived: " + _lanes_text(both.y1, width))
    box = p[p.into_box.fillna(False)]
    if len(box):
        out.append(f"Into the box: {int(box.complete.sum())}/{len(box)} passes completed")
    return out[:MAX]


def xthreat(passes: pd.DataFrame, zones: pd.DataFrame | None, length: float, width: float) -> list[str]:
    p = passes[passes.complete & passes.xthreat.notna()]
    if p.empty:
        return []
    total = p.xthreat.sum()
    nm = _names(p)
    g = p.groupby("player_id").xthreat.sum().sort_values(ascending=False).head(3)
    out = [f"Total {total:.2f}; top: " + "; ".join(f"{nm[int(k)]} {v:.2f}" for k, v in g.items())]
    third = length / 2 - length / 3
    out.append(f"{100 * p[p.x0 >= third].xthreat.sum() / total:.0f}% from passes starting in the final third")
    lane = p.groupby(_lane(p.y0, width)).xthreat.sum() / total
    out.append("By lane: " + ", ".join(f"{k} {100 * lane.get(k, 0):.0f}%" for k in ("left", "centre", "right")))
    return out[:MAX]


def engagements(e: pd.DataFrame, length: float) -> list[str]:
    if e.empty:
        return []
    third = length / 3
    zone = np.select([e.x < -length / 2 + third, e.x > length / 2 - third], ["own third", "final third"],
                     "middle third")
    z = pd.Series(zone).value_counts(normalize=True)
    nm = _names(e)
    top = e.player_id.value_counts().head(3)
    reg = e[e.outcome == "regain"]
    out = [f"{len(e)} engagements, {len(reg)} won the ball back ({100 * len(reg) / len(e):.0f}%)",
           "Where: " + ", ".join(f"{k} {100 * z.get(k, 0):.0f}%" for k in ("own third", "middle third",
                                                                           "final third")),
           "Most engaged: " + "; ".join(f"{nm[int(k)]} {v}" for k, v in top.items())]
    if len(reg):
        r = reg.player_id.value_counts().head(1)
        out.append(f"Most regains: {nm[int(r.index[0])]} {int(r.iloc[0])}")
    return out[:MAX]


def shots(s: pd.DataFrame, box_depth: float = 16.5, box_half: float = 20.16, length: float = 105.0) -> list[str]:
    if s.empty:
        return ["No shots"]
    inside = ((s.x >= length / 2 - box_depth) & (s.y.abs() <= box_half)).mean()
    out = [f"{len(s)} shots, {int((s.outcome == 'goal').sum())} goals; {100 * inside:.0f}% from inside the box, "
           f"median {s.distance.median():.0f} m out"]
    if s.xg.notna().any():
        out.append(f"xG {s.xg.sum():.2f} ({s.xg.sum() / len(s):.2f} per shot)")
    nm = _names(s)
    top = s.player_id.value_counts().head(3)
    out.append("Most shots: " + "; ".join(f"{nm[int(k)]} {v}" for k, v in top.items()))
    off = (s.outcome == "off_target").mean()
    out.append(f"{100 * off:.0f}% went off target (goal kick next)")
    return out[:MAX]


def control(t: pd.DataFrame, home_id: int, away_id: int, home: str, away: str) -> list[str]:
    """From the rolling xThreat difference: who had the upper hand for longer, and the longest spell."""
    h = t[t.team_id == home_id].set_index("minute")["rolling"]
    a = t[t.team_id == away_id].set_index("minute")["rolling"]
    d = (h - a).fillna(0)
    if d.abs().sum() == 0:
        return []
    up_h, up_a = int((d > 0.01).sum()), int((d < -0.01).sum())
    out = [f"{home} on top {up_h} min, {away} {up_a} min (rolling 5-min xThreat)"]
    sign = np.sign(d.where(d.abs() > 0.01, 0))
    best, cur, start, who = 0, 0, 0, 0
    for i, (minute, s) in enumerate(sign.items()):
        cur = cur + 1 if i and s == sign.iloc[i - 1] and s != 0 else (1 if s != 0 else 0)
        if cur > best:
            best, who, start = cur, s, minute - cur + 1
    if best:
        out.append(f"Longest spell: {home if who > 0 else away}, {start}'-{start + best - 1}'")
    return out


def flow(t: pd.DataFrame, home_id: int, away_id: int, home: str, away: str, goals: pd.DataFrame) -> list[str]:
    tot = t.groupby("team_id").xthreat.sum()
    out = [f"xThreat: {home} {tot.get(home_id, 0):.2f}, {away} {tot.get(away_id, 0):.2f}"]
    for tid, nm in ((home_id, home), (away_id, away)):
        g = t[t.team_id == tid].set_index("minute").xthreat
        if g.sum() > 0:
            r = g.rolling(15, min_periods=1).sum()
            out.append(f"{nm}'s best 15 min: {max(int(r.idxmax()) - 14, 0)}'-{int(r.idxmax())}' ({r.max():.2f})")
    return out[:MAX]


# -- against the average (Ben, 16 Nov: "with a comparison against the average (by position for players)") -----------
def _num(v: float) -> str:
    if v is None or not np.isfinite(v):
        return "-"
    return f"{v:.2f}" if abs(v) < 10 else f"{v:.1f}" if abs(v) < 100 else f"{v:.0f}"


def ordinal(n: float) -> str:
    n = int(round(n))
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


LEVEL_SD = 0.25   # within a quarter of the group's standard deviation of the median counts as about level


def _mark(v: float, ref: float, better: int, spread: float | None = None) -> str:
    """▲ / ▼ for better / worse than the reference (lower-is-better metrics flipped); ≈ when the gap is under
    LEVEL_SD of the group's spread. A flat 5% band called pass completion 79.9 vs 83.3 level although that gap is
    most of the league's spread (Ben, 16 Nov); the spread puts the band where the metric actually varies."""
    if not (np.isfinite(v) and np.isfinite(ref)):
        return "≈"
    band = LEVEL_SD * spread if spread is not None and np.isfinite(spread) and spread > 0 else 0.0
    if abs(v - ref) <= band:
        return "≈"
    return "▲" if (v > ref) == (better > 0) else "▼"


def vs_group(me: pd.Series, pct: pd.Series, group: pd.DataFrame, keys: list[str], metrics: dict,
             who: str = "group", lead: str | None = None) -> list[str]:
    """One takeaway: the player's per-90 value on each metric against the comparison group's median, with his
    percentile; ▲/▼ for better/worse than the median."""
    items = []
    for k in keys:
        m = metrics.get(k)
        if m is None or k not in me or k not in group:
            continue
        v, med = float(me[k]), float(group[k].median())
        unit = "%" if m.kind == "share" else " km/h" if m.kind == "max" else ""   # per 90 is in the lead
        p = pct.get(k, np.nan) if pct is not None else np.nan
        items.append(f"{m.label} {_num(v)}{unit} {_mark(v, med, m.better, float(group[k].std()))} median {_num(med)}"
                     + (f", {ordinal(p)} pct" if np.isfinite(p) else ""))
    lead = lead or (f"Vs {who} median, per 90" if len(who) <= 18 else "Vs group median, per 90")
    return [f"{lead}: " + "; ".join(items)] if items else []


def vs_league(row: pd.Series, table: pd.DataFrame, keys: list[str], labels: dict, better: dict,
              ranks: pd.Series | None = None, per: str = "per match") -> list[str]:
    """One takeaway: a team's value on each measure against the league median (`table`: one row per team, or one
    per team-match for a single match), with its rank when `ranks` is given."""
    items = []
    for k in keys:
        if k not in row or k not in table:
            continue
        v, med = float(row[k]), float(table[k].median())
        rk = ranks.get(k + "_rank") if ranks is not None else None
        items.append(f"{labels.get(k, k)} {_num(v)} {_mark(v, med, better.get(k, 1), float(table[k].std()))} "
                     f"median {_num(med)}"
                     + (f", #{int(rk)}/{len(table)}" if rk is not None and np.isfinite(rk) else ""))
    return [f"Vs league median, {per}: " + "; ".join(items)] if items else []


# -- one player in one match (the match report's player focus; Ben, 16 Nov: "more summary points") ------------------
def focus_heat(x: pd.Series, y: pd.Series, length: float, width: float) -> list[str]:
    x, y = pd.Series(x, dtype=float).dropna(), pd.Series(y, dtype=float).dropna()
    if x.empty:
        return []
    third = length / 2 - length / 3
    lane = _lane(pd.Series([y.mean()]), width).iloc[0]
    return [f"Average spot: {x.mean():+.0f} m from halfway, {lane} lane",
            f"Time by third: own {100 * (x < -third).mean():.0f}%; middle "
            f"{100 * ((x >= -third) & (x < third)).mean():.0f}%; final {100 * (x >= third).mean():.0f}%"]


def focus_threat(passes: pd.DataFrame, pid: int, team_id: int) -> list[str]:
    p = passes[passes.complete & passes.xthreat.notna()]
    if p.empty:
        return []
    by = p.groupby("player_id").xthreat.sum().sort_values(ascending=False)
    mine = float(by.get(pid, 0.0))
    team = float(p[p.team_id == team_id].xthreat.sum())
    rank = int((by > mine).sum()) + 1
    return [f"His xThreat: {mine:.2f}, #{rank} of {len(by)} in the match, "
            f"{100 * mine / team if team else 0:.0f}% of his team's {team:.2f}"]


def focus_network(nodes: pd.DataFrame, links: pd.DataFrame, pid: int) -> list[str]:
    if nodes.empty or pid not in set(nodes.player_id):
        return ["Not on the pitch during the same-XI spell the network uses."]
    me = nodes[nodes.player_id == pid].iloc[0]
    rank = int((nodes.touches > me.touches).sum()) + 1
    nm = _names(nodes)
    mine = links[(links.a == pid) | (links.b == pid)].sort_values("n", ascending=False).head(3)
    partners = "; ".join(f"{nm.get(int(b if a == pid else a), '?')} {int(n)}" for a, b, n in zip(mine.a, mine.b, mine.n))
    out = [f"In the spell: {int(me.made)} passes made, {int(me.received)} received; #{rank} of {len(nodes)} "
           "for touches in his team"]
    if partners:
        out.append(f"Main partners: {partners}")
    return out


def focus_entries(passes: pd.DataFrame, carries: pd.DataFrame, pid: int) -> list[str]:
    ps = passes[(passes.player_id == pid) & (passes.into_final_third.fillna(False) | passes.into_box.fillna(False))]
    cs = carries[(carries.player_id == pid) & (carries.into_final_third.fillna(False) | carries.into_box.fillna(False))]
    if ps.empty and cs.empty:
        return ["No passes or carries into the final third or box."]
    box = int((ps.into_box.fillna(False) & ps.complete).sum()) + int(cs.into_box.fillna(False).sum())
    return [f"Entries: {len(ps)} passes ({int(ps.complete.sum())} completed); {len(cs)} carries; {box} into the box"]


def focus_engagements(e: pd.DataFrame, pid: int, length: float, high_m: float) -> list[str]:
    q = e[e.player_id == pid]
    if q.empty:
        return ["No on-ball engagements."]
    won = int((q.outcome == "regain").sum())
    high = int((q.x >= length / 2 - high_m).sum())
    return [f"Engagements: {len(q)}; won the ball {won} ({100 * won / len(q):.0f}%); {high} within {high_m:.0f} m "
            "of goal"]


def focus_shots(s: pd.DataFrame, pid: int) -> list[str]:
    q = s[s.player_id == pid]
    if q.empty:
        return []
    return [f"Shots: {len(q)}; goals {int((q.outcome == 'goal').sum())}; median {q.distance.median():.0f} m out"]


def moment(f: dict, drawn: list[dict] | None = None, layers=(), bl: str = "deepest",
           space: dict | None = None) -> list[str]:
    """Takeaways under the match report's Playback pitch for one frame, from `window.moment`: who has the ball and for how long, the
    defending team's back line against its usual height in this phase, and how many defenders are goal-side.

    With layers on the pitch (PLAN.md phase 3), the takeaways give what is drawn (`window.layer_facts`, measured as
    the player measures it): with the back line on, the back line line gives both teams' drawn back lines instead of
    the frame's deepest line; with the block outline on, a line gives each block's length and width; with space
    control on (`window.space_facts`), each team's share of the pitch and of the half it attacks."""
    out = moment_base(f)
    out = _with_layers(out, drawn, layers, bl) if drawn else out
    if "space" in layers and space is not None:
        out = _with_space(out, space)
    return out[:MAX]


def _with_space(out: list[str], sp: dict) -> list[str]:
    """`out` with space control's line, second (after who has the ball)."""
    if sp["shares"] is None:
        line = f"Space control not drawn: {sp['hidden']} not seen"
    else:
        s, (home, away) = sp["shares"], sp["names"]
        line = (f"Space as drawn ({'Voronoi' if sp['mode'] == 'voronoi' else sp['mode']}): "
                f"{home} {s['pitch'][0]:.0%} of the pitch, {s['attack_half'][0]:.0%} of {away}’s half; "
                f"{away} {s['pitch'][1]:.0%} of the pitch, {s['attack_half'][1]:.0%} of {home}’s half")
    return out[:1] + [line] + out[1:]


def _where(v: float) -> str:
    return f"{abs(v):.1f} m {'inside their own half' if v < 0 else 'into the opponents’ half'}"


def _with_layers(out: list[str], drawn: list[dict], layers, bl: str) -> list[str]:
    """`out` with the drawn layers' measures: the back line line replaced by both teams' drawn back lines, a block
    line added."""
    def team_text(t, text):
        return (f"{t['name']} not drawn ({t['hidden']} of {t['outfield']} not seen)" if t["hidden"]
                else f"{t['name']} {text(t)}")
    if "backline" in layers:
        how = "four deepest" if bl == "deepest" else "back-line roles"
        line = f"Back line as drawn ({how}): " + "; ".join(
            team_text(t, lambda t: _where(t["back_line"]) if t["back_line"] is not None else "not read")
            for t in drawn)
        out = [line if x.startswith("Back line") else x for x in out]
        if not any(x.startswith("Back line as drawn") for x in out):
            out.insert(1, line)
    if "hull" in layers:
        out.insert(2, "Block: " + "; ".join(
            team_text(t, lambda t: f"{t['length']:.0f} m deep, {t['width']:.0f} m wide" if t["length"] is not None
                      else "not read") for t in drawn))
    return out[:MAX]


def moment_base(f: dict) -> list[str]:
    """`moment` before any layer: the frame's own reading."""
    out = []
    if f.get("clock") is None:
        return out
    if not f.get("tracked"):
        out.append("No tracking at this frame: a broadcast replay or camera cut")
    if f.get("team_name"):
        who = f"{f['carrier']} ({f['team_name']})" if f.get("carrier") else f["team_name"]
        held = ""
        if f.get("held_s") is not None:
            held = (f"; {f['team_name']} have had it {f['held_s']:.1f} s"
                    + (" since tracking resumed after a broadcast cut" if f.get("since_cut") else ""))
        out.append(f"On the ball: {who}{held}")
    else:
        out.append("On the ball: nobody (loose or out of play)")
    if f.get("defending") and f.get("outfield") is not None:
        est = f", {f['estimated']} of them estimated" if f.get("estimated") else ""
        if f.get("back_line") is not None:
            bl, usual = f["back_line"], f.get("usual_back_line")
            where = lambda v: f"{abs(v):.1f} m {'inside their own half' if v < 0 else 'into the opponents’ half'}"  # noqa: E731
            text = f"Back line: {f['defending']}'s deepest line {where(bl)}{est}"
            if usual is not None:
                diff = bl - usual
                text += (f"; usually {where(usual)} ({f['usual_key'].lower()}, their average), so "
                         f"{abs(diff):.1f} m {'higher' if diff > 0 else 'deeper'}")
            out.append(text)
        else:
            out.append(f"Back line: not read ({f['outfield']} of {f['defending']}'s outfield players tracked{est})")
        out.append(f"Goal-side: {f['goal_side']} of {f['defending']}'s {f['outfield']} outfield players are between "
                   f"the ball and their goal")
    return out[:MAX]


# -- the match report's Timeline (phase 4) -----------------------------------------------------------------------------
TIMELINE_WORDS = {"back_deepest": ("back line", "higher", "deeper"), "back_roles": ("back line", "higher", "deeper"),
                  "width": ("block width", "wider", "narrower"), "length": ("block length", "longer", "shorter")}


def _timeline_where(v: float, measure: str) -> str:
    if measure.startswith("back_"):
        return f"{abs(v):.1f} m {'inside their own half' if v < 0 else 'into the opponents’ half'}"
    return f"{v:.1f} m"


def timeline(t: pd.DataFrame, measure: str, teams: dict, league: pd.DataFrame, match_id: int,
             with_ball: bool = False) -> list[str]:
    """Takeaways under one Timeline chart, from the samples it averages (`measures.team_measures`): each team's
    match mean, the biggest change between the halves, and each team against the league's team-matches (`league`:
    one row per match x team with `measure`; rank 1 = the highest value). `teams`: team id -> name, home first."""
    word, up, down = TIMELINE_WORDS[measure]
    from . import measures as M
    d = M.sample(t, with_ball)
    d = d[d[measure].notna()]
    if d.empty:
        return []
    sample = "over all play" if with_ball else "without the ball"
    mean = d.groupby("team_id")[measure].mean()
    ids = [tid for tid in teams if tid in mean.index]
    out = [f"Mean {word} {sample}: " + "; ".join(f"{teams[tid]} {_timeline_where(mean[tid], measure)}" for tid in ids)]
    if len(ids) == 2:
        gap = mean[ids[0]] - mean[ids[1]]
        out[0] += (" (level)" if abs(gap) < 0.05 else
                   f" ({teams[ids[0]] if gap > 0 else teams[ids[1]]} {abs(gap):.1f} m {up})")
    halves = d.groupby(["team_id", "period"])[measure].mean().unstack()
    if {1, 2} <= set(halves.columns):
        ch = (halves[2] - halves[1]).dropna()
        if len(ch):
            tid = ch.abs().idxmax()
            out.append(f"Biggest change at half-time: {teams.get(tid, tid)} {abs(ch[tid]):.1f} m "
                       f"{up if ch[tid] > 0 else down} ({halves.at[tid, 1]:+.1f} → {halves.at[tid, 2]:+.1f} m)")
    lg = league.dropna(subset=[measure])
    if len(lg):
        med = float(lg[measure].median())
        parts = []
        for tid in ids:
            row = lg[(lg.match_id == match_id) & (lg.team_id == tid)]
            if not len(row):
                continue
            v = float(row[measure].iloc[0])
            rank = int((lg[measure] > v).sum()) + 1
            parts.append(f"{teams[tid]} {v:+.1f} m, {abs(v - med):.1f} m {up if v > med else down} than the median "
                         f"(#{rank}/{len(lg)}, 1 = {up.replace('er', 'est') if up.endswith('er') else up})")
        if parts:
            out.append(f"Vs league median ({med:+.1f} m per team-match, {sample}): " + "; ".join(parts))
    return out[:MAX]


CHANNELS_MIN = 30     # under this many conceded entries the shares get a warning mark


def channels(conceded: pd.DataFrame, team_id: int, team: str, n_matches: int) -> list[str]:
    """Takeaways under "where opponents' entries arrived" (`frames.conceded_entries` for every team): entries
    conceded per match, the share in each lane with a 90% Wilson interval, and the lane they used most against the
    league's median share in that lane (rank 1 = most). Lanes are named from the defending team's side as well (the
    attacker's left is its right)."""
    from .frames import LANES
    from .stats import _wilson
    mine = conceded[conceded.team_id == team_id]
    n = len(mine)
    if not n:
        return [f"No opponent entries into the final third or box against {team}"]
    share = mine.lane.value_counts().reindex(LANES, fill_value=0)
    warn = " ⚠ few entries" if n < CHANNELS_MIN else ""
    out = [f"Opponents' entries against {team}: {n / max(n_matches, 1):.1f} per match ({n} in {n_matches}){warn}"]
    parts = []
    for lane in LANES:
        lo, hi = _wilson(int(share[lane]), n)
        parts.append(f"{lane} {100 * share[lane] / n:.0f}% ({lo:.0f}-{hi:.0f})")
    out.append("By lane, as the opponents attack (90% range): " + "; ".join(parts))
    top = share.idxmax()
    ours = {"down the left": "down their right", "left channel": "their right channel", "centre": "the centre",
            "right channel": "their left channel", "down the right": "down their left"}[top]
    lg = conceded.groupby("team_id").lane.value_counts(normalize=True).unstack(fill_value=0)
    if top in lg.columns and len(lg) > 1:
        v = float(lg.at[team_id, top]) if team_id in lg.index else np.nan
        med = float(lg[top].median())
        rank = int((lg[top] > v).sum()) + 1
        out.append(f"Most often {ours} ({top} as they attack): {100 * v:.0f}% vs league median {100 * med:.0f}%, "
                   f"#{rank}/{len(lg)} (1 = most)")
    return out[:MAX]


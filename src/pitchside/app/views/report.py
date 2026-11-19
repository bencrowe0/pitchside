"""Match report page: one match, in sections (only the chosen one is computed).
- Overview: score and match facts with comparison bars, game control, xThreat flow, threat leaders.
- Playback: the match on a pitch, any half at any speed, with the whole match on a strip (`app/playback_ui.py`).
- In possession / Out of possession / Shots: the two teams side by side, each chart with 2-4 takeaways.
- Player focus: one player in this match (his numbers with ranks, his key moments to play, his actions highlighted
  on the match charts).
- One figure: the whole report as one image, to download and share.
Charts are interactive: hover for detail, click a player for his report or to compare. Data: `football/frames.py`;
charts: `app/match_charts.py`; takeaways: `football/takeaways.py`."""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from pitchside.app import match_charts as MC
from pitchside.app import nav, sidebar, state, stats_cache
from pitchside.app import playback_ui as PB
from pitchside.app import report_ui as UI
from pitchside.app.pitch import AWAY, HOME, Pitch
from pitchside.app.widgets import init
from pitchside.football import frames as FR
from pitchside.football import report as R
from pitchside.football import stats as S
from pitchside.football import takeaways as TK

name, side_filters = sidebar.current()
db = state.db(name)
nav.here("views/report.py", "Match report")
nav.back_button()
st.title("Match report")
if not R.supported(db):
    st.info("This source has no SkillCorner-style dynamic events (possessions, passing options, runs, engagements), "
            "so there's no match report for it.")
    st.stop()


@st.cache_data(max_entries=64, show_spinner=False)
def _summary(config_path, source, fp, mid, version):
    d = state._db(config_path, source, fp)
    return R.summary(d, mid), R.goal_check(d, mid)


matches = state.query(name, "SELECT match_id, label FROM matches ORDER BY date")
label = dict(zip(matches.match_id.astype(int), matches.label))
chosen = next((f.value for f in side_filters if f.column == "match_id"), None)
default = int(chosen[0]) if chosen else int(matches.match_id.iloc[0])
c1, _ = st.columns([2, 3])
nav.url_subject("match", f"rp_match_{name}", list(label))
mid = int(c1.selectbox("Match", list(label), format_func=label.get, key=init(f"rp_match_{name}", default,
                                                                               list(label))))
nav.url_write("match", mid)
# in the order a match is read (Ben, 19 Nov: "organise these into an intuitive order"): the match at a glance, how it
# unfolded, then watching it; each team with the ball (and where that ended: shots), without it, and its shape; one
# player; the whole report as one image
SECTIONS = ["Overview", "Timeline", PB.SECTION, "In possession", "Shots", "Out of possession", "Formations",
            "Player focus", "One figure"]
if PB.bookmarked(db, mid):          # a bookmark or back/forward to a moment opens on Playback
    st.session_state[f"rp_view_{name}"] = PB.SECTION
# the section bar has its own full-width row (Ben, 18 Nov: "all clickable without having to scroll")
sec = UI.section("Section", SECTIONS, f"rp_view_{name}")
if sec != PB.SECTION:
    PB.leave()

summary, check = _summary(state.config_arg(), name, state.source(name).cache.fp, mid, R.VERSION)
m = R.info(db, mid)
col = {m.home_id: HOME, m.away_id: AWAY}
if not check["match"]:
    f = check["found"]
    st.warning(f"Goals found in the events: {m.home} {f[m.home_id]}-{f[m.away_id]} {m.away}; official score "
               f"{m.home_score}-{m.away_score}. The events stop before a goal, so charts miss it.")
lu = FR.lineup(db, mid)
plabels = {("player", int(r.player_id)): f"{r.label} ({m.name(int(r.team_id))})" for r in lu.itertuples()}
CMP = f"pl_compare_{name}"


def chart(fig, key: str, **kw) -> None:
    UI.chart(fig, f"ch_{key}_{mid}", name, compare_key=CMP, labels=plabels, focus_match=mid, **kw)


TMT = stats_cache.tables(name)["team_match"]
TLAB = {k: lb for k, lb, *_ in S.TEAM_METRICS}
TBETTER = {k: b for k, _, b, *_ in S.TEAM_METRICS}


def vs_match(tid: int, *keys) -> list[str]:
    """One takeaway: this team's numbers in this match against the league's per-match median (Ben, 16 Nov)."""
    r = TMT[(TMT.match_id == mid) & (TMT.team_id == tid)]
    return TK.vs_league(r.iloc[0], TMT, list(keys), TLAB, TBETTER, per="per team-match") if len(r) else []


def net_links() -> bool:
    """The pass networks' link style: one line per pair, or an arrow each way (Ben, 16 Nov)."""
    opts = ["Combined", "By direction"]
    pick = st.segmented_control("Pass links", opts, key=init(f"rp_netdir_{name}", "Combined", opts),
                                help="Combined: one line per pair of players, width = passes either way. By "
                                     "direction: an arrow each way, width = passes that way.") or "Combined"
    return pick == "By direction"


def two_teams(build, take, key: str, keys: tuple = ()) -> None:
    """The same chart for both teams side by side, takeaways under each, each in its own card; `keys`: measures
    compared with the league's per-match median."""
    for c, tid in zip(st.columns(2, gap="medium"), (m.home_id, m.away_id)):
        with c:
            chart(build(tid), f"{key}_{tid}", notes=take(tid)[:3 if keys else 4] + vs_match(tid, *keys))


# ---------------------------------------------------------------------------------------------------------------------
if sec == "Overview":
    t, g = R.timeline(db, mid), FR.goals(db, mid)
    left, right = st.columns([4, 6], gap="medium")
    with left:
        with UI.card():
            st.html(UI.facts_html(summary, m.home, m.away, f"{m.home_score}-{m.away_score}", HOME, AWAY))
            st.caption("The side that did better on a measure is bright, the other muted (lower is better for "
                       "PPDA). Hover a row for its definition.")
        p = FR.passes(db, mid)
        chart(MC.threat_leaders(FR.leaders(db, mid, 12), col), "leaders",
              notes=[f"{m.name(t)}: {(TK.xthreat(p[p.team_id == t], None, m.length, m.width) or ['no xThreat'])[0]}"
                     for t in (m.home_id, m.away_id)])
    with right:
        chart(MC.game_control(t, g, m.home_id, m.away_id, m.home, m.away, col, match_id=mid), "control",
              notes=TK.control(t, m.home_id, m.away_id, m.home, m.away))
        chart(MC.xthreat_flow(t, g, m.home_id, m.away_id, m.home, m.away, col, FR.shots(db, mid), match_id=mid), "flow",
              notes=TK.flow(t, m.home_id, m.away_id, m.home, m.away, g))
    with st.expander("All numbers and definitions"):
        table = summary.rename(columns={"measure": "Measure", "home": m.home, "away": m.away,
                                        "definition": "Definition"})
        for c in (m.home, m.away):
            table[c] = table[c].map(UI._fmt)
        st.dataframe(table, hide_index=True, width="stretch",
                     column_config={"Definition": st.column_config.TextColumn(width="large")})

elif sec == PB.SECTION:
    PB.render(name, db, state.source(name), mid)

# ---------------------------------------------------------------------------------------------------------------------
elif sec == "Timeline":
    # each team's shape through the match (PLAN.md phase 4): football/measures.py, the numbers Playback's layers draw
    from pitchside.football import measures as M
    from pitchside.football import window as W
    halves = W.halves(db, mid)
    bin_names = {30: "30 s", 60: "1 min", 120: "2 min", 300: "5 min"}
    c1, c2, c3 = st.columns([2.4, 2.6, 2.6])
    bin_s = c1.segmented_control("Bins", list(M.BINS_S), format_func=bin_names.get,
                                 key=init(f"rp_tl_bin2_{name}", M.BIN_DEFAULT, list(M.BINS_S))) or M.BIN_DEFAULT
    bl_opts = ["roles", "deepest"]
    bl = c2.segmented_control("Back line", bl_opts, format_func={"roles": "Back-line roles",
                              "deepest": "Four deepest"}.get, key=init(f"rp_tl_bl_{name}", "roles", bl_opts),
                              help="Back-line roles: the players in the back line of the team's shape (re-read after "
                                   "a substitution changes it), as Playback's back line draws it. Four deepest: the "
                                   "four outfield players nearest their own goal.") or "roles"
    ball_opts = ["without", "all"]
    ball = c3.segmented_control("Samples", ball_opts, format_func={"without": "Without the ball",
                                "all": "All play"}.get, key=init(f"rp_tl_ball_{name}", "without", ball_opts),
                                help="Without the ball: each team while the other has it and SkillCorner's phase says "
                                     "it is defending (a block, or defending a transition, direct ball, quick break or "
                                     "set play). All play: every in-play moment.") or "without"
    with_ball = ball == "all"
    t = M.team_measures(db, mid)
    goals = FR.goals(db, mid).copy()
    goals["x"] = [M.frame_x(halves, int(f)) if pd.notna(f) else np.nan for f in goals.frame]
    ch, ax = FR.changes(db, mid), M.axis(halves)
    poss = M.possession(t, halves, bin_s)
    sample = "without the ball" if not with_ball else "all play"
    for measure, title, ytitle, what in (
            ("back_" + bl, "Back line height", "metres from halfway",
             "back-line roles' mean depth" if bl == "roles" else "four deepest outfielders' mean depth"),
            ("width", "Block width", "metres", "widest to widest outfield player")):
        pts = FR.timeline(db, mid, measure, int(bin_s), with_ball)
        d = M.sample(t, with_ball)
        means = {tid: float(d[d.team_id == tid][measure].mean()) for tid in (m.home_id, m.away_id)}
        sub = (f"{what}, {sample}, mean per {bin_names[int(bin_s)]} | flat dashed lines: each team's match mean | "
               f"hollow points: mostly estimated positions | ⚽ on the scoring team's colour, with the score")
        chart(MC.timeline(pts, goals, ch, ax, m.home_id, m.away_id, m.home, m.away, col, title, sub, ytitle,
                          means=means, possession=poss, match_id=mid), f"tl_{measure}_{bin_s}_{ball}",
              notes=TK.timeline(t, measure, {m.home_id: m.home, m.away_id: m.away}, M.league_matches(db, with_ball),
                                mid, with_ball))
    st.caption("Twice a second, in-play frames only (broadcast replays and stoppages have no positions). Heights are "
               "in each team's attacking direction, so they don't flip at half-time; negative = in its own half. "
               "Click a point to play from the start of that bin.")

# ---------------------------------------------------------------------------------------------------------------------
elif sec == "In possession":
    UI.heading("Pass networks", "hover a player or a link; click a player to open him")
    nets = {t: FR.network(db, mid, t) for t in (m.home_id, m.away_id)}
    shared = (max([float(n[1].n.max()) for n in nets.values() if len(n[1])] or [1.0]),
              max([float(n[0].touches.max()) for n in nets.values() if len(n[0])] or [1.0]))
    directed = net_links()
    two_teams(lambda tid: MC.network(*nets[tid], col[tid], m.name(tid), m.length, m.width, scale=shared,
                                     directed=directed),
              lambda tid: TK.network(*FR.network(db, mid, tid)[:2], m.width), "network", ("passes", "pass_pct"))
    UI.heading("Average shape in possession")

    def span(tid):
        a = R.average_shape(db, mid, tid).attrs
        return f"{a.get('from_min', 0):.0f}'-{a.get('to_min', 0):.0f}' same XI"
    two_teams(lambda tid: MC.shape(FR.shape(db, mid, tid), "in", col[tid], m.name(tid), m.length, m.width,
                                   span=span(tid)),
              lambda tid: TK.shape(FR.shape(db, mid, tid), "in", m.width), "shape_in")
    UI.heading("Into the final third and box", "passes and carries")
    P, C = FR.passes(db, mid), FR.carries(db, mid)
    two_teams(lambda tid: MC.entries(P[P.team_id == tid], C[C.team_id == tid], col[tid], m.name(tid), m.length,
                                     m.width, match_id=mid),
              lambda tid: TK.entries(P[P.team_id == tid], C[C.team_id == tid], m.width), "entries",
              ("final_third", "box_passes"))
    UI.heading("Most threatening passes", "the passes that added the most xThreat")
    two_teams(lambda tid: MC.threat_passes(P[P.team_id == tid], col[tid], m.name(tid), m.length, m.width,
                                           match_id=mid),
              lambda tid: TK.xthreat(P[P.team_id == tid], None, m.length, m.width), "xthreat", ("xthreat_for",))

elif sec == "Out of possession":
    UI.heading("Average shape out of possession")
    two_teams(lambda tid: MC.shape(FR.shape(db, mid, tid), "out", col[tid], m.name(tid), m.length, m.width,
                                   span="same XI spell as the pass network"),
              lambda tid: TK.shape(FR.shape(db, mid, tid), "out", m.width), "shape_out")
    UI.heading("On-ball engagements", "pressure, pressing and counter-press")
    E = FR.engagements(db, mid)
    two_teams(lambda tid: MC.engagements(E[E.team_id == tid], col[tid], m.name(tid), m.length, m.width,
                                         R.HIGH_REGAIN_M, match_id=mid),
              lambda tid: TK.engagements(E[E.team_id == tid], m.length), "engagements",
              ("ppda", "high_regains", "counter_press_regains"))

elif sec == "Formations":
    # formations from tracking for one match (app/formation_ui.py; Ben, 16 Nov: none in the match report)
    from pitchside.app import formation_ui as FU
    teams_ = [m.home_id, m.away_id]
    c1, c2, c3 = st.columns([2.4, 2.6, 2.4])
    tpick = c1.segmented_control("Team", teams_, format_func=m.name, key=init(f"rp_fteam_{name}_{mid}", m.home_id,
                                                                              teams_)) or m.home_id
    split = c2.segmented_control("Split by", FU.SPLITS, key=init(f"rp_fsplit_{name}", FU.SPLITS[0], FU.SPLITS)) \
        or FU.SPLITS[0]
    squad = lu[(lu.team_id == tpick) & (lu.minutes > 0)].rename(columns={"player": "short_name"})
    fopts = [0] + [int(p_) for p_ in squad.sort_values("minutes", ascending=False).player_id]
    flab = dict(zip(squad.player_id.astype(int), squad.label))
    focus = c3.selectbox("Follow a player", fopts, format_func=lambda p_: "Nobody" if p_ == 0 else flab[p_],
                         key=init(f"rp_ffocus_{name}_{mid}_{tpick}", 0, fopts))
    FU.render(db, chart, tpick, m.name(tpick), (mid,), "this match", squad, m.length, m.width, split,
              focus or None, (col[tpick], col[tpick]), {mid: "This match"}, f"rp_f{tpick}_", one_match=True)

elif sec == "Shots":
    s = FR.shots(db, mid)
    cols = st.columns(2, gap="medium")
    for c, tid in zip(cols, (m.home_id, m.away_id)):
        with c:
            chart(MC.shots(s[s.team_id == tid], col[tid], m.name(tid), m.length, m.width, match_id=mid),
                  f"shots_{tid}",
                  notes=TK.shots(s[s.team_id == tid], length=m.length)[:3] + vs_match(tid, "shots_for", "goals_for"))
    st.caption("No xG or shot end location in this data. Outcome comes from the restart after the shot: a goal kick "
               "means off target, a corner saved or deflected out; with no stoppage the shot was blocked, saved and "
               "held, or play went on. The chart sizes shots by xG when a source has it.")

# ---------------------------------------------------------------------------------------------------------------------
elif sec == "Player focus":
    T = stats_cache.tables(name)
    pm = T["player_match"]
    here = pm[(pm.match_id == mid) & (pm.minutes > 0)].sort_values(["team_id", "minutes"], ascending=[True, False])
    here = here[here.role_acronym.ne("GK")]
    opts = list(here.player_id.astype(int))
    lab = {int(r.player_id): f"{FR.label(r.number, r.short_name)} ({m.name(int(r.team_id))}, {r.role_acronym}, "
                             f"{r.minutes:.0f} min)" for r in here.itertuples()}
    c1, c2, c3 = st.columns([3, 2.2, 1])
    pid = int(c1.selectbox("Player", opts, format_func=lab.get,
                           key=init(f"rp_player_{name}_{mid}", opts[0], opts)))
    r = here[here.player_id == pid].iloc[0]
    P = T["players"]
    groups = S.group_options(r.role_acronym)
    gkey = f"rp_group_{name}"
    grp = c2.selectbox("Compare with", groups, key=init(gkey, groups[0], groups),
                       help="Groups that suit his position in this match. Each player counts in the group of the "
                            "position he played most minutes in, over all his matches.")
    min_m = c3.number_input("Min. minutes", 0, 900, step=45, key=init(f"rp_min_{name}", 180))
    group = S.members(P, grp, min_m)
    colour = col[int(r.team_id)]
    UI.hero(FR.label(r.number, r["name"]), [m.name(int(r.team_id)), r.role, f"{r.minutes:.0f} min in this match",
                                             f"{100 * r.seen_share:.0f}% of his tracking seen",
                                             f"vs {len(group)} {grp.lower()} ({min_m:.0f}+ min)"])
    st.caption(f"Group median: the median of {len(group)} {grp.lower()} with {min_m:.0f}+ minutes, per 90 over all "
               "their matches in the data.")
    st.button("Open his player report", icon=":material/person:", on_click=nav.go,
              args=("player", {f"pl_player_{name}": pid}))

    # numbers: this match, ranks in the match and his team, his average, the group median; cells coloured
    played = pm[(pm.match_id == mid) & (pm.minutes > 0) & pm.role_acronym.ne("GK")]
    mates = played[played.team_id == r.team_id]
    me_all = P[P.player_id == pid]

    def value(row, mt):
        if mt.kind == "share":
            return 100 * row[mt.num] / row[mt.den] if row[mt.den] else np.nan
        if mt.kind == "max":
            return row[mt.num]
        return row[mt.num]

    def rank(pool, mt):
        vals = pool.apply(lambda q: value(q, mt), axis=1).astype(float)
        mine = value(r, mt)
        if np.isnan(mine):
            return np.nan, len(pool)
        better = (vals > mine).sum() if mt.better > 0 else (vals < mine).sum()
        return int(better) + 1, int(vals.notna().sum())
    rows = []
    me90, pct90 = {}, {}   # this match per 90, and where that sits in the group: for the charts' comparison lines
    for mt in S.PLAYER_METRICS:
        v = value(r, mt)
        per90 = v if mt.kind in ("share", "max") else v * 90 / max(r.minutes, 1)
        me90[mt.key] = per90
        rk_m, n_m = rank(played, mt)
        rk_t, n_t = rank(mates, mt)
        med = float(group[mt.key].median()) if len(group) else np.nan
        pct = S._pct(group[mt.key].dropna().to_numpy(), per90, mt.better) if len(group) else np.nan
        pct90[mt.key] = pct
        rows.append({"Group": mt.group, "Metric": mt.label,
                     "Match": v if mt.kind not in ("share", "max") else np.nan,
                     "Per 90": per90, "Rank, match": f"{rk_m}/{n_m}" if pd.notna(rk_m) else "",
                     "Rank, team": f"{rk_t}/{n_t}" if pd.notna(rk_t) else "",
                     "His average": float(me_all[mt.key].iloc[0]) if len(me_all) else np.nan,
                     "Group median": med, "_pct": pct, "_rm": (rk_m / n_m) if pd.notna(rk_m) else np.nan,
                     "_rt": (rk_t / n_t) if pd.notna(rk_t) else np.nan})
    tab = pd.DataFrame(rows)
    # as text: Streamlit showed a missing number (shares and top speed have no match total) as "None"
    tab["Match"] = [f"{x:.2f}" if pd.notna(x) else "" for x in pd.to_numeric(tab["Match"], errors="coerce")]

    def shade(p):  # percentile (0-100, high good) -> red..grey..green
        if pd.isna(p):
            return ""
        a = abs(p - 50) / 50
        c = (60, 207, 110) if p >= 50 else (238, 51, 119)
        return f"background-color: rgba({c[0]},{c[1]},{c[2]},{0.08 + 0.5 * a:.2f})"

    def shade_rank(f):
        return "" if pd.isna(f) else shade(100 * (1 - f))
    show = tab.drop(columns=["_pct", "_rm", "_rt"])
    sty = show.style.format({"Per 90": "{:.2f}", "His average": "{:.2f}",
                             "Group median": "{:.2f}"}, na_rep="")
    sty = sty.apply(lambda _: [shade(p) for p in tab._pct], subset=["Per 90"], axis=0)
    sty = sty.apply(lambda _: [shade_rank(f) for f in tab._rm], subset=["Rank, match"], axis=0)
    sty = sty.apply(lambda _: [shade_rank(f) for f in tab._rt], subset=["Rank, team"], axis=0)
    st.dataframe(sty, hide_index=True, width="stretch", height=35 * (len(show) + 1) + 3)
    st.caption("Match: his total in this match. Per 90 is coloured by where it would sit in the comparison group "
               "(green above the median, red below; one match swings a lot). Ranks: among every outfield player in "
               "this match, and in his team, by match total (shares and top speed by value). Shares are %, top "
               "speed km/h.")
    PB.moments(name, db, state.source(name), mid, pid, FR.label(r.number, r.short_name))

    # his actions on the match charts
    tid = int(r.team_id)

    def vs(*keys):  # this match, per 90, against the comparison group's median (Ben, 16 Nov)
        return TK.vs_group(pd.Series(me90), pd.Series(pct90), group, list(keys), S.METRIC, grp.lower(),
                           lead="This match vs median, per 90")
    # where he played in his team's shape this match (Ben, 16 Nov: no formation analysis in player focus)
    from pitchside.app import position_charts as PC  # noqa: E402
    from pitchside.football import formations as FM  # noqa: E402
    from pitchside.football import positions as PS  # noqa: E402
    pmap = PS.player_maps(db, pid, (mid,))
    if len(pmap):
        UI.heading("Where he played in his team's shape", "this match | share of his frames in each place in the "
                                                          "shape, relative to team-mates | attacking left to right")
        pmx = pmap.set_index("state")
        cols_ = st.columns(3, gap="medium")
        for c_, (st_, t_) in zip(cols_, (("all", "Whole match"), ("in", "With the ball"), ("out", "Without the ball"))):
            if st_ not in pmx.index or not isinstance(pmx.loc[st_, "best"], str):
                continue
            q_ = pmx.loc[st_]
            conf_ = PS.confidence(q_.dist, q_.dist2)
            with c_:
                chart(PC.position_grid(q_[PS.CELLS], f"{t_}: {FM.SLOT_LABEL.get(q_.best, q_.best)}",
                                       f"{conf_.capitalize()} | nearest role template | {q_.n / 600:.0f} min of play",
                                       height=340), f"fgrid_{st_}_{pid}")
    UI.heading("His actions on the match charts", "highlighted; everyone else faded")
    tab_a, tab_b = st.columns(2, gap="medium")
    with tab_a, UI.card():
        pos = R.player_positions(db, pid, (mid,))
        hs = st.segmented_control("Heatmap", ["All", "In possession", "Out of possession"],
                                  key=init(f"rp_heat_{name}", "All"), label_visibility="collapsed") or "All"
        q = pos if hs == "All" else pos[pos.in_possession.fillna(False)] if hs == "In possession" else \
            pos[~pos.in_possession.fillna(True) & ~pos.no_possession]
        hp = Pitch(m.length, m.width)
        hp.density(q.x, q.y, colour)
        if len(q):
            hp.points([q.x.mean()], [q.y.mean()], "#141821", size=16, line_colour="#e7eaf1", line_width=2,
                      hover=["average position"], legend=False)
        chart(hp.finish(f"{r.short_name}: heatmap, {hs.lower()}",
                        f"{len(q) * 5 / m.fps / 60:.0f} min of tracking | ring: average position"), f"heat_{pid}",
              boxed=False, notes=TK.focus_heat(q.x, q.y, m.length, m.width) + vs("distance", "hsr"))
    with tab_b:
        chart(MC.threat_leaders(FR.leaders(db, mid, 14), col, highlight=pid), f"lead_{pid}",
              notes=TK.focus_threat(FR.passes(db, mid), pid, int(r.team_id)) + vs("xthreat", "box_passes"))
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        net = FR.network(db, mid, tid)
        chart(MC.network(*net, colour, m.name(tid), m.length, m.width, highlight=pid, directed=net_links()),
              f"net_{pid}",
              notes=TK.focus_network(net[0], net[1], pid) + vs("passes", "pass_pct", "line_breaks"))
    with c2, UI.card():
        sh = FR.shape(db, mid, tid)
        state_pick = st.segmented_control("Shape", ["In possession", "Out of possession"], label_visibility="collapsed",
                                          key=init(f"rp_pshape_{name}", "In possession")) or "In possession"
        chart(MC.shape(sh, "in" if state_pick.startswith("In") else "out", colour, m.name(tid), m.length, m.width,
                       highlight=pid, span="same XI spell"), f"shape_{pid}", boxed=False,
              notes=TK.positioning(sh, pid) or ["Not on the pitch during the same-XI spell the shape uses."])
    P_, C_, E_ = FR.passes(db, mid), FR.carries(db, mid), FR.engagements(db, mid)
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        chart(MC.entries(P_[P_.team_id == tid], C_[C_.team_id == tid], colour, m.name(tid), m.length, m.width,
                         highlight=pid, match_id=mid), f"ent_{pid}",
              notes=TK.focus_entries(P_, C_, pid) + vs("final_third", "box_passes", "carries"))
    with c2:
        chart(MC.engagements(E_[E_.team_id == tid], colour, r.short_name, m.length, m.width, R.HIGH_REGAIN_M,
                             highlight=pid, match_id=mid), f"eng_{pid}",
              notes=TK.focus_engagements(E_, pid, m.length, R.HIGH_REGAIN_M)
              + vs("pressures", "eng_regains", "regains"))
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        s = FR.shots(db, mid)
        mine = s[(s.team_id == tid) & (s.player_id == pid)]
        if mine.empty:
            with UI.card():
                UI.heading("Shots")
                st.caption(f"No shots by {r.short_name} in this match.")
                UI.bullets(vs("shots"))
        else:
            chart(MC.shots(s[s.team_id == tid], colour, r.short_name, m.length, m.width, highlight=pid,
                           match_id=mid),
                  f"shot_{pid}", notes=TK.focus_shots(s, pid) + vs("shots"))

# ---------------------------------------------------------------------------------------------------------------------
else:
    from pitchside.football import report_fig as F  # noqa: E402  (matplotlib only for the shareable figure)
    png = state.figure(name, f"match/v{R.VERSION}/{mid}/full.png", lambda: F.png(db, mid))
    st.download_button("Download PNG", png, file_name=f"match_report_{mid}.png", mime="image/png",
                       key=f"dl_rp_{mid}")
    st.image(png, width="stretch")

st.caption("Source: SkillCorner open data, cleaned by analytics-cup-2. Tracking measures include estimated positions "
           "for players off camera. No xG exists in this data.")

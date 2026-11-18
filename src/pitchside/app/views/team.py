"""Team report: one team across all its matches, against the league and up to 3 other teams. In sections (only the
chosen one is computed): Overview, In possession, Out of possession, Shots, Squad, Matches, Your charts.

Per-match means with 90% intervals (teams have 1-7 matches in the Cup data, so many differences aren't clear: those
rows are grey with ⚠). Average shape is shown per formation (from starting roles), by slot, with who played there on
hover. Click any player, team or match to open it; Back returns here."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from pitchside.app import match_charts as MC
from pitchside.app import nav, saved, sidebar, state, stats_cache
from pitchside.app import report_charts as RC
from pitchside.app import report_ui as UI
from pitchside.app.widgets import clear_button, init, pick_many
from pitchside.football import formations as FM
from pitchside.football import frames as FR
from pitchside.football import report as R
from pitchside.football import stats as S
from pitchside.football import takeaways as TK

name, _ = sidebar.current()
db = state.db(name)
nav.here("views/team.py", "Team report")
nav.back_button()
st.title("Team report")
if not R.supported(db):
    st.info("This source has no SkillCorner-style dynamic events, so there's no team report for it.")
    st.stop()

T = stats_cache.tables(name)
teams, tm = T["teams"], T["team_match"]
ranks = S.team_ranks(teams)
tname = dict(zip(teams.team_id.astype(int), teams.team))
ids = sorted(tname, key=tname.get)
top = int(teams.sort_values("matches").team_id.iloc[-1])
c1, c2 = st.columns([2, 3])
nav.url_subject("team", f"tm_team_{name}", ids)
tid = int(c1.selectbox("Team", ids, format_func=tname.get, key=init(f"tm_team_{name}", top, ids)))
nav.url_write("team", tid)
CMP = f"tm_compare_{name}"
with c2:
    st.markdown("<div style='height:1.75rem'></div>", unsafe_allow_html=True)
    pk, cl = st.columns([8, 1], vertical_alignment="center")
    with pk:
        compare = pick_many("Compare with teams", [t for t in ids if t != tid], key=CMP, format_func=tname.get,
                            max_n=3)
    with cl:
        clear_button(CMP)
row = teams[teams.team_id == tid].iloc[0]
mine = tm[tm.team_id == tid].sort_values("date")
P = T["players"]
plabels = {("player", int(r.player_id)): f"{FR.label(r.number, r.short_name)} ({r.team})" for r in P.itertuples()}
plabels.update({("team", t): n for t, n in tname.items()})
matches = state.query(name, "SELECT match_id, label FROM matches")
plabels.update({("match", int(m)): lb for m, lb in zip(matches.match_id, matches.label)})
forms = FM.team_formations(db, tid)
length = float(db.df("SELECT avg(pitch_length) l FROM matches").l.iloc[0])
width = float(db.df("SELECT avg(pitch_width) w FROM matches").w.iloc[0])

fcount = forms.formation.value_counts()
UI.hero(row.team, [f"{row.matches} matches", str(row.record),
                   f"goals {int(mine.goals_for.sum())}-{int(mine.goals_against.sum())}",
                   "formations: " + ", ".join(f"{f} ×{n}" for f, n in fcount.items()),
                   f"{100 * mine.seen_share.mean():.0f}% of tracking seen", f"{len(teams)} teams in the data"])
if row.matches < 3:
    st.warning(f"{row.matches} match{'es' if row.matches > 1 else ''} only: per-match means describe these games, "
               "not the team's level. Intervals need 2+ matches.")


def chart(fig, key: str, **kw) -> None:
    UI.chart(fig, f"ch_tm_{key}_{tid}", name, labels=plabels, **kw)


@st.cache_data(max_entries=16, show_spinner=False)
def _team_frames(config_path, source, fp, team_id, mids):
    d = state._db(config_path, source, fp)
    passes = pd.concat([FR.passes(d, m) for m in mids])
    eng = pd.concat([FR.engagements(d, m) for m in mids])
    shots = pd.concat([FR.shots(d, m) for m in mids])
    return passes[passes.team_id == team_id], eng[eng.team_id == team_id], shots


def frames():
    return _team_frames(state.config_arg(), name, state.source(name).cache.fp, tid, tuple(mine.match_id.astype(int)))


def time_without_ball() -> None:
    """Every team's time without the ball by SkillCorner phase (Ben, 16 Nov: counter-press or regroup at once?;
    17 Nov: tried in Formations, moved back here at Ben's call)."""
    # time without the ball by phase, every team (Ben, 16 Nov: counter-press or regroup at once?)
    shares = S.team_block_shares(db)
    bs = shares.set_index("team_id")
    if tid in bs.index:
        me_ = bs.loc[tid]
        press_all = bs.high_block + bs.defending_transition
        press = float(press_all.loc[tid])
        rk = 1 + int((press_all > press + 1e-9).sum())
        rk_low = 1 + int((bs.low_block > me_.low_block + 1e-9).sum())
        nth = lambda k: f"{k}{'th' if 11 <= k % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(k % 10, 'th')}"  # noqa
        notes = [f"Pressing end: {press:.0f}% of the time without the ball in a high block or defending the "
                 f"transition, {nth(rk)} of {len(bs)} (league median {press_all.median():.0f}%)",
                 f"Low block: {me_.low_block:.0f}%, {nth(rk_low)} most of {len(bs)} (league median "
                 f"{bs.low_block.median():.0f}%)"]
        chart(RC.block_shares(shares, tname, [tid] + compare, f"{row.team}: where the time without the ball goes",
                              "share of out-of-possession time in each SkillCorner phase, every team, all matches | "
                              "sorted by the pressing end (high block + defending transition)"),
              "blocks", notes=notes + vs("counter_press_regains", "ppda"),
              caption="A team that counter-presses spends more of its time in a high block and defending the "
                      "transition; one that regroups at once drops into a medium or low block. The opponent and the "
                      "score shape this too: a team that leads defends deeper.")


SECTIONS = ["Overview", "In possession", "Out of possession", "Formations", "Shots", "Squad", "Matches",
            "Your charts"]
sec = UI.section("Section", SECTIONS, f"tm_section_{name}")
keys = [k for k, *_ in S.TEAM_METRICS]
lab = {k: lb for k, lb, *_ in S.TEAM_METRICS}
GROUP_KEYS = {g: [k for k in keys if S.TEAM_METRIC_GROUP.get(k) == g] for g in set(S.TEAM_METRIC_GROUP.values())}
BETTER = {k: b for k, _, b, *_ in S.TEAM_METRICS}


def vs(*ks):  # one takeaway: the team's per-match means against the league median, with ranks (Ben, 16 Nov)
    return TK.vs_league(row, teams, list(ks), lab, BETTER, ranks[ranks.team_id == tid].iloc[0])


def shape_block(state_: str) -> None:
    opts = list(fcount.index)
    fkey = f"tm_form_{name}_{tid}"
    f = st.segmented_control("Formation", opts, key=init(fkey, opts[0], opts), label_visibility="collapsed",
                             format_func=lambda x: f"{x} ({fcount[x]} match{'es' if fcount[x] > 1 else ''})") \
        or opts[0]
    mids = list(forms[forms.formation == f].match_id.astype(int))
    slots, who = FM.shape_by_slot(db, tid, mids, state_)
    word = "in possession" if state_ == "in" else "out of possession"
    chart(MC.slot_shape(slots, who, state_, RC.MAIN, f"{row.team}: average shape {word}, {f}",
                        f"{len(mids)} matches started in {f} | by slot, whoever played it | dotted: usual area "
                        "(±½ SD) | hover a slot for who played there", length, width), f"shape_{state_}_{f}",
          boxed=False)


# ---------------------------------------------------------------------------------------------------------------------
if sec == "Overview":
    chart(RC.team_rows(teams, ranks, [tid] + compare), "rows")
    c1, c2 = st.columns(2, gap="medium")
    with c1, UI.card():
        kf = st.selectbox("Match-by-match metric", keys, format_func=lab.get,
                          key=init(f"tm_formm_{name}", "xthreat_for", keys))
        chart(RC.team_form(tm, kf, lab[kf], [tid] + compare, tname), "form", boxed=False)
    with c2, UI.card():
        a, b = st.columns(2)
        kx = a.selectbox("Scatter x", keys, format_func=lab.get, key=init(f"tm_qx_{name}", "possession", keys))
        ky = b.selectbox("Scatter y", keys, format_func=lab.get, key=init(f"tm_qy_{name}", "ppda", keys))
        chart(RC.team_quadrant(teams, kx, ky, lab[kx], lab[ky], [tid] + compare), "quad", boxed=False)

elif sec == "In possession":
    chart(RC.team_rows(teams, ranks, [tid] + compare, GROUP_KEYS["In possession"] + GROUP_KEYS["Chance creation"],
                       "In possession: vs the league"), "rows_in")
    c1, c2 = st.columns(2, gap="medium")
    with c1, UI.card():
        shape_block("in")
    with c2:
        p, _, _ = frames()
        chart(MC.threat_passes(p, RC.MAIN, row.team, length, width, top=15), "xt",
              notes=TK.xthreat(p, None, length, width)[:2] + vs("xthreat_for", "box_passes", "line_breaks"))
    from pitchside.football import player_fig as PF  # noqa: E402  (Ben's flow field stays a matplotlib figure)
    c1, c2 = st.columns(2, gap="medium")
    with c1, UI.card():
        st.image(state.figure(name, f"team/v{R.VERSION}/{tid}_flow_2.png",
                              lambda: PF.team_png("flow", db, tid, RC.MAIN, row.team)), width="stretch")
    with c2:
        p, _, _ = frames()
        carries = pd.concat([FR.carries(db, int(m)) for m in mine.match_id])
        carries = carries[carries.team_id == tid]
        chart(MC.entry_zones(p, carries, RC.MAIN, f"{row.team}: where entries arrived", length, width,
                             len(mine)), "entries", notes=TK.entries(p, carries, width)[:3] + vs("final_third", "box_passes"))

elif sec == "Out of possession":
    chart(RC.team_rows(teams, ranks, [tid] + compare, GROUP_KEYS["Out of possession"],
                       "Out of possession: vs the league"), "rows_out")
    c1, c2 = st.columns(2, gap="medium")
    with c1, UI.card():
        shape_block("out")
    with c2:
        # replaced "where they engaged" (a blob over the whole pitch: Ben, 16 Nov) with where they won the ball back
        reg = pd.concat([R.regains(db, int(m)) for m in mine.match_id])
        reg = reg[reg.team_id == tid]
        third = length / 2 - length / 3
        chart(MC.regain_zones(reg, "#EE8866", f"{row.team}: where they won the ball back", length, width,
                              len(mine)), "regains",
              notes=([f"Regains per match: {len(reg) / len(mine):.0f}; {100 * (reg.x >= third).mean():.0f}% in the "
                      f"final third; {100 * (reg.x < -third).mean():.0f}% in their own third"] if len(reg) else [])
              + vs("ppda", "high_regains", "counter_press_regains"))
    # where opponents got into the final third against them (PLAN.md phase 4: "channels opponents progress through")
    conc = FR.conceded_entries(db)
    against = conc[(conc.team_id == tid) & conc.match_id.isin(mine.match_id)]
    p_ = pd.DataFrame({"x1": against[against.kind == "pass"].x1, "y1": against[against.kind == "pass"].y1,
                       "into_final_third": True, "into_box": False, "complete": True})
    c_ = pd.DataFrame({"x1": against[against.kind == "carry"].x1, "y1": against[against.kind == "carry"].y1,
                       "into_final_third": True, "into_box": False})
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        chart(MC.entry_zones(p_, c_, "#EE7733", f"{row.team}: where opponents' entries arrived", length, width,
                             len(mine)), "conceded_entries",
              notes=TK.channels(pd.concat([conc[conc.team_id != tid], against]), tid, row.team, len(mine)),
              caption="Opponents attack left to right here, as on every attacking chart: the top of the pitch is "
                      "their left, so this team's right.")
    time_without_ball()

elif sec == "Formations":
    # Formations from tracking (app/formation_ui.py): shape progressions, the ten roles in each phase or third, back
    # line and length against the league (Ben, 16 Nov)
    from pitchside.app import formation_ui as FU
    mopts = [0] + [int(m) for m in mine.match_id]
    mname = {0: f"All {len(mine)} matches", **{int(m): f"{d:%d %b} v {o}" for m, d, o in
                                               zip(mine.match_id, mine.date, mine.opponent)}}
    c1, c2, c3 = st.columns([2, 2.6, 2.4])
    msel = c1.selectbox("Matches", mopts, format_func=mname.get, key=init(f"tm_fmatch_{name}_{tid}", 0, mopts))
    split = c2.segmented_control("Split by", FU.SPLITS, key=init(f"tm_fsplit2_{name}", FU.SPLITS[0], FU.SPLITS)) \
        or FU.SPLITS[0]
    mids = tuple(int(m) for m in mine.match_id) if msel == 0 else (int(msel),)
    squad = P[P.team_id == tid]
    fopts = [0] + [int(p_) for p_ in squad.sort_values("minutes", ascending=False).player_id]
    flab = {int(r.player_id): FR.label(r.number, r.short_name) for r in squad.itertuples()}
    focus = c3.selectbox("Follow a player", fopts, format_func=lambda p_: "Nobody" if p_ == 0 else flab[p_],
                         key=init(f"tm_ffocus_{name}_{tid}", 0, fopts),
                         help="Ring the role he played most on every pitch below, to follow it from phase to phase.")
    mlabels = {int(m): f"{d:%d %b} v {o}" for m, d, o in zip(mine.match_id, mine.date, mine.opponent)}
    FU.render(db, chart, tid, row.team, mids, mname[msel] if msel else mname[0].lower(), squad, length, width,
              split, focus or None, (RC.MAIN, "#EE7733"), mlabels, f"tm_f{tid}_", one_match=msel != 0)

elif sec == "Shots":
    _, _, s = frames()
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        f = s[s.team_id == tid]
        chart(MC.shots(f, RC.MAIN, row.team, length, width, title=f"{row.team}: shots for", label_goals=False), "shots_for",
              notes=TK.shots(f, length=length)[:1] + vs("shots_for", "goals_for", "xthreat_for"))
    with c2:
        a = s[s.team_id != tid]
        chart(MC.shots(a, "#EE7733", row.team, length, width, title=f"{row.team}: shots against", label_goals=False), "shots_against",
              notes=TK.shots(a, length=length)[:1] + vs("shots_against", "goals_against", "xthreat_against"))
    st.caption("All matches. Outcome from the restart after each shot; no xG or end location in this data.")

elif sec == "Squad":
    pm = T["player_match"]
    sq = pm[(pm.team_id == tid) & (pm.minutes > 0)]
    order = sq.groupby("player_id").minutes.sum().sort_values(ascending=False)
    nm = {int(p): FR.label(g.number.iloc[0], g.short_name.iloc[0]) for p, g in sq.groupby("player_id")}
    UI.heading("Minutes by match")
    mat = sq.pivot_table(index="player_id", columns="match_id", values="minutes", aggfunc="sum").reindex(order.index)
    mlab = dict(zip(mine.match_id, mine.date.astype(str).str[5:10] + " " + mine.opponent))
    mat = mat[[m for m in mine.match_id if m in mat.columns]]
    import plotly.graph_objects as go  # noqa: E402
    role = sq.groupby("player_id").role_acronym.agg(lambda r: r.value_counts().index[0])
    hm = go.Figure(go.Heatmap(
        z=mat.values, x=[mlab.get(m, str(m)) for m in mat.columns], y=[f"{nm[int(p)]} ({role[p]})" for p in mat.index],
        colorscale=[[0, "#1c2230"], [1, RC.MAIN]], zmin=0, zmax=100, xgap=2, ygap=2,
        hovertemplate="%{y}<br>%{x}: %{z:.0f} min<extra></extra>", colorbar=dict(title="min")))
    hm.update_yaxes(autorange="reversed", tickfont=dict(size=13), fixedrange=True)
    hm.update_xaxes(tickfont=dict(size=12), fixedrange=True, side="top")
    from pitchside.app.pitch import base_layout  # noqa: E402
    chart(base_layout(hm, "Who played when", f"{len(mat)} players, {len(mat.columns)} matches | sorted by minutes",
                      height=60 + 24 * len(mat) + 80), "minutes")
    UI.heading("Squad", "click a row to open the player")
    tab = P[P.team_id == tid].sort_values("minutes", ascending=False)
    tab = tab.assign(Player=[FR.label(n, s) for n, s in zip(tab.number, tab.short_name)])
    ev = st.dataframe(tab[["Player", "roles", "matches", "minutes", "passes", "line_breaks", "xthreat", "runs_behind",
                           "pressures", "distance"]].rename(columns={
                               "roles": "Roles", "matches": "Matches", "minutes": "Minutes", "passes": "Passes p90",
                               "line_breaks": "Line breaks p90", "xthreat": "xThreat p90",
                               "runs_behind": "Runs behind p90", "pressures": "Engagements p90", "distance": "km p90"}),
                      hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                      key=f"ch_tm_squad_{tid}",
                      column_config={c: st.column_config.NumberColumn(format="%.2f") for c in
                                     ("Minutes", "Passes p90", "Line breaks p90", "xThreat p90", "Runs behind p90",
                                      "Engagements p90", "km p90")})
    sel = ev.selection.rows if ev else []
    if sel:
        p_ = int(tab.player_id.iloc[sel[0]])
        nav.action_bar("player", p_, plabels.get(("player", p_), str(p_)), name, compare_key=f"pl_compare_{name}",
                       key="squad")
    st.caption("Click a row to open the player's report. Per 90 over each player's minutes in all his matches.")

elif sec == "Matches":
    show = mine.merge(forms[["match_id", "formation"]], on="match_id", how="left")
    ev = st.dataframe(show[["date", "opponent", "home", "result", "goals_for", "goals_against", "formation",
                            "possession", "xthreat_for", "xthreat_against", "shots_for", "shots_against", "ppda"]],
                      hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                      key=f"ch_tm_matches_{tid}",
                      column_config={"date": st.column_config.DateColumn("Date", format="D MMM YYYY"),
                                     **{c: st.column_config.NumberColumn(format="%.2f") for c in
                                        ("possession", "xthreat_for", "xthreat_against", "ppda")}})
    sel = ev.selection.rows if ev else []
    if sel:
        m_ = int(show.match_id.iloc[sel[0]])
        nav.action_bar("match", m_, plabels.get(("match", m_), str(m_)), name, key="tmm")
    st.caption("Click a row to open the match report.")

else:  # Your charts
    st.caption("Build a chart and save it to a section; it appears at the bottom of that section for any team.")
    kinds = ["Scatter", "Match by match", "Profile rows"]
    c1, c2, c3 = st.columns([1.3, 3, 1.6])
    kind = c1.selectbox("Chart", kinds, key=init(f"tm_ykind_{name}", "Scatter", kinds))
    if kind == "Scatter":
        a, b = c2.columns(2)
        mets = [a.selectbox("x", keys, format_func=lab.get, key=init(f"tm_yx_{name}", "possession", keys)),
                b.selectbox("y", keys, format_func=lab.get, key=init(f"tm_yy_{name}", "xthreat_for", keys))]
    elif kind == "Profile rows":
        with c2:
            mets = pick_many("Metrics", keys, key=f"tm_ymets_{name}", format_func=lab.get,
                             default=["possession", "xthreat_for", "ppda"])
    else:
        mets = [c2.selectbox("Metric", keys, format_func=lab.get, key=init(f"tm_ym_{name}", "xthreat_for", keys))]
    target = c3.selectbox("Save to section", SECTIONS[:-1], key=init(f"tm_ysec_{name}", "Overview", SECTIONS[:-1]))
    item = {"page": "team", "section": target, "kind": kind, "metrics": list(mets)}
    st.session_state["_tm_preview"] = item
    if st.button("Save to " + target, icon=":material/bookmark_add:"):
        saved.add(item)
        st.toast(f"Saved to {target}")
    for i, it in enumerate(saved.load("team")):
        c1, c2 = st.columns([6, 1])
        c1.markdown(f"{it['section']}: {it['kind']} of " + ", ".join(lab.get(k, k) for k in it["metrics"]))
        if c2.button("Remove", key=f"btn_tm_rm_{i}"):
            saved.remove(it)
            st.rerun()


def draw_saved(it: dict, key: str) -> None:
    ms = [k for k in it["metrics"] if k in lab]
    if not ms:
        return
    if it["kind"] == "Scatter" and len(ms) >= 2:
        chart(RC.team_quadrant(teams, ms[0], ms[1], lab[ms[0]], lab[ms[1]], [tid] + compare), key)
    elif it["kind"] == "Match by match":
        chart(RC.team_form(tm, ms[0], lab[ms[0]], [tid] + compare, tname), key)
    else:
        chart(RC.team_rows(teams, ranks, [tid] + compare, ms, "Your metrics"), key)


if sec == "Your charts":
    draw_saved(st.session_state["_tm_preview"], "preview")
else:
    extra = [it for it in saved.load("team") if it["section"] == sec]
    if extra:
        UI.heading("Your charts", "saved to this section")
        for i, it in enumerate(extra):
            draw_saved(it, f"saved_{i}")

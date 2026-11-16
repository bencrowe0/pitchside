"""Player report: one player across all his matches, against a comparison group the user picks among those that
suit his position, with up to 3 players to compare. In sections (only the chosen one is computed):
Overview, Passing and progression, Chance creation and shots, Movement, Defending, Physical, Match by match, Your
charts. Each topic section has its percentile rows, a beeswarm, a scatter chosen for that topic and pitch maps.

Everything carries its sample: per-90 values have 90% intervals; values too noisy to read are grey with ⚠
(football/stats.py says how). Click any player in a chart or the similar-players table to open or compare him;
click a match to open it; Back returns here. Ideas needing more data: docs/report-ideas.md."""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from pitchside.app import match_charts as MC
from pitchside.app import nav, saved, sidebar, state, stats_cache
from pitchside.app import report_charts as RC
from pitchside.app import report_ui as UI
from pitchside.app.widgets import clear_button, init, pick_many
from pitchside.football import frames as FR
from pitchside.football import report as R
from pitchside.football import stats as S
from pitchside.football import takeaways as TK

name, _ = sidebar.current()
db = state.db(name)
nav.here("views/player.py", "Player report")
nav.back_button()
st.title("Player report")
if not R.supported(db):
    st.info("This source has no SkillCorner-style dynamic events, so there's no player report for it.")
    st.stop()

T = stats_cache.tables(name)
P = T["players"]
P = P[P.position.ne("Other")].copy()  # goalkeepers: none of these metrics describe them
P["label"] = [FR.label(n, s) for n, s in zip(P.number, P.short_name)]
labels = {int(r.player_id): f"{r.label} ({r.team}, {r.roles}, {r.minutes:.0f} min)" for r in P.itertuples()}
by_name = sorted(labels, key=lambda p: P.loc[P.player_id == p, "short_name"].iloc[0])
top = int(P.sort_values("minutes").player_id.iloc[-1])

c1, c2, c3, c4 = st.columns([3, 2.2, 1, 2.6])
nav.url_subject("player", f"pl_player_{name}", by_name)
pid = int(c1.selectbox("Player", by_name, format_func=labels.get, key=init(f"pl_player_{name}", top, by_name),
                       help="Outfield players; goalkeepers aren't covered by these metrics."))
nav.url_write("player", pid)
me = P[P.player_id == pid].iloc[0]
groups = S.group_options(me.main_role)
gkey = f"pl_group_{name}"
if st.session_state.get(gkey) not in groups:
    st.session_state[gkey] = groups[0]
grp = c2.selectbox("Compare with", groups, key=gkey,
                   help="Groups that suit his main position. Each player counts in the group of the position he "
                        "played most minutes in, over all his matches.")
min_minutes = c3.number_input("Min. minutes", 0, 900, step=45, key=init(f"pl_min_{name}", 180),
                              help="Players with fewer minutes are left out of the comparison group; below it, his "
                                   "own values are marked noisy.")
CMP = f"pl_compare_{name}"
with c4:
    st.markdown("<div style='height:1.75rem'></div>", unsafe_allow_html=True)
    pk, cl = st.columns([6, 1], vertical_alignment="center")
    with pk:
        compare = pick_many("Compare with players", [p for p in by_name if p != pid], key=CMP,
                            format_func=labels.get, max_n=3)
    with cl:
        clear_button(CMP)
group = S.members(P, grp, min_minutes).reset_index(drop=True)
group_label = f"{grp.lower()} ({min_minutes:.0f}+ min)"
if len(group) < 5:
    st.error(f"Only {len(group)} players in the comparison group: lower the minutes threshold or pick a wider group.")
    st.stop()

pm_all = T["player_match"]
mine = pm_all[(pm_all.player_id == pid) & (pm_all.minutes > 0)]
played = ", ".join(f"{r} {m:.0f}'" for r, m in mine.groupby("role_acronym").minutes.sum()
                   .sort_values(ascending=False).items())
UI.hero(FR.label(me.number, me["name"]), [me.team, f"played {played}", f"{me.matches} matches, {me.minutes:.0f} min",
                                          f"{me.goals} goals", f"{100 * me.seen_share:.0f}% of his tracking seen",
                                          f"vs {len(group)} {group_label}"])
if me.minutes < min_minutes:
    st.warning(f"{me.minutes:.0f} minutes is under the {min_minutes:.0f}-minute threshold: every percentile here is "
               "marked noisy. Treat the page as a description of what happened, not of how good he is.")

ids = [pid] + compare
rows = P[P.player_id.isin(ids)].set_index("player_id").loc[ids].reset_index()
pct_rows = S.percentiles(rows, group, min_minutes=min_minutes).set_index("player_id")
pr = pct_rows.loc[pid]
names = {int(p): P.loc[P.player_id == p, "label"].iloc[0] for p in ids}
bar_rows = [(names[p], rows[rows.player_id == p].iloc[0], pct_rows.loc[p]) for p in ids]
hl = [(names[p], rows[rows.player_id == p].iloc[0]) for p in ids]
plabels = {("player", int(r.player_id)): f"{r.label} ({r.team})" for r in P.itertuples()}
matches = state.query(name, "SELECT match_id, label FROM matches")
plabels.update({("match", int(m)): lb for m, lb in zip(matches.match_id, matches.label)})
plabels.update({("team", int(t)): n for t, n in zip(T["teams"].team_id, T["teams"].team)})
length = float(db.df("SELECT avg(pitch_length) l FROM matches").l.iloc[0])
width = float(db.df("SELECT avg(pitch_width) w FROM matches").w.iloc[0])


def chart(fig, key: str, **kw) -> None:
    UI.chart(fig, f"ch_pl_{key}_{pid}", name, compare_key=CMP, labels=plabels, **kw)


SECTIONS = ["Overview", "Passing and progression", "Chance creation and shots", "Movement", "Defending",
            "Physical", "Match by match", "Your charts"]
sec = UI.section("Section", SECTIONS, f"pl_section_{name}")
GROUPS_OF = {"Passing and progression": ["Passing", "Progression", "Ball security"],
             "Chance creation and shots": ["Chance creation"], "Movement": ["Movement"], "Defending": ["Defending"],
             "Physical": ["Physical"]}
# The topic's pre-decided plots: beeswarm metric, scatter (x, y) and why that pair
PICKS = {"Passing and progression": ("line_breaks", ("passes", "pass_oe"),
                                     "Volume against quality: many passes, and more completed than expected?"),
         "Chance creation and shots": ("xthreat", ("box_passes", "xthreat"),
                                       "Getting the ball into the box against the threat his passes carry."),
         "Movement": ("runs_behind", ("options", "received_pct"),
                      "How often he offers himself, and how often team-mates use him."),
         "Defending": ("pressures", ("pressures", "eng_regains"),
                       "Engagement volume against how many win the ball back."),
         "Physical": ("top_speed", ("distance", "hsr"), "Total work against high-intensity work.")}


@st.cache_data(max_entries=32, show_spinner=False)
def _actions(config_path, source, fp, player_id):
    return FR.player_actions(state._db(config_path, source, fp), player_id)


def actions():
    return _actions(state.config_arg(), name, state.source(name).cache.fp, pid)


def pct_section(groups_: list[str], title: str) -> None:
    ms = [m for m in S.PLAYER_METRICS if m.group in groups_]
    chart(RC.percentile_rows(bar_rows, ms, len(group), group_label, title), f"pct_{title}")


def topic(sec_: str) -> None:
    pct_section(GROUPS_OF[sec_], f"{sec_}: percentiles")
    swarm, (kx, ky), why = PICKS[sec_]
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        chart(RC.beeswarm(group, S.METRIC[swarm], hl, group_label), f"swarm_{swarm}",
              caption=f"One dot per player in the group ({len(group)}); each chosen player has a row below the "
                      "line, his dot on his 90% interval. Click a dot to open or compare.")
    with c2:
        chart(RC.quadrant(group, S.METRIC[kx], S.METRIC[ky], hl, group_label, height=430), f"quad_{kx}_{ky}",
              caption=why)


# ---------------------------------------------------------------------------------------------------------------------
if sec == "Overview":
    from pitchside.football import player_fig as PF  # noqa: E402
    left, right = st.columns([5, 5], gap="medium")
    with left, UI.card():
        pz_metrics = [S.METRIC[k] for k in PF.PIZZA_KEYS]
        cmp = (P[P.player_id == compare[0]].iloc[0], pct_rows.loc[compare[0]]) if compare else None
        rel = (f"player/v{R.VERSION}-{S.STATS_VERSION}-pz7/{pid}_{min_minutes:.0f}_{grp}_"
               f"{compare[0] if compare else 0}_pizza.png")
        st.image(state.figure(name, rel, lambda: PF.pizza_png(me, pr, pz_metrics, len(group), group_label, cmp)),
                 width="stretch")
        if len(compare) > 1:
            st.caption("The pizza splits each slice with the first compared player only; the other charts show all of them.")
    with right:
        pct_group = S.percentiles(group, group, min_minutes=min_minutes)
        rel = T["reliability"]
        rs_group = S.role_scores_all(pct_group, rel)
        rs_me = S.role_scores_all(pct_rows.reset_index(), rel).set_index("player_id").loc[pid].copy()
        for role in S.ALL_ROLES:
            rs_me[role + "_rank"] = 1 + int((rs_group[role] > rs_me[role]).sum())
        positions = S.positions_played(mine.groupby("role_acronym").minutes.sum().to_dict())
        chart(RC.role_rows(rs_me, S.roles_for(positions), len(group), ", ".join(positions), rel), "roles")
        chart(RC.group_rows(S.group_summary(pr)), "groups")
    c1, c2 = st.columns([5, 5], gap="medium")
    with c1, UI.card():
        UI.heading("Most similar players", "tick a row to open his report or compare")
        pool = pd.concat([group, P[P.player_id == pid]]).drop_duplicates("player_id").reset_index(drop=True)
        sim = S.similar(pool, pid).merge(P[["player_id", "team", "label"]], on="player_id", how="left")
        ev = st.dataframe(sim[["label", "team", "roles", "minutes", "similarity"]].rename(
            columns={"label": "Player", "team": "Team", "roles": "Roles", "minutes": "Minutes",
                     "similarity": "Similarity (0-100)"}), hide_index=True, width="stretch", on_select="rerun",
            selection_mode="single-row", key=f"ch_sim_{pid}", height=35 * (len(sim) + 1) + 3,
            column_config={"Minutes": st.column_config.NumberColumn(format="%.0f"),
                           "Similarity (0-100)": st.column_config.ProgressColumn(min_value=0, max_value=100,
                                                                                format="%.1f")})
        sel = ev.selection.rows if ev else []
        if sel:
            other = int(sim.player_id.iloc[sel[0]])
            nav.action_bar("player", other, plabels[("player", other)], name, compare_key=CMP, key="sim")
        if not sel:
            st.caption("Tick a row (the box on the left) for buttons to open his report or add him to the comparison.")
        st.caption("Cosine similarity of z-scored per-90 values within the comparison group. With a few hundred "
                   "minutes each, treat it as a lead, not a finding.")
    with c2, UI.card():
        pos = R.player_positions(db, pid)
        hs = st.segmented_control("Heatmap", ["All", "In possession", "Out of possession"],
                                  key=init(f"pl_heat_{name}", "All"), label_visibility="collapsed") or "All"
        q = pos if hs == "All" else pos[pos.in_possession.fillna(False)] if hs == "In possession" else \
            pos[~pos.in_possession.fillna(True) & ~pos.no_possession]
        chart(MC.heatmap(q.x, q.y, RC.MAIN, f"{me.short_name}: heatmap, {hs.lower()}",
                         f"all {me.matches} matches | ring: average position", length, width), "heat", boxed=False)

elif sec in GROUPS_OF:
    topic(sec)
    A = actions()
    UI.heading("On the pitch", "all his matches")
    who = grp.lower()

    def vs(*keys):  # one takeaway: his per-90 values against the comparison group's median (Ben, 16 Nov)
        return TK.vs_group(me, pr, group, list(keys), S.METRIC, who)
    third = length / 2 - length / 3
    c1, c2 = st.columns(2, gap="medium")
    if sec == "Passing and progression":
        with c1, UI.card():
            only = st.segmented_control("Passes shown", ["all", "progressive", "line-breaking", "entries"],
                                        key=init(f"pl_passes_{name}", "progressive"),
                                        label_visibility="collapsed") or "progressive"
            chart(MC.pass_map(A["passes"], RC.MAIN, f"{me.short_name}: passes", length, width, only), "passmap",
                  boxed=False, notes=vs("passes", "pass_pct", "line_breaks"))
        with c2:
            chart(MC.entries(A["passes"], A["carries"], RC.MAIN, me.short_name, length, width), "entries",
                  notes=TK.entries(A["passes"], A["carries"], width)[:2] + vs("final_third", "box_passes", "carries"))
    elif sec == "Chance creation and shots":
        with c1:
            chart(MC.threat_passes(A["passes"], RC.MAIN, me.short_name, length, width), "xtzones",
                  notes=vs("xthreat", "box_passes", "crosses"))
        with c2:
            if len(A["shots"]):
                chart(MC.shots(A["shots"], RC.MAIN, me.short_name, length, width), "shots",
                      notes=TK.shots(A["shots"], length=length)[:1] + vs("shots"))
            else:
                with UI.card():
                    UI.heading("Shots")
                    st.caption(f"No shots by {me.short_name} in this data.")
                    UI.bullets(vs("shots"))
    elif sec == "Movement":
        rt = A["runs"].subtype.value_counts()
        per90 = rt * 90 / max(me.minutes, 1)
        with c1:
            chart(MC.runs_map(A["runs"], f"{me.short_name}: off-ball runs", length, width), "runs",
                  notes=["Run types per 90: " + "; ".join(f"{str(k).replace('_', ' ')} {v:.2f}"
                                                         for k, v in per90.head(5).items())]
                  + vs("runs", "runs_behind", "dangerous_runs"))
        with c2:
            rc = A["receptions"]
            # added after the section review (16 Nov): where he gets the ball says more about a role than run
            # counts, and nothing else on the page showed it
            share = 100 * (rc.x >= third).mean() if len(rc) else 0
            chart(MC.heatmap(rc.x, rc.y, RC.MAIN, f"{me.short_name}: where he received the ball",
                             f"{len(rc)} passes received ({len(rc) * 90 / max(me.minutes, 1):.1f} per 90) | ring: "
                             "average reception spot", length, width), "receptions",
                  notes=([f"{share:.0f}% in the final third; by lane: {TK._lanes_text(rc.y, width)}"] if len(rc)
                         else []) + vs("options", "received_pct"))
    elif sec == "Defending":
        with c1:
            chart(MC.engagements(A["engagements"], RC.MAIN, me.short_name, length, width, R.HIGH_REGAIN_M),
                  "eng", notes=vs("pressures", "counter_press", "eng_regains"))
        with c2:
            reg = A["regains"]
            chart(MC.heatmap(reg.x, reg.y, "#EE8866", f"{me.short_name}: where he won the ball",
                             f"{len(reg)} recoveries and interceptions", length, width), "regains",
                  notes=([f"{100 * (reg.x >= third).mean():.0f}% in the final third, "
                          f"{100 * (reg.x < -third).mean():.0f}% in his own third"] if len(reg) else [])
                  + vs("regains", "high_regains"))
    elif sec == "Physical":
        pm = pm_all[pm_all.player_id.isin(ids)]
        pm = pd.concat([pm[pm.player_id == p] for p in ids])
        with c1:
            chart(RC.history(pm, S.METRIC["distance"], float(group["distance"].median()), names), "hist_dist",
                  notes=vs("distance", "top_speed"))
        with c2:
            chart(RC.history(pm, S.METRIC["hsr"], float(group["hsr"].median()), names), "hist_hsr",
                  notes=vs("hsr", "sprint"))

elif sec == "Match by match":
    keys = [m.key for m in S.PLAYER_METRICS]
    mlab = {m.key: f"{m.group}: {m.label}" for m in S.PLAYER_METRICS}
    pm = pm_all[pm_all.player_id.isin(ids)]
    pm = pd.concat([pm[pm.player_id == p] for p in ids])
    with UI.card():
        kh = st.selectbox("Metric", keys, format_func=mlab.get, key=init(f"pl_hist_{name}", "passes", keys))
        chart(RC.history(pm, S.METRIC[kh], float(group[kh].median()), names), f"hist_{kh}", boxed=False)
    UI.heading("His matches", "click a row to open the match on him")
    mm = mine.sort_values("date")[["match_id", "date", "label", "role_acronym", "minutes", "passes_completed",
                                   "line_breaks", "xthreat_passes", "runs", "engagements", "distance_km"]]
    ev = st.dataframe(mm.drop(columns=["match_id"]).rename(columns={
        "date": "Date", "label": "Match", "role_acronym": "Role", "minutes": "Min", "passes_completed": "Passes",
        "line_breaks": "Line breaks", "xthreat_passes": "xThreat", "runs": "Runs", "engagements": "Engagements",
        "distance_km": "km"}), hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
        key=f"ch_matches_{pid}", column_config={"Date": st.column_config.DateColumn(format="D MMM YYYY"),
                                                 **{c: st.column_config.NumberColumn(format="%.1f")
                                                    for c in ("Min", "xThreat", "km")}})
    sel = ev.selection.rows if ev else []
    if sel:
        mid_ = int(mm.match_id.iloc[sel[0]])
        nav.action_bar("match", mid_, plabels[("match", mid_)], name, match_view="Player focus", key="mm")
        st.session_state[f"rp_player_{name}_{mid_}"] = pid  # open the match on him

else:  # Your charts
    st.caption("Build a chart from any metrics and save it to a section; saved charts appear at the bottom of that "
               "section every time, for whichever player is open.")
    keys = [m.key for m in S.PLAYER_METRICS]
    mlab = {m.key: f"{m.group}: {m.label}" for m in S.PLAYER_METRICS}
    kinds = ["Beeswarm", "Scatter", "Match by match", "Percentile rows"]
    c1, c2, c3 = st.columns([1.3, 3, 1.6])
    kind = c1.selectbox("Chart", kinds, key=init(f"pl_ykind_{name}", "Scatter", kinds))
    if kind == "Scatter":
        a, b = c2.columns(2)
        mets = [a.selectbox("x", keys, format_func=mlab.get, key=init(f"pl_yx_{name}", "passes", keys)),
                b.selectbox("y", keys, format_func=mlab.get, key=init(f"pl_yy_{name}", "xthreat", keys))]
    elif kind == "Percentile rows":
        with c2:
            mets = pick_many("Metrics", keys, key=f"pl_ymets_{name}", format_func=mlab.get,
                             default=["passes", "line_breaks", "xthreat"])
    else:
        mets = [c2.selectbox("Metric", keys, format_func=mlab.get, key=init(f"pl_ym_{name}", "passes", keys))]
    target = c3.selectbox("Save to section", SECTIONS[:-1], key=init(f"pl_ysec_{name}", "Overview",
                                                                       SECTIONS[:-1]))
    item = {"page": "player", "section": target, "kind": kind, "metrics": list(mets)}

    def draw(it: dict, key: str) -> None:
        ms = [S.METRIC[k] for k in it["metrics"] if k in S.METRIC]
        if not ms:
            return
        if it["kind"] == "Beeswarm":
            chart(RC.beeswarm(group, ms[0], hl, group_label), key)
        elif it["kind"] == "Scatter" and len(ms) >= 2:
            chart(RC.quadrant(group, ms[0], ms[1], hl, group_label, height=460), key)
        elif it["kind"] == "Match by match":
            pm = pm_all[pm_all.player_id.isin(ids)]
            pm = pd.concat([pm[pm.player_id == p] for p in ids])
            chart(RC.history(pm, ms[0], float(group[ms[0].key].median()), names), key)
        else:
            chart(RC.percentile_rows(bar_rows, ms, len(group), group_label, "Your metrics"), key)
    draw(item, "preview")
    if st.button("Save to " + target, icon=":material/bookmark_add:"):
        saved.add(item)
        st.toast(f"Saved to {target}")
    mine_saved = saved.load("player")
    if mine_saved:
        UI.heading("Saved charts")
        for i, it in enumerate(mine_saved):
            c1, c2 = st.columns([6, 1])
            c1.markdown(f"{it['section']}: {it['kind']} of " + ", ".join(S.METRIC[k].label for k in it["metrics"]
                                                                            if k in S.METRIC))
            if c2.button("Remove", key=f"btn_pl_rm_{i}"):
                saved.remove(it)
                st.rerun()

# saved charts for this section
if sec != "Your charts":
    extra = [it for it in saved.load("player") if it["section"] == sec]
    if extra:
        UI.heading("Your charts", "saved to this section")
        for i, it in enumerate(extra):
            ms = [S.METRIC[k] for k in it["metrics"] if k in S.METRIC]
            if it["kind"] == "Beeswarm" and ms:
                chart(RC.beeswarm(group, ms[0], hl, group_label), f"saved_{i}")
            elif it["kind"] == "Scatter" and len(ms) >= 2:
                chart(RC.quadrant(group, ms[0], ms[1], hl, group_label, height=460), f"saved_{i}")
            elif it["kind"] == "Match by match" and ms:
                pm = pm_all[pm_all.player_id.isin(ids)]
                pm = pd.concat([pm[pm.player_id == p] for p in ids])
                chart(RC.history(pm, ms[0], float(group[ms[0].key].median()), names), f"saved_{i}")
            elif ms:
                chart(RC.percentile_rows(bar_rows, ms, len(group), group_label, "Your metrics"), f"saved_{i}")

with st.expander("All numbers, intervals and definitions"):
    tab = pd.DataFrame([{
        "Group": m.group, "Metric": m.label,
        "Value": me[m.key], "90% interval": "" if np.isnan(me.get(m.key + "_lo", np.nan)) else
        f"{me[m.key + '_lo']:.2f} to {me[m.key + '_hi']:.2f}",
        "Percentile": pr[m.key], "Percentile range": f"{pr[m.key + '_plo']:.0f}-{pr[m.key + '_phi']:.0f}",
        "Noisy": "⚠" if pr[m.key + "_noisy"] else "", "Group median": group[m.key].median(),
        "Unit": "%" if m.kind == "share" else "km/h, max" if m.kind == "max" else "per 90",
        "Definition": m.note or m.label} for m in S.PLAYER_METRICS])
    st.dataframe(tab, hide_index=True, width="stretch", height=36 * (len(tab) + 1) + 3,
                 column_config={c: st.column_config.NumberColumn(format="%.2f") for c in
                                ("Value", "Percentile", "Group median")})
    st.caption("Intervals: counts use an exact Poisson interval, shares a Wilson interval, distances and xThreat the "
               "spread across his matches (needs 2+). Noisy: the interval spans more than "
               f"{S.NOISY_RANGE:.0f} percentile points, or he's under the minutes threshold.")

"""Player report: one player across all his matches, against a comparison group, with other players to compare.

Layout follows Ben's reference (Ben Griffis' player report, 13 Nov): percentile pizza, role scores, metric groups,
history, similar players. Everything carries its sample: per-90 values have 90% intervals, and values too noisy to
read are marked (football/stats.py says how). Parts of the reference that need data this source doesn't have
(other leagues, seasons, xG, age and contract) are logged in docs/report-ideas.md."""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from pitchside.app import report_charts as RC
from pitchside.app import sidebar, state, stats_cache
from pitchside.app.widgets import init, pick_many
from pitchside.football import report as R
from pitchside.football import stats as S

name, _ = sidebar.current()
db = state.db(name)
st.title("Player report")
if not R.supported(db):
    st.info("This source has no SkillCorner-style dynamic events, so there's no player report for it.")
    st.stop()

T = stats_cache.tables(name)
P = T["players"]
P = P[P.role_group.ne("Other")].copy()  # goalkeepers: none of these metrics describe them
labels = {int(r.player_id): stats_cache.player_label(r) for r in P.itertuples()}
by_name = sorted(labels, key=lambda p: labels[p])
top = int(P.sort_values("minutes").player_id.iloc[-1])

c1, c2, c3 = st.columns([3, 1.3, 1.7])
pid = int(c1.selectbox("Player", by_name, format_func=labels.get,
                       key=init(f"pl_player_{name}", top, by_name), help="Outfield players; goalkeepers aren't "
                       "covered by these metrics."))
me = P[P.player_id == pid].iloc[0]
min_minutes = c2.number_input("Minutes threshold", 0, 900, step=45, key=init(f"pl_min_{name}", 180),
                              help="Comparison group: players with at least this many minutes. Below it, values are "
                                   "marked noisy.")
groups = [f"Same role group ({me.role_group})"] + sorted(P.role_group.unique()) + ["All outfield players"]
gchoice = c3.selectbox("Compare against", groups, key=init(f"pl_group_{name}", groups[0], groups))
role_group = me.role_group if gchoice.startswith("Same") else None if gchoice.startswith("All") else gchoice
group = S.comparison_group(P, role_group, min_minutes).reset_index(drop=True)
group_label = f"{(role_group or 'outfield').lower()} players ({min_minutes:.0f}+ min)"
others = [p for p in by_name if p != pid]
compare = pick_many("Compare with (up to 3)", others, key=f"pl_compare_{name}", format_func=labels.get, max_n=3)

if len(group) < 5:
    st.error(f"Only {len(group)} players in the comparison group: lower the minutes threshold or widen the group.")
    st.stop()

# -- header -----------------------------------------------------------------------------------------------------------
st.markdown(f"## {me['name']}")
st.caption(f"{me.team} | {me.roles} | {me.matches} matches, {me.minutes:.0f} min | {me.goals} goals | "
           f"{100 * me.seen_share:.0f}% of his tracking seen by the camera | compared with {len(group)} {group_label}")
if me.minutes < min_minutes:
    st.warning(f"{me.minutes:.0f} minutes is under the {min_minutes:.0f}-minute threshold: every percentile here is "
               "marked noisy. Treat the page as a description of what happened, not of how good he is.")

rows = P[P.player_id.isin([pid] + compare)].set_index("player_id").loc[[pid] + compare].reset_index()
pct_rows = S.percentiles(rows, group, min_minutes=min_minutes).set_index("player_id")
pct_group = S.percentiles(group, group, min_minutes=min_minutes)
pr = pct_rows.loc[pid]

# -- pizza, role scores, metric groups --------------------------------------------------------------------------------
from pitchside.football import player_fig as PF  # noqa: E402

left, right = st.columns([6, 5])
with left:
    pz_metrics = [S.METRIC[k] for k in PF.PIZZA_KEYS]
    cmp = (P[P.player_id == compare[0]].iloc[0], pct_rows.loc[compare[0]]) if compare else None
    rel = (f"player/v{R.VERSION}-{S.STATS_VERSION}/{pid}_{min_minutes:.0f}_{role_group}_"
           f"{compare[0] if compare else 0}_pizza.png")
    st.image(state.figure(name, rel, lambda: PF.pizza_png(me, pr, pz_metrics, len(group), group_label, cmp)),
             width="stretch")
    if len(compare) > 1:
        st.caption("The pizza outlines the first compared player only; the bars below show all of them.")
with right:
    rg = role_group or me.role_group
    roles = list(S.ROLES.get(rg, {}))
    if roles:
        rs_group = S.role_scores(pct_group, rg)
        rs_me = S.role_scores(pct_rows.reset_index(), rg).set_index("player_id").loc[pid]
        for role in roles:
            rs_me[role + "_rank"] = 1 + int((rs_group[role] > rs_me[role]).sum())
        st.plotly_chart(RC.role_bars(rs_me, roles, len(group)), width="stretch")
    st.plotly_chart(RC.group_ranges(S.group_summary(pr)), width="stretch")

# -- percentile bars --------------------------------------------------------------------------------------------------
names = {int(p): P.loc[P.player_id == p, "short_name"].iloc[0] for p in [pid] + compare}
bar_rows = [(names[p], rows[rows.player_id == p].iloc[0], pct_rows.loc[p]) for p in [pid] + compare]
st.plotly_chart(RC.percentile_bars(bar_rows, S.PLAYER_METRICS, len(group), group_label), width="stretch")

# -- where he sits: beeswarm and quadrant -----------------------------------------------------------------------------
keys = [m.key for m in S.PLAYER_METRICS]
mlab = {m.key: f"{m.group}: {m.label}" for m in S.PLAYER_METRICS}
hl = [(names[p], rows[rows.player_id == p].iloc[0]) for p in [pid] + compare]
c1, c2 = st.columns(2)
with c1:
    k = st.selectbox("Beeswarm metric", keys, format_func=mlab.get, key=init(f"pl_swarm_{name}", "line_breaks", keys))
    st.plotly_chart(RC.beeswarm(group, S.METRIC[k], hl, group_label), width="stretch")
with c2:
    a, b = st.columns(2)
    kx = a.selectbox("Scatter x", keys, format_func=mlab.get, key=init(f"pl_qx_{name}", "passes", keys))
    ky = b.selectbox("Scatter y", keys, format_func=mlab.get, key=init(f"pl_qy_{name}", "xthreat", keys))
    st.plotly_chart(RC.quadrant(group, S.METRIC[kx], S.METRIC[ky], hl, group_label), width="stretch")

# -- history ----------------------------------------------------------------------------------------------------------
kh = st.selectbox("Match-by-match metric", keys, format_func=mlab.get, key=init(f"pl_hist_{name}", "passes", keys))
pm = T["player_match"]
pm = pm[pm.player_id.isin([pid] + compare)]
pm = pd.concat([pm[pm.player_id == p] for p in [pid] + compare])
st.plotly_chart(RC.history(pm, S.METRIC[kh], float(group[kh].median()), names), width="stretch")

# -- similar players --------------------------------------------------------------------------------------------------
pool = pd.concat([group, P[P.player_id == pid]]).drop_duplicates("player_id").reset_index(drop=True)
sim = S.similar(pool, pid).merge(P[["player_id", "team"]], on="player_id", how="left")
st.markdown("### Most similar players")
st.dataframe(sim[["short_name", "team", "roles", "minutes", "similarity"]].rename(
    columns={"short_name": "Player", "team": "Team", "roles": "Roles", "minutes": "Minutes",
             "similarity": "Similarity (0-100)"}), hide_index=True, width="stretch",
    column_config={"Minutes": st.column_config.NumberColumn(format="%.0f"),
                   "Similarity (0-100)": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f")})
st.caption(f"Cosine similarity of z-scored per-90 values over {len(keys) - 1} metrics, within the comparison group. "
           "With a few hundred minutes each, treat it as a lead to look at, not a finding.")

# -- maps across matches ----------------------------------------------------------------------------------------------
st.markdown("### On the pitch, all his matches")
from pitchside.football import report_fig as F  # noqa: E402

opts = {"heat_all": "All frames", "heat_in": "Team in possession", "heat_out": "Team out of possession"}
heat = st.segmented_control("Heatmap", list(opts), format_func=opts.get,
                            key=init(f"pl_heat_{name}", "heat_all", list(opts))) or "heat_all"
c1, c2 = st.columns(2)
base = f"player/v{R.VERSION}/{pid}"
with c1:
    st.image(state.figure(name, f"{base}_{heat}.png",
                          lambda: F.player_png(heat, db, pid, None, F.HOME, me.short_name)), width="stretch")
    st.image(state.figure(name, f"{base}_runs.png",
                          lambda: F.player_png("runs", db, pid, None, F.HOME, me.short_name)), width="stretch")
with c2:
    st.image(state.figure(name, f"{base}_progression.png",
                          lambda: F.player_png("progression", db, pid, None, F.HOME, me.short_name)), width="stretch")
    st.image(state.figure(name, f"{base}_defending.png",
                          lambda: F.player_png("defending", db, pid, None, F.HOME, me.short_name)), width="stretch")

# -- the numbers ------------------------------------------------------------------------------------------------------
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

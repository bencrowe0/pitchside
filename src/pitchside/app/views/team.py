"""Team report: one team across all its matches, against the league and other teams.
Per-match means with 90% intervals (teams have 1-7 matches in the Cup data, so many differences aren't clear)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from pitchside.app import report_charts as RC
from pitchside.app import sidebar, state, stats_cache
from pitchside.app.widgets import init, pick_many
from pitchside.football import report as R
from pitchside.football import stats as S

name, _ = sidebar.current()
db = state.db(name)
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
tid = int(c1.selectbox("Team", ids, format_func=tname.get, key=init(f"tm_team_{name}", top, ids)))
with c2:
    compare = pick_many("Compare with (up to 3)", [t for t in ids if t != tid], key=f"tm_compare_{name}",
                        format_func=tname.get, max_n=3)
row = teams[teams.team_id == tid].iloc[0]
mine = tm[tm.team_id == tid]
st.markdown(f"## {row.team}")
st.caption(f"{row.matches} matches in this data | {row.record} | goals {int(mine.goals_for.sum())}-"
           f"{int(mine.goals_against.sum())} | {100 * mine.seen_share.mean():.0f}% of tracking seen | "
           f"{len(teams)} teams in the league table here")
if row.matches < 3:
    st.warning(f"{row.matches} match{'es' if row.matches > 1 else ''} only: per-match means describe these games, "
               "not the team's level. Intervals need 2+ matches.")

st.plotly_chart(RC.team_dots(teams, ranks, [tid] + compare), width="stretch")

keys = [k for k, *_ in S.TEAM_METRICS]
lab = {k: lab for k, lab, *_ in S.TEAM_METRICS}
c1, c2 = st.columns(2)
with c1:
    kf = st.selectbox("Match-by-match metric", keys, format_func=lab.get, key=init(f"tm_form_{name}", "xthreat_for",
                                                                                     keys))
    st.plotly_chart(RC.team_form(tm, kf, lab[kf], [tid] + compare, tname), width="stretch")
with c2:
    a, b = st.columns(2)
    kx = a.selectbox("Scatter x", keys, format_func=lab.get, key=init(f"tm_qx_{name}", "possession", keys))
    ky = b.selectbox("Scatter y", keys, format_func=lab.get, key=init(f"tm_qy_{name}", "ppda", keys))
    st.plotly_chart(RC.team_quadrant(teams, kx, ky, lab[kx], lab[ky], [tid] + compare), width="stretch")

# -- pitch maps -------------------------------------------------------------------------------------------------------
from pitchside.football import player_fig as PF  # noqa: E402
from pitchside.football import report_fig as F  # noqa: E402

show_ids = [tid] + compare[:1]
st.markdown("### On the pitch, all matches" + (f": {tname[tid]} and {tname[compare[0]]}" if compare else ""))
if len(compare) > 1:
    st.caption("Pitch maps show the team and the first compared team.")
for kind, title in [("shape_in", "Average shape in possession"), ("shape_out", "Average shape out of possession"),
                    ("flow", "Pass flow"), ("xthreat", "Where xThreat came from"),
                    ("shots_for", "Shots for"), ("shots_against", "Shots against")]:
    st.markdown(f"#### {title}")
    cols = st.columns(2)
    for i, t in enumerate(show_ids):
        colour = F.HOME if i == 0 else F.AWAY
        with cols[i]:
            st.image(state.figure(name, f"team/v{R.VERSION}/{t}_{kind}_{i}.png",
                                  lambda k=kind, t=t, c=colour: PF.team_png(k, db, t, c, tname[t])), width="stretch")

# -- squad and matches ------------------------------------------------------------------------------------------------
st.markdown("### Squad")
P = T["players"]
sq = P[P.team_id == tid].sort_values("minutes", ascending=False)
st.dataframe(sq[["short_name", "roles", "matches", "minutes", "passes", "line_breaks", "xthreat", "runs_behind",
                 "pressures", "distance"]].rename(columns={
                     "short_name": "Player", "roles": "Roles", "matches": "Matches", "minutes": "Minutes",
                     "passes": "Passes p90", "line_breaks": "Line breaks p90", "xthreat": "xThreat p90",
                     "runs_behind": "Runs behind p90", "pressures": "Engagements p90", "distance": "km p90"}),
             hide_index=True, width="stretch",
             column_config={c: st.column_config.NumberColumn(format="%.2f") for c in
                            ("Minutes", "Passes p90", "Line breaks p90", "xThreat p90", "Runs behind p90",
                             "Engagements p90", "km p90")})
st.caption("Per 90 over each player's minutes for this team's matches and any others; open the player report for "
           "intervals and comparisons.")
st.markdown("### Matches")
st.dataframe(mine[["date", "opponent", "home", "result", "goals_for", "goals_against", "possession", "xthreat_for",
                   "xthreat_against", "shots_for", "shots_against", "ppda"]].sort_values("date"),
             hide_index=True, width="stretch",
             column_config={"date": st.column_config.DateColumn("Date", format="D MMM YYYY"),
                            **{c: st.column_config.NumberColumn(format="%.2f") for c in
                               ("possession", "xthreat_for", "xthreat_against", "ppda")}})

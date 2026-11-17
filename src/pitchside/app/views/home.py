"""Landing page: what pitchside is, what data is loaded, and a way into each page (Ben, 16 Nov)."""
import streamlit as st

from pitchside.app import report_ui as UI
from pitchside.app import sidebar, state

name, _ = sidebar.current()
st.title("pitchside")
st.markdown("Tracking and event data, explored: match, player and team reports with every number's sample shown, "
            "positions and formations read from tracking, and tables, charts and SQL over the raw data.")

try:
    n = state.query(name, """SELECT (SELECT count(*) FROM matches) AS matches, (SELECT count(*) FROM teams) AS teams,
                                    (SELECT count(DISTINCT player_id) FROM lineups WHERE start_frame IS NOT NULL)
                                    AS players""").iloc[0]
    UI.hero(state.source(name).label,
            [f"{int(n.matches)} matches", f"{int(n.teams)} teams", f"{int(n.players)} players who played"])
except Exception:   # a source without these tables: the table and SQL pages still work
    pass

PAGES = [
    ("views/report.py", "Match report", ":material/scoreboard:",
     "One match: summary, pass networks, shapes, threat, shots, and a focus on any player."),
    ("views/player.py", "Player report", ":material/person:",
     "One player across his matches: percentiles with intervals, roles, where he plays in his team's shape."),
    ("views/team.py", "Team report", ":material/groups:",
     "One team against the league: profile, formations by phase and by height, squad, matches."),
    ("views/table.py", "Table", ":material/table_chart:", "Any table: rows, completeness, filters, CSV export."),
    ("views/explore.py", "Explore", ":material/insights:", "Chart any columns, on a pitch where they're x/y."),
    ("views/sql.py", "SQL", ":material/terminal:", "Read-only DuckDB queries over every table."),
    ("views/roadmap.py", "Roadmap", ":material/map:", "What's built, what's next."),
]
cols = st.columns(3, gap="medium")
for i, (page, title, icon, blurb) in enumerate(PAGES):
    with cols[i % 3], UI.card():
        st.page_link(page, label=title, icon=icon)
        st.caption(blurb)

st.caption("Not part of the Analytics Cup entry. Credits for every method, design and data source: README, "
           "\"Credits and sources\" (positions after Hadi Sotudeh; report design after Ben Griffis; data: SkillCorner "
           "open data).")

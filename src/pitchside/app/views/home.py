"""Landing page: what pitchside is, what data is loaded, and a way into each page (Ben, 16 Nov)."""
import streamlit as st

from pitchside.app import nav, saved, sidebar, state
from pitchside.app import playback_ui as PB
from pitchside.app import report_ui as UI

name, _ = sidebar.current()
nav.here("views/home.py", "Home")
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

# saved moments (PLAN.md phase 4): every one of this source's, to reopen in Playback exactly as saved
items = saved.moments(name)
UI.heading(f"Saved moments ({len(items)})", "saved with ☆ under Playback's pitch; Open plays it exactly as saved")
with UI.card():
    try:
        known = dict(zip(state.query(name, "SELECT match_id FROM matches").match_id.astype(int), [""] * 10_000))
    except Exception:
        known = {}
    PB.moment_list(name, items, known, "home")
    if items:
        def _export() -> None:
            from pitchside.football import window as W
            db = state.db(name)

            def clock(it):
                h = W.half_of(db, int(it["match"]), int(it["frame"])) if int(it["match"]) in known else None
                return h.clock(int(it["frame"])) if h else ""
            st.session_state["nav__moments_csv"] = str(saved.export_moments(name, clock))
        st.button("Export notes to CSV", key="btn_mexport", on_click=_export, icon=":material/download:")
        if st.session_state.get("nav__moments_csv"):
            st.caption(f"Written: {st.session_state['nav__moments_csv']} (notes and where they are; no tracking data).")

st.caption("Not part of the Analytics Cup entry. Credits for every method, design and data source: README, "
           "\"Credits and sources\" (positions after Hadi Sotudeh; report design after Ben Griffis; data: SkillCorner "
           "open data).")

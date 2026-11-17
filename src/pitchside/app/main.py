"""Streamlit entry point: `pitchside run` (or `streamlit run src/pitchside/app/main.py -- --config pitchside.toml`)."""
from pathlib import Path

import streamlit as st

from pitchside.app import nav as clicks
from pitchside.app import prefs
from pitchside.app import sidebar
from pitchside.app.widgets import keep_state

# Sidebar starts 380 px wide and stays resizable by dragging its edge (a CSS width rule used to lock it).
st.set_page_config(page_title="pitchside", page_icon=":material/sports_soccer:", layout="wide",
                   initial_sidebar_state=380)

PAGES = Path(__file__).parent / "views"  # not "pages": Streamlit auto-runs a pages/ folder beside main.py on a cold start
nav = st.navigation([
    st.Page(str(PAGES / "home.py"), title="Home", icon=":material/home:", default=True),
    st.Page(str(PAGES / "report.py"), title="Match report", icon=":material/scoreboard:"),
    st.Page(str(PAGES / "player.py"), title="Player report", icon=":material/person:"),
    st.Page(str(PAGES / "team.py"), title="Team report", icon=":material/groups:"),
    st.Page(str(PAGES / "table.py"), title="Table", icon=":material/table_chart:"),
    st.Page(str(PAGES / "explore.py"), title="Explore", icon=":material/insights:"),
    st.Page(str(PAGES / "sql.py"), title="SQL", icon=":material/terminal:"),
    st.Page(str(PAGES / "roadmap.py"), title="Roadmap", icon=":material/map:"),
])
prefs.restore()  # a new browser session starts from the last saved choices
keep_state()
prefs.save()
clicks.run_pending()  # a click-through or Back asked for another page: switch before drawing anything
sidebar.render()
nav.run()
prefs.save()  # again after the page, so choices it made this run (back/forward, a click-through) are kept

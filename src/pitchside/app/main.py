"""Streamlit entry point: `pitchside run` (or `streamlit run src/pitchside/app/main.py -- --config pitchside.toml`)."""
from pathlib import Path

import streamlit as st

from pitchside.app import sidebar
from pitchside.app.widgets import keep_state

st.set_page_config(page_title="pitchside", page_icon=":material/sports_soccer:", layout="wide")

PAGES = Path(__file__).parent / "views"  # not "pages": Streamlit auto-runs a pages/ folder beside main.py on a cold start
nav = st.navigation([
    st.Page(str(PAGES / "table.py"), title="Table", icon=":material/table_chart:", default=True),
    st.Page(str(PAGES / "explore.py"), title="Explore", icon=":material/insights:"),
    st.Page(str(PAGES / "report.py"), title="Match report", icon=":material/scoreboard:"),
    st.Page(str(PAGES / "sql.py"), title="SQL", icon=":material/terminal:"),
    st.Page(str(PAGES / "roadmap.py"), title="Roadmap", icon=":material/map:"),
])
keep_state()
sidebar.render()
nav.run()

"""SQL page: query the source's views with DuckDB SQL. Read-only: one SELECT-style statement at a time.

The views are the same as the table page's (for football sources: matches, teams, lineups, phases, frames,
positions, events, facing). Results show up to 10,000 rows; the CSV download takes up to 1,000,000.
"""
from __future__ import annotations

import time

import streamlit as st

from pitchside.app import sidebar, state
from pitchside.core.db import quote
from pitchside.core.sqlguard import check

SHOW_ROWS, EXPORT_ROWS = 10_000, 1_000_000

EXAMPLES = {
    "Runs in behind per team": """SELECT t.short_name AS team, count(*) AS runs, sum(CASE WHEN received THEN 1 ELSE 0 END) AS received
FROM events e JOIN teams t USING (team_id)
WHERE type = 'off_ball_run' AND subtype = 'behind'
GROUP BY ALL ORDER BY runs DESC""",
    "Seen share by role group": """SELECT l.role_group, round(100 * avg(CASE WHEN p.detected THEN 1 ELSE 0 END), 1) AS seen_pct, count(*) AS rows
FROM positions p JOIN lineups l USING (match_id, player_id)
GROUP BY ALL ORDER BY seen_pct""",
    "Out-of-possession phases per match": """SELECT m.label, out_of_possession_phase, count(*) AS phases
FROM phases JOIN matches m USING (match_id)
GROUP BY ALL ORDER BY m.label, phases DESC""",
}


name, _ = sidebar.current()
src = state.source(name)
db = state.db(name)

st.title("SQL")
st.caption(f"DuckDB SQL over {src.label}. Sidebar filters don't apply here: write them in the query.")

left, right = st.columns([3, 1])
with right:
    st.markdown("**Views**")
    for v in src.views():
        with st.expander(v):
            cols = state.query(name, f"DESCRIBE SELECT * FROM {quote(v)}")[["column_name", "column_type"]]
            st.dataframe(cols, hide_index=True, width="stretch", height=min(35 * len(cols) + 40, 320))
    example = st.selectbox("Examples", ["(choose)"] + list(EXAMPLES), key="sql_example")
    if example != "(choose)" and st.button("Use example"):
        st.session_state["sql_text"] = EXAMPLES[example]

with left:
    sql = st.text_area("Query", key="sql_text", height=200,
                       placeholder="SELECT type, count(*) FROM events GROUP BY ALL ORDER BY 2 DESC")
    run = st.button("Run", type="primary")
    if run:
        st.session_state["sql_last"] = sql
    last = st.session_state.get("sql_last")
    if last:
        problem = check(last)
        if problem:
            st.error(problem)
        else:
            body = last.strip().rstrip(";")
            t = time.perf_counter()
            try:
                is_select = body.split(None, 1)[0].lower() in ("select", "with", "from", "values", "pivot",
                                                                 "unpivot")
                shown = db.df(f"SELECT * FROM ({body}) LIMIT {SHOW_ROWS + 1}") if is_select else db.df(body)
            except Exception as e:  # show DuckDB's message as is
                st.error(str(e))
            else:
                ms = (time.perf_counter() - t) * 1000
                more = len(shown) > SHOW_ROWS
                shown = shown.head(SHOW_ROWS)
                st.caption(f"{len(shown):,}{'+' if more else ''} rows in {ms:,.0f} ms"
                           + (f" (first {SHOW_ROWS:,} shown)" if more else ""))
                st.dataframe(shown, width="stretch", hide_index=True, height=480)

                @st.fragment
                def export():
                    if is_select and st.button(f"Prepare CSV (up to {EXPORT_ROWS:,} rows)"):
                        out = db.df(f"SELECT * FROM ({body}) LIMIT {EXPORT_ROWS}")
                        st.download_button(f"Download {len(out):,} rows", out.to_csv(index=False).encode("utf-8"),
                                           file_name=f"{name}_query.csv", mime="text/csv")
                export()

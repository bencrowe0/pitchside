"""Roadmap page: what's built, what's next, what to check on each page. Mirrors PLAN.md (the source of truth)."""
import streamlit as st

st.title("Roadmap")
st.caption("What's built and what's planned. The full plan, with each phase's checks, is PLAN.md in the repo.")

PHASES = [
    ("Phase 1: data, tables, charts, SQL", "Built (13 Nov)", [
        "Table: rows, completeness, completeness by group (e.g. which event columns apply to which event type), "
        "column filters, CSV export.",
        "Explore: pick 1-3 columns, choose a chart that suits them (histogram, box, violin, bars, scatter, density, "
        "heatmaps...). Charts of columns only, no pitch drawings yet.",
        "SQL: read-only DuckDB queries over every table.",
        "Sidebar filters (matches, team, half, phases) applied wherever a table has the column.",
    ]),
    ("Match report (proposed 13 Nov, to confirm)", "Not built", [
        "One page per match in the spirit of a match dashboard: score and summary table (possession, field tilt, "
        "passes, line breaks, runs in behind, shots, regains, PPDA, distance covered), pass networks from tracking "
        "average positions, passes into the final third and box, shot map, xThreat zones, defensive actions, pass "
        "flows, a game-control timeline. Exportable as an image.",
    ]),
    ("Phase 2: pitch view and playback", "Next", [
        "Find a moment (filters on event type, line breaks, runs in behind...), see it on a pitch: 22 players, "
        "estimated ones hollow, ball, camera view, event arrow.",
        "Play it at real speed with a 0.1x-10x slider, scrub, pause.",
    ]),
    ("Phase 3: overlays", "Planned", [
        "Tick any of: trails, formation lines, back line, block outline, velocity arrows, facing, vision cones, "
        "camera footprint, Voronoi, pitch control (blue/white/red), ghost (1-3 s earlier), scoreboard; camera "
        "follow; vertical pitch. Skeleton panel for the 2 body pose matches.",
    ]),
    ("Phase 4: team page, match timeline, saved moments", "Planned", [
        "Team shape measures (line height, block length/width, flatness) by phase; both back-line definitions.",
        "Match timeline of line height and width with events; click to open a moment.",
        "Save moments with a note; typical-shape ghost.",
    ]),
    ("Phase 4b: clip export", "Planned", ["MP4 (default) or GIF of any window with the ticked layers."]),
    ("Phase 5: docs and portfolio", "Planned", ["README with screenshots, portfolio tags, toolkit rows."]),
]

for title, status, items in PHASES:
    colour = {"Built (13 Nov)": "green", "Next": "orange"}.get(status, "gray")
    st.markdown(f"#### {title}  :{colour}-badge[{status}]")
    for it in items:
        st.markdown(f"- {it}")

st.markdown("#### What to check now")
st.markdown("""
- **Table:** does every table you expect open; are completeness and the by-group view useful; do filters behave.
- **Explore:** try a few column pairs and switch between the charts offered; is anything you'd want missing?
- **SQL:** try a query of your own (examples on the page).
- Anything slow, confusing or missing: say so before phase 2.
""")

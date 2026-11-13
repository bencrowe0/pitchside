"""Match report page: one match's summary numbers and pitch panels, as one figure (PNG download) and a table with
every definition. The work is in `football/report.py` (numbers) and `football/report_fig.py` (drawing)."""
from __future__ import annotations

import streamlit as st

from pitchside.app import sidebar, state
from pitchside.app.widgets import init
from pitchside.football import report as R

name, side_filters = sidebar.current()
db = state.db(name)

st.title("Match report")
if not R.supported(db):
    st.info("This source has no SkillCorner-style dynamic events (possessions, passing options, runs, engagements), "
            "so there's no match report for it.")
    st.stop()


@st.cache_data(max_entries=32, show_spinner="Drawing the report (a few seconds, once per match)...")
def _png(config_path, source, fp, mid, version):
    """On disk in the source's cache folder (keyed by data fingerprint and report version), so each match is drawn
    once; then in memory."""
    path = state.source(source).cache.dir / "report" / f"{mid}_v{version}.png"
    if path.exists():
        return path.read_bytes()
    from pitchside.football import report_fig
    data = report_fig.png(state._db(config_path, source, fp), mid)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(path)
    return data


@st.cache_data(max_entries=64, show_spinner=False)
def _summary(config_path, source, fp, mid, version):
    return R.summary(state._db(config_path, source, fp), mid), R.goal_check(state._db(config_path, source, fp), mid)


matches = state.query(name, "SELECT match_id, label FROM matches ORDER BY date")
label = dict(zip(matches.match_id.astype(int), matches.label))
chosen = next((f.value for f in side_filters if f.column == "match_id"), None)
default = int(chosen[0]) if chosen else int(matches.match_id.iloc[0])
key = init(f"rp_match_{name}", default, list(label))
mid = st.selectbox("Match", list(label), format_func=label.get, key=key)
st.caption("The report covers the whole match: the sidebar's team, half and phase filters aren't applied here "
           "(the match filter only sets the default match).")

src = state.source(name)
args = (state.config_arg(), name, src.cache.fp, int(mid), R.VERSION)
summary, check = _summary(*args)
m = R.info(db, int(mid))
if not check["match"]:
    f = check["found"]
    st.warning(f"Goals found in the events: {m.home} {f[m.home_id]}-{f[m.away_id]} {m.away}; official score "
               f"{m.home_score}-{m.away_score}. The events' running score never reaches the official one (the "
               "events stop before a goal), so the shot maps and timeline miss it.")

png = _png(*args)
st.image(png, width="stretch")
st.download_button("Download PNG", png, file_name=f"match_report_{mid}.png", mime="image/png", key=f"dl_rp_{mid}")

st.markdown("#### Numbers and definitions")
table = summary.rename(columns={"measure": "Measure", "home": m.home, "away": m.away, "definition": "Definition"})
for c in (m.home, m.away):
    table[c] = table[c].map(lambda v: v if isinstance(v, str) else (f"{v:.2f}" if isinstance(v, float) else str(v)))
st.dataframe(table, hide_index=True, width="stretch",
             column_config={"Definition": st.column_config.TextColumn(width="large")})
st.caption("Source: SkillCorner open data, cleaned by analytics-cup-2. Tracking measures include estimated positions "
           "for players off camera (seen share in the table). No xG exists in this data.")

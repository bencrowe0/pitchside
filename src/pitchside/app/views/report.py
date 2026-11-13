"""Match report page: one match, three views.
- Team panels: the summary in large type, then each panel as its own image, the two teams side by side.
- Player focus: one player in this match (numbers against his own average and his role group, and his maps).
- One figure: everything in one image, to download and share.
Numbers: `football/report.py`; drawing: `football/report_fig.py`; per-player tables: `football/stats.py`."""
from __future__ import annotations

import html

import numpy as np
import pandas as pd
import streamlit as st

from pitchside.app import sidebar, state, stats_cache
from pitchside.app.widgets import init
from pitchside.football import report as R
from pitchside.football import stats as S

name, side_filters = sidebar.current()
db = state.db(name)

st.title("Match report")
if not R.supported(db):
    st.info("This source has no SkillCorner-style dynamic events (possessions, passing options, runs, engagements), "
            "so there's no match report for it.")
    st.stop()


def fig(rel: str, build) -> bytes:
    return state.figure(name, f"match/v{R.VERSION}/{rel}.png", build)


def show(rel: str, build) -> None:
    st.image(fig(rel, build), width="stretch")


@st.cache_data(max_entries=64, show_spinner=False)
def _summary(config_path, source, fp, mid, version):
    d = state._db(config_path, source, fp)
    return R.summary(d, mid), R.goal_check(d, mid)


matches = state.query(name, "SELECT match_id, label FROM matches ORDER BY date")
label = dict(zip(matches.match_id.astype(int), matches.label))
chosen = next((f.value for f in side_filters if f.column == "match_id"), None)
default = int(chosen[0]) if chosen else int(matches.match_id.iloc[0])
c1, c2 = st.columns([3, 2])
mid = int(c1.selectbox("Match", list(label), format_func=label.get, key=init(f"rp_match_{name}", default,
                                                                               list(label))))
views = ["Team panels", "Player focus", "One figure"]
view = c2.segmented_control("View", views, key=init(f"rp_view_{name}", views[0], views)) or views[0]
st.caption("The whole match: the sidebar's team, half and phase filters aren't applied here (the match filter only "
           "sets the default match). Every team attacks left to right.")

summary, check = _summary(state.config_arg(), name, state.source(name).cache.fp, mid, R.VERSION)
m = R.info(db, mid)
if not check["match"]:
    f = check["found"]
    st.warning(f"Goals found in the events: {m.home} {f[m.home_id]}-{f[m.away_id]} {m.away}; official score "
               f"{m.home_score}-{m.away_score}. The events stop before a goal, so the shot maps and timeline miss it.")
from pitchside.football import report_fig as F  # noqa: E402  (matplotlib only when the page is used)


def summary_html(s: pd.DataFrame) -> str:
    def fmt(v):
        if isinstance(v, str):
            return v
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return "-"
        return str(int(v)) if float(v).is_integer() else f"{v:.2f}" if abs(v) < 10 else f"{v:.1f}"
    rows = "".join(
        f"<tr title='{html.escape(r.definition)}'><td class='h'>{fmt(r.home)}</td><td class='m'>{html.escape(r.measure)}"
        f"</td><td class='a'>{fmt(r.away)}</td></tr>" for r in s.itertuples())
    return f"""<style>
      .ps-sum {{ width: 100%; border-collapse: collapse; font-size: 1.15rem; }}
      .ps-sum td {{ padding: 6px 10px; border-bottom: 1px solid #2f3749; }}
      .ps-sum td.h {{ text-align: right; font-weight: 700; color: {F.HOME}; width: 30%; }}
      .ps-sum td.a {{ text-align: left; font-weight: 700; color: {F.AWAY}; width: 30%; }}
      .ps-sum td.m {{ text-align: center; color: #b9c0d0; text-transform: uppercase; letter-spacing: .04em;
                     font-size: .95rem; }}
      .ps-score {{ display: flex; justify-content: center; gap: 1rem; font-size: 1.6rem; font-weight: 700;
                   white-space: nowrap; flex-wrap: wrap;
                   margin: .4rem 0 .8rem; }}
    </style>
    <div class='ps-score'><span style='color:{F.HOME}'>{html.escape(m.home.upper())}</span>
      <span>{m.home_score}-{m.away_score}</span><span style='color:{F.AWAY}'>{html.escape(m.away.upper())}</span></div>
    <table class='ps-sum'>{rows}</table>"""


# ---------------------------------------------------------------------------------------------------------------------
if view == "Team panels":
    left, right = st.columns([5, 6])
    with left:
        st.html(summary_html(summary))
        st.caption("Hover a row for its definition; all definitions are in the table at the bottom. Click any "
                   "picture to open it full screen.")
    with right:
        show(f"{mid}/timeline", lambda: F.panel_png("timeline", db, mid))
        show(f"{mid}/flow", lambda: F.panel_png("flow", db, mid))
        show(f"{mid}/leaders", lambda: F.panel_png("leaders", db, mid))
    sections = [("network", "Pass networks"), ("shape_in", "Average shape in possession"),
                ("shape_out", "Average shape out of possession"), ("final_third", "Into the final third and box"),
                ("xthreat", "Where xThreat came from"), ("defending", "On-ball engagements"), ("shots", "Shots")]
    for kind, title in sections:
        st.markdown(f"### {title}")
        for col, tid in zip(st.columns(2), (m.home_id, m.away_id)):
            with col:
                show(f"{mid}/{kind}_{tid}", lambda k=kind, t=tid: F.panel_png(k, db, mid, t))
    with st.expander("Numbers and definitions", expanded=False):
        table = summary.rename(columns={"measure": "Measure", "home": m.home, "away": m.away,
                                        "definition": "Definition"})
        for c in (m.home, m.away):
            table[c] = table[c].map(lambda v: v if isinstance(v, str) else f"{v:.2f}" if isinstance(v, float)
                                    else str(v))
        st.dataframe(table, hide_index=True, width="stretch",
                     column_config={"Definition": st.column_config.TextColumn(width="large")})

# ---------------------------------------------------------------------------------------------------------------------
elif view == "Player focus":
    T = stats_cache.tables(name)
    pm = T["player_match"]
    here = pm[pm.match_id == mid].sort_values(["team_id", "minutes"], ascending=[True, False])
    here = here[here.minutes > 0]
    opts = list(here.player_id.astype(int))
    lab = {int(r.player_id): f"{r.short_name} ({m.name(int(r.team_id))}, {r.role_acronym}, {r.minutes:.0f} min)"
           for r in here.itertuples()}
    pid = int(st.selectbox("Player", opts, format_func=lab.get, key=init(f"rp_player_{name}_{mid}", opts[0], opts)))
    r = here[here.player_id == pid].iloc[0]
    colour = F.HOME if int(r.team_id) == m.home_id else F.AWAY
    st.markdown(f"## {r['name']}")
    st.caption(f"{m.name(int(r.team_id))} | {r.role} ({r.role_group}) | {r.minutes:.0f} min in this match | "
               f"{100 * r.seen_share:.0f}% of his tracking seen by the camera")

    # numbers: this match per 90 vs his own average and his role group's median (180+ min)
    P = T["players"]
    me = P[P.player_id == pid]
    group = S.comparison_group(P, r.role_group, 180)
    rows = []
    for mt in S.PLAYER_METRICS:
        if mt.kind == "share":
            val = 100 * r[mt.num] / r[mt.den] if r[mt.den] else np.nan
        elif mt.kind == "max":
            val = r[mt.num]
        else:
            val = r[mt.num] * 90 / max(r.minutes, 1)
        rows.append({"Group": mt.group, "Metric": mt.label,
                     "This match (total)": "" if mt.kind in ("share", "max") else f"{r[mt.num]:.2f}".rstrip("0")
                     .rstrip("."),
                     "This match (per 90)": val,
                     "His average (per 90)": float(me[mt.key].iloc[0]) if len(me) else np.nan,
                     f"{r.role_group} median": float(group[mt.key].median()) if len(group) else np.nan})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=36 * (len(rows) + 1) + 3,
                 column_config={c: st.column_config.NumberColumn(format="%.2f") for c in
                                ("This match (per 90)", "His average (per 90)", f"{r.role_group} median")})
    st.caption(f"Per-90 values from one match swing a lot, more so for short appearances ({r.minutes:.0f} min here). "
               f"Group median: {len(group)} {r.role_group.lower()} players with 180+ minutes. Shares are %; top speed "
               "km/h.")
    if st.button("Open his player report", icon=":material/person:"):
        st.session_state[f"pl_player_{name}"] = pid
        st.switch_page("views/player.py")

    state_opt = {"heat_all": "All frames", "heat_in": "Team in possession", "heat_out": "Team out of possession"}
    heat = st.segmented_control("Heatmap", list(state_opt), format_func=state_opt.get,
                                key=init(f"rp_heat_{name}", "heat_all", list(state_opt))) or "heat_all"
    pname = r.short_name
    c1, c2 = st.columns(2)
    with c1:
        show(f"{mid}/player_{pid}_{heat}", lambda: F.player_png(heat, db, pid, (mid,), colour, pname))
        show(f"{mid}/player_{pid}_runs", lambda: F.player_png("runs", db, pid, (mid,), colour, pname))
    with c2:
        show(f"{mid}/player_{pid}_progression", lambda: F.player_png("progression", db, pid, (mid,), colour, pname))
        show(f"{mid}/player_{pid}_defending", lambda: F.player_png("defending", db, pid, (mid,), colour, pname))

# ---------------------------------------------------------------------------------------------------------------------
else:
    png = fig(f"{mid}/full", lambda: F.png(db, mid))
    st.download_button("Download PNG", png, file_name=f"match_report_{mid}.png", mime="image/png",
                       key=f"dl_rp_{mid}")
    st.image(png, width="stretch")

st.caption("Source: SkillCorner open data, cleaned by analytics-cup-2. Tracking measures include estimated positions "
           "for players off camera. No xG exists in this data.")

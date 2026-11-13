"""The shared sidebar: source, then (for football sources) matches, team, half and phases of play.

The choices become a list of Filters kept in `st.session_state["filters"]`; each page applies those whose column its
view has (a team filter applies to positions and events, not to frames).
"""
from __future__ import annotations

import streamlit as st

from pitchside.core.filters import Filter
from pitchside.core.sources import Capability

from . import state


def render() -> None:
    srcs = state.sources()
    with st.sidebar:
        st.markdown("### pitchside")
        names = list(srcs)
        name = st.selectbox("Data source", names, format_func=lambda n: srcs[n].label, key="source")
        src = srcs[name]
        filters: list[Filter] = []
        if Capability.TRACKING in src.capabilities:
            matches = state.query(name, "SELECT match_id, label FROM matches ORDER BY date")
            label = dict(zip(matches.match_id, matches.label))
            chosen = st.multiselect("Matches (none = all)", list(label), format_func=label.get, key="f_matches")
            if chosen:
                filters.append(Filter("match_id", "in", [int(c) for c in chosen]))
            teams = state.query(name, f"""SELECT DISTINCT t.team_id, t.short_name FROM teams t
                JOIN matches m ON t.team_id IN (m.home_team_id, m.away_team_id)
                {'WHERE list_contains(?, m.match_id)' if chosen else ''} ORDER BY 2""",
                                [[int(c) for c in chosen]] if chosen else [])
            tname = dict(zip(teams.team_id, teams.short_name))
            team = st.selectbox("Team", [None] + list(tname), format_func=lambda t: "All" if t is None else tname[t],
                                key="f_team")
            if team is not None:
                filters.append(Filter("team_id", "eq", int(team)))
            half = st.radio("Half", [None, 1, 2], format_func=lambda h: "Both" if h is None else str(h),
                            horizontal=True, key="f_half")
            if half is not None:
                filters.append(Filter("period", "eq", int(half)))
            if Capability.PHASES in src.capabilities:
                ph = state.query(name, """SELECT DISTINCT in_possession_phase a, out_of_possession_phase b
                                          FROM phases""")
                inp = st.multiselect("Phase, team in possession", sorted(ph.a.dropna().unique()), key="f_ph_in")
                outp = st.multiselect("Phase, team out of possession", sorted(ph.b.dropna().unique()),
                                      key="f_ph_out")
                for cols, val in ((("phase_in_possession", "in_possession_phase"), inp),
                                  (("phase_out_of_possession", "out_of_possession_phase"), outp)):
                    if val:
                        filters += [Filter(c, "in", val) for c in cols]
        st.session_state["filters"] = filters
        st.caption(f"Cache {src.cache.fp} · {src.cache.size_bytes() / 1e6:,.0f} MB")


def current() -> tuple[str, list[Filter]]:
    return st.session_state["source"], st.session_state.get("filters", [])

"""The shared sidebar: source, then (for football sources) matches, team, half and phases of play.

The choices become a list of Filters kept in `st.session_state["filters"]`. Each page applies those its table can
take and says which it skipped (a team filter applies to positions, events and lineups, and to matches through the
home and away team; not to frames or phases).
"""
from __future__ import annotations

import streamlit as st

from pitchside.core.filters import Filter
from pitchside.core.sources import Capability

from . import state, theme
from .widgets import pick_many


def render() -> None:
    theme.apply()
    srcs = state.sources()
    with st.sidebar:
        st.markdown('<div class="ps-brand">PITCHSIDE</div>', unsafe_allow_html=True)
        names = list(srcs)
        name = st.selectbox("Data source", names, format_func=lambda n: srcs[n].label, key="source")
        src = srcs[name]
        filters: list[Filter] = []
        if Capability.TRACKING in src.capabilities:
            st.markdown('<div class="ps-section">Filters</div>', unsafe_allow_html=True)
            matches = state.query(name, "SELECT match_id, label FROM matches ORDER BY date")
            label = {int(k): v for k, v in zip(matches.match_id, matches.label)}
            chosen = pick_many("Matches", list(label), key=f"f_matches_{name}", format_func=label.get,
                               empty_means_all=True)
            if chosen:
                filters.append(Filter("match_id", "in", [int(c) for c in chosen],
                                      label=f"Matches ({len(chosen)})"))
            teams = state.query(name, f"""SELECT DISTINCT t.team_id, t.short_name FROM teams t
                JOIN matches m ON t.team_id IN (m.home_team_id, m.away_team_id)
                {'WHERE list_contains(?, m.match_id)' if chosen else ''} ORDER BY 2""",
                                [[int(c) for c in chosen]] if chosen else [])
            tname = {int(k): v for k, v in zip(teams.team_id, teams.short_name)}
            team = st.selectbox("Team", [None] + list(tname), format_func=lambda t: "All" if t is None else tname[t],
                                key=f"f_team_{name}")
            if team is not None:
                filters.append(Filter("team_id", "eq", int(team), any_of=("home_team_id", "away_team_id"),
                                      label=f"Team: {tname[team]}"))
            half = st.radio("Half", [None, 1, 2], format_func=lambda h: "Both" if h is None else str(h),
                            horizontal=True, key=f"f_half_{name}")
            if half is not None:
                filters.append(Filter("period", "eq", int(half), label=f"Half: {half}"))
            if Capability.PHASES in src.capabilities:
                ph = state.query(name, "SELECT DISTINCT in_possession_phase a, out_of_possession_phase b FROM phases")
                inp = pick_many("In possession", sorted(ph.a.dropna().unique()), key=f"f_ph_in_{name}",
                                empty_means_all=True, help="SkillCorner's phase of play for the team with the ball")
                outp = pick_many("Out of possession", sorted(ph.b.dropna().unique()), key=f"f_ph_out_{name}",
                                 empty_means_all=True, help="SkillCorner's phase of play for the team without it")
                if inp:
                    filters.append(Filter("phase_in_possession", "in", inp, any_of=("in_possession_phase",),
                                          label=f"In-possession phase ({len(inp)})"))
                if outp:
                    filters.append(Filter("phase_out_of_possession", "in", outp, any_of=("out_of_possession_phase",),
                                          label=f"Out-of-possession phase ({len(outp)})"))
        st.session_state["filters"] = filters
        st.caption(f"Cache {src.cache.fp} · {src.cache.size_bytes() / 1e6:,.0f} MB")


def current() -> tuple[str, list[Filter]]:
    return st.session_state["source"], st.session_state.get("filters", [])


def filters_note(where) -> str:
    """One line saying which sidebar filters this table took and which it couldn't."""
    parts = []
    if where.applied:
        parts.append("Filters on: " + ", ".join(where.applied) + ".")
    if where.skipped:
        parts.append("Not applicable to this table: " + ", ".join(where.skipped) + ".")
    return " ".join(parts) or "No filters on."

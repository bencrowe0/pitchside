"""The stats tables (football/stats.py) cached for the pages: on disk by the source's fingerprint (stats.py does
that), and in memory here so a rerun doesn't re-read them."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from pitchside.app import state
from pitchside.football import positions as PS
from pitchside.football import stats as S


@st.cache_data(max_entries=8, show_spinner="Building player and team tables (once per data version)...")
def _tables(config_path, name, fp, version):
    db = state._db(config_path, name, fp)
    names = db.df("SELECT team_id, short_name AS team FROM teams")
    per_match = PS.assigned(db)[0]
    per_match = per_match[per_match.state == "all"][["match_id", "player_id", "state", "best", "dist", "second",
                                                      "dist2", "role", "minutes", "n", "seen"]]
    players = S.with_tracking(S.players(db, 0), PS.player_assignments(db), per_match)
    players = players.merge(names, on="team_id", how="left")
    pm = S.player_match(db)
    return {"player_match": pm, "players": players, "team_match": S.team_match(db), "teams": S.teams(db),
            "reliability": S.metric_reliability(pm), "positions_match": per_match}


def tables(name: str) -> dict[str, pd.DataFrame]:
    return _tables(state.config_arg(), name, state.source(name).cache.fp,
                   f"{S.STATS_VERSION}-{PS.POSITIONS_VERSION}")


def player_label(row) -> str:
    return f"{row.short_name} ({row.team}, {row.roles}, {row.minutes:.0f} min)"

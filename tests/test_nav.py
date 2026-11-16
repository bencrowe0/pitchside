"""Click-through and back stack (app/nav.py)."""
import streamlit as st

from pitchside.app import nav


def _reset():
    for k in list(st.session_state.keys()):
        del st.session_state[k]


def test_clicked_reads_customdata():
    ev = {"selection": {"points": [{"x": 1}, {"customdata": ["player", 42]}]}}
    assert nav.clicked(ev) == ("player", 42)
    assert nav.clicked({"selection": {"points": []}}) is None
    assert nav.clicked({"selection": {"points": [{"customdata": ["zone", 1]}]}}) is None
    assert nav.clicked(None) is None


def test_go_and_back_restore_the_page_state():
    _reset()
    nav.here("views/report.py", "Match report")
    st.session_state["rp_match_cup"] = 7
    st.session_state["rp_view_cup"] = "Player focus"
    nav.go("player", {"pl_player_cup": 99})
    assert st.session_state[nav.PENDING] == ("views/player.py", {"player": "99"})
    assert st.session_state["pl_player_cup"] == 99
    st.session_state.pop(nav.PENDING)
    nav.here("views/player.py", "Player report")
    st.session_state["rp_match_cup"] = 8     # something changed it meanwhile
    nav.back()
    assert st.session_state[nav.PENDING] == ("views/report.py", {"match": "7"})
    assert st.session_state["rp_match_cup"] == 7 and st.session_state["rp_view_cup"] == "Player focus"
    assert st.session_state[nav.STACK] == []


def test_add_compare_keeps_newest_three():
    _reset()
    for p in (1, 2, 3, 4, 2):
        nav.add_compare("pl_compare_cup", p)
    assert st.session_state["pl_compare_cup__sel"] == [3, 4, 2]

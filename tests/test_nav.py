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


def test_every_fragment_that_can_switch_page_leaves_first():
    """A button in a fragment reruns only the fragment, so main.py never switches page: a fragment that uses nav (an
    action bar, Back) or report_ui's charts (whose clicks show an action bar) must start with nav.leave_fragment()
    (17 Nov: the pitch view's "Player report" did nothing). Streamlit's AppTest reruns the whole script on a click,
    so this can't be caught by running the page. (The Table and SQL pages' CSV fragments use neither.)"""
    import ast
    from pathlib import Path
    app = Path(nav.__file__).parent
    missing = []
    for f in sorted(app.rglob("*.py")):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef) and any(
                    ast.unparse(d).endswith("fragment") or ast.unparse(d).startswith("st.fragment")
                    for d in node.decorator_list):
                body = [b for b in node.body if not (isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant))]
                uses = {n.value.id for n in ast.walk(node) if isinstance(n, ast.Attribute)
                        and isinstance(n.value, ast.Name)}
                if not uses & {"nav", "UI"}:
                    continue
                if not body or ast.unparse(body[0]) != "nav.leave_fragment()":
                    missing.append(f"{f.name}:{node.lineno} {node.name}")
    assert not missing, missing


def test_play_opens_the_match_report_on_playback_at_a_frame():
    _reset()
    nav.here("views/player.py", "Player report")
    nav.play("cup", 7, 12345)
    assert st.session_state[nav.PENDING] == ("views/report.py", {"match": "7"})
    assert st.session_state["rp_match_cup"] == 7 and st.session_state["rp_view_cup"] == "Playback"
    assert st.session_state["nav__goto_cup"] == 12345
    assert st.session_state[nav.STACK][-1]["page"] == "views/player.py"      # Back returns to where it came from


def test_moment_of_reads_the_clicked_event():
    pick = lambda *cd: {"selection": {"points": [{"x": 1}, {"customdata": list(cd)}]}}   # noqa: E731
    assert nav.moment_of(pick("player", 9, "event", 5, "8_12")) == ("event", 5, "8_12")
    assert nav.moment_of(pick("none", 0, "frame", 5, 29381)) == ("frame", 5, 29381)
    assert nav.moment_of(pick("player", 9)) is None                      # click-through only: no moment
    assert nav.moment_of(pick("player", 9, "zone", 5, 1)) is None
    assert nav.moment_of({"selection": {"points": []}}) is None and nav.moment_of(None) is None
    assert nav.clicked(pick("player", 9, "event", 5, "8_12")) == ("player", 9)     # the player still clicks through
    assert nav.clicked(pick("none", 0, "frame", 5, 29381)) is None


def test_play_an_event_or_a_moment_at_a_frame():
    _reset()
    nav.here("views/team.py", "Team report")
    nav.play("cup", 7, event="8_12")
    assert st.session_state["nav__goto_cup"] == {"event": "8_12"}
    assert st.session_state[nav.PENDING] == ("views/report.py", {"match": "7"})
    nav.play("cup", 7, at=29381)
    assert st.session_state["nav__goto_cup"] == {"at": 29381}


def test_play_a_listed_event_with_more_state():
    """"All in Playback" (player focus): the event is on the finder's playlist (`marker`), the finder's filters come
    with it, they can't change the match or section, and Back restores the page as it was before them."""
    _reset()
    nav.here("views/report.py", "Match report")
    st.session_state["rp_pb_find_player_cup__sel"] = [1]
    nav.play("cup", 7, event="8_12", listed=True,
             also={"rp_pb_find_player_cup__sel": [42], "rp_view_cup": "Overview", "rp_match_cup": 3})
    assert st.session_state["nav__goto_cup"] == {"event": "8_12", "marker": True}
    assert st.session_state["rp_pb_find_player_cup__sel"] == [42]
    assert st.session_state["rp_match_cup"] == 7 and st.session_state["rp_view_cup"] == "Playback"
    assert st.session_state[nav.STACK][-1]["state"]["rp_pb_find_player_cup__sel"] == [1]


def test_a_fragment_that_keeps_player_options_saves_them():
    """main.py saves the choices only on full runs; the player's options arrive in a fragment rerun, so a reload
    before the next full run lost them (17 Nov). Every fragment that writes the player's options saves at once."""
    import ast
    from pathlib import Path
    src = Path(nav.__file__).with_name("playback_ui.py").read_text(encoding="utf-8")
    frags = [n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef)
             and any(ast.unparse(d) == "st.fragment" for d in n.decorator_list)]
    writes = [f for f in frags if "clean_opts(o)" in ast.unparse(f)]
    assert writes and all("prefs.save()" in ast.unparse(f) for f in writes)


def test_a_timeline_point_plays_from_its_frame():
    """Phase 4: a Timeline bin carries ("none", 0, "from", match, frame): playing starts exactly there (no lead-in,
    no stop), unlike a moment at a frame."""
    pick = lambda *cd: {"selection": {"points": [{"customdata": list(cd)}]}}   # noqa: E731
    assert nav.moment_of(pick("none", 0, "from", 5, 4100)) == ("from", 5, 4100)
    assert nav.clicked(pick("none", 0, "from", 5, 4100)) is None
    _reset()
    nav.here("views/report.py", "Match report")
    nav._play_moment("cup", ("from", 7, 4100))
    assert st.session_state["nav__goto_cup"] == 4100 and st.session_state["rp_view_cup"] == "Playback"
    nav._play_moment("cup", ("frame", 7, 4100))
    assert st.session_state["nav__goto_cup"] == {"at": 4100}


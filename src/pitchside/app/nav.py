"""Click-through between the reports, with a way back.

A click on a player or match in a chart (plotly selection event) or a table row becomes a small action bar: open
that player's or match's report, or compare. Going somewhere pushes the current page and its report choices onto a
back stack; "Back" restores them exactly.

Page switches happen in `run_pending()`, called by main.py before anything is drawn: a button callback only records
where to go. Calling st.switch_page in the middle of a page that has already drawn widgets made an error flash
briefly on the next page (Ben, 16 Nov).

Each report's subject (match, player, team) is also kept in the URL (`?player=123`). Streamlit pushes a browser
history entry when query params change, so the mouse's or browser's back button steps back through the players and
matches visited, and a bookmark opens that exact report (Ben, 16 Nov). `url_subject` runs before the subject's
selectbox: a URL value that changed since the page last wrote it (back/forward, a bookmark) wins; otherwise the page's
choice is written to the URL.
"""
from __future__ import annotations

import streamlit as st

PAGES = {"match": "views/report.py", "player": "views/player.py", "team": "views/team.py"}
PREFIX = {"views/report.py": "rp_", "views/player.py": "pl_", "views/team.py": "tm_"}
STACK, PENDING, CURRENT = "nav__stack", "nav__goto", "nav__here"
SUBJECT = {"views/report.py": ("match", "rp_match_"), "views/player.py": ("player", "pl_player_"),
           "views/team.py": ("team", "tm_team_")}
MAX_DEPTH = 20


def here(page: str, title: str) -> None:
    """Each report page calls this first, so a jump away knows what to come back to."""
    st.session_state[CURRENT] = (page, title)


def _snapshot(page: str) -> dict:
    p = PREFIX.get(page, "~")
    return {k: v for k, v in st.session_state.items() if isinstance(k, str) and k.startswith(p)
            and "__ed_" not in k and not k.endswith(("__all", "__none", "__find"))}


def go(page_key: str, set_state: dict) -> None:
    """Button callback: remember where we are, set the target page's choices, and ask main.py to switch."""
    cur = st.session_state.get(CURRENT)
    if cur:
        stack = st.session_state.setdefault(STACK, [])
        stack.append({"page": cur[0], "title": cur[1], "state": _snapshot(cur[0])})
        del stack[:-MAX_DEPTH]
    for k, v in set_state.items():
        st.session_state[k] = v
    st.session_state[PENDING] = (PAGES[page_key], _params(PAGES[page_key], set_state))


def _params(page: str, state: dict) -> dict:
    """The URL query params for a page given its state: its subject id, if the state has one."""
    param, prefix = SUBJECT.get(page, (None, None))
    for k, v in state.items():
        if param and k.startswith(prefix):
            return {param: str(v)}
    return {}


def play(source: str, match_id: int, frame: int | None = None, *, event: str | None = None,
         at: int | None = None, listed: bool = False, also: dict | None = None) -> None:
    """Button callback: open match `match_id` on the match report's Playback section: exactly at `frame`; or at event
    `event` or a moment at frame `at` (a goal with no event), each with a lead-in before it, stopping on it, an
    event's arrow drawn. app/playback_ui.py turns `nav__goto_<source>` into the seek. `listed`: the event is on the
    finder's playlist, so next/previous carry on from it; `also`: more of the report's state to set (the finder's
    filters), set after the page left behind is remembered, so Back restores the old values."""
    goto = ({"event": str(event), **({"marker": True} if listed else {})} if event is not None
            else {"at": int(at)} if at is not None else int(frame) if frame is not None else None)
    state = {**(also or {}), f"rp_match_{source}": int(match_id), f"rp_view_{source}": "Playback"}
    if goto is not None:
        state[f"nav__goto_{source}"] = goto
    go("match", state)


def moment_of(event) -> tuple[str, int, str | int] | None:
    """The moment a clicked chart point carries, or None: ("event", match, event id), ("frame", match, frame) (a
    moment: lead-in before it, stop on it) or ("from", match, frame) (play on from that frame: the Timeline's bins),
    from customdata ("player"|"none", id, kind, match, value) (app/match_charts.py `moments`, `timeline`)."""
    try:
        points = event.selection.points if hasattr(event, "selection") else event["selection"]["points"]
    except (KeyError, TypeError, AttributeError):
        return None
    for p in points or []:
        cd = p.get("customdata") if isinstance(p, dict) else None
        if isinstance(cd, (list, tuple)) and len(cd) >= 5 and cd[2] in ("event", "frame", "from"):
            try:
                return str(cd[2]), int(cd[3]), (str(cd[4]) if cd[2] == "event" else int(cd[4]))
            except (TypeError, ValueError):
                continue
    return None


def _play_moment(source: str, moment: tuple) -> None:
    kind, match_id, value = moment
    play(source, match_id, **({"event": value} if kind == "event" else {"frame": value} if kind == "from"
                               else {"at": value}))


def play_button(moment: tuple, source: str, key: str) -> None:
    """The "Play this moment" button for a clicked event (opens the match report's Playback on it)."""
    st.button("Play from here" if moment[0] == "from" else "Play this moment", icon=":material/play_circle:", key=f"nav_play_{key}_{moment[1]}_{moment[2]}",
              on_click=_play_moment, args=(source, moment), width="content")


def back() -> None:
    stack = st.session_state.get(STACK) or []
    if not stack:
        return
    last = stack.pop()
    for k, v in last["state"].items():
        st.session_state[k] = v
    st.session_state[PENDING] = (last["page"], _params(last["page"], last["state"]))


def run_pending() -> None:
    target = st.session_state.pop(PENDING, None)
    if target:
        page, params = target
        if params:
            st.session_state[f"nav__url_{next(iter(params))}"] = int(next(iter(params.values())))
        st.switch_page(page, query_params=params or None)


def leave_fragment() -> None:
    """Call first in every `st.fragment`. A button inside a fragment (an action bar) reruns only the fragment, which
    never reaches main.py's `run_pending()`, so a page switch it asked for would wait for the next full run: start that
    run now (found 17 Nov: "Player report" in playback did nothing; tests/test_nav.py checks every fragment)."""
    if st.session_state.get(PENDING):
        st.rerun()


def url_subject(param: str, key: str, options) -> None:
    """Call before the subject's selectbox. A URL value the page didn't write (browser back/forward, a bookmark)
    becomes the choice, if it's one of the options."""
    raw = st.query_params.get(param)
    try:
        val = int(raw) if raw is not None else None
    except ValueError:
        val = None
    if val is not None and val in list(options) and val != st.session_state.get(f"nav__url_{param}"):
        st.session_state[key] = val
        st.session_state[f"nav__url_{param}"] = val


def url_write(param: str, value: int) -> None:
    """Call after the subject's selectbox: the choice goes in the URL (a new history entry when it changed)."""
    st.session_state[f"nav__url_{param}"] = int(value)
    if st.query_params.get(param) != str(value):
        st.query_params[param] = str(value)


def back_button() -> None:
    stack = st.session_state.get(STACK) or []
    if stack:
        st.button(f"Back to {stack[-1]['title']}", icon=":material/arrow_back:", on_click=back, key="nav__back",
                  type="tertiary")


def clicked(event) -> tuple[str, int] | None:
    """The (kind, id) of the first clicked point carrying ("player"|"match"|"team", id) customdata, else None."""
    try:
        points = event.selection.points if hasattr(event, "selection") else event["selection"]["points"]
    except (KeyError, TypeError, AttributeError):
        return None
    for p in points or []:
        cd = p.get("customdata") if isinstance(p, dict) else None
        if isinstance(cd, (list, tuple)) and len(cd) >= 2 and cd[0] in ("player", "match", "team"):
            try:
                return str(cd[0]), int(cd[1])
            except (TypeError, ValueError):
                continue
    return None


def add_compare(compare_key: str, ident: int, max_n: int = 3) -> None:
    """Add a player to a pick_many comparison (keeps the newest `max_n`)."""
    sel, ver = f"{compare_key}__sel", f"{compare_key}__v"
    cur = [p for p in st.session_state.get(sel, []) if p != ident]
    st.session_state[sel] = (cur + [ident])[-max_n:]
    st.session_state[ver] = st.session_state.get(ver, 0) + 1


def _focus(source: str, match_id: int, player_id: int) -> None:
    """Open the match report's player focus on this player (from a chart on the match report itself)."""
    go("match", {f"rp_match_{source}": match_id, f"rp_view_{source}": "Player focus",
                 f"rp_player_{source}_{match_id}": player_id})


def action_bar(kind: str, ident: int, label: str, source: str, *, compare_key: str | None = None,
               match_view: str | None = None, focus_match: int | None = None, key: str = "",
               moment: tuple | None = None) -> None:
    """Buttons for a clicked player/match/team, in one row sized to their labels (Ben, 16 Nov: fixed columns cut
    them to "Op..."): open its report; for players also the match's player focus (charts on a match report) and
    add to the comparison. A clicked event (`moment`, from `moment_of`) comes first: "Play this moment"."""
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown(f"<span class='ps-pick'>{label}</span>", unsafe_allow_html=True, width="content")
        if moment is not None:
            play_button(moment, source, key)
        if kind == "player":
            st.button("Player report", icon=":material/person:", key=f"nav_open_{key}_{ident}", on_click=go,
                      args=("player", {f"pl_player_{source}": ident}), width="content")
            if focus_match is not None:
                st.button("Player focus, this match", icon=":material/center_focus_strong:",
                          key=f"nav_focus_{key}_{ident}", on_click=_focus, args=(source, focus_match, ident),
                          width="content")
            if compare_key:
                cur = list(st.session_state.get(f"{compare_key}__sel", []))
                st.button("Compare" if ident not in cur else "In comparison", icon=":material/compare_arrows:",
                          key=f"nav_cmp_{key}_{ident}", disabled=ident in cur, on_click=add_compare,
                          args=(compare_key, ident), width="content")
        elif kind == "match":
            state = {f"rp_match_{source}": ident}
            if match_view:
                state[f"rp_view_{source}"] = match_view
            st.button("Open match", icon=":material/scoreboard:", key=f"nav_open_{key}_{ident}", on_click=go,
                      args=("match", state), width="content")
        elif kind == "team":
            st.button("Open team", icon=":material/groups:", key=f"nav_open_{key}_{ident}", on_click=go,
                      args=("team", {f"tm_team_{source}": ident}), width="content")

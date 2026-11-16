"""Click-through between the reports, with a way back.

A click on a player or match in a chart (plotly selection event) or a table row becomes a small action bar: open
that player's or match's report, or compare. Going somewhere pushes the current page and its report choices onto a
back stack; "Back" restores them exactly.

Page switches happen in `run_pending()`, called by main.py before anything is drawn: a button callback only records
where to go. Calling st.switch_page in the middle of a page that has already drawn widgets made an error flash
briefly on the next page (Ben, 16 Nov).
"""
from __future__ import annotations

import streamlit as st

PAGES = {"match": "views/report.py", "player": "views/player.py", "team": "views/team.py"}
PREFIX = {"views/report.py": "rp_", "views/player.py": "pl_", "views/team.py": "tm_"}
STACK, PENDING, CURRENT = "nav__stack", "nav__goto", "nav__here"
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
    st.session_state[PENDING] = PAGES[page_key]


def back() -> None:
    stack = st.session_state.get(STACK) or []
    if not stack:
        return
    last = stack.pop()
    for k, v in last["state"].items():
        st.session_state[k] = v
    st.session_state[PENDING] = last["page"]


def run_pending() -> None:
    target = st.session_state.pop(PENDING, None)
    if target:
        st.switch_page(target)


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


def action_bar(kind: str, ident: int, label: str, source: str, *, compare_key: str | None = None,
               match_view: str | None = None, key: str = "") -> None:
    """Buttons for a clicked player/match/team: open its report; for players also add to the comparison."""
    cols = st.columns([3, 2, 2, 3]) if compare_key else st.columns([3, 2, 5])
    cols[0].markdown(f"**{label}**")
    if kind == "player":
        cols[1].button("Open report", icon=":material/person:", key=f"nav_open_{key}_{ident}", on_click=go,
                       args=("player", {f"pl_player_{source}": ident}))
        if compare_key:
            cur = list(st.session_state.get(f"{compare_key}__sel", []))
            cols[2].button("Compare", icon=":material/compare_arrows:", key=f"nav_cmp_{key}_{ident}",
                           disabled=ident in cur, on_click=add_compare, args=(compare_key, ident))
    elif kind == "match":
        state = {f"rp_match_{source}": ident}
        if match_view:
            state[f"rp_view_{source}"] = match_view
        cols[1].button("Open match", icon=":material/scoreboard:", key=f"nav_open_{key}_{ident}", on_click=go,
                       args=("match", state))
    elif kind == "team":
        cols[1].button("Open team", icon=":material/groups:", key=f"nav_open_{key}_{ident}", on_click=go,
                       args=("team", {f"tm_team_{source}": ident}))

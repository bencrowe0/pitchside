"""The match report's Playback section: play any half of the report's match on a pitch, at any speed, with the whole
match on a strip to jump around (Ben, 17 Nov: playback belongs in the match report rather than on its own page).

The player (`pitchside/player`) runs in the browser and is fed 30 s chunks of the half (`football/window.py`): the
chunk holding the playhead and one either side. Python reruns only the fragment below when the player asks for new
chunks, stops (to update the URL and the takeaways) or a player is clicked.

The URL holds the match and the frame (`?match=&frame=`), so the browser's back button and bookmarks return to a
moment; a bookmark with a frame opens the match report on this section (`bookmarked`). Other pages open a frame
with `nav.play(source, match_id, frame)`, and an event with `nav.play(source, match_id, event=id)` (the charts' "Play
this moment"): a lead-in before the action, a stop where it ends, its arrow drawn, and `&event=` in the URL.
"""
from __future__ import annotations

import re

import streamlit as st

from pitchside import style
from pitchside.app import nav
from pitchside.app import report_ui as UI
from pitchside.app.widgets import init
from pitchside.core.sources import Capability
from pitchside.football import report as R
from pitchside.football import takeaways as TK
from pitchside.football import window as W
from pitchside.player import DEFAULT_OPTS, clean_opts, pitch_player

SECTION = "Playback"
URL_FRAME = "nav__url_frame"
HALVES = {1: "1st half", 2: "2nd half", 3: "Extra time, 1st", 4: "Extra time, 2nd"}


def keys(name: str) -> dict:
    """Session keys for source `name`. `rp_pb_` keys are the match report's (saved with its choices and restored by
    Back); `nav__` ones are one-run requests, never saved (prefs skips them)."""
    k = {x: f"rp_pb_{x}_{name}" for x in ("half", "frame", "token", "time", "loaded", "seen", "lead", "stop", "skip",
                                          "flip", "types")}
    k.update(match=f"rp_match_{name}", goto=f"nav__goto_{name}", clicked=f"nav__pb_clicked_{name}",
             gotoseen=f"nav__pb_gotoseen_{name}", seekstop=f"nav__pb_seekstop_{name}",
             seekmark=f"nav__pb_seekmark_{name}", seekevent=f"nav__pb_seekevent_{name}",
             player=f"ch_player_{name}")
    return k


def bookmarked(db, mid: int) -> bool:
    """A frame in the URL that the page didn't write (a bookmark, back/forward) for a half of this match: the report
    opens on Playback for it."""
    raw = st.query_params.get("frame")
    return (raw is not None and raw.isdigit() and int(raw) != st.session_state.get(URL_FRAME)
            and W.half_of(db, mid, int(raw)) is not None)


def leave() -> None:
    """Another section is showing: take the moment out of the URL, so a bookmark of that section opens that section."""
    for k in ("frame", "event"):
        if k in st.query_params:
            del st.query_params[k]


def lead_in(db, mid: int, frame: int, lead_s: float) -> int:
    """`lead_s` seconds before `frame`, not before its half starts."""
    h = W.half_of(db, mid, frame)
    return frame if h is None else max(h.first, int(frame - lead_s * h.fps))


def resolve(db, mid: int, goto, lead_s: float, stop_on: bool):
    """A moment asked for, as (frame, stop, marker, event moment): an exact frame (int); a jump the player asked
    for in another half ({frame, stop, marker}); an event ({event: id}: a lead-in before its start, a stop at its
    end, its arrow); a moment at a frame ({at: frame}: a goal with no event). Strings ("bad", "outside", "no event")
    are passed through for the page to explain; None when nothing was asked."""
    if isinstance(goto, int) or goto is None or isinstance(goto, str):
        return goto, None, None, None
    if "event" in goto:
        em = W.event_moment(db, mid, str(goto["event"]))
        if em is None:
            return "no event", None, None, None
        return lead_in(db, mid, em["start"], lead_s), em["end"] if stop_on else None, None, em
    if "at" in goto and isinstance(goto["at"], int):
        f = goto["at"]
        return lead_in(db, mid, f, lead_s), f if stop_on else None, None, None
    frame = goto.get("frame")
    return (frame if isinstance(frame, int) else None,
            *(goto.get(k) if isinstance(goto.get(k), int) else None for k in ("stop", "marker")), None)


def _event_arrow(em: dict | None) -> dict | None:
    """The player's one-off arrow for an event moment: {s (the action's start: its lead-in counts from here), f
    (solid from), f1 (drawn until), a, team}."""
    return None if not em else {"s": em["start"], **{k: em[k] for k in ("f", "f1", "a", "team")}}


def _parse_time(text: str) -> int | None:
    m = re.fullmatch(r"\s*(\d{1,3})(?::(\d{1,2}))?\s*", text or "")
    if not m or (m.group(2) and int(m.group(2)) > 59):
        return None
    return int(m.group(1)) * 60 + int(m.group(2) or 0)


def render(name: str, db, src, mid: int) -> None:
    """The Playback section for match `mid` of source `name`."""
    K = keys(name)
    if Capability.TRACKING not in src.capabilities:
        st.info("This source has no tracking data, so there's nothing to play.")
        return

    def seek(frame: int, stop: int | None = None, marker: int | None = None, event: dict | None = None) -> None:
        """Move the player to `frame` (paused): a new token, which the player obeys once. `stop`, `marker` and
        `event` come with a jump to an event: the frame to stop on, a strip marker's frame (its arrow is drawn), or
        an event moment from a chart (`window.event_moment`, its arrow drawn)."""
        st.session_state[K["frame"]] = int(frame)
        st.session_state[K["token"]] = st.session_state.get(K["token"], 0) + 1
        st.session_state[K["seekstop"]], st.session_state[K["seekmark"]] = stop, marker
        st.session_state[K["seekevent"]] = event

    def go_to_time() -> None:
        """Callback of the "Go to" box: the half holding that match time, at that second."""
        secs = _parse_time(st.session_state.get(K["time"], ""))
        if secs is None:
            st.session_state[K["goto"]] = "bad"
            return
        for h_ in W.halves(db, mid).values():
            if h_.clock0 <= secs <= h_.clock0 + (h_.last - h_.first) / h_.fps:
                st.session_state[K["half"]] = h_.period
                st.session_state[K["goto"]] = h_.first + int(round((secs - h_.clock0) * h_.fps))
                return
        st.session_state[K["goto"]] = "outside"

    # -- which half and frame ---------------------------------------------------------------------------------------
    # A URL frame the page didn't write (back/forward, a bookmark) wins; then a moment asked for (another page, the
    # Go to box, the player's jump to the other half); then a new match or half starts at its first frame.
    halves = W.halves(db, mid)
    goto, stop, marker, event = resolve(db, mid, st.session_state.pop(K["goto"], None),
                                        st.session_state.get(K["lead"], DEFAULT_OPTS["lead"]),
                                        st.session_state.get(K["stop"], DEFAULT_OPTS["stop"]))
    if bookmarked(db, mid):
        # used once, then it's the page's own URL (17 Nov: unrecorded, a fresh load's URL frame won again on the next
        # full run and undid a jump to the other half). A bookmarked event brings its arrow back, with no stop.
        goto, stop, marker = int(st.query_params["frame"]), None, None
        st.session_state[URL_FRAME] = goto
        eid = st.query_params.get("event")
        event = W.event_moment(db, mid, eid) if eid else None
    if isinstance(goto, int) and (hg := W.half_of(db, mid, goto)):
        st.session_state[K["half"]] = hg.period
    c1, c2 = st.columns([3, 1.4])
    with c1:
        period = st.segmented_control("Half", list(halves), format_func=HALVES.get,
                                      key=init(K["half"], min(halves), list(halves))) or min(halves)
    with c2:
        st.text_input("Go to (match time)", key=K["time"], placeholder="63:20", on_change=go_to_time)
    if goto == "bad":
        st.warning("Go to takes a match time such as 63:20 or 63.")
    elif goto == "outside":
        st.warning("That time isn't inside a half of this match.")
    elif goto == "no event":
        st.warning("That event isn't in this match's data, so there's no moment to play.")
    h = halves[int(period)]
    if isinstance(goto, int) and h.first <= goto <= h.last:
        inside = lambda v: v if v is not None and h.first <= v <= h.last else None   # noqa: E731
        seek(goto, inside(stop), inside(marker), event if event and event["period"] == h.period else None)
    elif (st.session_state.get(K["loaded"]) != [mid, h.period]
          or not h.first <= st.session_state.get(K["frame"], -1) <= h.last):
        seek(h.first)
    st.session_state[K["loaded"]] = [mid, h.period]
    m = R.info(db, mid)

    def opts() -> dict:
        return clean_opts({k: st.session_state.get(K[k], DEFAULT_OPTS[k]) for k in DEFAULT_OPTS})

    @st.fragment
    def player_card() -> None:
        """The player, the moment's facts and takeaways, and the bar for a clicked player. Reruns on its own."""
        nav.leave_fragment()
        heard = st.session_state.get(K["player"]) or {}
        get = (lambda k: heard.get(k)) if isinstance(heard, dict) else (lambda k: getattr(heard, k, None))
        token = st.session_state.get(K["token"], 0)
        # the frame the player stopped on (each new report once: an old one mustn't undo a later seek)
        fr = get("frame")
        if isinstance(fr, int) and fr != st.session_state.get(K["seen"]):
            st.session_state[K["seen"]] = fr
            if h.first <= fr <= h.last:
                st.session_state[K["frame"]] = fr
        o = get("opts")
        if isinstance(o, dict):
            o = clean_opts(o)
            for k in DEFAULT_OPTS:
                st.session_state[K[k]] = o[k]
        gt = get("goto")
        if isinstance(gt, dict) and gt.get("n") is not None and gt.get("n") != st.session_state.get(K["gotoseen"]):
            # a click on the other half of the match strip, or a jump to an event there: the half is chosen outside
            # this fragment, so hand it to a full run
            st.session_state[K["gotoseen"]] = gt.get("n")
            if isinstance(gt.get("frame"), int) and W.half_of(db, mid, gt["frame"]):
                st.session_state[K["goto"]] = {k: gt.get(k) for k in ("frame", "stop", "marker")}
                st.rerun()
        chunk = get("chunk")
        around = st.session_state[K["frame"]]
        if isinstance(chunk, dict) and chunk.get("token") == token and isinstance(chunk.get("k"), int) \
                and 0 <= chunk["k"] < h.n_chunks:
            around = h.chunk_range(chunk["k"])[0]
        frame = st.session_state[K["frame"]]
        if st.query_params.get("frame") != str(frame):
            st.session_state[URL_FRAME] = frame
            st.query_params["frame"] = str(frame)
        ev = st.session_state.get(K["seekevent"])
        if ev and st.query_params.get("event") != ev["event_id"]:
            st.query_params["event"] = ev["event_id"]
        elif not ev and "event" in st.query_params:
            del st.query_params["event"]

        f = W.moment(db, mid, frame)
        goals = R.goals(db, mid)
        before = goals[goals.frame <= frame]
        hs, as_ = int((before.team_id == m.home_id).sum()), int((before.team_id == m.away_id).sum())
        phase = f.get("phase_out")
        moment = [f"Moment: {ev['label']}"] if ev and ev["start"] - 60 * h.fps <= frame <= ev["f1"] else []
        UI.hero(f"{m.home} {hs}-{as_} {m.away}",
                [m.date.strftime("%d %b %Y"), f"{HALVES[h.period]}, {f['clock']}"] + moment
                + ([f"Defending: {phase.replace('_', ' ')}"] if phase else []))
        with UI.card():
            payload = W.payload(db, mid, h.period, around, version=src.cache.fp,
                                seek={"frame": int(frame), "token": int(token),
                                      "stop": st.session_state.get(K["seekstop"]),
                                      "marker": st.session_state.get(K["seekmark"]),
                                      "event": _event_arrow(st.session_state.get(K["seekevent"]))}, opts=opts(),
                                style=style.player_style())
            out = pitch_player(payload, key=K["player"])
            if out.get("clicked") is not None:
                st.session_state[K["clicked"]] = int(out["clicked"])
            pid = st.session_state.get(K["clicked"])
            if pid is not None:
                names = {p["id"]: p for p in payload["players"]}
                if pid in names:
                    p = names[pid]
                    team = m.home if p["team"] == 0 else m.away
                    nav.action_bar("player", pid, f"{'#' + str(p['number']) + ' ' if p['number'] else ''}"
                                   f"{p['name']} ({team})", name, compare_key=f"pl_compare_{name}", focus_match=mid,
                                   key="pb")
            UI.bullets(TK.moment(f))
            st.caption("Positions are SkillCorner's broadcast tracking, smoothed. Hollow dots are players out of the "
                       "camera's view, placed by SkillCorner's estimate; a hollow ball is one the camera didn't see. "
                       "The strip under the pitch is the whole match (the other half dimmed: click it to go there): "
                       "team colours show who had the ball, grey stretches have no tracking, ticks mark key events "
                       "(click one to jump to it). Takeaways describe the frame shown when playback stopped.")

    player_card()

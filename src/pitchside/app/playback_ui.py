"""The match report's Playback section: play any half of the report's match on a pitch, at any speed, with the whole
match on a strip to jump around (Ben, 17 Nov: playback belongs in the match report rather than on its own page).

The player (`pitchside/player`) runs in the browser and is fed 30 s chunks of the half (`football/window.py`): the
chunk holding the playhead and one either side. Python reruns only the fragment below when the player asks for new
chunks, stops (to update the URL and the takeaways) or a player is clicked.

The URL holds the match and the frame (`?match=&frame=`), so the browser's back button and bookmarks return to a
moment; a bookmark with a frame opens the match report on this section (`bookmarked`). Other pages open a frame
with `nav.play(source, match_id, frame)`, and an event with `nav.play(source, match_id, event=id)` (the charts' "Play
this moment"): a lead-in before the action, a stop where it ends, its arrow drawn, and `&event=` in the URL.

Under the player, the event finder (PLAN.md phase 2, ways in, step 2) lists the match's events (`window.event_index`)
by type, team, player and half. Picking a row plays that event like "Play this moment". With any filter set, the
list is also a playlist: its events go on the strip as "Finder list" markers, and previous/next (and `[` `]`) step
through the list alone while its chip is ticked.

Saved moments (PLAN.md phase 4): ☆ (or S) in the player saves the frame with the player's whole options and the clicked
player (`app/saved.py`). They show on the strip as "Saved moments" stars, are listed under the player and on Home,
and reopen exactly as saved (`reopen`); `&moment=<id>` in the URL makes one a bookmark.
"""
from __future__ import annotations

import json
import re

import pandas as pd
import streamlit as st

from pitchside import style
from pitchside.app import nav, prefs, saved
from pitchside.app import report_ui as UI
from pitchside.app.widgets import init, pick_many
from pitchside.core.sources import Capability
from pitchside.football import pose as PO
from pitchside.football import report as R
from pitchside.football import takeaways as TK
from pitchside.football import window as W
from pitchside.player import DEFAULT_OPTS, DESELECTED, clean_opts, pitch_player

SECTION = "Playback"
URL_FRAME = "nav__url_frame"
HALVES = {1: "1st half", 2: "2nd half", 3: "Extra time, 1st", 4: "Extra time, 2nd"}


def keys(name: str) -> dict:
    """Session keys for source `name`. `rp_pb_` keys are the match report's (saved with its choices and restored by
    Back); `nav__` ones are one-run requests, never saved (prefs skips them)."""
    # every player option (DEFAULT_OPTS: lead-in, marker types, layers...) is kept under its own name
    k = {x: f"rp_pb_{x}_{name}" for x in ("half", "frame", "token", "time", "loaded", "seen", *DEFAULT_OPTS)}
    k.update(match=f"rp_match_{name}", goto=f"nav__goto_{name}", clicked=f"nav__pb_clicked_{name}",
             gotoseen=f"nav__pb_gotoseen_{name}", seekstop=f"nav__pb_seekstop_{name}",
             seekmark=f"nav__pb_seekmark_{name}", seekevent=f"nav__pb_seekevent_{name}",
             player=f"ch_player_{name}", picked=f"nav__pb_picked_{name}", table=f"ch_pb_finder_{name}",
             posedef=f"nav__pb_posedef_{name}", saveseen=f"nav__pb_saveseen_{name}",
             moment=f"nav__pb_moment_{name}", momentseen=f"nav__pb_momentseen_{name}")
    # the finder's filters: pick_many keys (their choice is saved with the report's other choices)
    k.update({f"f{x}": f"rp_pb_find_{x}_{name}" for x in ("type", "team", "player", "half")})
    return k


def bookmarked(db, mid: int) -> bool:
    """A frame in the URL that the page didn't write (a bookmark, back/forward) for a half of this match: the report
    opens on Playback for it."""
    raw = st.query_params.get("frame")
    return (raw is not None and raw.isdigit() and int(raw) != st.session_state.get(URL_FRAME)
            and W.half_of(db, mid, int(raw)) is not None)


def leave() -> None:
    """Another section is showing: take the moment out of the URL, so a bookmark of that section opens that section."""
    for k in ("frame", "event", "moment"):
        if k in st.query_params:
            del st.query_params[k]


def moment_state(name: str, it: dict) -> dict:
    """The session state that shows saved moment `it` as it was saved: every player option, the clicked player, and
    which moment it is (for the URL)."""
    K = keys(name)
    o = clean_opts(it.get("opts"))
    return {**{K[k]: o[k] for k in DEFAULT_OPTS}, K["clicked"]: it.get("selected"), K["moment"]: it["id"]}


def reopen(name: str, it: dict) -> None:
    """Button callback: open saved moment `it` in the match report's Playback, exactly at its frame, with its options
    and clicked player."""
    nav.play(name, int(it["match"]), int(it["frame"]), also=moment_state(name, it))


def saved_markers(name: str, mid: int, db) -> list[dict]:
    """This match's saved moments as strip markers (type "saved", drawn as stars; `team` is unused)."""
    out = []
    for it in saved.moments(name, mid):
        h = W.half_of(db, mid, int(it["frame"]))
        if h is not None:
            out.append({"f": int(it["frame"]), "t": "saved", "team": 0, "label": it.get("note") or it.get("title", ""),
                        "a": None, "f1": int(it["frame"]), "p": int(h.period)})
    return sorted(out, key=lambda x: x["f"])


def _note_changed(ident: str, key: str) -> None:
    saved.update_moment(ident, note=st.session_state.get(key, ""))


def moment_list(name: str, items: list[dict], known: dict, where: str) -> None:
    """Saved moments as rows: title (match and clock), an editable note, Open (Playback exactly as saved) and Delete.
    `known`: match id -> label for the matches the source still has; a moment of any other match can only be
    deleted. Widget keys start `ch_`/`btn_`, so the report's saved choices never copy them back."""
    if not items:
        st.caption("No saved moments yet: press ☆ under the pitch (or S) to save the frame shown, with its layers, "
                   "options and clicked player.")
        return
    for it in items:
        c1, c2, c3, c4 = st.columns([3.2, 4, 1.1, 1.1], vertical_alignment="center")
        ok = int(it.get("match", -1)) in known
        layers = ", ".join(it.get("opts", {}).get("layers", [])) or "no layers"
        c1.markdown(f"**{it.get('title', '')}**  \n<span style='opacity:.7'>{layers}</span>"
                    + ("" if ok else "  \n⚠ match not in this source"), unsafe_allow_html=True)
        nk = f"ch_mnote_{where}_{it['id']}"
        if nk not in st.session_state:
            st.session_state[nk] = it.get("note", "")
        c2.text_input("Note", key=nk, label_visibility="collapsed", placeholder="Add a note",
                      on_change=_note_changed, args=(it["id"], nk), disabled=not ok)
        c3.button("Open", key=f"btn_mopen_{where}_{it['id']}", on_click=reopen, args=(name, it), disabled=not ok,
                  icon=":material/play_circle:", width="stretch")
        c4.button("Delete", key=f"btn_mdel_{where}_{it['id']}", on_click=saved.remove_moment, args=(it["id"],),
                  icon=":material/delete:", width="stretch")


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
        # a row picked in the finder names its list marker too, so next/previous carry on from it
        return (lead_in(db, mid, em["start"], lead_s), em["end"] if stop_on else None,
                em["f"] if goto.get("marker") else None, em)
    if "at" in goto and isinstance(goto["at"], int):
        f = goto["at"]
        return lead_in(db, mid, f, lead_s), f if stop_on else None, None, None
    frame = goto.get("frame")
    return (frame if isinstance(frame, int) else None,
            *(goto.get(k) if isinstance(goto.get(k), int) else None for k in ("stop", "marker")), None)


def _event_arrow(em: dict | None) -> dict | None:
    """The player's one-off arrow for an event moment: {s (the action's start: its lead-in counts from here), f
    (solid from), f1 (drawn until), a, c (the carry leg before it, or None), team, label (the scoreboard shows it)}."""
    return None if not em else {"s": em["start"], **{k: em.get(k) for k in ("f", "f1", "a", "c", "team", "label")}}


def _parse_time(text: str) -> int | None:
    m = re.fullmatch(r"\s*(\d{1,3})(?::(\d{1,2}))?\s*", text or "")
    if not m or (m.group(2) and int(m.group(2)) > 59):
        return None
    return int(m.group(1)) * 60 + int(m.group(2) or 0)


# -- the event finder ---------------------------------------------------------------------------------------------------
SHORT_HALF = {1: "1st", 2: "2nd", 3: "ET 1st", 4: "ET 2nd"}
XT_COLUMN = {"xThreat": st.column_config.TextColumn("xThreat", help="SkillCorner's xThreat of the pass's target")}


def xthreat_text(values: pd.Series) -> list[str]:
    """xThreat as text, blank where there's none (only passes have it): as numbers, Streamlit showed "None"."""
    return [f"{x:.3f}" if pd.notna(x) else "" for x in values]


def finder_state(K: dict, idx: pd.DataFrame) -> tuple[dict, dict]:
    """The finder's filters (as `window.filter_index` takes them) and the options each offers. Options follow the
    other filters (house rule): players follow team and half, types follow team, player and half. A choice that no
    longer fits is dropped here, as `pick_many` drops it, so the list and the widgets agree on this run."""
    get = lambda k: list(st.session_state.get(f"{K[k]}__sel", []))   # noqa: E731
    ch = {"types": get("ftype"), "teams": get("fteam"), "players": get("fplayer"), "periods": get("fhalf")}
    opts = {"teams": list(dict.fromkeys(idx.team_name)), "periods": sorted(int(p) for p in idx.period.unique())}
    ch["teams"] = [t for t in ch["teams"] if t in opts["teams"]]
    ch["periods"] = [p for p in ch["periods"] if p in opts["periods"]]
    who = W.filter_index(idx, teams=ch["teams"], periods=ch["periods"]).dropna(subset=["player_id"])
    who = who.drop_duplicates("player_id").sort_values(["team", "player"])
    opts["players"] = {int(r.player_id): r.player for r in who.itertuples()}
    ch["players"] = [x for x in ch["players"] if x in opts["players"]]
    opts["types"] = W.finder_types(W.filter_index(idx, teams=ch["teams"], players=ch["players"], periods=ch["periods"]))
    ch["types"] = [t for t in ch["types"] if t in opts["types"]]
    return ch, opts


def _table_key(K: dict, ch: dict) -> str:
    """The results table's key changes with the filters, so a new list starts with nothing picked."""
    return f"{K['table']}_{abs(hash(json.dumps(ch, sort_keys=True, default=str))) % 10**8}"


def _rows(sel) -> list:
    try:
        return list(sel["selection"]["rows"])
    except (KeyError, TypeError):
        return []


def picked(K: dict, sub: pd.DataFrame, ch: dict) -> str | None:
    """The event id of a row newly picked in the finder's table, else None. Each pick is acted on once: the table
    keeps its selection across reruns, and the playhead may have moved on since."""
    rows = _rows(st.session_state.get(_table_key(K, ch)))
    eid = str(sub.event_id.iloc[rows[0]]) if rows and 0 <= rows[0] < len(sub) else None
    if eid == st.session_state.get(K["picked"]):
        return None
    st.session_state[K["picked"]] = eid
    return eid


def finder(K: dict, idx: pd.DataFrame, ch: dict, opts: dict, sub: pd.DataFrame) -> None:
    """The finder's card: filters, what the list holds, and the results table (a picked row plays)."""
    UI.heading("Event finder", "Every event in this match: pick a row to play it. Any filter makes the list a "
                               "playlist on the strip")
    with UI.card():
        if idx.empty:
            st.info("This source has no events to find.")
            return
        c = st.columns(4)
        with c[0]:
            pick_many("Event", opts["types"], K["ftype"], empty_means_all=True,
                      help="An event matches every type that fits it: a line-breaking pass into the box is a pass, "
                           "a line-breaking pass and a pass into the box")
        with c[1]:
            pick_many("Team", opts["teams"], K["fteam"], empty_means_all=True)
        with c[2]:
            pick_many("Player", list(opts["players"]), K["fplayer"], format_func=opts["players"].get,
                      empty_means_all=True)
        with c[3]:
            pick_many("Half", opts["periods"], K["fhalf"], format_func=HALVES.get, empty_means_all=True)
        n = len(sub)
        if any(ch.values()) and n:
            cut = f" (the first {W.PLAYLIST_MAX:,} are on it)" if n > W.PLAYLIST_MAX else ""
            st.caption(f"**{n:,}** of {len(idx):,} events. They're the playlist on the strip{cut}: accent dots, "
                       f"and ⏮ ⏭ or [ ] step through them alone while the Finder list chip is ticked.")
        else:
            st.caption(f"**{n:,}** of {len(idx):,} events. Set a filter to make the list a playlist on the strip.")
        if not n:
            st.info("No events match these filters.")
            return
        df = pd.DataFrame({"Time": sub.clock, "Half": sub.period.map(SHORT_HALF), "Team": sub.team_name,
                           "Player": sub.player, "Event": sub.what, "Detail": sub.detail,
                           "xThreat": xthreat_text(sub.xthreat)})
        st.dataframe(df, key=_table_key(K, ch), on_select="rerun", selection_mode="single-row", hide_index=True,
                     height=320, width="stretch", column_config=XT_COLUMN)
        st.caption("Event types and outcomes are SkillCorner's dynamic events; entries use the match report's "
                   "definitions. Passing options (passes not made) are left out.")


# -- his moments in this match: the match report's player focus (PLAN.md phase 2, ways in, step 3) ----------------------
# how the card counts each kind (window.MOMENT_KINDS): one, then several
KIND_WORDS = {"goal": ("goal", "goals"), "shot": ("shot", "shots"),
              "into the box": ("entry into the box", "entries into the box"),
              "run in behind": ("run in behind", "runs in behind"),
              "line-breaking pass": ("line-breaking pass", "line-breaking passes"),
              "into the final third": ("entry into the final third", "entries into the final third"),
              "regain": ("regain", "regains")}


def moment_counts(kinds: pd.Series) -> str:
    """'1 goal; 2 entries into the box; 5 regains', in MOMENT_KINDS order."""
    n = kinds.value_counts()
    return "; ".join(f"{n[k]} {KIND_WORDS[k][int(n[k] != 1)]}" for k, _ in W.MOMENT_KINDS if k in n)


def his_list_state(name: str, player_id: int, types) -> dict:
    """The finder's filters set to one player and `types` (team and half cleared), as session state for `nav.play`'s
    `also`: the finder then lists exactly his moments, and its playlist is his. Each choice's version is bumped, so
    the tick-box lists redraw with it (widgets.pick_many)."""
    K = keys(name)
    out = {}
    for k, v in (("fplayer", [int(player_id)]), ("ftype", list(types)), ("fteam", []), ("fhalf", [])):
        out[f"{K[k]}__sel"] = v
        out[f"{K[k]}__v"] = st.session_state.get(f"{K[k]}__v", 0) + 1
    return out


def moments(name: str, db, src, mid: int, pid: int, who: str) -> None:
    """The card "His moments in this match": his shots, line-breaking passes, entries, runs in behind and regains
    (`window.player_moments`), the best `MOMENTS_TOP` by default, in time order. A picked row offers "Play this
    moment"; "All in Playback" opens Playback with the finder set to him, so the strip's playlist is his whole list."""
    if Capability.TRACKING not in src.capabilities:
        return                                   # nothing to play: Playback needs tracking
    mo = W.player_moments(W.event_index(db, mid), pid)
    UI.heading("His moments in this match", "pick a row, then Play this moment")
    with UI.card():
        if mo.empty:
            st.caption(f"No shots, line-breaking passes, entries into the final third or box, runs in behind or "
                       f"regains by {who} in this match.")
            return
        st.caption(f"**{len(mo)}** key moments: {moment_counts(mo.kind)}.")
        show_opts = [f"Top {W.MOMENTS_TOP}", "All"]
        c1, c2 = st.columns([3, 2])
        with c1:
            show = (st.segmented_control("Show", show_opts, key=init(f"rp_pfm_show_{name}", show_opts[0], show_opts),
                                         label_visibility="collapsed") or show_opts[0]) \
                if len(mo) > W.MOMENTS_TOP else "All"
        with c2:
            types = [t for t in W.MOMENT_TYPES if any(t in ts for ts in mo.types)]
            first = mo.sort_values(["f", "start"], kind="stable").event_id.iloc[0]
            st.button(f"All {len(mo)} in Playback", icon=":material/playlist_play:", key=f"btn_pfm_all_{mid}_{pid}",
                      on_click=nav.play, args=(name, mid),
                      kwargs={"event": first, "listed": True, "also": his_list_state(name, pid, types)},
                      help="Opens Playback on his first moment, with the event finder set to him: ⏮ ⏭ (or [ ]) step "
                           "through his moments.", width="stretch")
        rows = W.top_moments(mo) if show != "All" else mo
        df = pd.DataFrame({"Time": rows.clock, "Half": rows.period.map(SHORT_HALF), "Moment": rows.kind,
                           "Event": rows.what, "Detail": rows.detail, "xThreat": xthreat_text(rows.xthreat)})
        ev = st.dataframe(df, key=f"ch_pfm_{mid}_{pid}_{show}", on_select="rerun", selection_mode="single-row",
                          hide_index=True, width="stretch", height=min(35 * len(df) + 38, 460),
                          column_config=XT_COLUMN)
        sel = ev.selection.rows if ev else []
        if sel and 0 <= sel[0] < len(rows):
            r = rows.iloc[sel[0]]
            nav.action_bar("moment", 0, r.label, name, moment=("event", int(mid), str(r.event_id)), key="pfm")
        top = (f"Top {W.MOMENTS_TOP} picks goals first, then shots, entries into the box, runs in behind, "
               "line-breaking passes, entries into the final third and regains, passes by xThreat within a kind; "
               "shown in time order. " if len(mo) > W.MOMENTS_TOP else "")
        st.caption(f"{top}An event that fits several kinds is listed under the first of goal, shot, into the box, run "
                   "in behind, line-breaking pass, into the final third, regain. Entries use the match report's "
                   "definitions; regains are possessions he started by winning the ball.")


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

    # -- the finder's list, and a row picked in it (played like "Play this moment") -------------------------------------
    idx = W.event_index(db, mid)
    ch, fopts = finder_state(K, idx)
    sub = W.filter_index(idx, **ch)
    plist = W.playlist(sub) if any(ch.values()) else []
    pk = picked(K, sub, ch)
    if pk is not None:
        st.session_state[K["goto"]] = {"event": pk, "marker": bool(plist)}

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
        mo = saved.moment(st.query_params.get("moment", "")) if st.query_params.get("moment") else None
        if mo and mo.get("match") == int(mid) and st.session_state.get(K["momentseen"]) != mo["id"]:
            st.session_state.update(moment_state(name, mo))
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
            # saved now: main.py saves only on full runs, and a reload before the next one lost the change (17 Nov)
            prefs.save()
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
        # a reopened saved moment names itself in the URL until the playhead leaves its frame
        mo_id = st.session_state.get(K["moment"])
        if mo_id:
            it = saved.moment(mo_id)
            if it and int(it["frame"]) == int(frame):
                st.session_state[K["momentseen"]] = mo_id
                if st.query_params.get("moment") != mo_id:
                    st.query_params["moment"] = mo_id
            else:
                st.session_state[K["moment"]] = None
                if "moment" in st.query_params:
                    del st.query_params["moment"]
        elif "moment" in st.query_params and st.query_params.get("moment") != st.session_state.get(K["momentseen"]):
            del st.query_params["moment"]
        ev = st.session_state.get(K["seekevent"])
        if ev and st.query_params.get("event") != ev["event_id"]:
            st.query_params["event"] = ev["event_id"]
        elif not ev and "event" in st.query_params:
            del st.query_params["event"]

        f = W.moment(db, mid, frame)
        # the final score and the date (Ben, 18 Nov): the clock, score at the moment, phase and event are on the
        # pitch's scoreboard, on by default
        UI.hero(f"{m.home} {m.home_score}-{m.away_score} {m.away}", [m.date.strftime("%d %b %Y")])
        with UI.card():
            pose_pid = st.session_state.get(K["clicked"])
            if pose_pid is None and int(mid) in PO.pose_matches(db):
                # before any click, the player nearest the ball when this half opened (kept for the half, so the
                # panel doesn't change player each time a new chunk loads)
                pd_ = st.session_state.get(K["posedef"])
                if not pd_ or pd_[0] != [int(mid), int(h.period)]:
                    pd_ = [[int(mid), int(h.period)], PO.default_player(db, mid, frame)]
                    st.session_state[K["posedef"]] = pd_
                pose_pid = pd_[1]
            payload = W.payload(db, mid, h.period, around, version=src.cache.fp,
                                seek={"frame": int(frame), "token": int(token),
                                      "stop": st.session_state.get(K["seekstop"]),
                                      "marker": st.session_state.get(K["seekmark"]),
                                      "event": _event_arrow(st.session_state.get(K["seekevent"]))}, opts=opts(),
                                style=style.player_style(), extra_markers=plist + saved_markers(name, mid, db),
                                pose_player=pose_pid, pose_auto=st.session_state.get(K["clicked"]) is None,
                                selected=st.session_state.get(K["clicked"]))
            out = pitch_player(payload, key=K["player"])
            if out.get("clicked") is not None:
                # a click on his dot selects him; a second click (-1) deselects him everywhere (Ben, 18 Nov): the bar,
                # the body pose panel (back to the player nearest the ball), vision and the following camera
                c = int(out["clicked"])
                st.session_state[K["clicked"]] = None if c == DESELECTED else c
                new_pose = st.session_state[K["clicked"]]
                # the payload above was built before the click arrived: send the right body pose now (one fragment
                # rerun; after a deselect, the player nearest the ball again)
                if int(mid) in PO.pose_matches(db) and (c == DESELECTED or pose_pid != new_pose):
                    st.rerun(scope="fragment")
            sv = out.get("save")
            if isinstance(sv, dict) and isinstance(sv.get("frame"), int) and sv.get("n") != st.session_state.get(
                    K["saveseen"]):
                st.session_state[K["saveseen"]] = sv.get("n")
                hs = W.half_of(db, mid, sv["frame"])
                if hs is not None:
                    it = saved.add_moment(name, mid, hs.period, sv["frame"], opts(), st.session_state.get(K["clicked"]),
                                          f"{m.home} v {m.away}, {hs.clock(sv['frame'])}")
                    st.toast(f"Saved: {it['title']}. Add a note under the player; Home lists every saved moment.")
                    st.rerun(scope="fragment")          # the star goes on the strip
            pid = st.session_state.get(K["clicked"])
            if pid is not None:
                names = {p["id"]: p for p in payload["players"]}
                if pid in names:
                    p = names[pid]
                    team = m.home if p["team"] == 0 else m.away
                    who = f"{'#' + str(p['number']) + ' ' if p['number'] else ''}{p['name']}"
                    nav.action_bar("player", pid, f"{who} ({team})", name, compare_key=f"pl_compare_{name}",
                                   focus_match=mid, key="pb")
            o_ = opts()
            drawn = (W.layer_facts(db, mid, frame, o_["bl"], o_["seen_only"])
                     if {"backline", "hull"} & set(o_["layers"]) else None)
            space = (W.space_facts(db, mid, frame, o_["space"], o_["project"], o_["seen_only"], power=o_["soft"])
                     if "space" in o_["layers"] else None)
            UI.bullets(TK.moment(f, drawn, o_["layers"], o_["bl"], space=space))
            st.caption("Positions are SkillCorner's broadcast tracking, smoothed. Hollow dots are players out of the "
                       "camera's view, placed by SkillCorner's estimate; a hollow ball is one the camera didn't see. "
                       "The strip under the pitch is the whole match (the other half dimmed: click it to go there): "
                       "team colours show who had the ball, grey stretches have no tracking, ticks mark key events "
                       "(click one to jump to it). Takeaways describe the frame shown when playback stopped.")
        mine = saved.moments(name, mid)
        with st.expander(f"Saved moments in this match ({len(mine)})", expanded=bool(mine)):
            moment_list(name, mine, {int(mid): ""}, "pb")

    player_card()
    finder(K, idx, ch, fopts, sub)

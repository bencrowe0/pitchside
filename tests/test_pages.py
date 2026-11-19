"""Every section of the three report pages runs on the real data without an exception, and a warm rerun stays quick
(the figure cache and memoised frames: Ben, 16 Nov "improve caching"). Slow: `pytest -m slow`."""
import os
import sys
import time

import pytest

from conftest import ROOT

PAGES = {
    "views/report.py": ("rp_view_cup", ["Overview", "Timeline", "Playback", "In possession", "Shots", "Out of possession", "Formations",
                                        "Player focus"]),
    "views/player.py": ("pl_section_cup", ["Overview", "Position", "Passing and progression", "Chance creation and shots",
                                           "Movement", "Defending", "Physical", "Match by match", "Your charts"]),
    "views/team.py": ("tm_section_cup", ["Overview", "In possession", "Out of possession", "Formations", "Shots", "Squad",
                                         "Matches", "Your charts"]),
}


@pytest.mark.slow
def test_every_report_section_runs(cup, monkeypatch, tmp_path):
    from streamlit.testing.v1 import AppTest

    from pitchside.app import prefs
    monkeypatch.setattr(prefs, "_path", lambda: tmp_path / "pitchside_state.json")   # never touch Ben's choices
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(sys, "argv", ["streamlit", "--config", "pitchside.toml"])
    at = AppTest.from_file(os.path.join(ROOT, "src", "pitchside", "app", "main.py"), default_timeout=600)
    at.run()
    slow = []
    for page, (key, sections) in PAGES.items():
        at.switch_page(page)
        for sec in sections:
            at.session_state[key] = sec
            at.run()
            assert not at.exception, f"{page} {sec}: {[e.value for e in at.exception]}"
            # the faster of two warm reruns: the page's own cost, not a busy machine's (17 Nov: one full-suite run
            # took 307 s instead of ~110 s and four sections measured 2.3-3.9 s; alone they all passed)
            took = []
            for _ in range(2):
                t0 = time.perf_counter()
                at.run()
                took.append(time.perf_counter() - t0)
            if min(took) > 2.0:   # generous: a warm rerun measured 0.1-0.5 s on 16 Nov
                slow.append((page, sec, round(min(took), 2)))
    assert not slow, slow
    # positions from tracking: comparison groups and roles follow the tracking role (Overview has the role scores)
    at.switch_page("views/player.py")
    at.session_state["pl_possrc_cup"] = "Tracking"
    at.session_state["pl_section_cup"] = "Overview"
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    at.session_state["tm_fsplit2_cup"] = "Ball position (height)"
    at.switch_page("views/team.py")
    at.session_state["tm_section_cup"] = "Formations"
    at.run()
    assert not at.exception, [e.value for e in at.exception]


def _app(monkeypatch, tmp_path):
    from streamlit.testing.v1 import AppTest

    from pitchside.app import prefs
    monkeypatch.setattr(prefs, "_path", lambda: tmp_path / "pitchside_state.json")   # never touch Ben's choices
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(sys, "argv", ["streamlit", "--config", "pitchside.toml"])
    at = AppTest.from_file(os.path.join(ROOT, "src", "pitchside", "app", "main.py"), default_timeout=600)
    at.run()
    at.switch_page("views/report.py")
    return at


@pytest.mark.slow
def test_playback_runs_and_opens_a_moment(cup, monkeypatch, tmp_path):
    """The match report's Playback section switches half, opens a moment another page asked for (`nav.play`'s
    `nav__goto_<source>`) and puts its frame in the URL; a bad "go to" time warns instead of failing; leaving the
    section takes the frame out of the URL."""
    from pitchside.football import window as W
    at = _app(monkeypatch, tmp_path)
    at.session_state["rp_view_cup"] = "Playback"
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    mid = at.session_state["rp_match_cup"]
    h2 = W.halves(cup[1], mid)[2]
    at.session_state["rp_pb_half_cup"] = 2
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["rp_pb_frame_cup"] == h2.first
    target = h2.first + 1234
    token = at.session_state["rp_pb_token_cup"]
    at.session_state["nav__goto_cup"] = target
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["rp_pb_frame_cup"] == target and at.session_state["rp_pb_token_cup"] == token + 1
    assert at.query_params["frame"] == str(target) and at.query_params["match"] == str(mid)
    at.session_state["nav__goto_cup"] = "bad"
    at.run()
    assert not at.exception and any("Go to takes" in w.value for w in at.warning)
    at.session_state["rp_view_cup"] = "Overview"
    at.run()
    assert not at.exception and "frame" not in at.query_params


@pytest.mark.slow
def test_a_bookmarked_moment_opens_playback_and_a_jump_beats_it(cup, monkeypatch, tmp_path):
    """A URL with a frame opens the match report on Playback at that frame. Then a jump the player asks for in the other
    half must land and stay (17 Nov: the bookmark's frame, never recorded as used, won again and undid the jump)."""
    from pitchside.football import window as W
    at = _app(monkeypatch, tmp_path)
    at.run()
    mid = at.session_state["rp_match_cup"]
    h1, h2 = W.halves(cup[1], mid)[1], W.halves(cup[1], mid)[2]
    at.query_params["frame"] = str(h1.first + 500)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["rp_view_cup"] == "Playback" and at.session_state["rp_pb_frame_cup"] == h1.first + 500
    at.session_state["nav__goto_cup"] = {"frame": h2.first + 700, "stop": h2.first + 800, "marker": h2.first + 800}
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["rp_pb_half_cup"] == 2 and at.session_state["rp_pb_frame_cup"] == h2.first + 700
    assert at.session_state["nav__pb_seekstop_cup"] == h2.first + 800
    at.run()
    assert at.session_state["rp_pb_frame_cup"] == h2.first + 700 and at.session_state["rp_pb_half_cup"] == 2


@pytest.mark.slow
def test_playing_an_event_from_a_chart(cup, monkeypatch, tmp_path):
    """"Play this moment" (nav.play(event=...)) opens Playback a lead-in before the action, stops where it ends,
    draws its arrow and puts &event= in the URL; a bookmark with that event brings the arrow back; an unknown event
    warns; another section takes the moment out of the URL."""
    from pitchside.football import window as W
    at = _app(monkeypatch, tmp_path)
    at.run()
    mid = at.session_state["rp_match_cup"]
    run = cup[1].df(f"SELECT event_id FROM events WHERE match_id = {mid} AND type = 'off_ball_run' "
                    "AND subtype = 'behind' ORDER BY frame_start LIMIT 1 OFFSET 5").event_id.iloc[0]
    em = W.event_moment(cup[1], mid, run)
    at.session_state["rp_view_cup"] = "Playback"
    at.session_state["rp_pb_lead_cup"] = 10
    at.session_state["nav__goto_cup"] = {"event": run}
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    h = W.halves(cup[1], mid)[em["period"]]
    assert at.session_state["rp_pb_frame_cup"] == max(h.first, em["start"] - 10 * int(h.fps))
    assert at.session_state["nav__pb_seekstop_cup"] == em["end"]
    assert at.session_state["nav__pb_seekevent_cup"]["event_id"] == run
    assert at.query_params["event"] == run
    # a fresh session opening that URL: the arrow comes back with the bookmark
    at2 = _app(monkeypatch, tmp_path)
    at2.query_params["match"], at2.query_params["frame"], at2.query_params["event"] = str(mid), str(em["end"]), run
    at2.run()
    assert not at2.exception, [e.value for e in at2.exception]
    assert at2.session_state["rp_view_cup"] == "Playback" and at2.session_state["rp_pb_frame_cup"] == em["end"]
    assert at2.session_state["nav__pb_seekevent_cup"]["event_id"] == run
    at2.session_state["nav__goto_cup"] = {"event": "no-such-event"}
    at2.run()
    assert any("isn't in this match" in w.value for w in at2.warning)
    at2.session_state["rp_view_cup"] = "Overview"
    at2.run()
    assert "frame" not in at2.query_params and "event" not in at2.query_params


@pytest.mark.slow
def test_the_event_finder_makes_a_playlist_and_a_pick_plays(cup, monkeypatch, tmp_path):
    """The finder under the player: filters cut the list and make it a playlist; a picked row (as `picked` hands it
    on) plays like "Play this moment" and names its list marker, so next/previous carry on from it."""
    from pitchside.football import window as W
    at = _app(monkeypatch, tmp_path)
    at.run()
    mid = at.session_state["rp_match_cup"]
    at.session_state["rp_view_cup"] = "Playback"
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    idx = W.event_index(cup[1], mid)
    assert any(f"of {len(idx):,} events. Set a filter" in c.value for c in at.caption)
    at.session_state["rp_pb_find_type_cup__sel"] = ["run in behind"]
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    runs = W.filter_index(idx, types=["run in behind"])
    assert any(f"**{len(runs):,}** of" in c.value and "playlist on the strip" in c.value for c in at.caption)
    em = W.event_moment(cup[1], mid, runs.event_id.iloc[-1])
    at.session_state["nav__goto_cup"] = {"event": em["event_id"], "marker": True}
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["rp_pb_half_cup"] == em["period"]
    assert at.session_state["nav__pb_seekstop_cup"] == em["end"]
    assert at.session_state["nav__pb_seekmark_cup"] == em["f"]
    assert at.query_params["event"] == em["event_id"]


@pytest.mark.slow
def test_his_moments_open_playback_on_his_playlist(cup, monkeypatch, tmp_path):
    """Player focus, "His moments in this match": the card lists his key moments, and "All in Playback" opens
    Playback on his first one (a lead-in before it, its list marker active) with the finder set to him, so the strip's
    playlist is his whole list."""
    from pitchside.football import window as W
    at = _app(monkeypatch, tmp_path)
    at.run()
    mid = at.session_state["rp_match_cup"]
    at.session_state["rp_view_cup"] = "Player focus"
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    pid = at.session_state[f"rp_player_cup_{mid}"]
    mo = W.player_moments(W.event_index(cup[1], mid), pid)
    assert len(mo), "the first player in the list has no key moments: pick another for this test"
    assert any(f"**{len(mo)}** key moments" in c.value for c in at.caption)
    at.button(key=f"btn_pfm_all_{mid}_{pid}").click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["rp_view_cup"] == "Playback"
    assert at.session_state["rp_pb_find_player_cup__sel"] == [pid]
    first = mo.sort_values(["f", "start"], kind="stable").iloc[0]
    assert at.query_params["event"] == first.event_id
    assert at.session_state["nav__pb_seekmark_cup"] == first.f
    assert any(f"**{len(mo):,}** of" in c.value and "playlist on the strip" in c.value for c in at.caption)


@pytest.mark.slow
def test_the_timeline_is_quick_and_light(cup, monkeypatch, tmp_path):
    """R7 (phase 4, bars set 18 Nov): the Timeline section's warm rerun takes at most 0.2 s and each chart sends at
    most 0.2 MB, at the default bins and at the finest (30 s)."""
    at = _app(monkeypatch, tmp_path)
    at.session_state["rp_view_cup"] = "Timeline"
    at.run()
    assert at.session_state["rp_tl_bin2_cup"] == 120          # Ben, 19 Nov: 2-minute bins by default
    for b in (120, 30):
        at.session_state["rp_tl_bin2_cup"] = b
        at.run()
        assert not at.exception, [e.value for e in at.exception]
        took = []
        for _ in range(3):
            t0 = time.perf_counter()
            at.run()
            took.append(time.perf_counter() - t0)
        charts = at.get("plotly_chart")
        assert len(charts) == 2
        sizes = [len(c.proto.spec) for c in charts]
        print(f"bins {b}: warm rerun {min(took):.3f} s, chart bytes {sizes}")
        assert min(took) <= 0.2 and max(sizes) <= 200_000, (min(took), sizes)


@pytest.mark.slow
def test_formations_strip_switches_back_line_definition(cup, monkeypatch, tmp_path):
    """R8: the team report's Formations strip draws the back line by the shape's roles (default) or by the four
    deepest (football/measures.py); both run, and the switch is its own persisted key."""
    at = _app(monkeypatch, tmp_path)
    at.switch_page("views/team.py")
    at.session_state["tm_section_cup"] = "Formations"
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    key = f"tm_f{int(at.query_params['team'])}_bldef"          # formation_ui's wkey for the team report
    assert at.session_state[key] == "roles"
    n = len(at.get("plotly_chart"))
    at.session_state[key] = "deepest"
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(at.get("plotly_chart")) == n

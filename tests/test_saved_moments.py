"""Phase 4: saved moments. Saved with the player's whole options and the clicked player (`app/saved.py`), on the strip
as "saved" stars, reopened exactly as saved (`playback_ui.reopen`), listed under the player and on Home, exported as
notes only."""
import csv
from datetime import datetime

import pytest

from pitchside import player as P
from pitchside.app import playback_ui as PB
from pitchside.app import saved

from test_player import _node

MID = 1874553


@pytest.fixture
def store(monkeypatch, tmp_path):
    monkeypatch.setattr(saved, "_path", lambda: tmp_path / "pitchside_saved.json")
    return tmp_path


def test_a_moment_round_trips_with_its_whole_view(store):
    """R10: save -> load gives back the match, half, frame, every option and the clicked player; notes change in
    place; charts saved beside them are untouched; two saves of one frame are two moments."""
    saved.add({"page": "team", "section": "Overview", "kind": "bar", "metrics": ["a"], "title": "x"})
    opts = {**P.DEFAULT_OPTS, "layers": ["score", "space", "vision"], "space": "voronoi", "vertical": True,
            "follow": "player", "zoom": 45}
    a = saved.add_moment("cup", MID, 2, 43_759, opts, 51678, "Brisbane v Adelaide, 69:35",
                         now=datetime(2026, 11, 18, 17, 0, 0))
    b = saved.add_moment("cup", MID, 2, 43_759, opts, None, "Brisbane v Adelaide, 69:35",
                         now=datetime(2026, 11, 18, 17, 0, 1))
    assert a["id"] != b["id"] and len(saved.moments("cup", MID)) == 2
    got = saved.moment(a["id"])
    assert (got["match"], got["period"], got["frame"], got["selected"]) == (MID, 2, 43_759, 51678)
    assert got["opts"] == opts and saved.moment(b["id"])["selected"] is None
    saved.update_moment(a["id"], note="back four too high")
    assert saved.moment(a["id"])["note"] == "back four too high"
    saved.remove_moment(b["id"])
    assert [m["id"] for m in saved.moments("cup")] == [a["id"]] and saved.moments("other") == []
    assert len(saved.load("team")) == 1


def test_reopening_sets_every_option_and_the_clicked_player(store):
    """R10: a reopened moment's session state holds every player option as saved (cleaned, so an option added later
    gets its default), the clicked player, and the moment's id for the URL."""
    opts = {**P.DEFAULT_OPTS, "layers": ["hull"], "bl": "roles"}
    opts.pop("zoom")                                          # saved before an option existed
    it = saved.add_moment("cup", MID, 1, 100, opts, 7, "t")
    s = PB.moment_state("cup", it)
    K = PB.keys("cup")
    assert all(s[K[k]] == P.clean_opts(opts)[k] for k in P.DEFAULT_OPTS)
    assert s[K["zoom"]] == P.DEFAULT_OPTS["zoom"] and s[K["layers"]] == ["hull"]
    assert s[K["clicked"]] == 7 and s[K["moment"]] == it["id"]


def test_export_writes_notes_and_places_only(store, tmp_path):
    """R12: the CSV holds where each moment is and its note, never tracking data."""
    saved.add_moment("cup", MID, 2, 43_759, P.DEFAULT_OPTS, None, "Brisbane v Adelaide, 69:35", note="press")
    path = saved.export_moments("cup", lambda it: "69:35", folder=tmp_path / "moments")
    rows = list(csv.reader(path.open(encoding="utf-8")))
    assert rows[0] == saved.CSV_COLUMNS and len(rows) == 2
    assert rows[1][:6] == ["cup", str(MID), "Brisbane v Adelaide, 69:35", "69:35", "43759", "press"]
    assert path.name == "cup.csv" and b"\r\n" not in path.read_bytes()


def test_saved_markers_pass_the_payload_check(cup, store):
    """R11: this match's saved moments go on the strip as "saved" markers in their half, and the payload with them
    passes `check_payload`; markers of other matches stay off."""
    from pitchside import style
    from pitchside.football import window as W
    src, db = cup
    h2 = W.halves(db, MID)[2]
    saved.add_moment("cup", MID, 2, h2.first + 500, P.DEFAULT_OPTS, None, "a", note="note a")
    saved.add_moment("cup", 999, 1, 5, P.DEFAULT_OPTS, None, "other match")
    mk = PB.saved_markers("cup", MID, db)
    assert [(m["t"], m["f"], m["p"], m["label"]) for m in mk] == [("saved", h2.first + 500, 2, "note a")]
    p = W.payload(db, MID, 2, h2.first, version=src.cache.fp, seek=None, opts=P.DEFAULT_OPTS,
                  style=style.player_style(), extra_markers=mk)
    P.check_payload(p)
    assert sum(m["t"] == "saved" for m in p["strip"]["markers"]) == 1
    assert "saved" in P.clean_opts({**P.DEFAULT_OPTS, "types": ["goal", "saved"]})["types"]


def test_javascript_saving_and_stepping_through_saved_moments():
    """R11: S saves; with only the "saved" chip ticked, next/previous step from star to star and skip the events."""
    r = _node("""
const mk = [{ f: 100, t: 'goal', p: 1 }, { f: 150, t: 'saved', p: 1 }, { f: 200, t: 'shot', p: 1 },
            { f: 260, t: 'saved', p: 1 }];
console.log(JSON.stringify({
  keys: [m.keyAction('s', false, 'DIV'), m.keyAction('S', true, 'DIV'), m.keyAction('s', false, 'INPUT')],
  step: m.stepTypes(mk, ['saved']),
  next: [m.nextMarker(mk, 120, m.stepTypes(mk, ['saved']), 1), m.nextMarker(mk, 150, m.stepTypes(mk, ['saved']), 1),
         m.nextMarker(mk, 250, m.stepTypes(mk, ['saved']), -1)],
}));
""")
    assert r["keys"] == ["save", "save", None]
    assert r["step"] == ["saved"] and r["next"] == [1, 3, 1]


@pytest.mark.slow
def test_a_saved_moment_reopens_in_playback_and_names_itself_in_the_url(cup, monkeypatch, tmp_path):
    """R10/R12 in the app: a moment reopened (the state `reopen` sets) lands on its frame with its layers and player,
    puts `moment=` in the URL, and is listed under the player and on Home."""
    import os
    import sys

    from streamlit.testing.v1 import AppTest

    from conftest import ROOT
    from pitchside.app import prefs
    from pitchside.football import window as W
    monkeypatch.setattr(prefs, "_path", lambda: tmp_path / "pitchside_state.json")
    monkeypatch.setattr(saved, "_path", lambda: tmp_path / "pitchside_saved.json")
    monkeypatch.chdir(ROOT)
    monkeypatch.setattr(sys, "argv", ["streamlit", "--config", "pitchside.toml"])
    h2 = W.halves(cup[1], MID)[2]
    frame = h2.first + 900
    it = saved.add_moment("cup", MID, 2, frame, {**P.DEFAULT_OPTS, "layers": ["score", "hull", "lines"]}, None,
                          "Brisbane v Adelaide", note="shape after the sub")
    at = AppTest.from_file(os.path.join(ROOT, "src", "pitchside", "app", "main.py"), default_timeout=600)
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("shape after the sub" == t.value for t in at.text_input)            # listed on Home
    at.switch_page("views/report.py")
    for k, v in {**PB.moment_state("cup", it), "rp_match_cup": MID, "rp_view_cup": "Playback",
                 "nav__goto_cup": frame}.items():
        at.session_state[k] = v
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["rp_pb_frame_cup"] == frame and at.session_state["rp_pb_half_cup"] == 2
    assert sorted(at.session_state["rp_pb_layers_cup"]) == ["hull", "lines", "score"]   # player order
    assert at.query_params["moment"] == it["id"] and at.query_params["frame"] == str(frame)
    assert any("shape after the sub" == t.value for t in at.text_input)            # listed under the player

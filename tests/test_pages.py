"""Every section of the three report pages runs on the real data without an exception, and a warm rerun stays quick
(the figure cache and memoised frames: Ben, 16 Nov "improve caching"). Slow: `pytest -m slow`."""
import os
import sys
import time

import pytest

from conftest import ROOT

PAGES = {
    "views/report.py": ("rp_view_cup", ["Overview", "In possession", "Out of possession", "Formations", "Shots",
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
            t0 = time.perf_counter()
            at.run()
            if time.perf_counter() - t0 > 2.0:   # generous: a warm rerun measured 0.1-0.5 s on 16 Nov
                slow.append((page, sec, round(time.perf_counter() - t0, 2)))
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

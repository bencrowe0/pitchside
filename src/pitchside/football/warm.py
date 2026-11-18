"""Build every per-match derived table the reports read, ahead of time (`pitchside cache build` runs it after the
adapter's own tables), so the first visit to a match after a server restart reads disk instead of computing.

Measured 18 Nov (match report, a match not visited since the process started): Playback 2.5-5.4 s, Timeline 3.6-8.8 s
on first visit; the work was each match's position windows (`positions.match_windows`), its spell lines
(`formation_detect.spell_lines`) and its twice-a-second shape measures (`measures.team_measures`). All three are now
kept on disk (`R.disk`, versioned), and this fills them for every match, with the two league tables the
Formations strips and the Timeline compare with.
"""
from __future__ import annotations

from . import formation_detect as FD
from . import measures as M
from . import positions as PS
from . import report as R


def warm(db, progress=lambda msg, frac: None) -> int:
    """Fill the disk caches for every match of `db`'s source; returns how many matches were done."""
    mids = sorted(int(m) for m in db.source.match_ids())
    for i, mid in enumerate(mids):
        progress(f"match {mid}: windows, spell lines, shape measures", i / max(len(mids), 1))
        m = R.info(db, mid)
        PS.match_windows(db, mid)
        for tid in (m.home_id, m.away_id):
            FD.spell_lines(db, int(tid), mid)
        M.team_measures(db, mid)
    progress("league summary of the shape measures; every team's role lines", 1.0)
    M.summary(db)
    FD.league_role_lines(db)
    return len(mids)

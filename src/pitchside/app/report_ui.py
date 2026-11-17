"""Shared pieces of the three report pages: a chart with click-through, takeaway bullets, the section switch and the
match facts with comparison bars."""
from __future__ import annotations

import html
import re

import numpy as np
import pandas as pd
import streamlit as st

from pitchside.app import nav
from pitchside.app.pitch import faded
from pitchside.app.widgets import init

PLOT_CONFIG = {"displayModeBar": False, "scrollZoom": False}


def card():
    """A bordered panel (styled in theme.py): one chart with its controls, takeaways and caption, so charts side by
    side read as separate pieces (Ben, 16 Nov)."""
    return st.container(border=True)


def chart(fig, key: str, source: str, *, compare_key: str | None = None, labels: dict | None = None,
          match_view: str | None = None, notes: list[str] | None = None, caption: str | None = None,
          boxed: bool = True, focus_match: int | None = None) -> None:
    """A plotly chart in a card, with its takeaways and caption under it; clicking a player/match point shows an
    action bar (open report, compare). `boxed=False` when the caller already opened a card (controls above)."""
    with (card() if boxed else st.container()):
        ev = st.plotly_chart(fig, width="stretch", key=key, on_select="rerun", selection_mode="points",
                             config=PLOT_CONFIG)
        hit, moment = nav.clicked(ev), nav.moment_of(ev)
        if hit:
            kind, ident = hit
            nav.action_bar(kind, ident, (labels or {}).get((kind, ident), f"{kind} {ident}"), source,
                           compare_key=compare_key, match_view=match_view, focus_match=focus_match, key=key,
                           moment=moment)
        elif moment is not None:          # an event with no player (a goal not credited to anyone)
            nav.play_button(moment, source, key)
        bullets(notes or [])
        if caption:
            st.caption(caption)


NAME = re.compile(r"(#\d+ (?:[A-Z][\w'’.\-]*)(?: [A-Z][\w'’.\-]*)*)")
CMP = re.compile(r"(-?[\d.]+(?:%| p90| km/h)?) ([▲▼≈])(?= median)")
MARK = {"▲": "up", "≈": "level", "▼": "down"}


def note_html(item: str) -> str:
    """One takeaway as HTML: the lead before the first colon in bold, a "; "-separated list as separate chips, and
    every "#9 Name" in bold white, so players and pairs stand apart (Ben, 16 Nov: lists were hard to read)."""
    lead, rest = (item.split(": ", 1) if ": " in item and len(item.split(": ", 1)[0]) <= 32 else ("", item))

    def names(t: str) -> str:
        t = NAME.sub(r"<b class='ps-name'>\1</b>", html.escape(t, quote=False))
        # "28.4 p90 ▲ median 21.0": value and arrow green (better), yellow (about level) or red (worse) (Ben, 16 Nov)
        return CMP.sub(lambda g: f"<span class='ps-{MARK[g.group(2)]}'>{g.group(1)} {g.group(2)}</span>", t)
    parts = [r for r in rest.split("; ") if r]
    # Lists: one item per line everywhere (Ben, 16 Nov: comparisons were too wordy to scan). Comparisons with a
    # median become a small aligned table: measure | value and arrow | median | rank or percentile.
    rows = [COMPARE.match(r) for r in parts]
    if len(parts) > 1 and all(rows):
        trs = "".join(
            f"<tr><td>{html.escape(g['label'])}</td>"
            f"<td class='ps-{MARK[g['mk']]}'>{html.escape(g['v'])} {g['mk']}</td>"
            f"<td class='ps-med'>median {html.escape(g['med'])}</td>"
            f"<td class='ps-rank'>{html.escape(g['tail'] or '')}</td></tr>" for g in rows)
        body = f"<table class='ps-cmp'>{trs}</table>"
    elif len(parts) > 1:
        body = "".join(f"<span class='ps-line'>{names(r)}</span>" for r in parts)
    else:
        body = names(rest)
    return (f"<span class='ps-lead'>{html.escape(lead, quote=False)}</span> " if lead else "") + body


COMPARE = re.compile(r"^(?P<label>.+?) (?P<v>-?[\d.]+(?:%| p90| km/h| m)?) (?P<mk>[▲▼≈]) median "
                     r"(?P<med>-?[\d.]+(?:%| m)?)(?:, (?P<tail>.+))?$")


def bullets(items: list[str]) -> None:
    """Takeaways as a compact list (styled by .ps-notes in theme.py)."""
    if items:
        lis = "".join(f"<li>{note_html(i)}</li>" for i in items)
        st.markdown(f"<ul class='ps-notes'>{lis}</ul>", unsafe_allow_html=True)


def heading(text: str, sub: str | None = None) -> None:
    """A heading inside a page section: uppercase with a rule under it."""
    st.markdown(f"<div class='ps-h'>{html.escape(text)}"
                + (f"<span>{html.escape(sub)}</span>" if sub else "") + "</div>", unsafe_allow_html=True)


def hero(title: str, chips: list[str]) -> None:
    """The page's subject: the name large, then its facts as chips."""
    st.markdown(f"<div class='ps-hero'><div class='ps-hero-t'>{html.escape(title)}</div><div>"
                + "".join(f"<span class='ps-chip'>{html.escape(c)}</span>" for c in chips) + "</div></div>",
                unsafe_allow_html=True)


def section(label: str, options: list[str], key: str, default: str | None = None) -> str:
    return st.segmented_control(label, options, key=init(key, default or options[0], options),
                                label_visibility="collapsed") or options[0]


# -- match facts with comparison bars --------------------------------------------------------------------------------
LOWER_BETTER = {"PPDA (engagements)"}
NEUTRAL = {"Tracking seen share %", "Goals (official)"}


def _num(v) -> float:
    if isinstance(v, str):
        m = re.match(r"\s*(-?\d+(?:\.\d+)?)", v)
        return float(m.group(1)) if m else np.nan
    try:
        return float(v)
    except (TypeError, ValueError):
        return np.nan


def _fmt(v) -> str:
    if isinstance(v, str):
        return v
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "-"
    return str(int(v)) if float(v).is_integer() else f"{v:.2f}" if abs(v) < 10 else f"{v:.1f}"


def facts_html(s: pd.DataFrame, home: str, away: str, score: str, ch: str, ca: str) -> str:
    """Score, then one row per measure: values either side and a split bar; the side that did worse on a measure
    is shown muted, so the winner stands out. Hover a row for its definition."""
    rows = []
    for r in s.itertuples():
        h, a = _num(r.home), _num(r.away)
        tot = (abs(h) if np.isfinite(h) else 0) + (abs(a) if np.isfinite(a) else 0)
        hw = 50.0 if not tot else 100 * (abs(h) if np.isfinite(h) else 0) / tot
        better = 0
        if r.measure not in NEUTRAL and np.isfinite(h) and np.isfinite(a) and h != a:
            better = 1 if (h > a) != (r.measure in LOWER_BETTER) else -1
        hc = ch if better >= 0 else faded(ch, 0.35)
        ac = ca if better <= 0 else faded(ca, 0.35)
        tc_h = "#e7eaf1" if better >= 0 else "#7d8699"
        tc_a = "#e7eaf1" if better <= 0 else "#7d8699"
        rows.append(f"""<div class='pf-row' title='{html.escape(r.definition)}'>
          <div class='pf-v' style='color:{tc_h}'>{_fmt(r.home)}</div>
          <div class='pf-mid'><div class='pf-m'>{html.escape(r.measure)}</div>
            <div class='pf-bar'><span style='width:{hw:.1f}%;background:{hc}'></span>
              <span style='width:{100 - hw:.1f}%;background:{ac}'></span></div></div>
          <div class='pf-v' style='color:{tc_a};text-align:left'>{_fmt(r.away)}</div></div>""")
    return f"""<style>
      .pf-score {{ display:grid; grid-template-columns: 1fr auto 1fr; align-items:center; gap:.8rem;
                   font-weight:700; margin:.2rem 0 .7rem; padding-bottom:.6rem; border-bottom:1px solid #2f3749; }}
      .pf-score span {{ font-size:1.05rem; letter-spacing:.04em; line-height:1.15; }}
      .pf-score span:first-child {{ text-align:right; }}
      .pf-score span:nth-child(2) {{ font-size:2rem; color:#e7eaf1; background:#141821; border:1px solid #2f3749;
                                     border-radius:8px; padding:.05rem .7rem; }}
      .pf-row {{ display:grid; grid-template-columns: 22% 56% 22%; align-items:center; padding:3px 0;
                 border-bottom:1px solid #262d3c; }}
      .pf-v {{ font-size:1.15rem; font-weight:700; text-align:right; padding:0 8px; white-space:nowrap; }}
      .pf-m {{ text-align:center; color:#b9c0d0; text-transform:uppercase; letter-spacing:.04em; font-size:.85rem; }}
      .pf-bar {{ display:flex; height:7px; border-radius:4px; overflow:hidden; background:#262d3c; margin-top:3px; }}
      .pf-bar span {{ display:block; height:100%; }}
    </style>
    <div class='pf-score'><span style='color:{ch}'>{html.escape(home.upper())}</span><span>{score}</span>
      <span style='color:{ca}'>{html.escape(away.upper())}</span></div>{''.join(rows)}"""

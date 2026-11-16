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


def chart(fig, key: str, source: str, *, compare_key: str | None = None, labels: dict | None = None,
          match_view: str | None = None) -> None:
    """A plotly chart; clicking a player/match point shows an action bar under it (open report, compare)."""
    ev = st.plotly_chart(fig, width="stretch", key=key, on_select="rerun", selection_mode="points",
                         config=PLOT_CONFIG)
    hit = nav.clicked(ev)
    if hit:
        kind, ident = hit
        nav.action_bar(kind, ident, (labels or {}).get((kind, ident), f"{kind} {ident}"), source,
                       compare_key=compare_key, match_view=match_view, key=key)


def bullets(items: list[str]) -> None:
    if items:  # names can hold markdown characters; escape the few that matter
        esc = lambda t: re.sub(r"([*_`\[\]#])", r"\\\1", t)  # noqa: E731
        st.markdown("\n".join(f"- {esc(i)}" for i in items))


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
      .pf-score {{ display:flex; justify-content:center; gap:.9rem; font-size:1.55rem; font-weight:700;
                   flex-wrap:wrap; margin:.2rem 0 .6rem; }}
      .pf-row {{ display:grid; grid-template-columns: 22% 56% 22%; align-items:center; padding:3px 0;
                 border-bottom:1px solid #262d3c; }}
      .pf-v {{ font-size:1.15rem; font-weight:700; text-align:right; padding:0 8px; white-space:nowrap; }}
      .pf-m {{ text-align:center; color:#b9c0d0; text-transform:uppercase; letter-spacing:.04em; font-size:.85rem; }}
      .pf-bar {{ display:flex; height:7px; border-radius:4px; overflow:hidden; background:#262d3c; margin-top:3px; }}
      .pf-bar span {{ display:block; height:100%; }}
    </style>
    <div class='pf-score'><span style='color:{ch}'>{html.escape(home.upper())}</span><span>{score}</span>
      <span style='color:{ca}'>{html.escape(away.upper())}</span></div>{''.join(rows)}"""

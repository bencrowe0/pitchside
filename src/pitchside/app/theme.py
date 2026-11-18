"""The look: a dark, dense, data-first style in the spirit of Football Manager's UI (navy panels, condensed type,
uppercase section labels, green highlights), with no FM assets.

Base colours go to Streamlit as theme options (`STREAMLIT_THEME`, passed by `pitchside run`); the rest is CSS
injected on every page, and a matching plotly template for charts.
"""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

from pitchside.style import ACCENT, ACCENT_2, BG, CARD, FONT, MUTED, PANEL, PANEL_2, TEXT  # noqa: F401 (re-exported)
from pitchside.style import BORDER as LINE  # borders, grid

STREAMLIT_THEME = {
    "theme.base": "dark", "theme.primaryColor": ACCENT, "theme.backgroundColor": BG,
    "theme.secondaryBackgroundColor": PANEL, "theme.textColor": TEXT,
}

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Semi+Condensed:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stText, label, button, input, textarea, select {{
  font-family: '{FONT}', 'Arial Narrow', sans-serif !important; letter-spacing: 0.01em; }}
.stApp {{ background: {BG}; }}
section[data-testid="stSidebar"] {{ background: {PANEL}; border-right: 1px solid {LINE}; }}
/* content starts below Streamlit's fixed header: the Back button above the title was half under it (Ben, 16 Nov) */
.block-container {{ padding-top: 3.4rem; max-width: 1500px; }}
/* page title: a short accent rule under it (a full-height green bar beside it looked heavy: Ben, 16 Nov) */
h1 {{ font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; font-size: 1.45rem !important;
      padding: 0.15rem 0 0.45rem !important; position: relative; }}
h1::after {{ content: ""; position: absolute; left: 0; bottom: 0; width: 2.2rem; height: 3px; border-radius: 2px;
             background: {ACCENT}; }}
h2, h3 {{ text-transform: uppercase; letter-spacing: 0.04em; font-weight: 600; }}
.ps-brand {{ font-weight: 700; letter-spacing: 0.25em; color: {ACCENT}; font-size: 1.15rem; margin-bottom: 0.4rem; }}
.ps-section {{ text-transform: uppercase; letter-spacing: 0.12em; font-size: 0.72rem; color: {MUTED};
              border-bottom: 1px solid {LINE}; padding-bottom: 2px; margin: 0.9rem 0 0.4rem; }}
label, [data-testid="stWidgetLabel"] p {{ text-transform: uppercase; letter-spacing: 0.06em; font-size: 0.74rem !important;
                                          color: {MUTED} !important; }}
[data-testid="stMetric"] {{ background: {PANEL}; border: 1px solid {LINE}; border-top: 3px solid {ACCENT};
                            padding: 0.5rem 0.8rem; border-radius: 2px; }}
[data-testid="stMetricValue"] {{ font-weight: 700; font-size: 1.55rem !important; }}
[data-testid="stMetricLabel"] p {{ text-transform: uppercase; letter-spacing: 0.08em; color: {MUTED}; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 2px; border-bottom: 1px solid {LINE}; }}
.stTabs [data-baseweb="tab"] {{ background: {PANEL}; padding: 0.3rem 0.9rem; text-transform: uppercase;
                                letter-spacing: 0.06em; font-size: 0.8rem; border-radius: 2px 2px 0 0; }}
.stTabs [aria-selected="true"] {{ background: {PANEL_2}; color: {ACCENT} !important; }}
[data-testid="stExpander"], [data-testid="stPopover"] button, .stDataFrame, [data-testid="stDataFrame"] {{
  border-radius: 2px !important; }}
div[data-testid="stPopover"] button {{ background: {PANEL}; border: 1px solid {LINE}; justify-content: space-between; }}
.stButton button[kind="primary"] {{ text-transform: uppercase; letter-spacing: 0.08em; font-weight: 600; }}
[data-testid="stCaptionContainer"] {{ color: {MUTED}; }}
/* Report pages (Ben, 16 Nov: "looks a bit cheap", cluttered when plots sit side by side): every chart sits in a
   card with its takeaways; headings get a rule; the subject gets a header strip with chips. */

div[data-testid="stVerticalBlock"][class*="border"], [data-testid="stVerticalBlockBorderWrapper"] {{
  background: {CARD}; border: 1px solid {LINE} !important; border-radius: 10px !important;
  box-shadow: 0 1px 0 rgba(255,255,255,0.03) inset, 0 6px 18px rgba(0,0,0,0.25); }}
ul.ps-notes {{ margin: 0.1rem 0.4rem 0.3rem; padding-left: 1rem; font-size: 0.92rem; color: #c3c9d6; }}
ul.ps-notes li {{ margin: 0.1rem 0; }}
/* segmented controls (section bars, options) wrap onto a second row instead of scrolling sideways, so every choice
   can be clicked without scrolling (Ben, 18 Nov) */
div[data-testid="stButtonGroup"] > div {{ flex-wrap: wrap; overflow-x: visible; row-gap: 0.25rem; }}
ul.ps-notes li::marker {{ color: {ACCENT}; }}
ul.ps-notes .ps-lead {{ color: {MUTED}; text-transform: uppercase; letter-spacing: 0.05em; font-size: 0.8rem;
                        font-weight: 600; margin-right: 0.15rem; }}
ul.ps-notes .ps-name {{ color: {TEXT}; font-weight: 600; }}
ul.ps-notes .ps-item {{ display: inline-block; background: {BG}; border: 1px solid {LINE}; border-radius: 6px;
                        padding: 0 0.45rem; margin: 0.1rem 0.3rem 0.1rem 0; line-height: 1.55; }}
ul.ps-notes .ps-line {{ display: block; padding-left: 0.2rem; line-height: 1.5; }}
ul.ps-notes table.ps-cmp {{ border-collapse: collapse; margin: 0.15rem 0 0.2rem; font-variant-numeric: tabular-nums;
                           font-size: 0.9rem; }}
ul.ps-notes table.ps-cmp td {{ padding: 0.05rem 0.9rem 0.05rem 0; border: none; white-space: nowrap; }}
ul.ps-notes table.ps-cmp td:first-child {{ color: #c3c9d6; white-space: normal; }}
ul.ps-notes table.ps-cmp .ps-med, ul.ps-notes table.ps-cmp .ps-rank {{ color: {MUTED}; }}
ul.ps-notes .ps-up {{ color: #3ccf6e; font-weight: 600; }}
ul.ps-notes .ps-level {{ color: #e8d44d; font-weight: 600; }}
ul.ps-notes .ps-down {{ color: #ff6b6b; font-weight: 600; }}
.ps-pick {{ font-weight: 700; color: {TEXT}; margin-right: 0.3rem; }}
/* hover boxes may run past a chart's edge instead of being cut off at it (Ben, 16 Nov) */
.stPlotlyChart, [data-testid="stPlotlyChart"], .js-plotly-plot, .js-plotly-plot .plot-container,
.js-plotly-plot .svg-container, .js-plotly-plot .main-svg {{ overflow: visible !important; }}
/* ...and past the card: the chart and card under the mouse sit above their neighbours (Ben, 16 Nov) */
[data-testid="stVerticalBlockBorderWrapper"], [data-testid="stVerticalBlock"], [data-testid="stColumn"],
[data-testid="stHorizontalBlock"] {{ overflow: visible !important; }}
[data-testid="stColumn"]:hover, [data-testid="stVerticalBlockBorderWrapper"]:hover,
.stPlotlyChart:hover {{ position: relative; z-index: 30; }}
.ps-h {{ text-transform: uppercase; letter-spacing: 0.1em; font-weight: 600; font-size: 0.95rem; color: {TEXT};
        border-bottom: 1px solid {LINE}; padding: 0.2rem 0 0.35rem; margin: 0.8rem 0 0.2rem; }}
.ps-h span {{ text-transform: none; letter-spacing: 0; font-weight: 400; color: {MUTED}; margin-left: 0.7rem;
             font-size: 0.85rem; }}
h4 {{ text-transform: uppercase; letter-spacing: 0.08em; font-size: 0.95rem !important; font-weight: 600 !important;
      border-bottom: 1px solid {LINE}; padding-bottom: 0.35rem !important; }}
.ps-hero {{ background: linear-gradient(90deg, {PANEL_2} 0%, {CARD} 70%); border: 1px solid {LINE};
           border-radius: 10px; padding: 0.8rem 1.1rem 0.7rem; margin: 0.3rem 0 0.4rem; }}
.ps-hero-t {{ font-size: 1.9rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.03em;
             line-height: 1.1; margin-bottom: 0.45rem; }}
.ps-chip {{ display: inline-block; background: {BG}; border: 1px solid {LINE}; border-radius: 999px;
           padding: 0.12rem 0.65rem; margin: 0 0.35rem 0.3rem 0; font-size: 0.85rem; color: #c3c9d6; }}
/* Click an image to open it fullscreen (Ben, 13 Nov): Streamlit's own fullscreen button, stretched invisibly over
   the whole image; clicking again closes it. */
[data-testid="stFullScreenFrame"]:has([data-testid="stImage"]) > div {{ position: relative; }}
[data-testid="stFullScreenFrame"]:has([data-testid="stImage"]) [data-testid="stElementToolbar"] {{
  position: absolute !important; inset: 0 !important; opacity: 0 !important; z-index: 3; }}
[data-testid="stFullScreenFrame"]:has([data-testid="stImage"]) [data-testid="stElementToolbar"] *,
[data-testid="stFullScreenFrame"]:has([data-testid="stImage"]) [data-testid="stElementToolbar"] button {{
  width: 100% !important; height: 100% !important; max-width: none !important; cursor: zoom-in; }}
</style>
"""


def _template() -> go.layout.Template:
    t = go.layout.Template()
    t.layout = go.Layout(
        paper_bgcolor=PANEL, plot_bgcolor=PANEL, font={"family": f"{FONT}, Arial Narrow, sans-serif", "color": TEXT},
        title={"font": {"size": 18}}, xaxis={"gridcolor": LINE, "zerolinecolor": LINE, "linecolor": LINE},
        yaxis={"gridcolor": LINE, "zerolinecolor": LINE, "linecolor": LINE},
        legend={"bgcolor": "rgba(0,0,0,0)"}, coloraxis={"colorbar": {"outlinewidth": 0}},
    )
    return t


pio.templates["pitchside"] = _template()
pio.templates.default = "plotly_dark+pitchside"


# Hover boxes out of the way (Ben, 16 Nov). Plotly draws each hover box inside the chart, so a card clips it. This
# copies the box into one floating layer on top of the page and hides plotly's own (still drawn, so plotly keeps
# working): a corner sits at the point and the box opens away from the plot's centre (hover bottom right: its top-left
# corner at the point), anywhere in the window. A MutationObserver on plotly's hover layer redraws it on every move.
HOVER_JS = """
<script>
(function () {
  if (window.__psHover2) return;
  window.__psHover2 = true;
  const PAD = 6, GAP = 10;
  let box = document.getElementById('ps-hover');
  if (!box) {
    box = document.createElement('div');
    box.id = 'ps-hover';
    box.style.cssText = 'position:fixed;z-index:100000;pointer-events:none;display:none;';
    document.body.appendChild(box);
  }
  function show() {
    const gs = [...document.querySelectorAll('.hoverlayer g.hovertext')];
    if (!gs.length) { box.style.display = 'none'; return; }
    const g = gs[0];
    const svg = g.ownerSVGElement;
    const m = /translate\\(\\s*([-\\d.e]+)[ ,]+([-\\d.e]+)\\s*\\)/.exec(g.getAttribute('transform') || '');
    if (!svg || !m) return;
    let bb;
    try { bb = g.getBBox(); } catch (e) { return; }
    if (!bb.width) return;
    gs.forEach(function (x) { x.style.opacity = '0'; });          // plotly's own box stays, unseen
    const r = svg.getBoundingClientRect();
    const px = r.left + parseFloat(m[1]), py = r.top + parseFloat(m[2]);
    let cx = r.left + r.width / 2, cy = r.top + r.height / 2;      // the plot area's centre if it has one
    const bg = svg.parentNode && svg.parentNode.querySelector('.bglayer rect.bg');
    if (bg && +bg.getAttribute('width')) {
      cx = r.left + +bg.getAttribute('x') + +bg.getAttribute('width') / 2;
      cy = r.top + +bg.getAttribute('y') + +bg.getAttribute('height') / 2;
    }
    const ns = 'http://www.w3.org/2000/svg';
    const out = document.createElementNS(ns, 'svg');
    out.setAttribute('width', bb.width);
    out.setAttribute('height', bb.height);
    out.style.overflow = 'visible';
    const c = g.cloneNode(true);
    c.style.opacity = '1';
    c.setAttribute('transform', 'translate(' + (-bb.x) + ',' + (-bb.y) + ')');
    const path = c.querySelector('path');
    if (path) path.setAttribute('d', 'M' + bb.x + ',' + bb.y + 'h' + bb.width + 'v' + bb.height + 'h-' + bb.width + 'Z');
    out.appendChild(c);
    box.replaceChildren(out);
    // a corner of the box at the point, the box opening away from the plot's centre; anywhere in the window,
    // past the chart's and card's edges (Ben, 16 Nov)
    let left = px >= cx ? px + GAP : px - GAP - bb.width;
    let top = py >= cy ? py + GAP : py - GAP - bb.height;
    left = Math.min(Math.max(left, PAD), window.innerWidth - PAD - bb.width);
    top = Math.min(Math.max(top, PAD), window.innerHeight - PAD - bb.height);
    box.style.left = left + 'px';
    box.style.top = top + 'px';
    box.style.display = 'block';
  }
  let queued = false;
  const obs = new MutationObserver(function (muts) {
    if (queued) return;
    for (const mu of muts) {
      const el = mu.target.nodeType === 1 ? mu.target : null;
      if (el && el.closest && el.closest('.hoverlayer')) {
        queued = true;
        requestAnimationFrame(function () { queued = false; show(); });
        return;
      }
    }
  });
  obs.observe(document.body, {subtree: true, childList: true, attributes: true, attributeFilter: ['transform']});
  document.addEventListener('scroll', function () { box.style.display = 'none'; }, true);
})();
</script>
"""


def apply() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    st.html(HOVER_JS, unsafe_allow_javascript=True, width=1)

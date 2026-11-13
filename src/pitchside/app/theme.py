"""The look: a dark, dense, data-first style in the spirit of Football Manager's UI (navy panels, condensed type,
uppercase section labels, green highlights), with no FM assets.

Base colours go to Streamlit as theme options (`STREAMLIT_THEME`, passed by `pitchside run`); the rest is CSS
injected on every page, and a matching plotly template for charts.
"""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

BG = "#141821"          # page
PANEL = "#1c2230"       # sidebar, cards, inputs
PANEL_2 = "#252c3d"     # headers, hover
LINE = "#2f3749"        # borders, grid
TEXT = "#e7eaf1"
MUTED = "#8d96ab"
ACCENT = "#3ccf6e"      # FM-style green
ACCENT_2 = "#f2c14e"    # gold for secondary highlights
FONT = "Barlow Semi Condensed"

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
.block-container {{ padding-top: 1.6rem; max-width: 1500px; }}
h1 {{ font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; font-size: 1.7rem !important;
      border-left: 5px solid {ACCENT}; padding-left: 0.6rem; }}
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


def apply() -> None:
    st.markdown(CSS, unsafe_allow_html=True)

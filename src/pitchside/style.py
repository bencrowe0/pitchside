"""The look's tokens: colours and font, in one place, with no Streamlit import.

The app's CSS and plotly template (`app/theme.py`), the plotly pitches (`app/pitch.py`), the matplotlib figures
(`football/report_fig.py`) and the playback player (`player/`) all read these, so a colour changed here changes
everywhere. `tests/test_style.py` fails if a module defines one of these values again instead of importing it.
"""
from __future__ import annotations

BG = "#141821"          # page
PANEL = "#1c2230"       # sidebar, cards, inputs
PANEL_2 = "#252c3d"     # headers, hover
CARD = "#181d29"        # chart cards on the report pages (charts draw on a transparent paper)
BORDER = "#2f3749"      # borders, grid
TEXT = "#e7eaf1"
MUTED = "#8d96ab"
GREY = "#6b7385"        # neutral marks: unknown team, the crowd
ACCENT = "#3ccf6e"      # FM-style green
ACCENT_2 = "#f2c14e"    # gold for secondary highlights
FONT = "Barlow Semi Condensed"
FONT_STACK = "Barlow Semi Condensed, Arial Narrow, sans-serif"

# Team pair (Paul Tol's bright scheme): home blue, away orange, on every chart, figure and the player.
HOME = "#33BBEE"
AWAY = "#EE7733"

# Pitches: the plotly and canvas pitch (dark grass, soft lines) and the matplotlib figures' line (opaque for PNG).
GRASS = "#18202c"
PITCH_LINE = "rgba(150,160,180,0.55)"
FIG_LINE = "#5a6478"

# Space control's even ground: the team colours blend through a pale neutral where neither team has the space, so a
# 50/50 line reads light on the dark pitch (fading to clear drew dark creases: Ben, 18 Nov), or through black (Ben's
# "option to switch between white and black").
SPACE_NEUTRAL, SPACE_BLACK = "#C8D0DC", "#000000"


def player_style() -> dict:
    """The playback player's `style` payload (`pitchside.player.STYLE_KEYS`)."""
    return {"bg": BG, "grass": GRASS, "line": PITCH_LINE, "text": TEXT, "muted": MUTED, "panel": PANEL_2,
            "border": BORDER, "accent": ACCENT, "font": FONT, "teams": [HOME, AWAY],
            "neutral": [SPACE_NEUTRAL, SPACE_BLACK]}

# pitchside

A local app for exploring football tracking and event data: browse and profile tables, chart columns, find moments,
and play them back on a pitch with overlays (trails, formation lines, Voronoi, pitch control, facing, vision cones,
ghosts), then export clips. Built first for Ben's Analytics Cup 2.0 exploration (SkillCorner A-League data), and
structured so other projects can plug in their own data. **Work in progress: phase 1 done and refined with Ben (13 Nov); match, player and team reports built (13 Nov) and reworked after his feedback (16 Nov), Ben to try them; next: the pitch view and playback (phase 2).**

Not part of the Analytics Cup entry: it reads the entry's cleaned data read-only and nothing in it feeds the entry.

## Status

| Phase | What | State |
|---|---|---|
| 0 | Setup, library check | done (13 Nov 2026) |
| 1 | Data layer, caching, table, explore and SQL pages, roadmap page | done (13 Nov 2026) |
| MR | Match report (team panels, player focus, one-figure PNG), player report (pizza, role scores, percentiles with intervals, comparisons, similar players), team report (profile vs league, form, shape, flow); noisy values marked | built (13 Nov 2026) |
| MR2 | Reports round 2: interactive plotly pitch charts with hover and click-through, takeaways, goal markers, xG-ready shot map, chosen comparison groups, sections with saved charts, team shape per formation | built (16 Nov 2026) |
| MR3 | Reports round 3: browser back and bookmarks per report (subject in the URL), choices kept between visits, role scores for positions played, cards and cleaner look, readable scatters (no label overlap, axes fit the points), most threatening passes, shot zones | built (16 Nov 2026) |
| MR4 | Reports round 4: takeaways compared with the group or league median, readable action buttons with player focus, unclipped hovers, one heat scale, intervals through the dot, receptions and regain zones, pass flow arrows | built (16 Nov 2026) |
| MR5 | Reports round 5: figure and frame caching, reliability-weighted role scores with ties marked, networks on one scale, coloured comparisons, player focus takeaways, side-by-side pizza comparison | built (16 Nov 2026), Ben to try |
| 2 | Playback component and pitch view | |
| 3 | Overlays | |
| 4 | Team page, match timeline, saved moments, typical-shape ghost | |
| 4b | Clip export (MP4/GIF) | |
| 5 | Docs and portfolio | |

The full plan, with each phase's checks: `PLAN.md`.

## How it's built

Three layers, each usable on its own:
- **`pitchside.core`**: generic tables from any folder of parquet/CSV files or a DuckDB file. Sources, DuckDB
  connections, caching, column profiles. Nothing football-specific.
- **`pitchside.football`**: a standard tracking model (metres, origin at the centre spot, x along the pitch) that each
  data provider's adapter converts into; geometry (orientation, back line, block, Voronoi, control), team-shape
  measures, playback windows. Plain Python, importable from notebooks.
- **`pitchside.player`**: the playback component, usable in any Streamlit app.
- **`pitchside.app`**: the Streamlit pages, thin, calling the layers above.

## How to run

Needs Python 3.12+.

```bash
python -m venv .venv
.venv\Scripts\activate             # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy pitchside.example.toml pitchside.toml   # then set the paths to your data
pitchside cache build              # optional: builds the cache up front (~25 s)
pitchside run
```

To keep it a click away: `pitchside open` starts it in the background (no console window) if it isn't running and
opens http://localhost:8601, which can be bookmarked. A report's URL names its match, player or team
(`/player?player=38673`), so a bookmark opens that report, and the browser's back button steps back through them.
The last choices are kept in `pitchside_state.json` beside `pitchside.toml`, saved charts in `pitchside_saved.json`. `pitchside restart` picks up edits to imported modules (page
edits show on a browser refresh); `pitchside stop` stops it. Its log is `.cache/server.log`. On Ben's machine a desktop
shortcut and a Start menu folder (open, restart, stop) run these with the venv's `pythonw.exe`.

## Library check (13 Nov 2026)

Checked against the football-analytics toolkit (`../../notes/toolkit.md`) before building anything by hand.

| Library | Verdict |
|---|---|
| Streamlit 1.67 | **Used** for the app. Its new `st.components.v2` API runs custom components without an iframe or a JavaScript build step. |
| plotly 7.1 | **Used** for every static chart (explore, team, timeline, the paused pitch). **Not** for playback: animation speed is fixed when a figure is built, any Streamlit rerun restarts it, Python can't read the current frame back, and heatmaps need a full redraw every frame. |
| DuckDB 2.0 | **Used** as the query layer: joins on the fly over parquet, all matches as one table without loading them into memory. |
| streamlit-soccer 0.0.1 (Devin Pleuler, Jan 2025) | **Not used**: a thin wrapper over one d3 file that loops frames with no play/pause, scrubber, speed, hover or overlays, and its end-of-clip check is broken. |
| SkillCorner's `viz_tools/SkillCorner_Tracking_Viewer.html` (opendata, MIT, © 2020 SkillCorner) | **Borrowed from** for the playback component's drawing and timing (canvas playback, scrubber, speed, Voronoi, pitch control). Its notice stays in any file that borrows code. |
| mplsoccer 1.8.1 | **Used** for the match report figure (SkillCorner pitch type, `bin_statistic`/`heatmap`, arrows, lines) and, from phase 2, static pitches and the Voronoi of the paused frame (`Pitch.voronoi`), rather than hand-clipping scipy cells. |
| socceraction (xT) | **Not used for the match report**: SkillCorner's own xThreat comes with every passing option, so the report sums that instead of fitting an xT grid on 20 matches. |
| mplsoccer `animate` branch (unreleased, commit `95c2edc`, 27 Oct 2026) | **Used for clip export (phase 4b)**: `mplsoccer.animation` with layer classes for scatter, trails, hulls, lines, arrows, surfaces, polygons, scoreboard and camera follow. Pinned to the commit, kept as a local wheel, behind an optional extra and one wrapper module, until it's released. It renders files (matplotlib), so it's not the in-browser player. |
| ligafooty 0.3 (PyPI, last updated May 2025) | **Not used**: built on kloppy and mplsoccer, it renders animations (no in-browser playback); mplsoccer's own animation module covers rendered clips with more layers. |
| databallpy, accessible-space, PitchAura | **Not used in the viewer.** These are pitch-control and space models; the viewer's control layer is a visual aid with no fitted parameters. They stay candidates for analyses (Cup idea D). |
| ffmpeg via imageio-ffmpeg | For MP4 export (phase 4b), as a bundled binary so nothing is installed system-wide. |

## Tools

Streamlit, plotly, DuckDB, pandas, numpy, scipy, pyarrow, mplsoccer, matplotlib; pytest. JavaScript: d3, d3-delaunay (vendored).

## Practices applied (analysis checklist)

- **§2 verify before using:** the match report's goals are reconciled with the official score on every match. The
  events' goal-interruption labels matched in 16 of 20 Cup matches and the events' running score in 19, so goals come
  from the running score (one goal's label sat on the scorer's own shot as `goal_against`). Raw event coordinates and
  reception points are tested against tracking (`tests/test_report.py`).
- **§3 simple, honest metrics:** each number on the report has its definition beside it. Where the data differs from
  the usual metric, the label says so (PPDA from SkillCorner engagements; xThreat, not xG; no xG exists in this data).
- **§5 limits:** estimated positions are flagged with a seen share on every tracking measure, and passes without a
  recorded possession are named as missing.
- **§6 communicate:** headline score and summary first, panels underneath; titles say what's shown; source on the
  figure; colour-blind-safe team colours (Paul Tol's vibrant cyan/orange), not kit colours, which vanish on the dark
  background.
- **§3 signal or noise, §6 concise:** every chart has 2-4 takeaways with a number each; noisy values are grey
  with ⚠ rather than hidden; charts say their sample in the subtitle.
- **§7 reproducible:** pinned `requirements.txt`; tests run against the real data.

## Licence

MIT. Code borrowed from SkillCorner's viewer keeps SkillCorner's MIT notice.

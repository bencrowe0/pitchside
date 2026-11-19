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
| POS | Positions and formations from tracking: player position maps (whole match, in/out of possession, per phase) with the nearest SkillCorner role, an option to group players by it, and the team's formations per phase of play and per ball third (how the shape changes with height) | built (16 Nov 2026), Ben to try |
| 2 | Playback component and pitch view | built (17 Nov 2026) as the match report's Playback section, after Ben's first look: any half of any match plays in the browser at 0.1x-10x from 30 s chunks (never the whole match), with a strip of the whole match (possession, broadcast cuts, key events; click the other half to switch), dots gliding between frames, an estimated ball drawn hollow, jumps to a lead-in before any event, skips, keys, go to a time, hover with roles and speed, click a player for his report, URL bookmarks, and takeaways at the paused frame. "Play this moment" from the reports (17 Nov) and an event finder under the pitch whose filtered list is a playlist on the strip (17 Nov) and "His moments in this match" in player focus, whose list opens as his playlist (17 Nov) are built; Ben to try, then a feedback round |
| 3 | Overlays | round A built (17 Nov 2026), Ben to try: layer chips in the player (trails, velocity, block outline, formation lines, back line, earlier positions, uncertainty halo, scoreboard, camera view), "seen only", takeaways for the drawn back line and block; after Ben's first look (18 Nov) shapes, lines and roles are re-read after substitutions; Ben: round A finished (18 Nov). Round B built (18 Nov), Ben to try: a "Space control" layer in team colours blending through a pale neutral, in three modes: smooth (default: nearest-player distances, as granular as a Voronoi near the players and softer with distance, after Ben Griffis' frames), influence (Fernández & Bornn 2018 as databallpy implements it: rounded zones) and Voronoi; smooth and Voronoi optionally 0.5 s ahead; settings for the even colour (white or black), smoothing
(smooth mode) and how wide a band around 50% counts as even. Each team's share of the pitch and of the half it attacks goes in the takeaways; Ben: round B done (18 Nov). Round C, first part built (18 Nov), Ben to try: a "Facing" layer (a half-ring on each dot: bright where body pose measured it, faint where estimated by a rule whose miss is measured on the two pose matches), a "Vision" layer (the clicked player's field of view, Wide Open Gazes' model, widened by his facing's uncertainty) and, on the pose matches, the clicked player's body pose in a panel right of the pitch that moves with playback and turns by dragging. After Ben's first look (18 Nov) vision is drawn exactly (no grid) and Playback opens with goals and the camera view only. Round C, second part built (18 Nov): each team's phase of play on the scoreboard, a vertical pitch, and a camera that zooms in and follows the ball or the clicked player (30, 45 or 60 m across, dots to scale). After Ben's look (18 Nov): the report opens on Overview, Playback with the scoreboard on and a heading of the final score and date; a clicked player keeps a ring and his box until clicked again (which deselects him everywhere); layer chips in groups (match, shape and space, movement, looking, estimates). A typical-shape ghost ("Usual shape") was built and removed at Ben's request (parked: `docs/plans/PARKED.md` P-phase-3-overlays-2). Ben: phase 3 done (18 Nov); phase 4 next |
| 4 | Match timeline, team page gaps, saved moments | done (19 Nov 2026, after two feedback rounds): the match report's Timeline (each team's back line, by its back-line roles or its four deepest, and block width, twice a second through the match, in bins of 30 s to 5 min; gaps where there was too little play, hollow where mostly estimated; goals, substitutions and who had the ball marked; click a point to play from it; takeaways vs the league); the Formations strip's back line by roles or four deepest; where opponents' entries arrived (lanes, intervals, rank) in the team report's Out of possession; saved moments (☆ or S in the player saves the frame with every option and the clicked player; stars on the strip; lists under Playback and on Home with notes; CSV export). Plan: `docs/plans/2026-11-18-phase-4-timeline.md` |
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
| SkillCorner's `viz_tools/SkillCorner_Tracking_Viewer.html` (opendata, MIT, © 2020 SkillCorner) | **Planned as a source, not used** (17 Nov 2026): the player (`pitchside/player/`) was written from scratch for chunked loading, the match strip and the timing rule, so no code comes from it. If phase 3 borrows its Voronoi or pitch control drawing, its notice goes in that file. |
| mplsoccer 1.8.1 | **Used** for the match report figure (SkillCorner pitch type, `bin_statistic`/`heatmap`, arrows, lines). Its `Pitch.voronoi` is the independent check on pitchside's own Voronoi (18 Nov 2026, `tests/test_geometry.py`): equal to 0.01 m² per cell on 20 real frames with everyone on the pitch. It isn't the Voronoi used: it reflects points across the touchlines, which assumes they're inside the pitch (0.7% of Cup positions aren't; one at y 34.21 gave a 1.7 m² gap). |
| d3-delaunay (Mike Bostock, ISC) | **Not used** (18 Nov 2026, round B): `st.components.v2` takes the player's script as one string, with no module imports, so vendoring it meant pasting d3-delaunay and delaunator into that string with their import/export lines stripped. For 22 players a Voronoi cell is the pitch clipped by 21 bisectors (484 clips a frame, 0.9 ms to draw with every layer on), written once in Python and once in the player with the same arithmetic, like the hull. |
| socceraction (xT) | **Not used for the match report**: SkillCorner's own xThreat comes with every passing option, so the report sums that instead of fitting an xT grid on 20 matches. |
| mplsoccer `animate` branch (unreleased, commit `95c2edc`, 27 Oct 2026) | **Used for clip export (phase 4b)**: `mplsoccer.animation` with layer classes for scatter, trails, hulls, lines, arrows, surfaces, polygons, scoreboard and camera follow. Pinned to the commit, kept as a local wheel, behind an optional extra and one wrapper module, until it's released. It renders files (matplotlib), so it's not the in-browser player. |
| ligafooty 0.3 (PyPI, last updated May 2025) | **Not used**: built on kloppy and mplsoccer, it renders animations (no in-browser playback); mplsoccer's own animation module covers rendered clips with more layers. |
| databallpy (MIT) | **Method used, package not installed** (18 Nov 2026, Ben's pick for space control): its Fernández & Bornn influence model (`features/pitch_control.py`) gives the formulas and parameters of Playback's "influence" mode. Reimplemented rather than imported: the browser draws every frame in JavaScript, so the model must exist there anyway, and the Python side must match that arithmetic exactly for the agreement test; databallpy also wants its own frame format and dependency versions. Checked against a scipy Gaussian built its way. |
| accessible-space, PitchAura | **Not used in the viewer.** Space models (pass-based reach; closed source). They stay candidates for analyses (Cup idea D). PitchAura 0.1.0 also lists vision cones (checked 18 Nov): GPL-3.0, Python only, repository not public, so not for the browser player. |
| Wide Open Gazes code (`USSoccerFederation/ssac26_visual_exploratory_behavior`, BSD-3, © UnravelSports) | **Method used, code not copied** (18 Nov 2026): its field-of-view formula (120° wedge; distance and angle Gaussians whose scale grows with speed) is reimplemented in `football/facing.py` and the player, with the facing's uncertainty added; its occlusion model isn't used. |
| ffmpeg via imageio-ffmpeg | For MP4 export (phase 4b), as a bundled binary so nothing is installed system-wide. |
| Hadi Sotudeh's `analytics_cup_research` (MIT, research code, Nov 2025) | **Method reimplemented, code not used** (16 Nov 2026): position maps and templates (`football/positions.py`). His code reads SkillCorner's raw JSON row by row; here it runs on the cached positions, out of sample, with seen shares. |
| SoccerCPD (research code, last commit 2023) | **Idea used, code not used** (18 Nov 2026): like its sessions, the match splits at every change of a team's eleven, and Playback's formation lines and the match report's "Shape after each change" are re-read per spell when the new players fit another shape clearly better (`formation_detect.spell_lines`). Its change-point detection inside a session and frame-by-frame role assignment aren't used. |
| scipy `linear_sum_assignment` | **Used** to match players to formation template spots (Hungarian algorithm). |

## Tools

Streamlit, plotly, DuckDB, pandas, numpy, scipy, pyarrow, mplsoccer, matplotlib; pytest and node (to run the player's JavaScript rules). JavaScript: plain, no libraries (d3-delaunay was planned for phase 3's Voronoi and not needed: library check).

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
- **§4 models: baseline, out of sample (positions and formations, 16 Nov):** the role templates are checked with each
  match left out (72% the same role as SkillCorner's label, 78% the same position; Sotudeh's published 71% was
  in-sample). SkillCorner's labels are tagged by hand from video, so they are a check, not the truth. Formation
  detection was compared with two simpler methods (gaps in depth, the grid's fixed rows: 8-35% agreement with the
  labelled formation vs 45% for template matching in a medium block). Grouping players by their tracking role was
  tested for what it does to role scores and made them less steady (49% vs 55% best-fit agreement between alternate
  matches), so it's an option, not the default. Every assignment says how clear it was (margin to the runner-up).

## Credits and sources

Everything pitchside draws on, directly or indirectly. Anything shown publicly from it should carry these credits.

**Methods**
- **Position maps, templates and nearest-template roles**: Hadi Sotudeh, "Positional Player Scouting with Tracking
  Data", SkillCorner x PySport Analytics Cup 1.0, research track (entry Nov 2025, final presentation 2026); code
  https://github.com/hadisotudeh/analytics_cup_research (MIT). The 5 x 5 team-relative grid with row weights
  (0.5, 1, 1, 1, 0.5), maps per possession state and phase of play, templates by SkillCorner role and Hellinger
  distance are his; reimplemented in `football/positions.py`, with the changes listed in its docstring. His PhD thesis
  on identifying team formations and player positions (announced in his Cup talk as open access from March 2026)
  is the fuller version. From his Cup talk: positions over match time (his colour-coded time series; here
  5-minute windows, `positions.player_windows`) and players with more than one position.
- **Formations from tracking by matching average shapes to templates**: after Bialkowski, Lucey, Carr, Yue, Sridharan
  & Matthews 2014, "Large-scale analysis of soccer matches using spatiotemporal tracking data" (IEEE ICDM), and Shaw &
  Glickman 2019, "Dynamic analysis of team strategy in professional football" (Barca Sports Analytics Summit).
  SoccerCPD (Kim, Kim, Chung, Kim, Ko & Yoon 2022, "SoccerCPD: Formation and Role Change-Point Detection in Soccer
  Matches Using Spatiotemporal Tracking Data", KDD): splitting a match into sessions at substitutions, which
  `formation_detect.spell_lines` follows to re-read shapes after each change; its change-point detection isn't used.
- **Split-half reliability with the Spearman-Brown step-up** (role-score weights): standard psychometrics (Spearman
  1910; Brown 1910).
- **Intervals**: exact Poisson (Garwood 1936) and Wilson score (Wilson 1927) intervals, Student's t.
- **Hellinger distance** (Hellinger 1909), **Hungarian algorithm** (Kuhn 1955) via scipy.
- **Convex hull** (Playback's block outline): Andrew's monotone chain (Andrew 1979), in `football/geometry.py` and
  the player.
- **Uncertainty halo around estimated players** (an assumption, 1 m per second unseen): the nearest published figure
  is Penn, Donnelly & Bhatt 2025, "Continuous football player tracking from discrete broadcast data"
  (R Soc Open Sci 12(10):251175; preprint arXiv 2311.14642, 2023, CC BY 4.0): their method's mean error stays under 10 m with up to 10 s to the nearest sighting.
  It's a different method from SkillCorner's, which publishes no error figure.
- **Space control** (Playback's "Space control" layer; nothing fitted on this data):
  - **Smooth mode** (default): each team's nearest-player distance dH, dA, home share dA⁴ / (dH⁴ + dA⁴), i.e. the
    logistic of 4 ln(dA / dH): the Voronoi split near the players, softening with distance. Its look (granular, pale
    where contested or far from everyone) follows Ben Griffis' pitch-control frames (@BeGriffis), which Ben gave as the
    reference; the formula is pitchside's own, picked from five variants rendered on one frame (18 Nov).
  - **Influence mode**: the player influence model of Fernández & Bornn 2018, "Wide Open Spaces: A statistical
    technique for measuring space creation in professional soccer" (MIT Sloan Sports Analytics Conference), appendix
    formulas 20-21, with the parameters and formulas of databallpy's `features/pitch_control.py` (Alexander Oonk and
    contributors, MIT licence, https://github.com/Alek050/databallpy): influence radius min(4 + d³/972, 10) m from
    the distance to the ball, speed ratio capped at 13 m/s, axes R(1 ± r) (the paper halves them; databallpy doesn't),
    each player's Gaussian scaled to peak 1, home share sigmoid(home - away). Reimplemented in
    `football/geometry.py` and the player (no code copied); checked against a Gaussian built with scipy. Built on
    18 Nov as the smooth layer, judged too blobby by Ben, and kept as an option.
  - **Voronoi mode**: the dominant region of each player after Taki & Hasegawa 2000, "Visualization of dominant region
    in team games and its application to teamwork analysis" (Computer Graphics International). Polygon clipping:
    Sutherland & Hodgman 1974.
- **Vision cones** (Playback's "Vision" layer): the field-of-view model of Bekkers 2026, "Wide Open Gazes: Quantifying
  Visual Exploratory Behavior in Soccer with Pose Enhanced Positional Data" (MIT Sloan Sports Analytics Conference;
  arXiv 2602.18519; code BSD-3, © UnravelSports), reimplemented; pitchside adds the facing's measured uncertainty.
- **Estimated facing** ("Facing" layer, players without body pose): the rule "face the run above 2 m/s, else the ball"
  and its miss by speed and ball position, from the Analytics Cup entry's idea L (`../2026-11_analytics-cup-2/ideas/
  L-facing-for-all-matches.md`), measured again here on both pose matches.
- **Camera follow and the layer list** follow mplsoccer's unreleased `animate` branch (trails, hulls, lines,
  scoreboard, camera follow), written for the browser.
- **Body pose** (facing, skeleton): SkillCorner's open body pose data for two A-League matches
  (https://huggingface.co/datasets/SkillCorner/opendata-bodypose, MIT), cleaned by the analytics-cup-2 repo.

**Design references**
- Ben Griffis' player report and match dashboard (@BeGriffis): the player and match report layouts, pizza chart,
  role scores, similar players, metric-group balance (see `docs/report-ideas.md` for what came from them).
- Football Manager's look for the app theme (dark navy, condensed type, uppercase labels).
- Paul Tol's colour-blind-safe palettes (vibrant and muted) for teams, categories and formations.
- Barlow Semi Condensed (Jeremy Tribby, SIL Open Font Licence) for type.

**Data and code**
- SkillCorner open data (A-League 2024/25 broadcast tracking, dynamic events, phases of play, xThreat, role labels):
  https://github.com/SkillCorner/opendata. Role labels come with the video from the video supplier, tagged by hand.
- SkillCorner's `viz_tools/SkillCorner_Tracking_Viewer.html` (MIT, © 2020 SkillCorner): borrowed from for the playback
  component's drawing and timing; its notice stays in any file that borrows code.
- Libraries: Streamlit, plotly, DuckDB, pandas, numpy, scipy, pyarrow, mplsoccer (Andrew Rowlinson, Anmol Durgapal),
  matplotlib. mplsoccer's Voronoi checks pitchside's own in the tests.

## Licence

MIT. Code borrowed from SkillCorner's viewer keeps SkillCorner's MIT notice.

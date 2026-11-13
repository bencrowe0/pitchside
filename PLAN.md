# Plan: build "pitchside", the football data viewer

## Context

Ben wants a local app to explore the cleaned Analytics Cup 2.0 data before choosing his question (IDEAS.md "First
steps": a general EDA first, the viewer to support it), and to reuse on other projects later. The features and
decisions are agreed in `projects/2026-11_analytics-cup-2/explore/viewer/SPEC.md` (13 Nov):
- 8 features, on Streamlit, plotly and DuckDB;
- real-time playback with a 0.1×–10× speed slider;
- an optional blue/white/red space-control overlay (Voronoi or smooth);
- team measures with both back-line definitions;
- body-pose facing arrows.

Ben's answers (13 Nov):
- **own repo, named `pitchside`;**
- **built in phases, with Ben trying each on the real data before the next;**
- **highly optimised for caching;**
- **structured so it's easy to repurpose and generalise for other projects.**

Rules that bind it:
- It's not part of the Cup entry: never in the entry's README or requirements.
- It reads the Cup's cleaned data read-only.
- Nothing flows into the entry unless Ben reimplements it there.
- No other data is ever mixed into a Cup view.

Analysis-checklist items that shape it:
- §6: charts chosen by the data, titles that say what's shown, sample and source on the chart, colour-blind-safe
  colours.
- §7: reproducible, pinned versions, README with tools and practices.

Toolkit "Don't rebuild these": ligafooty for animating tracking; databallpy, accessible-space and PitchAura for pitch
control. Checked in phase 0.

## Library research (13 Nov) and one change to the spec

- **streamlit-soccer: not used.**
  - About 10 lines of Python wrapping one d3 file.
  - It loops frames with no play/pause, scrubber, speed control, hover or overlays.
  - Its end-of-clip check is broken, and it's version 0.0.1 from Jan 2025.
- **plotly animation: not used for playback** (the spec change).
  - Speed is fixed per button when the figure is built.
  - Any Streamlit rerun resends the figure and restarts it at frame 1.
  - Python can't read the current frame back.
  - Heatmaps need a full redraw every frame.
  - plotly stays for every static chart: explore, team, timeline, and the paused pitch.
- **Playback: a custom Streamlit component** (`st.components.v2` in Streamlit 1.67: no iframe, no npm build).
  - Plain JavaScript, with d3 and d3-delaunay vendored into the repo.
  - Plays frames in the browser with play/pause, a scrubber and 0.1×–10× speed.
  - Draws overlays and hover, and reports the current frame back to Python.
- **SkillCorner's viewer** (`viz_tools/SkillCorner_Tracking_Viewer.html`, MIT, © 2020 SkillCorner).
  - Canvas playback, scrubber, 0.25×–4× speed, Voronoi and pitch control.
  - The reference to borrow drawing and playback code from; its notice stays in any borrowed file.
  - UX references: SkPy (a replay synced to an event list) and Dynamic Skills Finder (page layout).
- **Versions to pin:** streamlit 1.67.0, plotly 7.1.0, duckdb 2.0.0. DuckDB's `filename` is a virtual column.
- **mplsoccer's animation gallery** (Ben's screenshot) is on an unreleased branch, `animate`: two commits on 27 Oct
  2026 adding `mplsoccer/animation.py` (about 1,500 lines, layer classes) and 13 examples. PyPI's latest is still
  1.8.1. It draws with matplotlib, so it produces files, not interactive playback. Hence the split: the browser
  player for exploring, mplsoccer for clip export.
- **Re-estimating unseen players (Ben's question): not needed in this data.** SkillCorner's estimates already use the
  frames after a player reappears.
  - When a player is seen again, the step is a normal frame step (median 0.17–0.22 m) whatever the time unseen.
  - Of the 522 one-frame jumps over 12 m/s, only 22 happen at reappearance and 13 at disappearance; 280 are between
    seen frames and 207 inside estimated spells.
  - The "teleports" people describe come from providers or loaders that extrapolate only forwards.
  - What forward-and-backward blending can't fix is the estimates' bias (Choi 2026b). That's handled by flags, the
    seen-only checks and the visuals below.

## Where it lives

- **Folder:** `football-analytics/projects/2026-11_pitchside/`, its own git repo (the own-repo rule).
  - Started from `projects/_template/`, which keeps the checklist/toolkit pointer in CLAUDE.md.
  - Listed in football-analytics `.gitignore`.
- **GitHub:** `bencrowe0/pitchside`, private. **Ben creates it**; Claude pushes only on his yes.
- **Portfolio:** `PORTFOLIO.md` tags with `repo:`, plus a row in the football-analytics README (data and tools).
- **Package:** installable (`pyproject.toml`, `pip install -e .`), src layout `src/pitchside/`, tests in `tests/`.
  - Own `.venv`, Python 3.12, pinned `requirements.txt`.
  - CLI: `pitchside run`, `pitchside cache build|status|clear`, `pitchside check-adapter <source>`.
- **Config:** `pitchside.toml` has one `[sources.<name>]` block per data source. It's gitignored because of its local
  paths; `pitchside.example.toml` is committed.

## Structure: layered so each part can be reused on its own

```
src/pitchside/
  core/            generic, nothing football-specific (usable for any tabular data)
    sources.py       Source protocol + registry; capability flags
    tables.py        "tables" sources: a folder of parquet/CSV, a .duckdb file (read-only)
    db.py            DuckDB connection, per-session cursors, query helpers
    cache.py         fingerprints, the on-disk cache, cached-query decorators
    profile.py       per-column profile (type, nulls, distinct, range, sample), cached
  football/        the standard tracking model and everything built on it (no Streamlit)
    model.py         view names, required/optional columns, units, coordinate frame
    contract.py      check_adapter(source): conformance checks every adapter must pass
    adapters/
      skillcorner.py   SkillCorner opendata (the Cup's cleaned files)
      kloppy.py        later: any provider kloppy loads (Metrica, Tracab, StatsPerform...) via one adapter
    geometry.py      orientation per period, back line, block measures, Voronoi, smooth control
    measures.py      team-shape table per frame (2 fps)
    window.py        the JSON payload for one playback window
  player/          the playback component (st.components.v2); usable in any Streamlit app
    __init__.py      pitch_player(payload, overlays, speed, key) -> {"frame", "action"}
    player.js  player.css  vendor/ (d3, d3-delaunay, licences)
  app/             Streamlit pages: thin, call core/football only
    main.py  sidebar.py  pages/{table,explore,pitch_view,team,timeline,moments}.py
    charts.py        explore charts chosen by column kind; plotly pitch for static views
tests/  docs/adapters.md
```

How this makes it reusable:
- **Three layers, one direction of dependency:** app → football → core.
  - `core` works on any tables: a later non-tracking project gets the table and explore pages from config alone.
  - `football` is plain Python, importable from notebooks and other projects' code (e.g. the measures or the Voronoi).
  - `player` drops into any Streamlit app.
- **Standard model:** metres, origin at the centre spot, x along the pitch, frame rate per match. Adapters convert
  into it, so geometry, measures and pages never branch on provider.
- **Capabilities:** each source declares what it has (tables, tracking, events, phases, facing, pose, camera view).
  Pages show only the features a source supports (no facing toggle without `facing`; event-only data gets tables and
  event maps, no playback).
- **Adapter contract:** `check_adapter()` checks views, columns, types, units, frame continuity and on-pitch counts.
  `pitchside check-adapter cup` runs it, and pytest runs it on every configured source. A new provider means one
  adapter file that passes the contract; `docs/adapters.md` says how.
- **Generalising:**
  - **Built now:** the SkillCorner adapter.
  - **Designed for, built later:** a kloppy adapter (one adapter covering every provider kloppy loads), which is the
    main generalisation route. It's added when a second tracking project needs it, with a tracker item.
  - **Generic tables source:** a folder of parquet/CSV or a `.duckdb` file. It covers any project's tables
    immediately (e.g. `football.duckdb`, in its own source, never mixed with Cup views).

## Caching (optimised throughout)

Five levels, each keyed so it can't serve stale data:

1. **Fingerprints.** Each source's fingerprint is a hash of its files' paths, sizes and modification times (and the
   cleaning commit, where the source has a log). Every cached item is keyed by (source, fingerprint, parameters), so
   re-cleaning the Cup data invalidates exactly what depends on it.
2. **Disk cache** (`.cache/<source>/<fingerprint>/`, parquet; built on first use with a progress bar, or all at once
   by `pitchside cache build`):
   - **frame-sorted positions:** one file per match, sorted by frame, in row groups of about 25k rows. The Cup's
     players files are sorted by player and then frame, so a frame-range query has to scan the whole match. Sorted by
     frame, DuckDB's row-group statistics skip to the window and a ±5 s read touches about 1% of the file;
   - small dimension tables: matches, teams, lineups (from `match.json`), phases;
   - a slim event index (id, match, frames, type, subtype, team, player, flags, time) for the event finder;
   - column profiles per table (completeness, ranges, distinct values; events by event type), so table pages open
     instantly;
   - team-shape measures at 2 fps per match.

   Old fingerprint folders are removed by `pitchside cache clear --stale`.
3. **Process memory** (Streamlit):
   - one DuckDB connection per source via `st.cache_resource`, with a `cursor()` per session;
   - dimension tables and profiles via `st.cache_resource`, shared and read-only;
   - query results via `st.cache_data`, keyed by SQL and parameters, with `max_entries` and `max_size` (Streamlit
     1.67) so memory stays bounded;
   - the current match's frame-sorted positions held in an LRU of 2 matches.
4. **Reruns kept small:** `st.fragment` around the pitch view, event finder and timeline, so a widget there reruns
   only that fragment, not the page. Sidebar state lives in `st.session_state`.
5. **Browser:** a window's payload is sent once (about 300 frames × 23 objects). Playing, scrubbing, speed changes and
   overlay toggles run in JavaScript with no Python rerun. Overlay geometry is computed in the browser per frame, and
   each payload is cached by (match, window, columns) on the Python side.

Targets (checked in verification):
- opening a match: under 1 s once its cache is built;
- loading a ±5 s window: under 200 ms;
- table and explore pages on all 20 matches' positions (about 19 M rows): DuckDB aggregates only, never the full table
  in pandas.

## Phases (Ben tries each before the next)

**Phase 0: setup, library check, spec update**
- Folder from the template, `git init`, venv, pinned requirements (streamlit, plotly, duckdb, pandas, numpy, scipy,
  pyarrow, pytest), `pyproject.toml` with the CLI, `.gitignore` (`.venv/`, `.cache/`, `pitchside.toml`), and the
  football-analytics `.gitignore` line.
- Library check into the README and toolkit:
  - streamlit-soccer: rejected (reasons above).
  - SkillCorner viewer: borrowed from.
  - ligafooty: check whether it's embeddable.
  - mplsoccer `Pitch.voronoi` vs scipy for the static view.
  - databallpy, accessible-space, PitchAura: noted only (pitch-control models stay out of the viewer).
- Cup `SPEC.md`: playback moves to the custom component; caching and layering noted.
- Ben: create `bencrowe0/pitchside` (private).

**Phase 1: core, data layer, cache, table and explore pages** (features 1–4)
- `core/` sources, db, cache, profile; `football/model.py`, `contract.py`, the SkillCorner adapter.
  - Reads the Cup's `data/clean/`, `match.json` and phases CSV.
  - Doesn't import the Cup's `ac2`.
  - Drawing uses `x_s`/`y_s`, tables use raw `x`/`y`, events use `*_trk`.
- Cache levels 1–3 for positions, dimensions, event index and profiles; `pitchside cache build|status|clear`.
- Sidebar: source → match (or all) → team, half, phase of play; these become SQL `WHERE` clauses.
- **Table page:**
  - rows, columns and file size;
  - completeness per column (events: by event type);
  - column filters (numeric range keeps NULLs unless asked; multiselect for categories);
  - the first N rows;
  - CSV export of the filtered rows.
- **Explore page:**
  - pick 1–3 columns, and the chart follows their kinds (histogram, scatter, box, bar, line);
  - colour or group by team, phase or event type;
  - sample cap, with the sample size on the chart.
- **SQL page** (added 13 Nov at Ben's request): DuckDB SQL over the source's views, read-only (one SELECT-style
  statement; writes, ATTACH, COPY, INSTALL and settings blocked by `core/sqlguard.py`), a schema list per view,
  example queries, first 10,000 rows shown, CSV up to 1,000,000.
- Also tried on a generic source (one `football.duckdb` table) to prove the core is generic.
- Tests:
  - the contract passes for the Cup source;
  - row counts equal the parquet files;
  - filters build the right SQL;
  - a fingerprint change invalidates the cache;
  - a frame-window query reads only the expected row groups.
- **Ben tries:** browse events and players for a match; completeness by event type; a few explore charts.

**Match report (proposed 13 Nov after Ben's example, a match dashboard by @BeGriffis; Ben chose it before phase 2,
13 Nov). First version built 13 Nov; reworked the same day after Ben's feedback (larger panels, shape in and out of possession, player focus, player and team report pages, comparisons, noise marks; see CLAUDE.md decisions and `docs/report-ideas.md`):** `football/report.py` (numbers), `football/report_fig.py` (figure),
`app/pages/report.py`. Built: everything below except zone-to-zone pass flows, average shape in and out of possession,
and line height and block length per phase (these wait for phase 4's measures). Changes from the spec: goals come from
the events' running score (the goal labels missed or mis-credited 4 of 20 matches); the pass network uses the team's
longest spell with an unchanged XI (one team changed at 13'); team colours are a colour-blind-safe pair, not kits;
shots are unweighted (`xshot` is only on engagements, so not used).
- **What:** one page per match with a summary table and pitch panels for both teams, rendered with mplsoccer as one
  figure (downloadable as PNG, so it can be shared) plus the numbers as a table.
- **Header:** teams, score, date, kit colours.
- **Summary table**, all from the cleaned SkillCorner data:
  - possession %, from frames by possession team;
  - field tilt: share of possession time with the ball in the opponent's final third;
  - passes completed/attempted, into the final third, into the box;
  - line-breaking passes (first, second-last, last line);
  - runs in behind (made, targeted, received);
  - shots (possessions ending in a shot) and goals;
  - SkillCorner xThreat of completed passes;
  - high regains, counter-press regains, PPDA (opponent passes in their own 60% per defensive engagement there);
  - crosses (wide channel into the box), corners, fouls (from game interruptions and end types);
  - from tracking only: distance covered, high-speed running, average line height and block length per phase.
- **Pitch panels per team:**
  - pass network on **average positions from tracking** in possession (sturdier than event averages), edges for
    completed passes passer → receiver, node size by touches;
  - xThreat start zones;
  - passes in the final third, into the final third, into the box (complete/incomplete);
  - shot map. **No xG exists in SkillCorner's open data**, so it's shots and goals only, sized by nothing or by
    SkillCorner's `xshot` (labelled clearly);
  - defensive actions (on-ball engagements by outcome, high-regain zone);
  - zone-to-zone pass flows;
  - average shape in and out of possession (formation lines);
  - a game-control timeline: rolling difference in xThreat (or territory) with goals marked.
- **Caveats on the page:** estimated positions shape tracking averages (seen share shown); SkillCorner's pass events
  come from player possessions, so passes without a recorded possession are missing.

**Phase 2: playback component and pitch view** (feature 5 without overlays)
- **Spike first, at most half a day:** a minimal v2 component playing 100 frames of 23 dots with play/pause and
  speed. If v2 doesn't hold up, fall back to the v1 iframe API (same JavaScript), and only then to plotly frames with
  fixed speed buttons. Report which before going on.
- **Event finder:** filters on type, subtype, team and flags (line breaks, runs in behind, targeted/received), from
  the cached event index.
- **Pitch at the event:**
  - 22 players in kit colours (fallback blue/red), estimated players hollow;
  - hover: name, role, number, seconds unseen;
  - the ball (height on hover), the camera's view as a light patch, the event arrow, attacking direction.
- **Window:** ±5 s, widening to ±30 s.
- **Speed slider:** 0.1×–10× on a log scale, 1× in the middle, driven by the real clock. At speed s the player shows
  the data frame at elapsed time × fps × s, so 1× is real time, slow speeds hold frames and fast speeds skip them.
  Drawing is capped at the screen's refresh rate.
- **Pause** reports the current frame to Python.
- Tests:
  - `window.py` output (frame count, 22 on-pitch players, metres);
  - the timing rule mirrored in Python and tested: 1× → 10 data frames a second, 0.1× → 1, 10× → 100 shown at
    ≤ 60 fps.
- **Ben tries:** runs in behind at 1×, 0.5× and 4×; hover; estimated players.

**Phase 3: overlays** (rest of feature 5), drawn per frame in the browser. A multiselect of layers, all off by
default, modelled on mplsoccer's new animation gallery (the unreleased `animate` branch; see "Clip export"):

| Layer | What |
|---|---|
| Trails | Fading tail of each player's last 2–5 s |
| Formation lines | Each unit joined: back line, midfield, attack. Units from lineup roles, or grouped by depth (switch) |
| Back line | The four deepest outfielders joined; switch to named defenders |
| Block outline | Convex hull of the 10 outfielders |
| Velocity arrows | 1 s ahead |
| Facing | Half-circle marker. Real on the 2 pose matches; estimated elsewhere, drawn lighter and labelled |
| Vision cones | Field of view around facing, blurred by facing uncertainty (below) |
| Camera footprint | The patch of pitch the broadcast camera shows |
| Voronoi / pitch control | Blue/white/red, as below |
| Ghost | Phase 3: the same players 1–3 s earlier (adjustable); phase 4 adds the typical shape |
| Scoreboard | Clock, score, phase of play, event |

Display options (not layers): camera follow (zoom and pan with the ball or a chosen player), vertical pitch.

**Estimated positions, shown honestly** (always on, adjustable):
- Estimated players are hollow, with opacity fading as `unseen_s` grows, so long-unseen estimates look less certain.
- Hover shows "estimated, unseen for N s".
- An optional "uncertainty halo" widens with time unseen, labelled as an assumption. It uses published error growth
  (Penn et al. 2025): no SkillCorner figure exists.
- A "seen only" switch hides estimated players. Team overlays (back line, hull, Voronoi) then show "incomplete" rather
  than drawing from a partial team.
- Drawing uses smoothed positions; the 522 flagged one-frame jumps are drawn interpolated across the flagged frames
  and marked. This is display only: the data isn't changed.

**Vision cones and estimated facing:**
- Facing comes from the `facing` table where the source has it (crisp).
- Elsewhere it's estimated with "movement above 2 m/s, else face the ball", plus an uncertainty interval. The
  intervals come from the miss distribution measured on the 2 pose matches, by speed band and by whether the ball is
  behind the player. A calibration table is built once from any source with pose, and cached.
- The cone is a field of view (default ±60° attentive, up to ±90°, adjustable) convolved with the facing
  distribution. Each direction is shaded by its chance of being in view, so uncertain facing shows as a blurred cone.
  Length defaults to 30 m and narrows with speed.
- When idea L's facing model (tracker F1) exists, its prediction intervals replace the interim table through the same
  interface.
- **Space control, blue/white/red:**
  - **Voronoi:** d3-delaunay cells clipped to the pitch, tinted by team, with white boundaries.
  - **Smooth:**
    - On a 1 m grid, take each team's nearest-player distance; control is the logistic of the difference, with a
      display scale (default 2 m, adjustable).
    - Optionally, project positions 0.5 s ahead by velocity.
    - Drawn on a canvas under the players; white means 50/50.
    - It's a visual aid with no parameters fitted on data.
  - The paused plotly view computes the same layers in Python (scipy plus the same formula), and a test checks the two
    agree.
- **Facing arrows** where the source has `facing` (the Cup's two pose matches), plus a side panel showing the
  selected player's skeleton from `pose_joints` at the nearest pose frame.
- Tests: Voronoi cells cover the pitch area exactly once; control is 0.5 on the bisector of two players; Python and
  JavaScript agree on one frame.
- **Ben tries:** the overlays on a few moments; colours against the Ben Griffis reference.

**Phase 4: team page, match timeline, saved moments** (features 6–8)
- **Measures** (`measures.py`, disk-cached): at 2 fps, for the team out of possession, oriented to defend
  x = −length/2 (from `home_team_side`):
  - last-line height (deepest four; named defenders);
  - block length and width;
  - line flatness;
  - the seen share of the players used.

  The logic of the Cup's `scripts/explore_shape.py` and `diagnose.py` `backline()` is rewritten against the standard
  model, with no kloppy.
- **Team page:**
  - distributions by out-of-possession phase;
  - matches and seen share shown on each chart;
  - channels opponents progress through;
  - both back-line definitions side by side.
- **Match timeline:**
  - line height and block width through the match per team, with events marked;
  - clicking a marker (`on_select`, event id in `customdata`) goes through `st.session_state` and `st.switch_page` to
    the pitch view.
- **Saved moments:**
  - the pitch view's save button writes match, frame (the player's last reported frame), event, window and a note to
    `moments/<source>.csv`, committed (Ben's notes, no data);
  - a page lists the moments and reopens one.
- **Typical-shape ghost:** the average position of each role, given the ball's zone (a 6×4 grid) and the team's
  out-of-possession phase. It's computed across the team's matches, with a switch to the league average because
  teams have only 1–7 matches. It's cached with the measures and drawn faded, so whoever is out of their usual spot
  stands out. This follows the data-driven ghosting idea (Le et al. 2017) using averages. A model-based "ideal
  positions" ghost is logged as an idea, not built.
- Tests: orientation flips with the period; measures on a synthetic frame; moments round-trip; the ghost on a
  synthetic team equals its mean shape.
- **Ben tries:** compare teams, open a timeline, save and reopen moments, toggle the ghosts.

**Phase 4b: clip export** (Ben, 13 Nov: yes)
- An "Export clip" button renders the current window, with the ticked layers and display options, using mplsoccer's
  `animate` and its layer classes (AnimationScatter, Trail, Hull, Lines, Arrows, Surface, Polygon, Scoreboard,
  Follow).
- Output goes to `output/clips/<source>_<match>_<frame>_<layers>.mp4`, with a sidecar `.json`: source, match, frames,
  layers, mplsoccer commit, pitchside commit.
- **MP4 by default:** H.264 at the data's 10 fps (option: 25 fps with interpolated positions, for smoother video).
  Small, smooth, and what X, YouTube and video editors take; this is the format for the Cup video.
- **GIF as an option** for README and GitHub loops: at most 10 s, at most 10 fps, smaller pitch. Gradients (pitch
  control) band in GIF's 256 colours.
- ffmpeg comes from the `imageio-ffmpeg` package (a bundled binary, set as matplotlib's `animation.ffmpeg_path`), so
  nothing needs installing system-wide.
- Rendering runs in the background with a progress bar; a 30 s clip is expected to take 20–60 s.
- **Guards, because the branch isn't released:**
  - Pinned to the exact commit SHA (`git+https://github.com/andrewRowlinson/mplsoccer@<sha>`), never the branch
    name.
  - A wheel built from that commit is kept in `vendor/wheels/` (MIT, licence included), so a reinstall works even if
    the branch is rebased or deleted.
  - An optional extra (`pip install -e .[export]`). The viewer runs without it; the button is disabled with a reason
    if the import fails.
  - Every mplsoccer call goes through one module (`pitchside/export.py`), so an API change touches one file.
  - A slow-marked pytest renders a 10-frame clip with every layer, to catch breakage when the pin moves.
  - The tracker holds an item to switch to the PyPI release once one ships, then rerun that test.
  - Never added to the Cup entry's requirements (it's unreleased); the entry uses released mplsoccer only.
- Each layer is drawn twice (browser and export). Shared geometry code in `football/geometry.py` and agreement tests
  keep them the same.

**Phase 5: finish**
- **Docs:** README (what it is, how to run, config, caching, adapters, screenshots, tools, practices applied),
  CLAUDE.md, `docs/adapters.md`.
- **Portfolio:** `PORTFOLIO.md` tags, then `python tools/skills_matrix.py` and commit `SKILLS.md`.
- **Toolkit:** rows for Streamlit, plotly and DuckDB SQL now ✅ (pitchside); the football-analytics README row.
- **Cup:** `SPEC.md` points to the repo.
- **Tracker:** items for the kloppy adapter and for switching mplsoccer to its PyPI release (and anything left).
- **Ideas:** a model-based ghost (where defenders "should" be), linked to A, H and D.

## Critical files

- **New:** `football-analytics/projects/2026-11_pitchside/` (layout above).
- **Read only:**
  - Cup `data/clean/<id>_{frames,players,events,pose_*,facing}.parquet`;
  - SkillCorner `match.json` (lineups with `playing_time` frames, kit colours, `home_team_side`) and
    `phases_of_play.csv`;
  - `viz_tools/SkillCorner_Tracking_Viewer.html` (reference).
- **Logic to reuse (rewritten, not imported):**
  - Cup `scripts/explore_shape.py` (block measures, orientation);
  - `scripts/diagnose.py` `backline()`;
  - `src/ac2/cleaning.py` `_heading()`.
- **Edited elsewhere:**
  - football-analytics `.gitignore`, `README.md`, `notes/toolkit.md`, `SKILLS.md`;
  - Cup `explore/viewer/SPEC.md`.

## Verification

- **Tests:** `pytest` after each phase (contract, cache invalidation, geometry, timing, JavaScript/Python agreement,
  round-trips).
- **In the browser:** `pitchside run`, opened in the browser pane; walk each phase's checks on real data with
  screenshots, then Ben tries the same.
- **Cross-checks with the Cup's own numbers:**
  - row counts per match;
  - event completeness against the `qc/` reports;
  - a run in behind's back-line height against `output/backline_moments.csv`;
  - facing arrows against the `facing` rows.
- **Playback timing:**
  - at 1×, a 10 s window plays in 10 s (±0.5 s);
  - at 0.1×, the frame counter moves 1 a second;
  - at 10×, the window ends in about 1 s;
  - scrubbing and speed changes don't restart playback.
- **Clip export:**
  - a 10 s window exports to MP4 and GIF, each with a sidecar;
  - the exported layers match the browser's on the same frame (checked visually and by the shared-geometry tests);
  - with the export extra uninstalled, the app still runs and the button explains why it's off.
- **Estimated positions:** on a known long unseen spell, the player fades and the halo widens; "seen only" marks team
  overlays incomplete; the flagged jumps draw smoothly and are marked.
- **Caching:**
  - the second open of a match is under 1 s;
  - window load is under 200 ms;
  - after touching a cleaned file, `pitchside cache status` shows the source stale and rebuilds only what depends on
    it.

## Housekeeping before phase 0

- Done 13 Nov: `fewer-permission-prompts` run; allowlist in the base folder's `.claude/settings.json`.

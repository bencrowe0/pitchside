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

**Revised 17 Nov:** after phase 1, the match, player and team reports and the positions and formations work were built
(13–17 Nov, six rounds of Ben's feedback). What they settled became the "House protocol" below, and phases 2–5 were
rewritten to follow it ("Phases 2–5, rewritten 17 Nov"). Ben asked for this.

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
  - Plain JavaScript, no libraries (d3 and d3-delaunay were planned; not needed, 18 Nov: README library check).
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
    player.js  player.css  (no vendored libraries: 18 Nov)
  app/             Streamlit pages: thin, call core/football only
    main.py  sidebar.py  pages/{table,explore,pitch_view,team,timeline,moments}.py
    charts.py        explore charts chosen by column kind; plotly pitch for static views
tests/  docs/adapters.md
```

As built by 17 Nov (differences from the tree above):
- Page scripts live in `app/views/` (a `pages/` folder broke cold starts).
- The reports added these modules:
  - `football/`: `frames.py` (chart contracts), `stats.py`, `takeaways.py`, `report*.py`, `positions.py`,
    `formations.py`, `formation_detect.py`;
  - `app/`: `pitch.py` (plotly pitch kit), `report_ui.py`, `nav.py`, `prefs.py`, `saved.py`, `widgets.py`,
    `*_charts.py`.
- `geometry.py`, `measures.py`, `window.py` and `player/` are still to come (phases 2–4).
- Phase 2 adds `pitchside/style.py` for the theme tokens.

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
5. **Browser:** the player gets 30 s chunks of frames, never the whole match (phase 2, "Loading"). Playing, scrubbing,
   speed changes and overlay toggles run in JavaScript with no Python rerun. Overlay geometry is computed in the browser
   per frame, and each chunk is cached by (fingerprint, match, chunk) on the Python side.

Targets (checked in verification):
- opening a match: under 1 s once its cache is built;
- building a 30 s chunk: under 100 ms; a payload of three chunks: under 600 KB;
- table and explore pages on all 20 matches' positions (about 19 M rows): DuckDB aggregates only, never the full table
  in pandas.

## House protocol for every new feature (from phase 1 and the report rounds, 13–17 Nov)

Six rounds of Ben's feedback on the reports, then positions and formations, settled how pitchside looks, behaves and
is built. Every feature from phase 2 on follows this, so a new page feels like the old ones and Ben doesn't have to ask
for the same fixes again. Where a phase below departs from it, the phase says why. The detail behind each rule is in
CLAUDE.md "Decisions".

**Look**
- **One theme.** Colours and font come from the theme tokens (`BG`, `PANEL`, `CARD`, `LINE`, `TEXT`, `MUTED`,
  `ACCENT`, Barlow Semi Condensed). Phase 2 moves the tokens out of `app/theme.py` into a Streamlit-free
  `pitchside/style.py`, so the player's canvas and exported clips read the same values without breaking the layering.
- **Colours keep one meaning everywhere** (all colour-blind safe):
  - the chosen subject is cyan (`MAIN`) and the compared ones orange, pink, yellow and teal (`COMPARE`), in that order;
  - the two teams use the match report's pair, not kit colours (kits clash on navy and with each other);
  - metric categories have one colour each (`report_charts.CATEGORY`, `TEAM_CATEGORY`);
  - formations get Paul Tol's light set, assigned per chart with the most frequent first;
  - heat uses one scale (`pitch.HEAT`);
  - comparisons are green, yellow and red (`report_ui.CMP`), with ▲ ▼ ≈ ("about level" = within a quarter of the
    group's standard deviation, `takeaways.LEVEL_SD`).
- **Players are "#9 Name"** (`frames.label`), with the shirt number inside every player dot. Circles are nudged apart
  where they would overlap (`pitch.spread`), and hover keeps the true spot.
- **Hover:** one floating hover layer above the page (`theme.HOVER_JS`); long texts are wrapped (`pitch.wrap_hover`).
  Anything not drawn by plotly (the player) uses the same box style.
- **Pages:**
  - the subject goes in a header strip with chips (`report_ui.hero`);
  - pages are split into sections (`report_ui.section`), and only the chosen one is computed;
  - each chart sits in a card with its takeaways under it (`report_ui.chart`, `card`, `heading`).
- **Titles say what's drawn and on what sample** (`pitch.base_layout` title and subtitle lines; checklist §6).
  Pitches are drawn to scale (`scaleanchor`) and never stretched.
- **No clutter:** add only what a section lacks (Ben, 16 Nov). Captions say what was left out and why (e.g. minutes are
  in-play only).

**Interaction**
- **Choices:**
  - several choices: `widgets.pick_many`, never Streamlit's tag multiselect;
  - defaults are set through `widgets.init`;
  - choices survive page switches (`keep_state`) and closing the browser (`prefs`);
  - changing a default means a new key suffix (e.g. `_labels2`), so an old saved value can't override it.
- **Keys:**
  - each page's persisted widgets share one prefix (`rp_`, `pl_`, `tm_`; Playback, inside the match report, uses
    `rp_pb_`);
  - selectable charts and tables start `ch_`, and buttons `btn_`, so `keep_state` doesn't swallow them.
- **The subject is in the URL** (`nav.url_subject` before the selector, `nav.url_write` after it), so the browser's
  back button steps through what was opened and a bookmark reopens it.
- **Click-through:**
  - points carry `(kind, id)` customdata;
  - `nav.clicked` reads a click and `nav.action_bar` offers the next step;
  - every page calls `nav.here()` first;
  - pages switch only in `nav.run_pending()`, never by calling `st.switch_page` directly.
- **Saved things** go in a JSON file beside `pitchside.toml` (gitignored), like `saved.py`'s charts.

**Data and code**
- **Layering:** `app` → `football` → `core`; pages stay thin; nothing branches on the provider.
- **Every chart takes a contract frame** from `football/frames.py` (`frames.check`), never a database. Optional columns
  switch features on, so another source plugs in by filling them.
- **Takeaways come from the same frame** (`football/takeaways.py`):
  - two to four items, one per line, each with a number;
  - the last compares with a median (`vs_group` for players, `vs_league` for teams), shown as a table with a rank or
    percentile.
- **Caching** (measure first, with the `tests/test_pages.py` harness):
  - frame builders are memoised per (database, match);
  - derived tables go under `.cache/<source>/<fingerprint>/<name>/`;
  - figures are cached with `pitch.cache_figures`, and callers never change a returned figure;
  - a `VERSION` constant is bumped when a definition changes.
- **Honest numbers** (checklist §3 and §5):
  - before a reading is shown, check it repeats (odd vs even matches or instances, alternate matches, split-half
    reliability). Readings that didn't repeat were dropped: per-instance shapes, and unweighted role scores;
  - show intervals and mark noise (grey ⚠, hatching);
  - where two definitions compete, the default is the one that repeats better (the SkillCorner label stays the role
    default);
  - SkillCorner's role labels are tagged by hand: use them as a check, not the truth;
  - estimated positions always look estimated.
- **Library first, then credit:**
  - check the toolkit's "Don't rebuild these" before writing a method by hand, and update the toolkit row;
  - every borrowed method, code, design or data source goes in the README's "Credits and sources" and the module
    docstring.

**Process**
- **Plans:**
  - each phase gets a `plan-v2` plan in `docs/plans/` (status board, handover, logs);
  - confer points: C1 = the plan; C2 = an early look at the first page in a new style, before it's copied elsewhere;
    C3 = the end;
  - parked items go in `docs/plans/PARKED.md`; ideas that need more data in `docs/report-ideas.md`; ideas worth a Cup
    question in the Cup repo's `ideas/` (as idea O was).
- **Feedback rounds are part of the phase.** Each area so far took 4–6 rounds. A phase is done when Ben has tried it
  and the round's fixes are in, with each round logged in CLAUDE.md ("all built") and on the Roadmap page.
- **Checks:**
  - `pytest` after each task; `tests/test_layout.py` compile-checks every view; `tests/test_pages.py` runs the real app
    (point `prefs._path` at a temp file);
  - an agreement test wherever two implementations draw the same thing (Python and JavaScript, browser and clip);
  - a look in the browser pane: the background server is on port 8601, so use `preview_start` with the URL, and run
    `pitchside restart` after editing a module.
- **Committing:**
  - one commit per round, staged by name, with LF line endings (`newline="\n"`);
  - push only on Ben's yes;
  - at the checkpoint, update the README status table, the Roadmap page and tracker item F3.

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

### Phases 2–5, rewritten 17 Nov

The reports, positions and formations were built between phase 1 and phase 2 (13–17 Nov). That changed the phases
that follow:
- **Way in:** the reports become the main route into playback, through "Play this moment" on any event they draw.
- **House protocol:** the pitch view follows it (above), so it looks, clicks and bookmarks like the reports.
- **Phase 4 shrinks.** The team page, back line and length against the league, block shares and formations per phase
  exist already. The typical-shape ghost is mostly `formation_detect`'s role shapes, so it moves up to phase 3.
- **Phase 5 shrinks:** credits, portfolio tags and the README status are already kept current.

When: Claude's suggestion (17 Nov) is to start phase 2 once the Cup question is picked (~20 Nov), because the Cup comes
first and the player supports its EDA. Ben decides.

**Phase 2: pitch view and playback** (feature 5 without overlays)
- **Status (17 Nov):** built up to C2: the spike, `style.py`, the window contracts and `football/window.py`, the
  chunked player with the match strip and navigation, the pitch view and its takeaways, with tests. After Ben's first
  look (17 Nov) the pitch view became the match report's **Playback** section (`app/playback_ui.py`) instead of its
  own page: playback is always one match, and the report already picks it, keeps it in the URL and has Back. Ways in
  open it with `nav.play(source, match, frame)`. Left: the ways in ("Play this moment" in the reports, the event
  finder, player focus moments). The decisions made while building are in CLAUDE.md (17 Nov entries).
- **Spike first, at most half a day:** a minimal `st.components.v2` component playing 100 frames of 23 dots with
  play/pause and speed. The spike must also show three things:
  1. the component takes the style tokens and the shared hover style;
  2. a rerun elsewhere on the page doesn't restart playback;
  3. it can report a click on a dot back to Python.

  If v2 doesn't hold up, fall back to the v1 iframe API (same JavaScript), and only then to plotly frames with fixed
  speed buttons. Report which before going on.
- **Style tokens:** move them into `pitchside/style.py` (no Streamlit); `app/theme.py` imports them. The player and
  phase 4b's export read the same values.
- **Data:** a `window` contract in `football/frames.py`, built by `frames.window(db, mid, f0, f1)`:
  - required columns: frame, time, period, player id, team id, shirt number, `x_s`/`y_s`, `unseen_s`, and the ball's
    x, y, z and detected flag;
  - optional columns: speed, facing;
  - `football/window.py` packs it into the player's payload in 30 s chunks (below). It reads the frame-sorted cache
    from phase 1 and is memoised per fingerprint.
- **Loading (measured 17 Nov on match 1874553):** reading is cheap and the browser payload isn't, so the player is fed
  in chunks:
  - reading from the frame-sorted cache takes 23–35 ms for any span up to a half (DuckDB reads only the row groups
    holding those frames; the whole match is 57 ms), so reading isn't what costs;
  - the payload grows with the span: about 5.4 KB per second of play. 10 s is 54 KB and 11 ms to build; 60 s is
    327 KB and 38 ms; 5 min is 1.6 MB and 182 ms; a half is 20 MB and 14 s. Sending a whole match is ruled out;
  - so playback runs on **30 s chunks aligned on frame numbers** (chunk k is frames 300k to 300k + 299 at 10 fps).
    Each chunk is built once and cached with `st.cache_data`, keyed (fingerprint, match, chunk). The payload carries
    the chunk holding the playhead and one either side (90 s, about 490 KB);
  - when the playhead enters a new chunk, the player sends its number to Python (a state value, like `frame`). Python
    sends the shifted set, and the 30 s ahead is already in the browser, so playback never waits. Positions are keyed
    by frame number and the payload id is (match, half), so a new set never resets playback;
  - the scrubber covers the whole half. Scrubbing into frames not loaded yet shows "loading" and holds the clock until
    they arrive: time held, never skipped;
  - a rerun with the same chunks resends nothing large: Streamlit keeps messages of 10 KB or more in the browser by
    hash (`global.minCachedMessageSize`, `runtime/forward_msg_cache.py`) and sends a reference;
  - each chunk set stays inside one half, with frames that have no tracking kept as empty rows. `check_payload`
    rejects any gap in the frame numbers, because the timing rule counts frames as time;
  - JSON with positions to the centimetre. v2 can also send a DataFrame as an Arrow blob; that's only worth it if
    chunks grow, after measuring the browser's parse time.
- **Match report section "Playback"** (`app/playback_ui.py`, widget prefix `rp_pb_`; was the page `views/pitch.py`
  with prefix `pv_` until 17 Nov):
  - the URL holds `?match=&frame=` (and `&event=` when opened from one; `span` was dropped on 17 Nov: chunks play on through the half, so a moment needs no span), so back and bookmarks work;
  - `report_ui.hero` shows the match, the score at that moment, the clock and the phase of play as chips;
  - **the player sits in a card:**
    - dots in the team pair with the shirt number inside;
    - estimated players hollow, fading as `unseen_s` grows;
    - the ball, with its height on hover;
    - the camera's view as a light patch, the event arrow, and the attacking direction;
    - a "same attacking direction" switch, as on Explore;
  - **hover:** "#9 Name", the match role (`formation_detect.match_roles`) with the SkillCorner label beside it, speed,
    and seconds unseen;
  - **controls:** play/pause, a scrubber, and the speed slider (0.1×–10× on a log scale, 1× in the middle, driven by
    the real clock: at speed s the player shows the data frame at elapsed time × fps × s, with drawing capped at the
    screen's refresh rate). Playback covers the whole half, loaded in chunks as above;
  - **getting around the match** (Ben, 17 Nov), all in the browser. Only a jump into a chunk that isn't loaded asks
    Python for anything:
    - **match strip** under the pitch, the whole match at a glance (both halves side by side; the other half dimmed,
      and a click or event jump there switches half: 17 Nov, a one-half strip showed Ben 3 of 5 goals):
      - possession as a band in the team colours;
      - stretches with no tracking in grey;
      - markers for goals (⚽), shots, line-breaking passes, runs in behind and regains, with the types to show ticked
        beside it;
      - hover a marker for "#9 Name, shot, 34:12"; click anywhere on the strip to go there;
    - **jump to a key event:** a marker click, or the previous and next buttons (keys `[` `]`), lands a lead-in before
      the event: 5, 10 or 30 s (30 s by default, Ben's figure). "Stop at the event" (on by default) pauses on the
      event's frame, so the lead-in plays and the moment holds for a look;
    - **skip:** −10 s and +10 s buttons; keys ← → for 5 s, Shift+← → for 30 s, and `,` `.` for one frame while paused;
    - **speed:** the 0.1×–10× slider. Double-click it for 1×; keys `<` `>` step through 0.25×, 0.5×, 1×, 2× and 4×;
    - **skip stretches with no tracking** (on by default): playback jumps over broadcast replays and camera cuts, and
      the clock shows the jump. 26% of Cup frames have no tracking, so this saves about a quarter of the watching;
    - **go to a time:** first or second half, and a box that takes a match time such as "63:20";
    - **replay** (key R): back to the lead-in of the last event jumped to;
    - keys work only while the player has focus (clicked or tabbed into), so they never take keys from a text box;
    - **cost (measured 17 Nov):** the strip's data is about 590 possession and tracking runs plus about 200 key events
      per match: 29 KB, built in 30 ms, once per match and cached. A jump within the 90 s already loaded is instant; one
      further away loads its chunks in a single Python rerun (about 0.1 s, then cached). Target: under 300 ms from
      click to picture;
  - **pausing** reports the frame to Python and updates the URL. Clicking a dot reports `("player", id)`, which opens
    `nav.action_bar` (player report, "player focus, this match", compare);
  - **takeaways** under the card (`takeaways.moment`), each with a number:
    - who has the ball and how long since possession changed;
    - the defending team's back line height at that frame against its average in this phase of play (the same
      definition as the Formations strips);
    - how many defenders are goal-side of the ball.
- **Ways in** (designed 17 Nov after Ben's first look; Playback is the match report's section, so every way in ends
  there through `nav.play`, and Back returns to where the click came from):
  - **One idea of a moment: an event.** Every event row the charts draw already carries its SkillCorner `event_id`
    (passes, carries, shots, goals, engagements, regains, runs; ids are never empty and unique within a match: 94,361
    Cup events checked). So a moment is (match, event id), not a frame: from the id, `window.event_moment(db, match,
    event)` reads its frames, period, type and coordinates, and Playback works out the rest. Goals not credited to an
    event (no id) fall back to (match, frame).
  - **What playing a moment does,** the same from every way in:
    - start a lead-in before the action begins (the event's `frame_start`: when he got the ball, started the run or
      engaged), using the lead-in chosen in the player (5, 10 or 30 s, default 30);
    - stop where the action ends (`frame_end`: the pass or shot leaving his foot, the end of the run, carry or
      engagement), when "Stop at the event" is on;
    - draw the action's arrow (start to end, in the tracking frame, team colour, faint until it happens), whether or
      not the event is one of the strip's five marker types; the seek carries it as a one-off marker;
    - put the moment in the URL (`?match=&frame=&event=`), so a bookmark redraws the arrow too.
  1. **"Play this moment" on the report charts.** Each event point's `customdata` grows from `("player", id)` to
     `("player", id, "event", match, event id)`: the player stays first, so clicking still opens his report or
     comparison, and `nav.moment_of(click)` reads the rest. `nav.action_bar` then adds a **Play this moment** button
     (`nav.play`). Hover text ends "click to play". The charts:
     - **match report:** shots; goals (⚽ on game control and xThreat flow); most threatening passes; entries into the
       final third and box (passes and carries, which carry no click-through today); engagements; and the same charts
       in player focus;
     - **player report** (across matches, so the moment's match comes from each row's `match_id`): pass map, entries,
       most threatening passes, shots, off-ball runs, engagements; the heatmaps stay areas, not events;
     - **team report:** most threatening passes, shots for and against.

     Data: the player report's events gain `frame_start`/`frame_end` (`report.player_events`); match-report frames
     already have `event_id`. A test builds every event chart from real frames and fails if an event trace lacks the
     moment, so a new chart can't miss it.
  2. **An event finder in Playback**, under the pitch, in its own card:
     - a cached index per match (`window.event_index`): its ~2,300 events (936 possessions, 872 engagements, 495 runs
       per match on average; the 2,415 passing options, passes not made, are left out), each with clock, half, team,
       "#9 Name", a plain type (shot, goal, pass, line-breaking pass, into the box, into the final third, carry, run in
       behind and the other run kinds, engagement by outcome, regain) and its detail (outcome, xThreat, target);
     - filters with `pick_many` (type, team, player, half) and a results table (key `ch_`, newest choices kept as
       `rp_pb_` keys); picking a row plays it;
     - **playlist:** the filtered list becomes the strip's previous/next, as a sixth marker type "Finder" (ticked on
       when the finder has a filter), so "all of Goodwin's runs in behind" steps through with `[` `]` and stops on each.
  3. **Player focus: "His moments in this match"**, a card in the match report's player focus: his shots, line-breaking
     passes, entries, runs in behind and regains in time order (top 12 by default), each row playing it; a button
     "All in Playback" opens Playback with the finder set to him, so the playlist is his.
  - **Order:** charts in the match report first (one session, then Ben looks), then the player and team reports, then
    the finder with the playlist, then player focus.
  - **Status (17 Nov):** step 1 built. Every match report event chart (shots, goals on game control and xThreat
    flow, most threatening passes, entries, engagements, and the same in player focus) offers "Play this moment".
    Because a moment is looked up by event id, the player report's pass map, runs, entries, threatening passes,
    shots and engagements, and the team report's threatening passes and shots, got it too (their rows carry
    `match_id`; passes, carries and engagements frames now always do).
  - **Status (17 Nov, later):** step 2 built: the event finder card under the player (`playback_ui.finder`), the
    index `window.event_index` (contract `event_index`; 2,372 events and 0.36 s for match 1874553, 1.7 s at worst
    cold, memoised), `filter_index`, `finder_types` and `playlist` (markers type `finder` with `s`/`e`, at most
    `PLAYLIST_MAX` 1,000; every pass of a match is 117 KB). Each event carries every type that fits it (a
    line-breaking pass into the box is a pass, a line-breaking pass and a pass into the box); entries use
    `report.passes`/`carries`; engagements are grouped by outcome, runs by kind. Picking a row sends
    `{event, marker}` through `nav__goto`, so it plays exactly as "Play this moment" and the list's marker is active.
  - **Status (17 Nov, later still):** step 3 built: "His moments in this match" (`playback_ui.moments`) under the
    numbers table in player focus. His moments are `window.player_moments`: the finder's index filtered to him and
    `MOMENT_TYPES` (goal, shot, entries into the box, run in behind, line-breaking pass, entries into the final third,
    regain), each listed once under the best kind it fits. "Top 12" (`top_moments`; measured: median 13 per
    player-match, over 12 in 51% of 621) picks by kind in that order, then xThreat, shown in time order; "All" shows
    the rest. A picked row gives the action bar's "Play this moment" (as the charts around it do). "All N in
    Playback" sets the finder to him and those types (`his_list_state`, through `nav.play(listed=, also=)`, so Back
    restores filters set before) and opens his first moment with its list marker active. `test_finder` checks the card
    and the finder agree for every player of every match. All three ways in are built; next, Ben's try.
- **Credit:** SkillCorner's tracking viewer (MIT, © 2020 SkillCorner; its notice stays in any file borrowed from) and
  the space control sources (18 Nov; no d3 was vendored) go in the README's "Credits and sources".
- **Tests:**
  - the window contract: frame count, 22 on-pitch players, metres, `unseen_s` ≥ 0;
  - a cap on the payload's size (600 KB for three chunks) and on a chunk's build time;
  - the timing rule mirrored in Python: 1× → 10 data frames a second, 0.1× → 1, 10× → 100 shown at ≤ 60 fps;
  - a moment's URL round-trips through `nav`;
  - ways in: every event chart's event traces carry ("player", id, "event", match, event id); `nav.moment_of` reads
    it and ignores two-item click-through; `event_moment` gives frames inside the event's half, and its arrow agrees
    with SkillCorner's tracking-frame event columns; the finder's filters and playlist follow the index (e.g. its
    runs in behind = the strip's); a played moment lands lead-in seconds before `frame_start` and stops on
    `frame_end`;
  - navigation under node, like the timing: the lead-in lands on the right frame; next and previous follow the ticked
    types; skipping stretches with no tracking lands on the first tracked frame; keys don't fire while a text box has
    focus;
  - the match strip's payload stays under 100 KB for every Cup match (both halves), and every goal found is on it;
  - the new view in `test_layout`, and opening a moment in `test_pages`.
- **Confer:** C2 is Ben's first look at the pitch view (style and controls) before the ways in are wired into all
  three reports.
- **Ben tries:**
  - a run in behind opened from a player report, at 1×, 0.5× and 4×;
  - a goal opened from game control;
  - back and bookmark;
  - hovering over estimated players.

  Then a feedback round.

**Phase 3: overlays and ghosts** (rest of feature 5), drawn per frame in the browser
- **Status (17 Nov):** split into rounds A (geometry layers, honest estimated positions), B (space control) and C
  (facing, cones, typical-shape ghost, display options), each with Ben's try; plan `docs/plans/2026-11-17-phase-3-
  overlays.md`. Round A built: trails, velocity, block outline, formation lines, back line (two definitions), earlier
  ghost, uncertainty halo, scoreboard, camera view as a layer, "seen only"; `football/geometry.py` mirrors the player
  and an agreement test runs both on 50 real frames; takeaways give the drawn back line and block. Departures from
  below: layer switches are chips in the player (opts, keys `rp_pb_`), not `pick_many` `pv_layers`; flagged jumps aren't
  marked (nothing visible at them in the smoothed path); the scoreboard has no phase of play yet (round C). Ben's
  look at round A (C2, 18 Nov): fixes built (shapes re-read after substitutions), then "round a looks finished".
- **Status (18 Nov): round B built, Ben to try.** A "Space control" layer chip (key `space`), drawn first, in team
  colours blending through a pale neutral at 50/50: **smooth** (default), **influence** or **Voronoi** ("0.5 s
  ahead" for smooth and Voronoi). Departures from below, the last three from Ben's two looks (18 Nov, against Ben
  Griffis' pitch-control frames):
  - Voronoi is hand-written half-plane clipping in both languages, not d3-delaunay (no module imports in
    `st.components.v2`; README library check);
  - with "seen only" the layer counts keepers too;
  - **smooth** is dA⁴ / (dH⁴ + dA⁴) on a 0.5 m grid, softening with distance, not a fixed-scale logistic (that one
    kept dark creases and saturated far from everyone). Ben's words: "it should be as granualar as it was before, just
    with better smoothing";
  - **influence** (Fernández & Bornn 2018 with databallpy's parameters) was built as the smooth layer first, judged
    "way worse", and kept as an option at Ben's request; it reverses "pitch-control models stay out of the viewer" for
    this model (published parameters, nothing fitted on this data, labelled so);
  - **team colours only** (Ben's pick), blending through a neutral; no blue/white/red. Then (Ben: "option to switch
    between white and black and adjust smoothing and how much is considered neutral"): the even colour white or
    black, smoothing (smooth mode's power k: 2, 3, 4, 6, 8) and an even band (shares within ±0-20 points of 50% drawn
    fully even).

  Takeaways give each team's share of the pitch and of the half it attacks. Measured: agreement on 50 frames (cell
  areas ≤ 0.01 m², smooth and influence grids ≤ 1e-9), mplsoccer's Voronoi and a scipy Gaussian as outside checks,
  draw median 3.8 ms smooth / 3.8 ms influence / ~1 ms Voronoi with every layer on (visible pane). Ben: done (18 Nov).
- **Status (18 Nov): round C, first part (C1) built, Ben to try.** "Facing" and "Vision" layer chips and a skeleton
  panel. Facing is real on the two pose matches (the `facing` view, sent in the chunks as two base-64 characters per
  player-frame to keep the payload under its cap) and estimated elsewhere by "the run above 2 m/s, else the ball",
  whose miss is measured on the pose matches in 8 buckets (speed band x ball behind; cross-match 80% arcs cover 81.2%
  and 78.7%). Vision is Wide Open Gazes' field of view (BSD-3; PLAN's ±60° default, ±90° option), its angular spread
  widened by the facing's sigma and its wedge by the 80% half-width, drawn exactly (1° slices of radial gradients,
  added up: no grid). The clicked player's body pose streams with the chunks (5 a second, interpolated) and a panel
  right of the pitch draws it, turned by dragging (Ben's first look, 18 Nov); payloads carrying it may weigh 650 KB
  (Ben's call). Playback opens with goals and the camera view only, every session. Departure from below: cones for one player (clicked, else
  nearest the ball), not all 22 (unreadable at once).
- **Status (18 Nov): round C, second part (C2) built; Ben's look done.** Each team's phase of play on the
  scoreboard (SkillCorner's phase instances, in the chunks); display options: a vertical pitch and a camera that
  zooms in (30/45/60 m across, default 60, dots to scale) and follows the ball or the clicked player, centred on its
  mean over a second either side. After Ben's look: Overview first, the scoreboard on by default, a final-score
  heading, a clicked player pinned until clicked again, layer chips in groups. The **typical-shape ghost** below was
  built and removed (Ben: "remove the usual shape layer for now"): a team's own spots repeated in only 21 of 168
  team-keys, so it mostly showed the league's spots for the team's roles (parked: P-phase-3-overlays-2).
- **Status (18 Nov): phase 3 done.** Ben signed it off after his look at round C part 2 ("push and close it").
  Not built from the list below: the typical-shape ghost (parked) and its takeaway; marks at flagged jumps
  (nothing visible there); cones for all 22 (one player). Next: phase 4.
- **Library check first:**
  - PitchAura (vision cones, Voronoi, pitch control; one release, closed source);
  - `ssac26_visual_exploratory_behavior` (vision maps from pose, fits the two pose matches);
  - mplsoccer's `animate` layer set (the list to match).

  Use one, or record in the toolkit why not. Pitch-control *models* (databallpy, accessible-space) stay out of the
  viewer.
- **Layers** come from one `pick_many` (key `pv_layers`), all off by default and kept between visits:

| Layer | What |
|---|---|
| Trails | Fading tail of each player's last 2–5 s |
| Formation lines | Each line joined, cut by `formation_detect.match_lines` from the match roles, so the lines on the pitch view match the Formations pitches (not the hand-tagged labels) |
| Back line | Both definitions, by a switch: the four deepest outfielders, or the match's back-line roles (as on the Formations strip) |
| Block outline | Convex hull of the 10 outfielders |
| Velocity arrows | 1 s ahead |
| Facing | Half-circle marker. Real on the 2 pose matches; estimated elsewhere, drawn lighter and labelled |
| Vision cones | Field of view around facing, blurred by facing uncertainty (below) |
| Camera footprint | The patch of pitch the broadcast camera shows |
| Space control | Voronoi or smooth, as below |
| Ghost: earlier | The same players 1–3 s earlier (adjustable) |
| Ghost: typical shape | The team's usual role spots for the current phase of play (and ball third), from `formation_detect` role shapes over its matches, or the league's (a switch; teams have 1–7 matches). Drawn faded with role names; hover says how far each player is from his usual spot. Moved up from phase 4. |
| Scoreboard | Clock, score, phase of play, event |

  Display options (not layers): camera follow (zoom and pan with the ball or a chosen player), vertical pitch.
- **Typical-shape ghost, honesty first:** use the same odd vs even check as the Formations section. Where a team's
  shape for a phase didn't repeat (build-up and the high block agreed only 30–40%), the ghost falls back to the league
  shape and says so, or isn't drawn. Le et al. 2017 (data-driven ghosting) goes in the credits. A model-based "where
  he should be" ghost stays an idea.
- **Estimated positions, shown honestly** (always on, adjustable):
  - estimated players are hollow, fading as `unseen_s` grows; hover says "estimated, unseen for N s";
  - an optional "uncertainty halo" widens with time unseen, labelled as an assumption (nearest published figure: Penn,
    Donnelly & Bhatt 2025, R Soc Open Sci 12(10):251175 (arXiv 2311.14642), a different method; no SkillCorner figure exists);
  - a "seen only" switch hides estimated players, and team overlays (back line, hull, Voronoi, ghost) then say
    "incomplete" rather than drawing from a partial team;
  - the 522 flagged one-frame jumps are drawn interpolated and marked (display only; the data isn't changed).
- **Vision cones and estimated facing:**
  - facing comes from the `facing` table where the source has it;
  - elsewhere it's "movement above 2 m/s, else face the ball", with uncertainty from the miss distribution on the
    pose matches (by speed band and whether the ball is behind), calibrated once and cached;
  - cones are a field of view (default ±60°, up to ±90°) convolved with that uncertainty, 30 m long by default and
    narrower with speed;
  - when tracker item F1's facing model exists, its intervals replace the interim table through the same interface.
- **Space control:**
  - **Voronoi:** each player's cell, the pitch clipped by every bisector (built 18 Nov; d3-delaunay not needed) with white boundaries;
  - **Smooth** (default, 18 Nov after Ben's two looks): nearest-player distances, home share dA⁴ / (dH⁴ + dA⁴) on a
    0.5 m grid, drawn on a canvas under the players; nothing fitted on data.
  - **Influence** (an option): Fernández & Bornn 2018's player influence model with databallpy's parameters on a 1 m
    grid, sigmoid(home - away); published parameters, nothing fitted on this data.
  - **Colours:** team colours blending through a pale neutral at 50/50 (Ben, 18 Nov; blue/white/red dropped).
- **Facing arrows** where the source has `facing`, plus a side panel with the selected player's skeleton from
  `pose_joints` at the nearest pose frame.
- **Shared geometry** in `football/geometry.py` (Voronoi, smooth control, back lines, hull, ghost), and the JavaScript
  mirrors it. One frame is computed both ways and must agree, so phase 4b's clips can reuse the Python side.
- **Takeaways follow the layers:** with the back line or ghost on, the takeaways add its height or the biggest
  departure from the typical shape, with numbers.
- **Tests:**
  - Voronoi cells cover the pitch exactly once;
  - control is 0.5 on the bisector of two players;
  - Python and JavaScript agree on one frame;
  - the typical ghost on a synthetic team equals its mean shape;
  - "seen only" marks team layers incomplete.
- **Ben tries:** the overlays on a few moments from the reports; ghost against what he sees; the colour choice. Then a
  feedback round.

**Phase 4: match timeline, team page gaps, saved moments**
- **Status (19 Nov): done.** Ben, after two feedback rounds: "close it". Open questions closed with Claude's picks: both back-line readings stay as they are (the R2 bar stays failed and recorded); the moments CSV is gitignored; the conceded-entries card keeps its half-width place.
- **Status (18 Nov): built, Ben to try (C3).** Plan `docs/plans/2026-11-18-phase-4-timeline.md` (Ben: "Plan it now", then
  `/proceed`). Departures from below:
  - measures are spell-aware (Playback's lines after substitutions), so the Timeline equals Playback at every sampled
    frame (tested exactly); the roles back line differs from the Formations strip's (median 0.39 m, max 4.7 m, high
    block worst: the strip reads a shape per phase): the R2 bar failed and is with Ben, guarded by a strict xfail;
  - "without the ball" is a SkillCorner defending phase as well as not in possession (possession alone counted a
    team's own dead-ball corners: bins at +34 m);
  - the "four deepest" strip reads the Timeline's samples (equal by construction), the roles strip is unchanged and
    stays the default (neither definition repeated clearly better between matches);
  - no red card marks (this source has no card events); the reference line is each team's match mean of what's drawn;
  - opponents' entries are drawn as they attack, lanes named both ways; saved moments keep every player option and the
    clicked player, reopen exactly at the frame, and show as stars on the strip.
- **Already built (not redone):**
  - the team page's Formations section: shapes per phase and ball third, back line and length against the league as
    ranked strips, progressions;
  - time without the ball by phase (block shares);
  - average shape and pass flow;
  - the match report's Formations section.
- **Measures** (`football/measures.py`, disk-cached, 2 fps, from the defending team's view):
  - back line height (both definitions), block length and width, line flatness, and the share of seen players;
  - the back-line roles are the same set as `formation_detect`. A test checks that the timeline's mean per match and
    phase equals the Formations strip value for the role-based definition (both are means of the same positions).
- **Match timeline:** a "Timeline" section in the match report (not a new page):
  - each team's line height and block width over match time, phases of play shaded, goals as ⚽, key events marked;
  - clicking a point offers "Play this moment" (`("moment", …)` through `nav`);
  - takeaways against the league's per-match median.
- **Team page gaps:**
  - both back-line definitions side by side (a switch on the Formations strip);
  - "channels opponents progress through" (lanes by thirds of opponents' entries) in Out of possession;
  - the plan's "distributions by out-of-possession phase" is already covered by block shares and the per-phase strips.
- **Saved moments:**
  - a ☆ button on the pitch view saves {match, frame, span, layers, note} with `saved.py` (page "moments"), and the
    URL is the moment's bookmark;
  - the Home page lists them to reopen or delete;
  - "Export" writes `moments/<source>.csv` (Ben's notes, no data), which can be committed if Ben wants them in git.
- **Tests:**
  - orientation flips with the period;
  - measures on a synthetic frame;
  - the timeline–Formations agreement;
  - moments round-trip.
- **Ben tries:** a timeline for a match he knows; click through to a moment; save and reopen one; compare two teams'
  back lines both ways. Then a feedback round.

**Phase 4b: clip export** (Ben, 13 Nov: yes)
- **First, re-check mplsoccer:** if `animate` is now on PyPI, use the release and drop the vendored wheel. Otherwise
  keep the guards below.
- An "Export clip" button in the pitch view's card renders the current window with the ticked layers and display
  options, through mplsoccer's `animate` and its layer classes (AnimationScatter, Trail, Hull, Lines, Arrows, Surface,
  Polygon, Scoreboard, Follow).
- **The clip looks like the app:**
  - style tokens from `pitchside/style.py` (navy, Barlow, the team pair, numbers in the dots);
  - a title and subtitle like `pitch.base_layout`: what's shown, match, minute, and "Data: SkillCorner";
  - the layers from `football/geometry.py`, so the clip, the player and the paused frame agree (agreement test).
- **Output:** `output/clips/<source>_<match>_<frame>_<layers>.mp4`, with a sidecar `.json` (source, match, frames,
  layers, mplsoccer commit, pitchside commit).
- **MP4 by default:** H.264 at the data's 10 fps (option: 25 fps with interpolated positions). It's the format for X,
  YouTube and the Cup video.
- **GIF as an option** for README loops: at most 10 s and 10 fps, on a smaller pitch. Gradients band in 256 colours.
- **ffmpeg** comes from `imageio-ffmpeg` (a bundled binary); nothing is installed system-wide.
- Rendering runs in the background with a progress bar (a 30 s clip: 20–60 s expected).
- **Guards while unreleased:**
  - pinned to a commit SHA, never the branch name;
  - a wheel kept in `vendor/wheels/` (MIT, licence included);
  - an optional extra (`pip install -e .[export]`); the button is disabled with a reason if the import fails;
  - every mplsoccer call goes through `pitchside/export.py`;
  - a slow pytest renders a 10-frame clip with every layer;
  - a tracker item to switch to the PyPI release;
  - never in the Cup entry's requirements.
- Checklist §6 ("back every claim with a visual and an example clip") is the point of this phase. A report takeaway
  could later link its example moment.

**Phase 5: finish**
- README: screenshots of the pitch view and each report, how to run, config, caching, adapters. Most of the README
  (credits, tools, practices, status) is already kept current per round.
- `docs/adapters.md`: the adapter contract plus the `frames.py` contracts (what a new source fills, and which optional
  columns switch on what).
- **Generalising, recorded for later:** the next tracking source comes through a kloppy adapter, or fast-forward,
  which keeps SkillCorner's detected flag that kloppy drops (kloppy issue #639). Pick by whether the source needs
  seen/estimated. Add a tracker item.
- **Toolkit rows:** Streamlit components v2, d3 and d3-delaunay, mplsoccer `animate`, and anything phase 3's library
  check picks.
- **Portfolio:** `PORTFOLIO.md` tags, then `python tools/skills_matrix.py` and commit `SKILLS.md`; the football-analytics
  README row; the Cup's `SPEC.md` points to the repo.
- **CLAUDE.md:** fold the per-round decision log into standing rules (it's long), keeping the gotchas.
- **Tracker:** items for the kloppy/fast-forward adapter and the mplsoccer PyPI switch. **Ideas:** a model-based ghost,
  linked to Cup ideas A, H, D and O.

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

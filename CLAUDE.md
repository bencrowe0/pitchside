# CLAUDE.md: pitchside

> **Before analysis or modelling work, read** `../../notes/analysis-checklist.md` (best practice) and
> `../../notes/toolkit.md` (libraries by task, and its "Don't rebuild these" table). Say which items shaped the
> approach and which libraries were picked; record them in the README's "Practices applied" and "Tools". If those
> paths aren't there (a clone or cloud session), they're in the `bencrowe0/football-analytics` repo under `notes/`.
> Rule source: `../../../CLAUDE.md`.

## What this is

A local Streamlit app for exploring football tracking and event data (tables, charts, playback with overlays, clip
export). Built 13 Nov 2026 onwards for Ben's Analytics Cup 2.0 EDA, structured to be reused by other projects. Own repo
(own-repo rule: a system with its own environment), untracked by football-analytics. GitHub `bencrowe0/pitchside`
(private; Ben creates it; push only on his yes). Full plan with every phase: `PLAN.md` (agreed 13 Nov). Spec it came
from: `../2026-11_analytics-cup-2/explore/viewer/SPEC.md`.

## Rules

- **Not part of the Cup entry.** It reads the Cup's `data/clean/` read-only. Nothing here goes into the entry's code,
  README or requirements; anything the entry needs is reimplemented there. Never mix another source into a Cup view.
- **Built in phases; Ben tries each phase on the real data before the next starts.**
- Layering: `app` → `football` → `core`, never the other way. `core` stays football-free. Pages are thin.
- New data providers come in as adapters that pass `football/contract.py` (`pitchside check-adapter <source>`); pages
  never branch on provider.
- Caching: everything cached is keyed by (source, fingerprint, parameters); derived tables live in `.cache/`, never
  next to the source data.
- mplsoccer's animation module is unreleased: only through `pitchside/export.py`, pinned to a commit, optional extra.
- `core.autocrlf=false`; Python scripts that rewrite tracked files pass `newline="\n"`. Stage named paths.

## Data

Configured per machine in `pitchside.toml` (gitignored; template `pitchside.example.toml`). The Cup source reads
`../2026-11_analytics-cup-2/data/clean/` (built by that repo's `scripts/clean.py` and `scripts/clean_pose.py`) and the
SkillCorner opendata clone at `../../../football-data/data/skillcorner/data` (`match.json`, phases CSV).

## How to run

From this folder, with the venv: `pip install -r requirements.txt`, then `pitchside run` (from phase 1). Tests:
`pytest` (slow ones: `pytest -m slow`).

## Decisions

- 2026-11-13: name `pitchside`; own repo; phases with Ben trying each; caching and reuse as first-class goals (Ben).
- 2026-11-13: playback is a custom `st.components.v2` component (plain JavaScript, d3 vendored), not plotly animation;
  plotly for static charts; DuckDB as the query layer; clip export via mplsoccer's `animate` branch (commit `95c2edc`),
  MP4 default, GIF option (library check in README).
- 2026-11-13: ghosting = "same players 1–3 s earlier" and "typical shape for the team (or league) given ball zone and
  phase"; a model-based ghost is an idea, not built. Vision cones from estimated facing blurred by its uncertainty.
- 2026-11-13: re-estimating unseen positions isn't needed for SkillCorner (its estimates already use later frames;
  only 35 of 522 jumps sit at a seen/unseen change). Estimated players are shown hollow, fading with time unseen.

- 2026-11-13, Ben's feedback on phase 1 (all built):
  - every multiple choice is a **dropdown of tick boxes** with type-to-find and a list filter (`widgets.pick_many`),
    never Streamlit's tag multiselect;
  - **Football Manager style**: dark navy, condensed type (Barlow Semi Condensed), uppercase labels, green accent
    (`app/theme.py`; Streamlit theme flags passed by `pitchside run` and `.claude/launch.json`); wider sidebar;
  - **choices survive page switches** (`widgets.keep_state` + `init` for defaults; "none" options are strings,
    because a restored None shows as an empty widget). Tabs and expander states still reset;
  - column filters on Table and Explore (shared `colfilters.py`); **values offered follow every other filter**
    (pick a match, the player list holds that match's players); ids filtered by ticking named values;
  - sidebar filters reach every table that can take them (team via home/away on matches) and pages say which
    filters applied or didn't;
  - Explore: a chart chooser per column kinds; x/y columns draw on a pitch (heatmap, scatter); "same attacking
    direction" toggle flips each team's coordinates per half (`home_side_1/2`); scatter never silently becomes a
    density chart;
  - a Roadmap page shows what's built vs planned (Ben didn't know what Explore was meant to cover).
- 2026-11-13: Ben expected basic match analysis (example: a match dashboard by @BeGriffis). A **match report** page
  is specced in PLAN.md (SkillCorner has no xG: shots and goals only). Ben chose it before phase 2 (13 Nov); first
  version built the same day (PLAN.md "Match report" says what's in and what changed from the spec).
- 2026-11-13, match report data findings: goals come from the events' running score (`team_score`,
  `opponent_team_score`), not `game_interruption_after` labels (16/20 vs 19/20 matches reconciled; 1899585's events
  stop before its last goal). Raw event `x/y_start/end` are exactly tracking × attacking direction (rotated 180° for
  the -x side); `player_targeted_x/y_reception` is where the receiver's next possession starts (<0.1 m). Bump
  `report.VERSION` when a definition or the figure changes, so the page's cache redraws.
- Gotcha: Streamlit doesn't reload changed imported modules on rerun; restart the server after editing them.
- Gotcha (13 Nov): the page scripts live in `app/views/`, not `app/pages/`. A `pages/` folder beside `main.py` makes
  Streamlit run a deep-linked page on a cold start without `main.py` (no sidebar, KeyError on `source`).
- 2026-11-13, Ben's feedback on the match report (all built): text too small, so each panel is its own image,
  two teams side by side, and a click on any image opens it full screen (Streamlit's fullscreen button stretched over
  the image in `app/theme.py`); average shape in and out of possession; a player focus in the match report; player and
  team report pages with comparisons (up to 3); a warning mark or intervals where data is too thin. Reference: Ben
  Griffis' player report. Ideas needing more data: `docs/report-ideas.md`.
- Report uncertainty (13 Nov, `football/stats.py` docstring): 90% intervals (Poisson counts, Wilson shares, t across
  matches for sums), mapped to a percentile range; noisy = range over 50 points or under the minutes threshold
  (default 180). Role weights (`stats.ROLES`) are Claude's first draft, not agreed.
- The sidebar is resizable again: width comes from `initial_sidebar_state=380` (main.py), not a CSS width rule.
- Match report speed (13 Nov): `report.py` memoises per (Database, match) and the page caches each PNG on disk
  (`.cache/<source>/<fp>/report/<match>_v<VERSION>.png`): about 1.5 s for a new match, instant after.

- 2026-11-16: background server for Ben's bookmark (`pitchside open|stop|restart`, `cli.py`; desktop and Start menu
  shortcuts run them with the venv's `pythonw.exe`). Port 8601, same as `.claude/launch.json`: if the background server
  is up, open the pane with `preview_start` `url` http://localhost:8601 rather than by name, or `pitchside stop` first.
  It runs the repo's code (editable install), so edits need only a refresh (pages) or `pitchside restart` (modules).
- Gotcha (16 Nov): Windows Smart App Control is on and blocks pyarrow 26.0.1's `_compute` DLL ("An Application Control
  policy has blocked this file"; it already blocked `arrow_acero.dll` and `_s3fs` from 12 Nov). pandas and Streamlit
  both import it, so the app wouldn't start. Pinned `pyarrow==24.0.0`, which passes (25.0.0 passes too but streamlit
  excludes it). Reinstalling 26.0.1 didn't help. Blocks show in Event Viewer, CodeIntegrity/Operational, event 3077.

- 2026-11-16, Ben's second round on the reports (all built; plan `docs/plans/2026-11-16-reports-round-2.md`):
  - on-page pitch charts are **plotly** (hover, click); matplotlib stays for the one-figure PNG, the pizza and the
    team flow field. Charts take frames that meet the contracts in `football/frames.py`, never a database
    (test_frames checks), so another source plugs in by building the frames; optional columns (`xg`, `end_y`,
    `end_z`) switch features on;
  - click-through: `app/nav.py` (action bar, back stack); page switches only in `nav.run_pending()` from main.py;
  - takeaways (2-4 bullets, a number in each) in `football/takeaways.py`; pages in sections (only the chosen one
    is computed); saved charts in `pitchside_saved.json` beside `pitchside.toml` (gitignored);
  - comparison groups by main position (`stats.POSITION_OF`, `GROUPS`, `COMPATIBLE`); all roles scored with the
    position in brackets; metric categories keep one colour everywhere (`report_charts.CATEGORY`); noisy = grey ⚠
    on rows, hatched on the pizza; pizza values on one ring at the outer edge (Ben, 16 Nov);
  - team shape per formation from starting roles (`football/formations.py`), by slot; SkillCorner's LM/RM shown as
    LCM/RCM; duplicated slots (two CFs) split by side.
- Gotcha (16 Nov): a widget or chart key starting with a persisted prefix (`rp_`, `pl_`, `tm_`, ...) is copied back
  every run by `widgets.keep_state`; for a plotly chart or dataframe with `on_select` that swallows the selection.
  Selectable charts and tables use keys starting `ch_`.
- Gotcha (16 Nov): SkillCorner's role acronyms LM/RM are central midfielders (|y| 2-6 m), not wide players.

- 2026-11-16, Ben's third round (all built):
  - **URL holds the report's subject** (`?match=`, `?player=`, `?team=`; `nav.url_subject`/`url_write`): Streamlit
    pushes a history entry when query params change, so the mouse/browser back button steps through players and
    matches, and a bookmark opens that report. Click-throughs switch page with the target's query params;
  - **choices survive closing the browser**: `app/prefs.py` writes the persisted widget values to
    `pitchside_state.json` beside `pitchside.toml` (gitignored) and a new session starts from them;
  - role scores only for roles of positions he played (15%+ of minutes; `stats.positions_played`, `roles_for`,
    `ROLE_GROUPS_FOR`): a striker gets forward roles only;
  - percentile rows: dots in the player's own colour (cyan main, orange etc. compared), category shown by the square
    before the label (Ben found category-coloured dots hard to compare). Axes padded so 0/100 dots aren't half-cut;
  - scatter axes fit the points, not the 90% whiskers (possession's whiskers squeezed every team into the middle);
    names placed by `app/labels.py` so none overlap (the rest on hover; whiskered points labelled diagonally);
  - player circles on pitch charts nudged apart where they'd overlap (`pitch.spread`; hover keeps the true spot);
  - "Where xThreat came from" grid replaced by **most threatening passes** (top 12-15 passes by xThreat as arrows);
    entry zones start at the final-third line and follow the box lines; shot map has count-shaded zones underneath;
  - game control goals have a line from the zero line (like the xThreat flow); smaller ⚽;
  - look: each chart in a card with its takeaways (`report_ui.chart(..., notes=)`, `card()`), headings
    (`heading`), a header strip with chips (`hero`), page title with a short accent rule (no green side bar).
- 2026-11-16, Ben's fourth round (all built):
  - action bar is one row sized to its labels (`st.container(horizontal=True)`); a player clicked on a match-report
    chart also gets "Player focus, this match" (`nav._focus`);
  - takeaways: lead in small caps, "; "-separated lists as chips, every "#9 Name" bold (`report_ui.note_html`);
    each chart's takeaways end with a comparison: players vs their comparison group's median (with percentile),
    teams vs the league median (with rank), match teams vs the league's per-match median (`takeaways.vs_group`,
    `vs_league`; ▲/▼ = better/worse, lower-is-better flipped);
  - percentiles: higher is always better (already so); lower-is-better metrics say "(fewer = better)";
  - long hover texts wrapped to ~52 characters in `base_layout` (`pitch.wrap_hover`), and plot containers allow
    overflow, so hover boxes aren't cut at the card edge;
  - beeswarm: each chosen player on a lane under the strip, dot on his interval line; axes may stretch up to 30% of
    the span to show more of a chosen player's interval (`labels.axis_range(extra=)`); beeswarms 290 px tall;
  - heatmaps: one scale everywhere (`pitch.HEAT`: clear, green, yellow, orange, red), bins end at the pitch lines;
  - carries solid; run-type dots share the arrows' legend group (double-click isolates both);
  - team page: "where they engaged" replaced by where they won the ball back (thirds by lane, per match); team shot
    maps unlabelled; pass flow arrows redrawn (filled heads, outline, length = consistency, width 1-7 pt = volume);
  - section review: added "where he received the ball" (Movement; run types moved to a takeaway). Nothing else
    added: the other sections already cover their metrics, and Ben asked for no clutter.
- 2026-11-16, Ben's fifth round (all built):
  - **caching** (measured first with `tests/test_pages.py`'s harness): warm reruns were 0.1-0.5 s server-side and
    chart payloads under 0.2 MB, so the cost was rebuilding figures and frames on every click. Frame builders are
    memoised (`R._memo`), chart builders cached by an input fingerprint (`pitch.figcache` / `cache_figures`;
    callers must not change a returned figure), `percentiles` builds its columns in one go. Match report reruns
    went from 0.14-0.53 s to 0.08-0.17 s;
  - **role scoring checked**: scores spread (SD ~20) and best fits vary, but at 3-4 matches a half the best-fit
    role agreed between alternate matches for only 33-75% of players; some inputs barely repeat (runs in behind
    r 0.04, passes into the box 0.07, completion vs expected 0.13; runs, carries, HSR 0.55-0.65). Role weights are
    now multiplied by each metric's split-half reliability (`stats.metric_reliability`, Spearman-Brown, floor 0.1),
    computed from the data so another source gets its own. Mean role-score reliability 0.34 -> 0.45 (weights from
    the same data, so a little optimistic). Roles within `stats.ROLE_TIE` (16 points, the noise in a gap between
    two roles) of the best are outlined and marked "≈ best fit";
  - pass networks: both teams on one width/size scale (the match's maxima);
  - comparison values and arrows coloured green / yellow / red (`report_ui.CMP`);
  - player focus: takeaways on every chart (`takeaways.focus_*`) plus this match per 90 vs the group median;
  - the player's pass map had no line-breaking passes: `player_events` didn't carry the line-break flags or
    targets; it does now (test: completed line breaks on his map = his line-breaks metric);
  - pizza: comparisons as side-by-side half slices (cyan / orange, both values on the ring; an overlay blended
    into brown), pizza raised so the bottom names clear the legend;
  - off-ball runs: one click on a run type shows only it (`itemclick="toggleothers"`).
- 2026-11-16, Ben's sixth round: pass networks have a "Pass links" toggle (combined, or an arrow each way with 3+
  passes, side by side on the right of travel); "about level" (≈, yellow) now means within a quarter of the group's
  or league's standard deviation (`takeaways.LEVEL_SD`; a flat 5% band called 79.9 vs 83.3 pass completion level);
  takeaways drop "p90" (the lead says "per 90"); comparing players or teams on percentile rows joins the dots with a
  line in the colour of whoever ranks higher, and the main interval steps back (thin, faint).
- Gotcha (16 Nov): the timing harness and `tests/test_pages.py` run the real app; point `prefs._path` at a temp
  file or they overwrite the saved choices in `pitchside_state.json`.
- Gotcha (16 Nov): `pitch.py` already had a `hover_lines(*parts)` defined later in the file; a new function of the
  same name was silently overridden. The hover wrapper is `wrap_hover`.
- Gotcha (16 Nov): `fig.update_layout(shapes=list)` merges with the existing shapes by position instead of replacing
  them; it silently dropped every zone of `Pitch.grid`. Assign `fig.layout.shapes = list`.
- Gotcha (16 Nov): buttons can't be written to session state, so a button key must not start with a persisted
  prefix unless its suffix is in `widgets.NOT_SETTABLE` (`__all`, `__none`, `__clear`); the Remove buttons use `btn_`.
- Gotcha (16 Nov): plotly titles clip a long subtitle segment instead of wrapping; `pitch.wrap` word-wraps it, never
  inside an HTML tag or an open `<span>`. Views are compile-checked in `tests/test_layout.py` (a stray newline in an
  f-string once broke the whole match report).

_Tasks for this project go in the football tracker (`../../../TASKS.md`), not here._

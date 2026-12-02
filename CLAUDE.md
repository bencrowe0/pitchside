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
(**public since 2 Dec 2026**, Ben's switch; push only on his yes). Full plan with every phase: `PLAN.md` (agreed 13 Nov). Spec it came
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
- 2026-11-16, positions and formations from tracking (Ben: "go ahead with order"; all built, Ben to try):
  - **player positions** after Hadi Sotudeh's position maps (`football/positions.py`, method reimplemented, MIT
    repo credited): cached cell counts and shape sums (`.cache/.../positions_trk/`, 15 s once). Templates per
    (state, SkillCorner role); out of sample 72% same role, 78% same position. Confidence = Hellinger margin to the
    runner-up (`positions.CONFIDENT` 0.10, `CLOSE` 0.04: under 0.04 agreed only 51%);
  - SkillCorner's role labels are **tagged by hand by the video supplier** (Sotudeh's talk), so they're called
    "SkillCorner label", never "team sheet", and treated as a check, not the truth;
  - **"Positions from" option** on the player report (`stats.use_positions`): tracking roles changed the group of
    18 of 95 players with 180+ min but made best-fit roles less steady between alternate matches (49% vs 55%), so
    the label stays the default;
  - **formations** (`football/formation_detect.py`): average team-relative shape per unchanged-XI stretch x context
    (in/out, six phases, ball in each third) matched to hand-made templates by the Hungarian algorithm. Beat depth-only
    methods against labelled formations (medium block 45% vs 8-35%). Team report "Formations" section;
  - **credit every source** (Ben, 16 Nov): README "Credits and sources" lists methods, design references, data and
    code; add to it with any new borrowed idea.
- 2026-11-16, Ben's feedback on positions and formations (all built):
  - formations are read **per match x context** (all its in-play time there, the ten outfield players with most
    of it), not per unchanged-XI spell: spells under 2 minutes were dropped and the minutes looked wrong. Minutes
    shown are in-play only (the caption says why they don't reach 90);
  - **slot names from Sotudeh's grid**: row from the detected formation's line (`formation_detect.LINE_ROWS`), lane
    from actual width, distinct per line (`cell_names`); wide players in the line in front of the defence are
    LWB/RWB, not LDM/RDM;
  - pitches: shirt number of the main player in each dot, grid name under it, a 70 m window on the shape, a
    "Follow a player" ring across all pitches; bars: level labels, legend, minutes per row; phase of play is the
    default split (new key `tm_fsplit2_`), blocks ordered low -> medium -> high;
  - back line and length per context vs every team's all-match average with rank (`formation_detect.league_lines`);
  - **hover boxes on every chart** are moved by `theme.HOVER_JS` (a MutationObserver on plotly's hover layer,
    injected with `st.html(..., unsafe_allow_javascript=True)`); placement changed again in the next round;
  - by-direction pass network: each direction a curve bowing to its right, smaller circles in that mode;
  - Home landing page (`views/home.py`, the default); nav order Home, reports, Table, Explore, SQL, Roadmap;
  - player Overview shows the whole-match position grid.
- 2026-11-16, Ben's third look at formations (all built):
  - **roles persist across phases**: each player's role per match = nearest SkillCorner role template to his
    whole-match map (`formation_detect.match_roles`; two unsided roles in one match split by side); the ten roles with
    most time are averaged per context (`role_shapes`) and that shape is matched to templates (`read_shape`). Slots
    matched separately per context had swapped players between pitches and blurred a DM into the AM;
  - names: a line's players are named by their order across it (pair = RDM/LDM, three = R/C/L), wide lanes only
    when actually wide (`cell_names`);
  - tested 16 Nov: counting players per row of Sotudeh's grid frame by frame gives 4-1-2-2-1-style strings, 0-5%
    agreement with labelled formations; his grid places players, it doesn't read formations. Template matching stays;
  - **progressions**: every SkillCorner phase instance (2+ s) gets a shape (`instances`, cached); chains of one
    side's possession, forward moves counted (`progressions`), shown as a Sankey (build-up -> create -> finish; high ->
    medium -> low block), shapes under 8% grouped "other", top 3 paths as takeaways. Per-instance shapes are noisy (53
    different paths from 75 moves for one team over 3 matches);
  - back line and length vs the league as a strip per context with rank (`line_strips`, `league_role_lines`);
  - shared renderer `app/formation_ui.py` used by the team report and a new match report "Formations" section;
    player focus shows his position grids for the match;
  - **takeaway lists, everywhere** (Ben: "apply everywhere"): one item per line; comparisons with a median render
    as an aligned table, measure | value and arrow | median | rank or percentile (`report_ui.note_html`, `COMPARE`);
  - hover boxes: a corner at the point, opening away from the plot's centre (`theme.HOVER_JS`);
  - player Overview: metric groups under the pizza, the position grid above role scores; no grid lines on grids.
- 2026-11-16, Ben's fourth look at formations and positions (all built):
  - **per-instance shapes dropped**: back-to-back readings of the same phase (median 6 s each) agreed 21-39%
    (chance ~10%), 56% close calls; even the number at the back only 54-76%. Shapes are now read **per match and
    phase** (`formation_detect.match_phase_shapes`): odd vs even instances agreed 57-75% in create, finish and a
    medium block, 30-40% in build-up and a high block (short). The Sankey went; progressions are each match's path
    (`match_progressions`, `PC.progression_table`) with a most-common row;
  - pitches show the most common shape per phase (or 2nd/3rd, or the average of all), averaged over the matches that
    used it, so the table, the pitch and its title agree (`app/formation_ui.py`, "Pitches show");
  - dots show the role (from the whole-match map, same in and out of possession) or the main player's shirt number;
  - back line and length: a block per context on a pitch strip, league median under it, ranks at the right
    (`PC.block_chart`);
  - hover boxes may run past the card (clamped to the browser window; hovered column/card raised);
  - **positions over match time** (Sotudeh's talk, Halloran on both wings): 5-minute windows matched to role
    templates, a lone odd window takes its neighbours' role (`positions.player_windows`, `positions_played`);
    player Position section timeline + heatmap per position; Overview heatmap can be split by position.
- 2026-11-16, Ben's fifth look (all built):
  - formation colours assigned per chart from Paul Tol's light set, most frequent first (`PC.formation_colours`): a
    fixed colour per formation made 4-2-3-1 and 4-2-2-2 two near-identical teals;
  - shape table: most common and 2nd most common per phase, a divider, then each match; "Pitches show" has no 3rd;
    without the ball ordered low -> medium -> high block again; dots show the player's number by default
    (new key `..._labels2`);
  - back line and length back to the dot strips (`PC.line_strips`), the back line drawn on a pitch (metres from
    halfway, boxes and thirds); length has no pitch (it's a distance, not a place);
  - **hover boxes are copied into one floating layer** on top of the page (`theme.HOVER_JS`): plotly's own box is
    hidden, the copy can't be clipped by a card; CSS overflow alone didn't free it;
  - player Overview grid lists every position from his 5-minute windows (Halloran: RW, LW, CF) with a grid per
    position;
  - Ben's question "could shape transitions between phases be an idea in itself?": filed in the Cup repo as idea O
    (`../2026-11_analytics-cup-2/ideas/O_shape_transitions/README.md`) with the stability checks.
- 2026-11-16, Ben's sixth look (all built):
  - **shape labels read from the drawn spots** (`formation_detect.match_lines`): players sorted by depth cut into
    each formation's lines (heights free), scored by depth tightness + 0.1 x width fit + 0.05 per line. The template
    matching worked on frame-relative positions with evenly spaced lines, so a title could disagree with the drawn
    shape (Ben). Against labelled formations per match: medium block 40% (templates 40%), low 40% (30%), high 22% (20%);
  - **position windows keep the match role** unless 2+ windows in a row read another role by a 0.05 Hellinger margin
    (`positions.SWITCH_GAP`, `SWITCH_RUN`): Halloran had two lone CF windows; now RW 55%, LW 45%. Across 95 regulars,
    54 still show 2+ roles, mostly neighbours across set-ups (RCB/CB, DM/RDM);
  - back-line strip: a real pitch behind it, **to scale**: y is metres across the pitch locked 1:1 to x
    (`scaleanchor`), rows spread over the middle 46 m (boxes and centre circle), x fitted to the data (50 m+), height
    from the x span. On a categorical y (first try) the pitch came out stretched (Ben);
  - a ranked row with no shape in a phase says "only one shape" (every match used the same one); nothing is excluded
    between rows or phases.
- 2026-11-16, time without the ball by phase (Ben: counter-press or regroup at once?): team report, Out of
  possession (`team.time_without_ball`; tried in Formations on 17 Nov, moved back: it reads better here, Ben), `RC.block_shares` from `stats.team_block_shares` (frames in each SkillCorner out-of-possession phase /
  all of them, every team, all matches; cached as `stats/block_shares`). Sorted by the pressing end (high block +
  defending transition); takeaways rank it and the low-block share. Kept off the back-line chart (Ben's call). Counter-
  press engagements per possession lost were left out: the events tag only one kind of loss (`possession_loss`).
- 2026-11-17: PLAN.md gained a "House protocol" (how every new feature looks, clicks, caches and is checked, taken
  from the report rounds) and phases 2-5 were rewritten to follow it (Ben asked).
- 2026-11-17, **phase 2 spike: `st.components.v2` holds**, so no fallback. `pitchside/player/`
  (`pitch_player(payload, key=)`, `player.js` canvas, `player.css`) was tested on a real 100-frame window:
  - timing rule within 0.06 frames at 0.1×, 0.32×, 1× and 10×;
  - reruns from a widget or button leave playback running with 0 frames lost: Streamlit doesn't re-call the
    component's JS when its payload is unchanged, and state on the root survives if it does;
  - pause, scrub release and end of window send `frame`; a click on a dot sends `clicked` (a trigger: None on later
    reruns);
  - house-style hover follows the dots during playback;
  - the payload is ~42 KB per 100 frames (±30 s ≈ 250 KB).

  The payload has an explicit `seen` array (see the gotcha below), and a gap of over 1 s between drawn frames isn't
  counted as playing time (`MAX_STEP_MS`), so a background tab resumes where it was instead of jumping to the end.
  `tests/test_player.py` pins the JS mirror of the timing rule. Pitch-view page, window contract and ways in: the rest
  of phase 2.
- 2026-11-17, after Ben's three questions (estimated players, exact timing, efficient loading):
  - **timing is checked by running `player.js` itself under node** (`advance`, `setSpeed`, `frameIndex` are exported for
    it): steady and jittered ticks, a stall, a tick before the click, all within 1e-9 frames of `data_frame_at`. The
    test caught a real slip: a speed change mid-play applied to the time since the last tick (up to ~17 ms at the new
    speed); `setSpeed` now counts the time so far at the old speed first. The test skips only if node is missing;
  - frame count is time only when frames are consecutive. Cup frames are exactly 0.1 s apart within a half in all 20
    matches; the only jumps are the 20 half-times. `check_payload` rejects any gap;
  - 26% of Cup frames (303,381 of 1,182,244, `frames.is_empty`) have no positions at all: broadcast replays and camera
    cuts, runs of 16 s median and 197 s at most. The player says so on the pitch, with when tracking resumes, instead of
    an empty pitch. A legend under the bar says what solid and hollow dots mean;
  - **loading: 30 s chunks, never the whole match** (PLAN.md phase 2, "Loading", with the measurements). Reading is
    cheap (any window 23-35 ms from the frame-sorted cache); the payload is the cost (a half is 20 MB and 14 s).
    Close call over a fixed ±30 s window: chunks let a moment play on through the half for one more state value.
    Reverse by giving the payload one fixed window.
- 2026-11-17, **navigation controls designed** (Ben asked for good ways around the match that stay efficient): match
  strip, jump to a lead-in before key events (5/10/30 s, 30 s default from Ben's message, stop at the event), previous
  and next event, ±10 s buttons and keys, frame steps, speed keys, skip no-tracking stretches (on by default), go to a
  time, replay. Detail and tests in PLAN.md phase 2. The strip's data is 29 KB and 30 ms per match (measured). The
  library check of 13 Nov still holds: nothing offers an interactive player like this for Streamlit.
- 2026-11-17, **phase 2 built up to Ben's first look (C2)**: `pitchside/style.py` (tokens in one place;
  `tests/test_style.py` fails on a redefined token), `football/window.py` (halves, 30 s chunks, strip, markers,
  payload, moment facts), `frames.window` contracts, the chunked player with strip and navigation, `views/pitch.py`
  (now `app/playback_ui.py`, below),
  `takeaways.moment`. "Play this moment" in the reports, the event finder and player focus moments wait for C2. Decisions:
  - **chunks list only the players in them, and a frame with no positions is one `null`**: full rows made a second-half
    payload 767 KB against the 600 KB target (subs are ten empty columns; 26% of frames have no positions). Now a chunk
    is 108-156 KB and three are under 600 KB on every half tested. Reverse: full rows in `chunk_json`;
  - **the playhead is the only thing a chunk request is made from** (`request(s)`), and a skip over a cut moves the
    playhead to where it lands even if that chunk isn't loaded (`playStep`). Found in the browser: holding at the old
    frame while asking for the landing's chunk made two requests take turns, a rerun loop. Node test pins it;
  - **the strip is the scrubber** (click or drag; markers jump); the range input is gone. Option toggles (lead-in,
    stop at event, skip cuts, same direction, marker chips) live in the player, so changing one never reruns Python;
    the player reports them (`opts`) and the page keeps them as `pv_` (now `rp_pb_`) keys, saved like other choices;
  - **the player sits in an `st.fragment`**: checked with markers in the browser, a stop or chunk request reruns only
    the fragment. A button in a fragment never reaches `run_pending()`, so "Player report" did nothing (found in the
    browser); `nav.leave_fragment()` starts a full run, and `tests/test_nav.py` checks every fragment that uses nav or
    report charts calls it first (AppTest reruns the whole script on a click, so a page test can't catch it);
  - **same attacking direction on by default** (as on Explore): in a half where home attacks -x the pitch turns round;
  - payload id = (cache fingerprint, match, half), so re-cleaned data never mixes with parsed chunks; one-run requests
    (`nav__goto_<source>`, `nav__pb_clicked_<source>`) aren't saved with the choices;
  - takeaways: back line = deepest line of the defending ten at the frame (`match_lines`, as the Formations pitches),
    against `role_lines` for that out-of-possession phase (the Formations strips' figure); time on the ball doesn't
    bridge a broadcast cut (who had it is unknown) and says so;
  - README corrected: SkillCorner's viewer was planned as a source but no code was borrowed; no d3 yet.
- 2026-11-17, **Ben's first look: "the ball curves dramatically for no reason"; "only 3 of the 5 goals"**. Measured on
  the Cup data (scripts in the session scratchpad, not kept):
  - frame-to-frame ball noise is tiny (2.4 cm when seen, under a pixel); sharp turns over 25° at speed with no player
    within 3 m are 0.3% of seen frames;
  - the visible bends are (a) estimated stretches (`ball_detected` false, 20% of tracked frames): long smooth arcs
    between sightings, and a 0.5 m+ jump in 18% of the frames where the camera picks the ball up again; (b) balls in
    the air: in 3,237 flights of 1 s+ over 10 m, the path bends 1.7 m from straight at the median, more the higher the
    ball (0.7 m below 3 m apex, 4.3 m above 10 m). The bend points away from the camera as often as towards it
    (46-55%), so it isn't the simple height-error signature; spin can bend a long ball metres, so these were left;
  - so, **no change to the data**. The player draws an estimated ball hollow (like estimated players; hover says so),
    and draws every dot between data frames (`frameData`, linear between two frames that both have it), because at
    10 frames a second a fast ball jumps up to 2.5 m a step. Timing is untouched (the frame shown is still the rule's).
    Reverse: draw `rowAt`'s frame instead of `frameData`;
  - **the strip is the whole match**: all five Brisbane v Adelaide goals were found and marked, but the strip showed
    one half. Both halves now sit side by side (the other dimmed); a click there or a jump to an event there sends
    `goto` and Python switches half, landing on the lead-in with the stop and arrow set. `test_window` checks every
    goal found is on the strip for all 20 matches;
  - bug found in the browser: a fresh load's URL frame was used as a bookmark but never recorded, so on the next full
    run it won again and undid the jump to the other half. Recorded when used; `test_pages` reproduces the sequence and
    fails without the fix;
  - a timing test failed once inside the full suite (0.4 s chunks that build in 40-70 ms alone: the machine was busy);
    it now takes each chunk's fastest of three cold builds. The report pages' warm-rerun check now takes the faster of
    two reruns; it still failed while Ollama's `llama-server` used about 10 of 20 cores (from 13:46, suite 307 s
    against ~110 s), and passed alone before that; with Ollama stopped the full suite passed (134, 85 s).
- 2026-11-17, **the pitch view is the match report's Playback section** (Ben chose it from two options: section, or
  keep the page). `views/pitch.py` became `app/playback_ui.py` (`render`, `bookmarked`, `leave`), the section sits
  after Overview, and the page left the sidebar. Keys moved from `pv_` to `rp_pb_` so the report's Back and saved
  choices cover them; one-run requests stay `nav__`. A URL with `?frame=` opens the report on Playback; another
  section takes the frame out of the URL, so its bookmark opens that section. Other pages open a moment with
  `nav.play(source, match, frame)` (tested in `test_nav`). Checked in the browser: bookmark, Overview and back.
  Reverse: restore the page from git history before this change and point `nav.play` at it.
- 2026-11-17, **ways in, step 1: "Play this moment"** (Ben agreed the design, PLAN.md phase 2 "Ways in"):
  - a moment is (match, event id), not a frame: `window.event_moment` reads the event's frames, half, arrow (tracking
    frame) and label. Lead-in counts back from `frame_start`, the stop is `frame_end`, the arrow turns solid at the
    release (pass, shot) or the start (run, carry, engagement). A goal with no event uses its frame (`nav.play(at=)`);
  - chart points carry `["player", id, "event", match, event id]` (`match_charts.moments`; "none" when there's no
    player), so the player still clicks through and `nav.moment_of` reads the rest; hover ends "click to play this
    moment"; the action bar's first button is "Play this moment";
  - the match comes from each row's `match_id`, so the player and team reports got it with no extra work once
    passes, carries and engagements frames always carry `match_id` (the team report's pooled passes didn't);
  - Playback's seek can carry a one-off arrow (`seek.event`, drawn from the lead-in before the action starts); the
    URL gets `&event=`, and a bookmark with it brings the arrow back (no stop); another section drops both params;
  - guards: `tests/test_moments.py` builds every match report event chart from real data and fails if an event trace
    lacks a playable moment, checks the arrows against SkillCorner's own tracking-frame coordinates, and that every
    event frame says its match; `test_nav` (moment_of, play), `test_pages` (event flow, bookmark, unknown event);
  - checked in the browser: a shot click shows "Play this moment", Playback opens on the 2nd half 30 s before the
    move with the stop on the shot, the arrow and "Moment: #18 J. Brazete, shot, 87:20"; Back returns to Shots.
    In the browser pane the first scripted click on a chart point didn't select it and the second did (probably the
    automation clicking without moving the pointer there first; not checked against the old click-through).
- 2026-11-17, **ways in, step 2: the event finder** (PLAN.md phase 2 "Ways in"; Ben: "event finder next"):
  - **one definition of a moment**: `window._moment` turns an event row into frames, arrow and label; `event_moment`
    ("Play this moment") and `event_index` (the finder) both call it, and `test_finder` checks they agree on every match;
  - each event carries **every type that fits** (`types` tuple): ticking "pass into the box" or "line-breaking pass"
    finds the same pass. Entries come from `report.passes`/`carries`, goals and own goals from `report.goals`, so the
    finder agrees with the reports (tested on all 20 matches, and runs in behind = the strip's);
  - the finder sits **outside the player's fragment**: a filter change or a pick needs a full run anyway (the
    playlist goes in the payload; a pick may switch half). A pick goes through `nav__goto` as `{event, marker}`, so
    it plays exactly as "Play this moment" and its list marker is active for next/previous; `picked` acts on each
    selection once (the table keeps it across reruns), and the table key changes with the filters;
  - **playlist**: any filter makes the list markers of type `finder` (`s`/`e` = the event's start and end, so a jump
    leads in from the start and stops at the end). While its chip is ticked and the list holds events, previous/next
    step through **the list alone** (`stepTypes`); a new list ticks the chip; the active marker survives a new
    payload (`remapActive`); a seek prefers the list's own marker at a frame (`seekMarker`);
  - checked in the browser: "run in behind" gives 45 list markers; ⏭ lands 30 s before each run and stops at its
    end, skipping the shots and regains between; a picked row plays with `&event=` in the URL.
- 2026-11-17, Ben's first look at the finder: **"carry into the box" listed passes and shots**. Right events, wrong
  words: SkillCorner flags `carry` on a whole player possession, which then ends in a pass or shot (all 15 in match
  1874553). A possession is now described whole: `what` = "carry, then pass" / "regain, carry, then shot", the
  detail says where he carried it ("carried into the box"; the box wins over the final third), and the moment has a
  carry leg `c` (start to release, drawn solid like the reports' carries) before the dashed pass or shot arrow `a`.
  This also changes "Play this moment" labels and arrows (same `_moment`). Test: `test_finder` "described whole".
- 2026-11-17, **ways in, step 3: "His moments in this match"** in player focus (Ben: "finish step 2", read as
  finishing phase 2's ways in; `playback_ui.moments`, `window.player_moments`/`top_moments`):
  - **his list is the finder's**, filtered to him and `MOMENT_TYPES`, never a second definition: "All N in Playback"
    sets the finder's filters to exactly that (`his_list_state`), and `test_finder` checks the two agree for every
    player of every Cup match. Each event is listed once under the best kind it fits (`MOMENT_KINDS` order);
  - **"Top 12" ranks by kind** (goal, shot, into the box, run in behind, line-breaking pass, into the final third,
    regain), then xThreat (only passes have it), shown in time order. Measured first: median 13 key moments per
    player-match, over 12 in 51% of 621, so the cut matters for half the players. Close call against first-12-in-time
    (biased to the first half) and xThreat alone (only passes have it). Reverse: change `MOMENT_KINDS` order or
    `top_moments`' sort;
  - **a picked row gives the action bar** with "Play this moment" (the charts around it in player focus work the same
    way), rather than playing at once as the finder does: the finder already sits in Playback, this card doesn't. It
    also avoids setting the section from inside the page run. Reverse: an `on_select` callback calling `nav.play`;
  - `nav.play` gained `listed` (the event's list marker is active) and `also` (more report state, set after the page
    left behind is remembered: Back restores finder filters set before; a filter never used before stays set to him).
    The match and section can't be overridden through `also`;
  - xThreat in the finder and this card is text, blank where there's none: as a number column Streamlit showed
    "None" (found in the browser; `xthreat_text`, tested). Counts read in words ("2 entries into the box",
    `KIND_WORDS`; a test fails if a kind has no words).
  - Checked in the browser on match 1874553: #23 Jelacic's 11 moments; a row plays at 69:35 for the 70:05
    line-breaking pass with its arrow; Back returns to player focus; "All 11 in Playback" opens his goal at 5:26
    with the finder on him (11 of 2,372 events, the playlist).
- 2026-11-17, **phase 3 round A built** (plan `docs/plans/2026-11-17-phase-3-overlays.md`; Ben: "Yes, plan + round A"):
  - **layers are chips in the player** (`opts.layers`, plus `trail`, `ghost`, `bl`, `seen_only`; kept as `rp_pb_` keys
    from `DEFAULT_OPTS` itself), off by default except the camera view (drawn since phase 2). Drawing never needs
    Python; `draw()` with all nine on: median 0.9 ms (bar 8 ms);
  - **one geometry, two languages**: `football/geometry.py` (hull, back line, block) and the player's exported `hull`,
    `backLine`, `velocityAt`, `teamLines`; `test_geometry` runs both on 50 real frames and compares exactly. Velocity is
    the ±0.2 s central difference, which *is* the cleaned vx/vy (median gap 0.01 m/s), so no new payload arrays;
  - **lines from the Formations reading**: `formation_detect.player_lines` (line_in, line_out per player; a player
    outside the ten kept roles takes the nearest kept role's line: 80 of 583 Cup outfielders). The payload's players
    carry `gk`, `line_in`, `line_out`; a team uses its with-ball shape when it has the ball (18 Nov: lines are now
    per spell, below; `player_lines` gives spell 0);
  - **honest estimated positions**: "seen only" hides them and a team with anyone hidden draws no team layer ("team
    layers incomplete, N not seen"); outlines and lines through an estimated player are dashed; the halo is 1 m per
    second unseen, capped 20 m, dashed when unknown, an assumption whose nearest published figure is Penn, Donnelly &
    Bhatt 2025 (R Soc Open Sci 12(10):251175; arXiv 2311.14642 is its 2023 preprint; the Cup's "Penn et al. 2025" is right: 18 Nov,
    `football-analytics/reference/data-quality/2026-11-12 broadcast tracking evidence review.md` row 6). Earlier
    positions are faint discs (rings looked like estimated players). Flagged `qc_speed_jump` rows aren't marked: the
    smoothed path shows no step there (1.29 m vs 1.26 m either side);
  - takeaways: with the back line or block on, `window.layer_facts` measures what's drawn and `TK.moment` gives it (the
    back line line then uses the drawn definition for both teams, without the "usually" comparison);
  - found on the way: the player's options were saved only on the next full run (a reload before one lost them);
    the fragment now calls `prefs.save()` when the player reports options (`test_nav`). `_node` sends its script on
    stdin (a real payload overflowed the Windows command line).
- 2026-11-18, **shapes re-read after substitutions** (Ben, C2: "why isn't blue dm connected", then "re-read after
  subs" and "anything else that needs re-reading after subs should be done too"):
  - a player alone in his line draws a 4 m bar across the pitch (`lineSegments`); 13 of 80 match shapes have a line
    of one by formation;
  - **lines per spell** (`formation_detect.spell_lines`; a spell = an unchanged eleven, `positions.spell_cuts`, the
    same cuts `match_frames` uses): spell 0 is the match shape (agrees with the Formations pitches); later spells
    carry the lines (newcomers take a leaver's line, paired by spot; leavers wait in a pool until replaced) unless
    the spell's own `match_lines` reading costs `SPELL_SWITCH` = 30% less (`lines_cost`). Why a margin: the same
    eleven read twice keeps all ten lines only 45-67% of the time, so re-reading at every sub would move lines at
    like-for-like changes. Under `MIN_SHAPE_FRAMES` in a context the lines carry over. Who's on comes from the
    lineups, not in-play frames (half-time leaver and replacement are often 10 frames apart: an empty spell);
  - the payload's `line_in`/`line_out` are lists per spell with `spells` (cut frames per team); the back line
    ("roles") and the takeaways' drawn numbers use the frame's spell;
  - hover: a player's role at the moment where his role over match time (`positions.match_windows`: the Position
    section's 5-minute windows, all players of a match in one read, 0.4-1.4 s against 27 s per player) moved off his
    match role ("LWB since 55'; LB over the match"), from the payload's `moves`;
  - match report Formations: a "Shape after each change" table (`formation_ui.spell_changes`). The pitches stay
    whole-match per phase (Ben, 16 Nov: shapes over short stretches were noise and the minutes didn't add up).
  - Not changed: the takeaways' "usual" back line (the team's average over its matches) and the team report.
- 2026-11-18, **phase 3 round B built: space control** (Ben: "round a looks finished. continue with round b"; plan
  `docs/plans/2026-11-17-phase-3-overlays.md` tasks 9.1-9.7):
  - one layer chip "Space control" (`space`), drawn first (under the camera patch); opts `space`
    smooth/influence/voronoi (default smooth) and `project` (smooth and Voronoi: 0.5 s ahead by `velocityAt`; Python
    uses the cleaned vx/vy);
  - **smooth** (Ben's second look, 18 Nov: the influence model was "way worse. it should be as granualar as it was
    before, just with better smoothing", pointing at Ben Griffis' frames): home share dA⁴ / (dH⁴ + dA⁴) from each
    team's nearest-player distance (`geometry.smooth_grid`, player `smoothGrid`, squared distances squared, no sqrt) on
    a 0.5 m grid (`SMOOTH_STEP`; 1.2 ms in node, 0.25 m took 4.4 ms). Picked from five variants rendered on frame
    44600 (fixed-scale logistic at 2 m and 3 m, ratio k = 4 and 6): the ratio keeps the Voronoi split near players and
    goes pale far from everyone, as Griffis' frames do;
  - **Voronoi is hand-written** half-plane clipping (`geometry.voronoi_cells`, player `voronoiCells`), not
    d3-delaunay: `st.components.v2` takes player.js as one string with no imports. mplsoccer's `Pitch.voronoi` is the
    outside check in the tests, on frames with everyone on the pitch only (it reflects points across the touchlines,
    wrong for the 0.7% of positions outside);
  - **influence** (built first as the replacement for the first smooth layer, then kept as an option at Ben's
    request: "keep the blobby version as another option though"): Fernández & Bornn 2018's player influence model with
    databallpy's formulas and parameters (MIT; reimplemented, not installed: README library check). Per player a
    Gaussian centred at p + 0.5 v, axes R(1 + r) along his run and max(R(1 - r), 0.001) across it, r = min(speed,
    13)² / 13², R = min(4 + d³/972, 10) from his distance to the ball (10 when the ball is unknown), scaled to peak 1
    on the grid; home share sigmoid(Σhome - Σaway). `geometry.influence_shape`/`player_influence`/`influence_grid`
    and the player's `influenceShape`/`influenceGrid`, step for step (agree to 1e-12 on made-up frames, 1e-9 on 50
    real ones); scipy's multivariate normal is the outside check. On a 1 m grid that tiles the pitch (`grid_centres`:
    floor(v + 0.5), not Python's round(), so 104.5 m agrees with JS), drawn as an ImageData scaled with smoothing,
    turned through the canvas transform;
  - colours: **team colours only** (Ben's pick), blending through a neutral at one alpha 0.5 (`spaceRGBA`): fading to
    clear drew dark creases on every 50/50 line. Display only;
  - settings (Ben: "option to switch between white and black and adjust smoothing and how much is considered
    neutral"): `even` white/black (style key `neutral` = [`SPACE_NEUTRAL`, `SPACE_BLACK`]); `soft`, the smooth mode's
    power k (`SMOOTH_POWERS` 2, 3, 4, 6, 8; in both `geometry.py` and the player's opts, a test keeps them equal;
    it changes the shares, so `space_facts(power=)` follows it); `band`, shares within ±band of 50% drawn fully even,
    the colour ramping from the band's edge (`spaceRamp`; display only). Soft shows for smooth only, even and band for
    smooth and influence;
  - honesty: "seen only" counts keepers too (space is split among everyone) and draws "Space control incomplete";
    an estimated player's Voronoi cell is at half alpha; the legend names the model and says nothing is fitted;
  - takeaways (`window.space_facts`, `TK.moment(..., space=)`): each team's share of the pitch and of the half it
    attacks. Voronoi's pitch share sits near 50% in open play (each keeper holds his end). Under the influence model a
    spot nobody is near counts 0.5, so the shares lean towards 50% (46% / 40% of the attacking halves at 71:00 in
    1874553): open for Ben;
  - **speed** (Ben: "it runs a bit laggy as well. improve efficiency"): the surface is built once per data frame and
    setting (`spaceKey`: half id, frame, mode, soft, project, even, band; not the flip, which the drawing turns) from
    that frame's positions (`buildSpace`, cached as `el.spaceCache`), and the animation frames in between reuse it:
    positions change 10 times a second, the browser draws up to 60. Smoothing powers are multiplies, not Math.pow
    (`powHalf` / `geometry.pow_half`, same branches): the grid took 1.7 ms with pow, 0.9 ms without (node). Hidden
    pane: reusing adds 0.4 ms to a 1.8 ms frame, a rebuild 10 ms, so 1x playback does about a third of the work it did;
  - gotcha (18 Nov): the cache was first stored as `el.space`, the mode dropdown; the next rerun crashed in
    styleControls ("Cannot set properties of undefined (setting 'background')"). `test_player_never_overwrites_its_
    controls` allows assignments only to `el.layout`, `mouse`, `stripMouse`, `spaceCanvas`, `spaceImg`, `spaceCache`;
  - measured: 50-frame agreement (smooth and influence grids ≤ 1e-9); draw median 3.8 ms smooth / 3.8 ms influence /
    ~1 ms Voronoi with every layer on, visible pane (bar 8 ms). With the browser pane hidden every mode ran 3-8×
    slower (Voronoi 4-8 ms): time with the pane showing.
- 2026-11-18, **phase 3 round C, first part built** (Ben: "start round c /airtight"; plan tasks 10.1-10.5):
  - **facing** (`football/facing.py`): real where the source has it (`facing` view, 2 pose matches, degrees
    anticlockwise from +x: checked against movement, 14° median gap above 4 m/s); else `rule` (run above 2 m/s, else
    the ball) with `miss_table` (8 buckets: speed band 0-1/1-2/2-4/4+ x ball more than 120° behind the run; p80 and
    sigma = p80 / 1.2816), cached; cross-match 80% arcs cover 81.2% / 78.7% (bar 75-85%). The player mirrors the rule
    (`ruleFacing`, `facingBucket`, `ballBehind`; numpy's degrees() multiplies by 180/π first: JS does the same);
  - real facing travels in the chunks as `face`: per frame a string of two base-64 characters per player (4095
    steps, "__" unknown; `encode_row`/`decode_row`, player `decodeFace`): as JSON numbers it pushed every pose half
    over the 600 KB cap (worst 611 KB); a test checks every pose half's largest three-chunk window;
  - **vision**: Wide Open Gazes' field of view (BSD-3; `vision_at` / `visionAt` + `visionParams`, equal to 1e-12):
    within the wedge (±`fov`, 60 or 90, + the facing's p80), exp(-c_r (d/75)²) exp(-θ² / (2 (0.4²/(2 c_a) + σ²))),
    1 where he stands. One player: the clicked one (`s.selected`), else the one nearest the ball (`visionTarget`).
    Drawn exactly (Ben: "improve resolution of vision"): 1° slices from the player, each a radial gradient of
    `visionAt`, added up ('lighter') on an offscreen canvas the size of the pitch canvas, clipped to the pitch (a 1 m
    grid stepped; 0.25 m cost 4 ms a rebuild);
  - **skeleton** (Ben: "the skeleton doesn't move when i click play ... resets the view ... right side of the
    pitch"): `Capability.POSE` when a match has `<id>_pose_frames/joints.parquet`; views `pose_frames`, `pose_joints`
    read the cleaned files where they are (never copied). The clicked player's pose rides in the payload (`pose`:
    `pose.chunks` / `track`, cached per chunk): the pose frames that fall on whole tracking frames (5 a second), per
    joint x, y relative to his hips and z, two base-64 characters each in cm + 2048 (feet read a cm or two below
    ground). The player interpolates (`poseAt`) and draws an orthographic figure in a canvas right of the pitch
    (`drawSkeleton`; `skelWidth`: about a third of the player, 300-420 px: Ben, "make it wider"), turned by dragging
    (`s.skelYaw`, `s.skelTilt`: kept through playback and reruns). `poseAt` takes one side alone up to 2 frames away
    (pose comes every other frame: paused at kick-off, Ben saw none when it was 1). The panel is open by default on a
    pose match (Ben: "have the body pose panel open by default"): before a click it shows `pose.default_player`, the
    seen player nearest the ball when the half opened, kept for the half (`nav__pb_posedef_`), captioned as such; a
    click switches (one fragment rerun: the payload of the click's run was built before it arrived). Payloads carrying pose may weigh `window.CAP_WITH_POSE` 650 KB (Ben's call: worst 639 KB),
    others `CAP` 600 KB; tests size every window from counts (`_pose_size`, checked against real tracks);
  - **opening setup** (Ben: "default to this setup on open"): marker types goals only, layers the camera view only,
    and `prefs.SKIP` keeps `rp_pb_types_`/`rp_pb_layers_` out of the saved file, so every session opens that way;
  - facing and vision are cached per data frame like space (`el.faceCache`, `el.visCache`); every layer on, a frame
    draws in 1.1 ms reused, 2.8 ms when a new data frame rebuilds them;
  - estimated facing is drawn faint and solid: dashes on so small a ring looked like gear teeth (browser).
- 2026-11-18, **phase 3 round C, second part built** (Ben: "do round c part 2 /airtight"; plan tasks 10.6-10.8):
  - **usual shape** (a typical-shape ghost): built, then removed the same day (Ben: "remove the usual shape layer
    for now"); a team's own role spots repeated in only 21 of 168 team-keys. Parked: `docs/plans/PARKED.md`
    P-phase-3-overlays-2; the build is commit 2c499b6;
  - **phase of play**: each chunk carries the phase instances overlapping it (`ph`), a frame taking the latest one
    starting at or before it (`window.phase_rows`/`phase_at`, player `phaseAt`); the scoreboard shows both teams';
  - **view**: every drawn point goes through one affine map (`viewMatrix`; `L.px(x, y)`, `L.py(x, y)`, `L.ang`).
    `vertical` turns the pitch a quarter (home attacks up with the same direction on); `follow` ball/player zooms
    to `zoom` m across on the target's mean over ±1 s (`followCentre`), held so the pitch fills the view. Space is
    drawn through the canvas transform; the vision field's cache is keyed by the map (rebuilt every draw while
    following: 4.7 ms median with every layer, hidden pane).
- 2026-11-18, Ben's look at round C part 2: the match report opens on Overview every session (`rp_view_` not
  saved); Playback opens with the scoreboard and camera view; the heading above the pitch is the final score and
  date; a clicked player keeps a ring and his hover box until he's clicked again, which deselects him everywhere
  (`clicked` = `player.DESELECTED`; payload `selected`); following zooms dots to scale, 60 m across by default; the
  skeleton's scale is capped by its panel's width (a vertical pitch makes the panel tall). Then: the usual-shape
  layer removed, and the layer chips grouped (`LAYER_GROUPS`: match, shape and space, movement, looking, estimates;
  `LAYERS` in that order).
- Gotcha (18 Nov): two bugs today showed only in the browser (the space cache stored over the `el.space` control;
  `has` used before its declaration in `styleControls`). `test_the_component_mounts_reruns_and_draws_every_layer`
  runs the component itself under node with a fake DOM (a Proxy where everything exists): mount with every layer,
  rerun with each mode, draw with a clicked player. Re-introducing either bug fails it. The fake's host must be one
  object across calls, or reruns never reuse their elements.
- Gotcha (18 Nov): DuckDB returns `match_frames` rows in no fixed order; compare such tables after sorting.
- Gotcha (17 Nov): the player lives in a shadow root (`st.components.v2`). From `javascript_tool`, find `.ps-player`
  by walking `shadowRoot`s; its state is `host.getRootNode().__psPlayer`. With the pane hidden, animation frames
  don't run: drive `draw()` through the speed slider's `input` event (it sends nothing to Python).
- Gotcha (17 Nov): Cup `unseen_s` is NULL for estimated rows not seen since a broadcast cut (61,778 of 409,367
  estimated rows in match 1874553). Never infer seen from `unseen_s`; use `detected` (the player's `seen` array).
  Defaulting NULL to 0 drew 12% of a window's player-frames as seen.
- Gotcha (17 Nov): while the browser pane is hidden, `requestAnimationFrame` is throttled (ticks 0.4-1 s apart) or
  stops until a screenshot forces a render. Measure playback timing from the state (`pos` plus time since `last`), not
  from wall-clock waits, and never `await` the player's loop from `javascript_tool`.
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

- 2026-11-18, **phase 4 built** (Ben: "Plan it now", then `/proceed`; plan `docs/plans/2026-11-18-phase-4-timeline.md`):
  - **`football/measures.py`**: each team's back line (four deepest; back-line roles in the frame's spell), block
    length and width, twice a second (every 5th frame from each half's start), in-play frames only, disk-cached per
    match (`measures/<mid>_v<VERSION>`) and as a league summary per match, team and context key. Built with
    `geometry.back_line`/`block` on `positions.match_frames`, so the Timeline equals `window.layer_facts` at every
    sampled frame (`test_the_timeline_is_what_playback_draws`, 50 frames, exact). 0.9 s a match warm, 36 s the league
    cold. Bump `measures.VERSION` when a definition changes;
  - **Timeline** (match report section after Playback): `FR.timeline` -> `MC.timeline`, bins of 30 s-5 min (`rp_tl_`
    keys), a gap under `MIN_BIN_SAMPLES` (10 s), hollow under `HOLLOW_SEEN`; the halves sit side by side
    (`measures.x_offsets`: the second half starts after the first half's added time). Points carry `("none", 0, "from",
    match, frame)`: `nav.moment_of` reads "from", and "Play from here" plays from that frame with no lead-in;
  - **"without the ball" = `measures.sample`**: not in possession *and* a SkillCorner defending phase. Possession alone
    counted a team's own dead-ball corners (bins at +34 m). Takeaways and their league (`league_matches`) use it too;
    the Formations strip's "Out of possession" keys stay possession-based;
  - **R2 failed** (with Ben): the roles back line averaged over the Timeline's samples is within 0.5 m of the
    Formations strip's in 56% of match x key cells (bar 90%), max 4.7 m, high block worst; `test_r2_roles_bar` is a
    strict xfail and a guard holds today's gap;
  - **Formations strip**: "Back line" switch (`<wkey>bldef`), roles (default: A6 found no clear winner) or four deepest
    (`measures.team_lines`/`league_lines`, the Timeline's own samples);
  - **opponents' entries** (team report, Out of possession): `FR.conceded_entries` (every match, by the defending
    team; equal to the other team's entries exactly), lanes by the box lines (`FR.LANES`), `TK.channels` with Wilson
    90% ranges and a league rank; drawn as the opponents attack;
  - **saved moments**: `saved.py` page "moments" (id, source, match, period, frame, the player's whole `opts`, the
    clicked player, note, title, created); ☆ or S in the player sends the `save` trigger; strip type "saved" (stars,
    chip ticks itself after a save, a jump lands exactly on the frame); `playback_ui.reopen`/`moment_state` set every
    option and the clicked player; `&moment=<id>` in the URL until the playhead leaves the frame; lists under Playback
    and on Home (`moment_list`, keys `ch_mnote_`/`btn_m*`); "Export notes to CSV" writes `moments/<source>.csv` beside
    `pitchside.toml` (not committed until Ben says).
- 2026-11-18, **Ben's first look at phase 4** (all built):
  - section bars (any segmented control) wrap to a second row instead of scrolling sideways (theme CSS on
    `stButtonGroup`); the match report's section bar has its own full-width row;
  - Timeline: the legend sits under the tick labels and names the shading ("<team> had the ball"), substitutions
    (dotted line, ▼) and the dashed link; a break in a team's line is crossed by a dashed link, half-time included,
    with "HT" over the half-time line; a tick that would touch the next (45' twice) is dropped; each goal is a ⚽ on a
    disc in the scoring team's colour with the score after it;
  - **caching** (measured per section, first visit to a match after a restart vs warm; warm was always 0.13-0.32 s):
    the Timeline's chart set its 60-200 shading rectangles with `add_vrect`, which re-validates the layout each call
    (most of 3.6-8.8 s): shapes are now one list assigned once. Per-match position windows, spell lines and the
    league's role lines are kept on disk (`R.disk(db, name, build)`, versioned: `positions.WINDOWS_VERSION`,
    `formation_detect.SPELLS_VERSION`, `LEAGUE_LINES_VERSION`; bump with any change to what they return), and
    `pitchside cache build` fills them for every match (`football/warm.py`, 23 s for 20 matches). First visits after:
    Timeline 0.27-0.44 s (was 3.6-8.8), Playback 0.9-2.2 (2.5-5.4), Formations 1.0-3.5 (0.9-4.2, before the league
    lines went on disk), One figure 0.3 once its PNG exists.
- 2026-11-19, Ben: match report sections "in an intuitive order": Overview, Timeline, Playback, In possession, Shots,
  Out of possession, Formations, Player focus, One figure (glance, how it unfolded, watch it; with the ball and where it
  ended, without it, shape; one player; export). Timeline bins default to 2 minutes (`measures.BIN_DEFAULT`, new key
  `rp_tl_bin2_` so a saved 1 minute doesn't override it).
- Gotcha (18 Nov): plotly's `add_vrect`/`add_vline`/`add_hline`/`add_annotation` re-validate the whole layout per call:
  for more than a handful, build dicts and assign `fig.layout.shapes` / `fig.layout.annotations` once.
- Gotcha (18 Nov): a second top-level `def` of the same name silently replaces the first: a new `takeaways._where`
  broke the Playback takeaways. `test_no_module_defines_a_top_level_name_twice` (test_layout) now fails on any.
- Gotcha (18 Nov): an edit script passed through a bash heredoc turned a backslash-n escape inside a Python string
  into a real line break, three times (saved.py, playback_ui.py, this note). Use Edit for strings with escapes, or
  write the script to a scratch file with the Write tool.
- Gotcha (18 Nov): `pitchside-check` (8602) shares `pitchside_saved.json` with Ben's server too: a ☆ pressed while
  checking writes a moment into his list. Delete it (or restore the file) after checking.

- 2026-12-02, **tidied for going public** (Ben: "Yes, tidy it", to link it in the Cambridge United Data & AI Challenge
  application): `LICENSE` (MIT), README head rewritten for an outside reader (what it does, data, status, screenshots
  in `docs/img/`). Screenshots were taken with headless Chrome driven over CDP from a scratch node script at
  1600 px wide (the browser pane caps its screenshots near 800 px), then cropped; Ben's `pitchside_state.json` was
  backed up first and restored after. Making the repo public is Ben's step.

_Tasks for this project go in the football tracker (`../../../TASKS.md`), not here._

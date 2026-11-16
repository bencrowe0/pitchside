# Reports round 2 Plan

> **Living document**, worked under the `plan-v2` skill. After every task, and the moment
> anything surprising turns up, update the Handover, the Status board and the logs. If this
> file and memory disagree, this file wins; fix whichever is wrong.

**Goal:** Ben's second round of feedback on the match, player and team reports (16 Nov 2026), all of it: interactive
pitch charts with hover and click-through, goal markers on the flow charts, a redesigned xG-ready shot map, shirt
numbers everywhere, takeaway bullets per chart, selectable comparison groups, sectioned player and team pages with
pre-decided plots plus a saved custom-plot builder, cleaner percentile charts, fixed average shapes, and compact pages.

**Architecture:** Pitch panels move from matplotlib PNGs to plotly figures, because hover and click need them (the
one-figure PNG stays matplotlib, for sharing). Each panel is split into a *data* function returning a tidy frame
with a documented column contract (`football/frames.py`: shots, passes, network, shape, engagements, goals), a
*chart* function that draws any frame meeting the contract (`app/pitch.py`, plotly), and a *takeaways* function
returning 2-4 short bullets from the same frame. Optional columns (`xg`, `end_y`, `end_z`) switch features on, so a
future source with xG plugs in by filling a column. Clicking a player or match in any chart or table opens an action
bar (open report / compare) and pushes a back-stack entry, so "Back" returns to the exact view.

**Confer points:**
- **C1 (now, 16 Nov):** this plan, answers to Ben's questions, and the comparison-group map (Task 11). Not blocking:
  work starts at once; Ben can redirect.
- **C2 (after Section B+C, the match report):** Ben tries the interactive match report before the player and team
  pages are rebuilt in the same style (catches a wrong look early, before it's copied to two more pages).
- **C3 (end):** Ben tries the player and team pages; push on his yes.

## Handover

- **Now:** task #1, measuring A3, A4, A7 in the data
- **Last done:** plan written
- **Next:** Task 1: measure A1-A7
- **Uncommitted:** this plan
- **Running / locks:** background pitchside server on port 8601 (`pitchside open`); restart after module edits
- **Waiting on:** nothing (C1 is informational)

---

## Status board

| # | Task | Timebox | Status | Commit |
|---|------|---------|--------|--------|
| 1 | Verify assumptions A1-A7; research shot maps, flow-chart goal markers, report plot sets | 45 min | done | 30c6965 |
| 2 | Frame contracts + plotly pitch kit (pitch, nodes with numbers, arrows, grids, hover) | 60 min | doing | |
| 3 | Click-through and back stack; fix the switch_page error flash | 40 min | todo | |
| 4 | Takeaways framework (bullets per chart) | 25 min | todo | |
| 5 | Match facts: comparison bars, loser muted | 25 min | todo | |
| 6 | Game control and xThreat flow: goal markers (icon, number, name, minute) beyond the bar peak, no overlap | 45 min | todo | |
| 7 | Pass network and average shape: interactive, hover on players and links, takeaways | 60 min | todo | |
| 8 | Final third (passes vs carries clear, incomplete visible), xThreat zones, engagements: interactive + takeaways | 45 min | todo | |
| 9 | Shot map: research-led redesign, xG-ready, end location from ball tracking if A5 holds | 60 min | todo | |
| 10 | Player focus: table with ranks (match, own team) and coloured cells; shirt numbers everywhere | 35 min | todo | |
| 11 | Comparison groups: compatible-position map, chooser on focus and player page, says who is in the median | 35 min | todo | |
| 12 | Player focus: match plots with his actions highlighted, positioning brief | 45 min | todo | |
| 13 | **C2**: Ben tries the match report | 5 min | todo | |
| 14 | Pizza: bigger text, wrapped labels, clear category colours, per-90 check | 25 min | todo | |
| 15 | Role scores: every role (position in brackets), sorted, where he played, lines, colours | 30 min | todo | |
| 16 | Metric groups and percentiles: numbers in columns, grey-but-visible noisy, category colours, hover definitions | 45 min | todo | |
| 17 | Beeswarm and scatter fixes (legend, circle marker same size) | 15 min | todo | |
| 18 | Player sections with pre-decided plots + custom plot builder with saving; match-by-match | 75 min | todo | |
| 19 | Fix the NaN crash in the progression map | 10 min | todo | |
| 20 | Team report: same percentile treatment, sections, most-used players, minutes by position on hover | 60 min | todo | |
| 21 | Team average shape: fix wide players in the middle; formation-based view | 45 min | todo | |
| 22 | Compact layout pass on all three pages | 30 min | todo | |
| 23 | Docs (CLAUDE.md, README, report-ideas, roadmap), tests, **C3** | 30 min | todo | |

---

## Context

- Pages: `app/views/report.py` (183 lines), `player.py` (164), `team.py` (98); drawing `football/report_fig.py`
  (478, matplotlib), `football/player_fig.py` (199), `app/report_charts.py` (229, plotly); numbers
  `football/report.py` (500), `football/stats.py` (444). Read 16 Nov.
- Plotly pitch drawing exists: `app/charts.py:88 draw_pitch` (Explore page). Reuse, extend.
- Shirt numbers: `lineups.number` (with `short_name`, `role`, `role_acronym`, `role_group`), checked 16 Nov.
- Shots: 526 shot events (`end_type='shot'`). Outcome only via `game_interruption_after`: goal_for 61, goal_kick_against
  189 (off target), corner_for 53, free_kick_against 12, throw_in_for 4, goal_against 1, none 206. No shot end
  location column; `xshot_player_possession_*` is SkillCorner's chance of a possession ending in a shot, not xG.
  Ball tracking has `ball_x, ball_y, ball_z, ball_detected` per frame (frames table), checked 16 Nov.
- Comparison group today: `stats.comparison_group(P, role_group, min_minutes)`: every player in the database with that
  SkillCorner role group and at least the minutes threshold, over all their matches (not this match only).
- Ben's chart survey (13 Nov, `docs/report-ideas.md`): reused progression heatmap, flow field, xT bars, xG flow,
  beeswarm, quadrant, percentile bars; not yet reused: pass flow, k-means pass clusters, waffle, Voronoi, pass sonar,
  radar.
- Ben's "waffle plot" on the player page = the pizza (it is the only chart of that kind there).
- Notes read 16 Nov: analysis checklist §3 (show uncertainty, sample size), §6 (headline first, title states the
  takeaway, colour-blind safe, concise); toolkit: plotly for interactive charts, mplsoccer kept for the shareable PNG.

### Assumptions (verified by Task 1)
- **A1** Streamlit 1.67 `st.plotly_chart(on_select="rerun", selection_mode="points")` returns the clicked point's
  customdata on a pitch scatter. Check: small test page / script.
- **A2** Plotly can show hover on pass-network links (invisible midpoint markers carry the hover). Check: render.
- **A3** The progression NaN crash comes from events with no start coordinates in some match. Check: query.
- **A4** Auckland's LM/RM sit centrally because positions are averaged per role across matches where the role label
  means different slots (or sides swap). Check: per-match average y for those players.
- **A5** Shot end points can be read from ball tracking: ball crossing the goal line (or stopping) within ~2 s of the
  shot, with `ball_z` usable for height. Check: share of the 526 shots with a detected crossing; sanity on goals.
- **A6** The error flash on player → match report is a widget key restored before its options exist. Check: logs.
- **A7** `lineups.number` is filled for every player who appears. Check: count nulls.

### Decisions already taken
- Ben, 16 Nov (verbatim points in the conversation): hover everywhere; click player/match → report with a way back;
  numbers with every player; xG-ready shot map; comparison groups the user can pick among appropriate ones; sections
  of pre-decided plots plus your own (savable); noisy = grey but still clearly visible; compact pages.
- Earlier (13 Nov): every multiple choice is `widgets.pick_many`; Football Manager style theme; colour-blind-safe
  team colours HOME `#33BBEE`, AWAY `#EE7733`.

## Requirements

- **R1** Every player-bearing chart shows the shirt number and name on hover, and every label uses "#n Name" —
  guard: test that chart builders put `number` in hover/customdata for each frame type.
- **R2** Hover info on every pitch chart point/line — guard: test each chart's traces have `hovertemplate`.
- **R3** Clicking a player or match anywhere offers open/compare and a working Back — guard: manual check in the pane
  per page; unit test of the back-stack functions.
- **R4** Flow charts mark each goal with icon, "#n Name", minute, outside the bars/line, labels never overlapping —
  guard: test the label placer returns non-overlapping boxes for close goals (e.g. 2 goals in 2 minutes).
- **R5** Shot map works with and without xG — guard: test renders with an `xg` column and without.
- **R6** Comparison groups only offer compatible positions; the page says who is in the median — guard: test the map.
- **R7** No chart crashes on missing coordinates — guard: test with NaN rows for each frame type.
- **R8** Charts take frames by contract, not database queries — guard: chart modules import no `report`/`db`.
- **R9** Existing 39 tests keep passing — guard: `pytest`.

## Bars (set before measuring)

- Shot end location shown only if ≥70% of shots get an end point that passes a sanity check (goals' end points inside
  the goal mouth in ≥90% of cases) — below that it's noise on the chart — set 16 Nov, before any result was seen.
- A page renders a new match/player in ≤3 s in the pane, cached ≤1 s (today about 1.5 s) — set 16 Nov.
- Takeaway bullets: at most 4 per chart, each under ~15 words — set 16 Nov (Ben: "not waffly").

## Not in this plan

- A fitted xG model — no xG data to train or check one on; the shot map is ready for an `xg` column instead.
- Phase 2 (playback) — next after this round, per PLAN.md.
- Ben's charts needing more data (k-means pass clusters need many matches per team; radar duplicates the pizza).

## File structure

| Path | Change | Why |
|---|---|---|
| `football/frames.py` | new | column contracts + builders from report.py data |
| `app/pitch.py` | new | plotly pitch kit and pitch charts |
| `app/takeaways.py` | new (or in frames) | bullet generators |
| `app/nav.py` | new | click actions, back stack |
| `app/report_charts.py` | edit | percentile/role/beeswarm fixes, flows |
| `app/views/report.py`, `player.py`, `team.py` | rewrite | sections, compact layout |
| `football/stats.py` | edit | groups map, roles across positions |
| `football/report.py` | edit | goals with numbers, shot outcomes/end points |
| `tests/test_frames.py`, `tests/test_pitch.py`, `tests/test_nav.py` | new | guards R1-R8 |

## Design

| How it breaks | Handling |
|---|---|
| Missing coordinates | frames drop rows without x/y and count them in a caption |
| Source lacks a column (xg, number) | contract marks it optional; chart degrades (no size scale, name only) |
| Click on a trace without customdata | ignored |
| Back stack after a page reload | stored in session_state; empty stack hides Back |
| Many labels near each other | greedy vertical stacking of goal labels in data units |

---

## Open questions

- **Q1** Should the custom-plot builder's saved plots be per machine (gitignored file) or shared in the repo? Default:
  per machine, `.cache/saved_plots.json`... moved to `pitchside_saved.json` beside `pitchside.toml` so a cache clear
  doesn't wipe them. Ben can say otherwise at C2.

## Decision log

- 2026-11-16 · interactive pitch charts · plotly for every on-page panel, matplotlib only for the one-figure PNG ·
  hover/click impossible on PNGs · reverse by keeping `report_fig` panels.
- 2026-11-16 · "should we have an xG graph?" · no separate xG chart: no xG in this data; the flow chart takes an `xg`
  column when a source has one · Ben can ask for both.
- 2026-11-16 · docs/plans/ created in the pitchside repo for this plan (plan-v2 default location).
- 2026-11-16 · page structure · a section switch (segmented control, remembered) instead of one long scroll or
  st.tabs: only the chosen section is computed (faster) and it survives page switches (tabs reset) · reverse: tabs.
- 2026-11-16 · team shape · formation view: per most-used formation (from starting roles), each slot as a dot with a
  1-SD ellipse, labelled by slot (LCM not LM), hover lists players by share of minutes in the slot · the ellipse
  shows rotation that a bare average hides (research) · reverse: plain averages.
- 2026-11-16 · shot outcomes · from `game_interruption_after`: Goal / Off target (goal kick) / Saved or deflected
  out (corner) / Blocked, saved or play on · the only outcome signal in the events; labels say what's actually known.

## Progress log

- 2026-11-16 11:03 · #1 started
- 2026-11-16 11:05 · #1 finished — A4/A5/A7 measured, A3 partial; A1/A2/A6 checked in tasks 2-3 where built; research logged
- 2026-11-16 11:05 · #2 started
- 2026-11-16 11:08 · #2 finished — frames.py contracts + builders, app/pitch.py kit; 7 tests pass
- 2026-11-16 11:08 · #3 started

## Findings

- 2026-11-16 · A7 holds: `lineups.number` filled for 719/719 rows.
- 2026-11-16 · A4 false as stated: Auckland's "LM"/"RM" (Gallegos, Brimmer, Verstraete) average |y| 2-6 m in every
  match: SkillCorner's LM/RM are the left/right *central* midfielders of a midfield three/two, not wide midfielders.
  The plot was right, the label misleads. Fix: label slots by where they play (formation slots, e.g. LCM), and show
  SkillCorner's label in hover. Lineup roles: CF 104, SUB 96, RW 65, LW 62, RCB 45, LCB 44, RB 43, GK 40, RM 40,
  LM 40, LB 36, AM 27, RDM 17, LDM 13, CB 11, RWB 10, LWB 9, DM 7, LF 5, RF 5.
- 2026-11-16 · A5 fails the bar: a goal-line crossing within 2 s found for 59.5% of 526 shots (bar 70%); goals with a
  crossing land inside the mouth (±0.3 m) 80% (bar 90%). No end-location panel; parked P-reports-round-2-1. Outcome
  classes from the restart after the shot instead: goal 61, goal kick (off target) 189, corner (saved or deflected
  out) 53, no stoppage (blocked, saved and held, or play on) 206, other 17.
- 2026-11-16 · A3: the most-tracked player has 2 passes with NaN x1, none with NaN x0; the crash case needs the exact
  player (Task 19). Charts will drop NaN rows (R7) regardless.
- 2026-11-16 · Research (web, 16 Nov): shot maps: half pitch, vertical, size = xG when present, outcome by fill/shape
  (goal filled in accent, saved filled, off target hollow, blocked ×), stats row beside (shots, goals, on target,
  xG, xG/shot, distance) ([mplsoccer scatter](https://mplsoccer.readthedocs.io/en/latest/gallery/pitch_plots/plot_scatter.html),
  [Soccermetrics xG plots](https://soccermetrics.net/?p=3738)). Race charts: goal marker on the step with scorer and
  minute in team colour ([ggfootball xg_chart](https://aymennasri.r-universe.dev/ggfootball/doc/manual.html),
  [BTVC race charts](https://btvc.beehiiv.com/p/explainer-btvc-xg-race-charts-pass-networks)). Shapes: averages
  mislead when players rotate; Stats Perform clusters shapes per phase, and a Ligue 1 paper draws each role as a
  1-SD ellipse ([The Analyst](https://theanalyst.com/articles/shape-analysis-automatically-detecting-formations/),
  [arXiv 2502.03342](https://arxiv.org/pdf/2502.03342)). Scouting platforms group player stats in tabs (attacking,
  passing, defending) with pitch maps beside the numbers ([Hudl StatsBomb](https://www.hudl.com/products/statsbomb/platform)).
  The background research agent couldn't run: auto mode can't review Agent calls the context-mode hook rewrites.

## Parked

- P-reports-round-2-1 — shot end location from ball tracking (fails the bar)

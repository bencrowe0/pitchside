# Phase 3: overlays and ghosts Plan

> **Living document**, worked under the `plan-v2` skill. After every task, and the moment
> anything surprising turns up, update the Handover, the Status board and the logs. If this
> file and memory disagree, this file wins; fix whichever is wrong.

**Goal:** PLAN.md phase 3 (Ben, 17 Nov: "Yes, plan + round A"): layers drawn on Playback's pitch, in three rounds,
each ending with Ben's try. Round A (geometry layers and honest estimated positions) is built in this session; rounds
B (space control) and C (facing, vision cones, typical-shape ghost) are planned here and detailed when they start.

**Architecture:** Layers are drawn per frame in `player.js` on the canvas, under the dots, from data the browser
already holds (30 s chunks of positions). Python adds only small per-half extras to the payload: each player's
goalkeeper flag and line in his team's shape (from the match roles, as the Formations section reads them), phase
of play runs for the scoreboard, and the frames flagged as one-frame jumps. Layer switches live in the player as
chips (`opts`), like the strip's marker chips, so ticking one never needs Python to build anything. Every measure a
layer draws is also written in Python (`football/geometry.py`), for the takeaways now and phase 4b's clips later; an
agreement test runs `player.js`'s exported geometry under node on real frames and compares with Python.

**Confer points:**
- **C1 (17 Nov, done in chat):** the round outline; Ben: "Yes, plan + round A". The departures from PLAN.md listed
  under "Decisions already taken" were in that outline.
- **C2 (end of round A):** Ben's first look at the layers' style and switches, before rounds B and C copy them. Push
  on his yes. **Closed 18 Nov:** fixes in 8.1 (pushed, 845e877), then Ben: "phase 3 round a looks finished. continue
  with round b".
- **CB (end of round B):** Ben tries space control and picks the palette (`teams` or `bwr`); push on his yes.
  **Closed 18 Nov:** after two reworks (influence, then smooth with settings) and the speed fix: "keep shares as is,
  push both, start round c".
- **C3 (end of round C):** Ben tries all of phase 3; feedback round.
- Round B, at its try: Ben picks the space-control colours (team pair fading to clear, or blue/white/red).

## Handover

- **Now:** 10.8: round C second part built and checked in the browser; Ben tries it (CC2 = C3, all of phase 3)
- **Last done:** 10.6 usual-shape ghost and phase on the scoreboard; 10.7 vertical pitch and camera follow
- **Next:** Ben's try (CC2/C3), fixes first; push on his yes. Open for Ben: the ghost's repeat rule shows a team's
  own spots in only 21 of 168 team-keys (Findings, 10.6)
- **Uncommitted:** none (2c499b6, not pushed)
- **Running / locks:** Ben's pitchside server on 8601 restarted on round C part 2; 8602 stopped
- **Waiting on:** Ben (CC2)

---

## Status board

| # | Task | Timebox | Status | Commit |
|---|------|---------|--------|--------|
| 1 | Check assumptions A1-A6 | 20 min | done | 56e319b |
| 2 | Python: geometry.py and the payload's overlay data | 40 min | done | 8eb0710 |
| 3 | Layer options: opts schema and the chips row | 25 min | done | f8dbb40 |
| 4 | Draw the round A layers in player.js | 60 min | done | 072768f |
| 5 | Estimated positions shown honestly | 35 min | done | 036baa7 |
| 6 | Agreement and speed checks (node, browser) | 30 min | done | 30aac06 |
| 7 | Takeaways follow the layers | 20 min | done | cff2e5e |
| 8 | Browser look, docs, full suite, commit (C2) | 30 min | done | 4210b21 |
| 8.1 | C2 fixes: lone-player bar; lines, back line, takeaways, hover role and a match report table re-read after substitutions | 60 min | done | c91f84e |
| 9 | Round B: space control (split into 9.1-9.7 when it started, 18 Nov) | 120 min | split — detailed into 9.1-9.7 | |
| 9.1 | Library check; B1-B3 | 20 min | done | |
| 9.2 | Python geometry: voronoi_cells, control_grid, space_shares | 40 min | done | 6572f51 |
| 9.3 | Opts: space layer and its settings | 20 min | done | 9fecb61 |
| 9.4 | Draw space control in player.js | 60 min | done | 40ca935 |
| 9.5 | Agreement and speed | 30 min | done | 40ca935 |
| 9.6 | Takeaways follow space control | 20 min | done | f53fe4d |
| 9.7 | Browser look, docs, full suite, commit (CB) | 30 min | done | e1c7301 |
| 9.8 | CB feedback: smooth rebuilt (dA^4 / (dH^4 + dA^4), 0.5 m) as default; influence and Voronoi as modes; team colours | 60 min | done | 31c83f8 |
| 9.9 | Ben: space settings: even colour white/black, smoothing (smooth power), even band; defaults; speed | 40 min | done | 9ba479f |
| 10 | Round C: facing, cones, typical-shape ghost (split into 10.1-10.8 when it started, 18 Nov) | 180 min | split — detailed into 10.1-10.8 | |
| 10.1 | Library check; C1-C6 measured | 25 min | done | 2608fb8 |
| 10.2 | Facing: real (pose matches) and estimated with a calibrated miss table; Python + payload | 45 min | done | 1a5a765 |
| 10.3 | Facing arrows and vision cones in the player | 50 min | done | 485ddf0 |
| 10.4 | Skeleton panel for a clicked player (pose matches) | 35 min | done | d7a551b |
| 10.5 | Browser look, suite, commit (CC1: Ben tries facing, cones, skeleton) | 25 min | done | d7a551b |
| 10.5.1 | CC1 feedback: vision drawn exactly; skeleton animated in the player, right of the pitch, view kept; opening setup | 60 min | done | 38523ee |
| 10.6 | Typical-shape ghost + phase on the scoreboard | 60 min | done | 2c499b6 |
| 10.7 | Camera follow and vertical pitch | 45 min | done | 2c499b6 |
| 10.8 | Browser look, docs, suite, commit (CC2/C3: Ben tries the rest) | 30 min | done | 2c499b6 |
| 10.8.1 | CC2 feedback: Overview first, scoreboard on, final-score heading, pinned box and deselect, dots to scale when following (60 m), skeleton fits a vertical pitch's panel | 45 min | done | 736e509 |
| 10.8.2 | Ben: usual-shape layer removed (parked P-phase-3-overlays-2); layer chips in groups | 25 min | done | (this commit) |

- **Status:** `todo` · `doing` · `done`; `parked — {reason} ({P-ID})`; `split — {why}`; `dropped`.
- **Timebox:** my own working time.

---

## Context

- PLAN.md phase 3 (rewritten 17 Nov) lists the layers, the honesty rules and the tests; the house protocol (PLAN.md,
  "House protocol") applies to everything here.
- The player (`src/pitchside/player/player.js`, 775 lines, 17 Nov) draws one frame in `draw()`: pitch, camera patch,
  event arrow, dots, ball. `frameData` interpolates positions between data frames. Pure functions are exported and run
  under node by `tests/test_player.py` (timing, navigation).
- Chunks (`window.chunk_json`) carry per frame and player: x, y (smoothed `x_s`/`y_s`), seen, unseen, speed; per frame:
  ball, camera corners. 108-156 KB a chunk; three under 600 KB on every half tested (CLAUDE.md, 17 Nov).
- The positions table also has `vx`, `vy` and `qc_speed_jump` (`adapters/skillcorner.py:186-188`), not sent yet.
- Player options (`player/__init__.py` `DEFAULT_OPTS`, `clean_opts`, `check_payload`) are reported as `opts` and kept
  as `rp_pb_` keys (`playback_ui.keys`); changing one draws at once in the browser (CLAUDE.md, 17 Nov).
- Formations (`formation_detect`): `match_roles` gives each player's role in a match; `role_shapes(db, team, mids)`
  averages the ten kept roles per context key; `read_shape` cuts them into lines with `match_lines`; `role_lines`
  gives the back line per key. The Formations strips' back line = line 1 of `read_shape` per key.
- The paused-frame takeaway already reads a back line: the deepest line of `match_lines` on the frame's ten
  (`window.moment`), against `role_lines` for the phase.
- Penn et al. 2025, as cited in the Cup's `qc/expectations.md:30`: mean error of an unseen player's estimated position
  passes ~10 m beyond 10 s unseen. No SkillCorner figure exists.
- Goals: `R.goals` credits the scoring team (`team_id`); the strip's goal markers carry it (`window.markers`), and
  `test_window` checks every goal is on the strip.
- PARKED.md: one entry (P-reports-round-2-1, shot end location): not touched by this plan.
- Toolkit (17 Nov): mplsoccer's unreleased `animate` branch lists the layer set (trails, hulls, lines, scoreboard,
  camera follow); PitchAura, databallpy, accessible-space for round B's check.

### Assumptions (verified by Task 1)
- **A1** JS velocity from smoothed positions (central difference over ±0.2 s) agrees with the cleaned `vx`/`vy`, so
  velocity arrows need no new payload arrays. Task 1 compares on 3 chunks.
- **A2** One-frame jumps (`qc_speed_jump`) are still visible in the smoothed `x_s`/`y_s` the player draws; if not,
  marking them adds nothing. Task 1 measures the step at flagged rows against neighbouring steps.
- **A3** Every outfield player who appears in a match has a role in `match_roles` and that role is among the ten
  `role_shapes` keeps, so he gets a line. Task 1 counts the players without one.
- **A4** Phase-of-play runs per half are small (under 20 KB a match) and can join the cached strip.
- **A5** `draw()` today takes well under 8 ms a frame, leaving room for the layers. Task 1 times it in the browser.
- **A6** My pace: `progress.mjs` ratio from prior plans (one prior plan here).

### Decisions already taken
- Ben, 17 Nov: "Yes, plan + round A", after the outline in chat with these departures from PLAN.md:
  - layer switches are chips inside the player (opts), not a `pick_many` with key `pv_layers` (that key predates the
    17 Nov rule that player options never rerun Python; `pv_` keys are now `rp_pb_`);
  - phase 3 is split into rounds A, B, C, each with a try.
- PLAN.md (13 Nov, agreed): layers off by default and kept between visits; estimated positions always look estimated;
  "seen only" makes team layers say "incomplete"; the halo is labelled an assumption; jumps drawn interpolated and
  marked, display only; Python and JavaScript agree on one frame.

## Requirements

- **R1** Every round A layer is drawn from data already in the browser; ticking one changes the drawing at once and
  builds nothing in Python. — guard: the layer data is in the payload (`check_payload`); node test that the
  geometry functions take a frame and the payload's player list only.
- **R2** One definition per measure, in both languages. — guard: agreement test (node vs `geometry.py`) on real frames.
- **R3** Formation lines and the role-based back line follow the Formations section's reading of the match. — guard:
  test that each player's line equals `read_shape`'s slot for his role, every Cup match.
- **R4** Estimated positions stay honest: "seen only" hides them and team layers then say "incomplete"; segments and
  outlines through an estimated player are dashed; the halo is labelled an assumption with its source; flagged jumps
  are marked. — guard: node tests on the incomplete rule; the legend text test.
- **R5** Fast enough: drawing stays inside the frame budget; the payload stays inside its cap. — guard: bars below;
  `test_window`'s payload cap.
- **R6** Takeaways follow the layers: with the back line or block outline on, the paused frame's takeaways give the
  drawn measure. — guard: test that the takeaway number equals `geometry.py` on that frame.
- **R7** House protocol: style tokens, a legend line for every layer on, players as "#9 Name", credits. — guard:
  `test_style`, review at C2.
- **R8** Nothing else breaks. — guard: full suite (`pytest -m "slow or not slow"`).

## Bars (set before measuring)

- `draw()` median ≤ 8 ms a frame with every round A layer on, 1400 px wide, in the browser pane — half a 60 Hz frame,
  leaving the rest for the browser — set 17 Nov 16:50, before any result.
- JS velocity vs cleaned `vx`/`vy`: median vector difference ≤ 0.3 m/s over seen players on 3 chunks — a tenth of a
  jog, below what an arrow shows — set 17 Nov 16:50.
- Python vs JS: hull area, back-line heights and line memberships equal to 1 cm / exactly, on 50 random frames from 5
  matches — set 17 Nov 16:50.
- Three chunks plus the new overlay data still under the 600 KB payload cap on every half `test_window` checks —
  the existing cap — set 17 Nov 16:50.

## Not in this plan

- Pitch-control *models* (databallpy, accessible-space): PLAN.md keeps them out of the viewer.
- A model-based "where he should be" ghost: an idea (PLAN.md).
- Phase-specific formation lines: round A uses the in/out of possession shapes; per-phase shapes come with round C's
  typical-shape ghost, which needs the phase runs anyway.

## File structure

| Path | Change | Why |
|---|---|---|
| `src/pitchside/football/geometry.py` | new | hull, back lines (two definitions), block size, velocity, lines: Python side |
| `src/pitchside/football/window.py` | edit | players' `gk`, `line_in`, `line_out`; jump flags in chunks; phase runs on the strip |
| `src/pitchside/player/__init__.py` | edit | opts: `layers` and their settings; payload keys documented and checked |
| `src/pitchside/player/player.js` | edit | layer chips; drawing; exported geometry for node |
| `src/pitchside/football/takeaways.py`, `app/playback_ui.py` | edit | takeaways for the drawn layers |
| `tests/test_geometry.py` | new | agreement, lines vs Formations, velocity vs vx/vy |
| `tests/test_player.py`, `tests/test_window.py` | edit | opts, payload, incomplete rule |
| `PLAN.md`, `CLAUDE.md`, `README.md`, `app/views/roadmap.py` | edit | status, decisions |

## Design

Round A layers (all off by default except the camera patch, which is drawn today):

| Layer | Drawn | Data |
|---|---|---|
| Trails | each player's last 2, 3 or 5 s, fading | chunks (previous chunk is loaded) |
| Velocity | arrow to where he'll be in 1 s | central difference of positions |
| Block outline | convex hull of each team's outfield ten, team colour, faint fill | positions, `gk` |
| Formation lines | each line of the team's shape joined, right to left | `line_in`/`line_out` by who has the ball |
| Back line | per team, at its mean depth, labelled in metres from halfway; switch: four deepest outfielders or the back-line roles | positions, `gk`, lines |
| Ghost: earlier | the same players 1, 2 or 3 s before, hollow and faint | chunks |
| Scoreboard | clock, score, phase of play, the event being played | strip goals, phase runs, active marker |
| Camera | the patch of pitch the camera shows (on by default, as now) | chunks |

Honesty: "seen only" switch; uncertainty halo (radius grows with time unseen, labelled "assumption: ~10 m after
10 s unseen, Penn et al. 2025"); jumps marked if A2 holds.

| How it breaks | Handling |
|---|---|
| Trail or ghost frame not loaded (just after a jump) | draw what's loaded; nothing for missing frames |
| Trail crosses a broadcast cut | break the trail at frames with no positions |
| Fewer than 10 outfield players (red card, cut) | hull/back line from those present; scoreboard unaffected |
| Player with no line (A3) | not joined; counted in the legend |
| Nobody has the ball | formation lines use the out-of-possession shape for both teams |
| "Seen only" and a team has hidden players | team layers not drawn; "incomplete: N not seen" in the team colour |
| Flip (same attacking direction) | geometry in data coordinates; only `L.px/py` flip, as now |

---

## Section A: round A

### Task 1: Check assumptions A1-A6
**Timebox:** 20 min. **Done when:** each of A1-A6 has a measured answer in Findings. **Serves:** R2, R4, R5.
- [ ] A1, A2, A3, A4 in one scratch script over the Cup data; A5 in the browser; A6 from `progress.mjs`.

### Task 2: Python geometry and overlay data
**Timebox:** 40 min. **Done when:** `geometry.py` and the payload extras exist, `check_payload` checks them, tests
pass. **Serves:** R1, R2, R3, R5.
- [ ] Failing tests: lines equal `read_shape` slots (R3); payload carries `gk`/`line_in`/`line_out`; cap holds.
- [ ] Implement; verify `pytest tests/test_geometry.py tests/test_window.py`.

### Task 3: Layer options
**Timebox:** 25 min. **Done when:** `opts.layers` (and trail, ghost, back-line, seen-only, halo settings) round-trip
through `clean_opts` and the chips row shows them. **Serves:** R1, R7.
- [ ] Failing test: `clean_opts` keeps known layers, drops unknown; `check_payload` refuses bad ones.

### Task 4: Draw the layers
**Timebox:** 60 min. **Done when:** every round A layer draws in the browser, under the dots, both attacking
directions. **Serves:** R1, R7.
- [ ] Node tests for the exported geometry (hull, back line, velocity, lines) on hand-made frames first.

### Task 5: Estimated positions honestly
**Timebox:** 35 min. **Done when:** seen only, incomplete labels, dashed segments, halo, jump marks work. **Serves:** R4.

### Task 6: Agreement and speed
**Timebox:** 30 min. **Done when:** agreement bar met on 50 frames; draw time measured against its bar. **Serves:** R2, R5.

### Task 7: Takeaways follow the layers
**Timebox:** 20 min. **Done when:** back line and block takeaways appear with those layers on and equal
`geometry.py`. **Serves:** R6.

### Task 8: Browser look, docs, suite, commit
**Timebox:** 30 min. **Done when:** screenshot of layers on a real moment; PLAN.md, CLAUDE.md, README, Roadmap
updated; full suite green; committed; C2 asked. **Serves:** R7, R8.

## Section B: round B, space control (detailed 18 Nov)

Plan agreed in chat 18 Nov (plan mode, approved). One layer chip **"Space control"** (`space`), off by default,
drawn first (under the camera patch and every round A layer). Settings beside the chips while it's on: `space`
voronoi/smooth (default voronoi), `scale` 1/2/4 m (smooth only, default 2), `project` (0.5 s ahead by `velocityAt`,
default off), `palette` teams/bwr (Ben picks at CB).

- **Voronoi:** the pitch rectangle clipped by each bisector half-plane (Sutherland-Hodgman), one cell per player
  present, goalkeepers included. Team colour fill, faint; white boundaries; an estimated player's cell at half alpha.
- **Smooth:** home share per 1 m cell centre = `1 / (1 + exp((dHome - dAway) / scale))`, nearest-player distances;
  an ImageData on an offscreen canvas scaled with smoothing; flip through the transform. A visual aid, nothing fitted.
- **Honesty:** "seen only" with anyone hidden → not drawn, "incomplete" label; frames missing players (B1) decide
  between drawing from those present (with a legend count) and incomplete.
- **Python:** the same algorithms in `geometry.py` (one definition, two languages); mplsoccer's `Pitch.voronoi` is
  the independent oracle in the tests.
- **Takeaways:** `layer_facts` + `TK.moment`: each team's share of the pitch and of the opponent's half.

Requirements (round B):
- **R9** The layer draws from data already in the browser; the payload doesn't change. — guard: `test_window` cap;
  `check_payload` unchanged keys.
- **R10** One definition in both languages. — guard: agreement test, cell areas to 1 cm² and grid values to 1e-9, on
  the 50 frames of round A's test.
- **R11** Honest: cells cover the pitch once; 0.5 on a bisector; seen only → incomplete; estimated cells fainter;
  legend says it's a visual aid. — guard: Python and node tests; legend text test.
- **R12** Fast: `draw()` median ≤ 8 ms with every layer on (space smooth, projected). — guard: browser measure.
- R6 (takeaways), R7 (house style, credits), R8 (suite) carry over.

Bars (set 18 Nov, before any result):
- Python vs JS: per-player Voronoi cell area equal to 0.01 m², smooth grid equal to 1e-9, same 50 frames.
- Python Voronoi vs mplsoccer: per-player cell area equal to 0.01 m² on 20 real frames.
- `draw()` median ≤ 8 ms, all layers on with smooth projected, 1400 px viewport, browser pane.

### Task 9.1: Library check; B1-B3
**Timebox:** 20 min. **Done when:** B1-B3 measured in Findings; library decision logged. **Serves:** R9-R12.
- B1: frames with tracking but under 22 positions: how many, and why. B2: smooth grid time in node (105×68×22).
  B3: mplsoccer `Pitch(pitch_type='skillcorner', pitch_length, pitch_width).voronoi` runs on Cup sizes, covers once.

### Task 9.2: Python geometry
**Timebox:** 40 min. **Done when:** `voronoi_cells`, `control_grid`, `space_shares` pass cover-once, bisector, sums
and the mplsoccer oracle bar. **Serves:** R10, R11. Verify: `pytest tests/test_geometry.py`.

### Task 9.3: Opts
**Timebox:** 20 min. **Done when:** `LAYERS` has `space`; `space`, `scale`, `project`, `palette` round-trip through
`clean_opts`, `check_payload` refuses bad ones; JS LAYERS order test passes. **Serves:** R7, R9.

### Task 9.4: Draw in player.js
**Timebox:** 60 min. **Done when:** both modes draw in the browser under everything, both directions, settings row,
honesty rules, legend note; node tests (cover-once, bisector, incomplete) pass. **Serves:** R9, R11, R7.

### Task 9.5: Agreement and speed
**Timebox:** 30 min. **Done when:** R10 bars met on the 50 frames; draw median measured against R12's bar.

### Task 9.6: Takeaways
**Timebox:** 20 min. **Done when:** with the layer on, the paused frame's takeaways give the space shares, equal to
`geometry.py` (test). **Serves:** R6.

### Task 9.7: Browser look, docs, suite, commit (CB)
**Timebox:** 30 min. **Done when:** screenshot of both modes on a real moment (8602); PLAN.md, CLAUDE.md, README
(status, credits, tools), toolkit, Roadmap updated; full suite green; committed; CB asked. **Serves:** R7, R8.

## Section C: round C (detailed 18 Nov)

Ben, 18 Nov: "keep shares as is, push both, start round c /airtight". Scope is PLAN.md phase 3's remaining list:
facing arrows, vision cones, skeleton panel, typical-shape ghost (with the odd/even repeat check and league fallback),
phase of play on the scoreboard (moved here from round A, A4), camera follow, vertical pitch. Two sub-rounds, each
ending with Ben's try (he has reworked every round so far): **C1** facing, cones, skeleton; **C2** ghost, phase,
camera follow, vertical pitch.

- **Facing (PLAN.md):** real where the source has it (`facing` view: the 2 pose matches, shoulder facing at 10 fps
  for seen players); elsewhere the rule "movement above 2 m/s, else face the ball" (Cup idea L: median miss 22°, 76%
  within 45°), drawn lighter and labelled estimated, with its uncertainty from the miss distribution on the pose
  matches by speed band and whether the ball is behind, calibrated once and cached. F1's model would replace the
  table through the same interface (not built here).
- **Vision cones:** ±60° default (±90° option), 30 m, narrower with speed, widened by the facing uncertainty.
- **Skeleton panel:** the clicked player's joints at the nearest pose frame, pose matches only.
- **Ghost:** the team's usual role spots for the frame's phase (absolute, attacking frame: `role_shapes` x, y over the
  team's matches), faded with role names; hover says how far each player is from his usual spot; falls back to the
  league or isn't drawn where the team's shape for that phase didn't repeat (odd vs even matches); takeaway gives the
  biggest departure.
- **Honesty (R4 carries):** estimated facing and cones drawn lighter; "seen only" makes the ghost incomplete like the
  other team layers.

Assumptions (checked by 10.1):
- **C1** The `facing` view has facing for most seen player-frames on the two pose matches (Cup: 96-98%) and joins the
  positions on (match, frame, player).
- **C2** The rule's miss on the pose matches, by speed band (0-1, 1-2, 2-4, 4+ m/s) x ball behind (> 120° from
  movement) or not, reproduces idea L's figures (median 22°), so a calibrated table is honest.
- **C3** Facing adds little to the payload: one small integer per player-frame on 2 matches only, inside the 600 KB cap.
- **C4** Pose joints for one player at one frame read fast from the parquet (predicate pushdown), under 0.5 s.
- **C5** Phase per frame: how often it's null or flips within a second (A4: 45.5% null, flicker), and whether the
  phases table's instances give steadier runs to show and to key the ghost by.
- **C6** The ghost's repeat check: per team and phase, odd vs even matches give spots within some distance; how many
  team-phases pass.

Bars (set 18 Nov, before results): estimated-facing 80% arcs hold 75-85% of pose facings on the pose matches; draw
median ≤ 8 ms with every layer on (visible pane), cones included; payload under the 600 KB cap on every half;
Python and JS agree on estimated facing to 1e-9° on 50 real frames.

### Task 10.1: Library check; C1-C6
**Timebox:** 25 min. **Done when:** each of C1-C6 measured in Findings; PitchAura, `ssac26_visual_exploratory_behavior`
and mplsoccer's animate layer set checked and logged. **Serves:** all.

### Tasks 10.2-10.8
Detailed in their rows above; each starts with failing tests (Python and node), ends with the targeted tests, and
the sub-round ends with the full suite, a browser look on 8602 (Ben's saved choices backed up and restored) and a
commit.

---

## Open questions

- **Q1** Space-control colours — Ben, at round B's try; blocks nothing in round A.
- **Q3** (CB feedback, 18 Nov) Ben: "i'm not sure the pitch control overlay should just be a smoothed version of
  voronoi. see ben griffiths version - it looks a lot smoother, cleaner and high res than ours" (screenshot: a light
  blue/white/red surface with rounded zones around players). Ours is the logistic of nearest-distance gaps, so it keeps
  Voronoi's seams, and the 1 m grid plus fade-to-clear shows dark creases. Option found: Fernández & Bornn 2018
  influence model as databallpy implements it (MIT; per-player Gaussian centred 0.5 s ahead, stretched by speed,
  radius 4-10 m growing with distance to the ball; control = sigmoid(home - away)). Changes the feature (PLAN.md kept
  pitch-control models out of the viewer): asked Ben.
- **Q2** (C2 feedback, 18 Nov) Formation lines after substitutions: keep one shape per match, or re-read per spell?
  **Answered** (Ben, 18 Nov): "re-read after subs", and "anything else that needs re-reading after subs should be
  done too". Built as task 8.1.

## Decision log

- 2026-11-18 · usual-shape ghost removed (Ben, after "what is it for?" and the answer that it mostly showed the
  league's spots: "remove the usual shape layer for now") · all its code and tests out (Python and JS); the phase
  instances in the chunks stay (the scoreboard uses them); parked as P-phase-3-overlays-2 · reverse: `git revert` this
  commit's removal, or take 2c499b6's files.
- 2026-11-18 · layer order (Ben: "sort the layers in a more intuitive order") · chips in five named groups: Match
  (scoreboard, camera view), Shape and space (formation lines, back line, block outline, space control), Movement
  (trails, earlier, velocity), Looking (facing, vision), Estimates (uncertainty); `LAYERS` (Python) and `LAYER_KEYS`
  (JS) in that order, settings beside the chips in the same order · grouped by what a viewer asks (the match, the
  team's shape, how players move, what they see, how sure the positions are) · reverse: the old order in 736e509.

- 2026-11-18 · CC2 feedback (Ben: "match report should open to overview by default"; "have scoreboard on by default
  too. make the big heading card above the pitch just show the final score and date"; "when you click a player, can
  you keep his hover box with him until he is clicked again (which completely deselects him in all regards) or someone
  else is clicked"; "scale players accordingly when following ... follow ball should default to 60m") · the report's
  section isn't saved (`prefs.SKIP` `rp_view_`), so every session opens on Overview (a URL frame still opens
  Playback); default layers scoreboard + camera; zoom 60; the heading is the official final score and the date (the
  clock, score at the moment, phase and event are on the scoreboard); a click selects (ring, pinned box that follows
  him, vision, follow, pose, the bar), a second click sends `clicked` = DESELECTED (-1) and the page forgets him (pose
  back to the player nearest the ball); the payload's `selected` puts a selection back after a half switch; dots, ball
  and labels scale with the zoom (k / k0) · reverse: drop `rp_view_` from SKIP; `layers` ["camera"]; zoom 45; the
  old hero chips (git); `clickSelect` always selecting; r capped at 12 px.
- 2026-11-18 · Ben: "does vertical pitch work with the body pose panel?" · yes, the panel sits right of the 480 px
  pitch, as tall as it; the figure was scaled by the panel's height alone and ran off its sides at 720 px, so its
  scale is capped by the panel's width ((width - 20) / 1.2 px a metre) and he stands mid-panel when capped (landscape
  unchanged: the cap is above its 226 px a metre) · reverse: S = (H - 70) / 2.1.

- 2026-11-18 · ghost repeat rule kept as decided (own spots when odd vs even < team vs league) after measuring it: 21
  of 168 team-keys show their own (Findings) · the rule is conservative (own spots shown only when the team departs
  from the league by about twice its own noise), and its reason holds; the gaps are small anyway (2.4 m median) because
  roles are assigned from position templates · reverse: own when vs_league > odd_even / 2 (one noise width) in
  `formation_detect.usual_spots`, or always the team's own with its odd/even gap in the caption. For Ben at CC2.
- 2026-11-18 · ghost key per frame · the team's own SkillCorner phase where it's one of the six main ones, else the
  ball's third with or without the ball, else in/out of possession, else none (nobody's ball): exactly how
  `formation_detect._keyed` filed the shapes, so every key a frame asks for exists · reverse: in/out of possession only
  outside the six phases.
- 2026-11-18 · ghost per player · his match role (`match_roles`, the payload's `match_role`), the same function the
  role shapes use, so his role's spot is the one he was averaged into; a player whose role isn't among the ten kept
  gets no line and his hover says so (3 of Brisbane's 10 at 71:00 in 1874553, all substitutes) · reverse: nearest kept
  role, as `player_lines` does.
- 2026-11-18 · league spots · the frame-weighted mean of every team's `role_shapes` per key and role, the team itself
  included (13 teams: leaving it out moves a spot by about a 13th of its gap) · reverse: exclude the team.
- 2026-11-18 · phase data · the phase instances overlapping each chunk ride in the chunk (`ph`, 1-5 rows a chunk),
  not a per-half list in the payload · keeps the pose payloads under their 650 KB cap (the cap test sums chunks) and
  needs nothing new from Python when the playhead moves · reverse: a half's runs in the payload.
- 2026-11-18 · one view for every drawing · `L.px(x, y)`/`L.py(x, y)` through one affine map (`viewMatrix`), with
  space drawn through the canvas transform and the vision field's cache keyed by the map · vertical and follow both
  need x and y mixed; two separate ways to place a point would drift · reverse: `px(x)`, `py(y)` as at 0ed926e.
- 2026-11-18 · vertical size · as tall as the landscape pitch or the window minus 180 px, whichever is taller, the
  strip keeping the full width · a vertical pitch as tall as the landscape one is 44% as wide (364 px at 818) · reverse:
  fixed height.
- 2026-11-18 · follow · the target's mean over the data frames within 1 s either side (`followCentre`), the view's
  longer side `zoom` m (30/45/60, default 45), held so the pitch and run-off fill the canvas; "the clicked player" falls
  back to the ball until a click · deterministic (a paused frame always shows the same view; no smoothing state) and
  without lag · reverse: an exponentially smoothed centre kept in the player's state.

- 2026-11-18 · payload cap with pose (Ben: "Raise cap to 650 KB", asked: the clicked player's pose at 5 fps over the
  three chunks took the worst pose-match payload from 566 to 639 KB) · 650 KB for a payload carrying a pose stream,
  600 KB otherwise, both tested over every window of every pose half with the heaviest player · reverse: pose for one
  chunk only, or compact the positions.
- 2026-11-18 · vision drawn exactly · 1° slices with radial gradients of `visionAt`, added up on an offscreen canvas
  ('lighter': shared edges sum to one, no seams), clipped to the pitch; `vision_grid`/`visionGrid` replaced by the
  point formula `vision_at`/`visionAt` · a 0.25 m grid cost 4 ms a rebuild (1 m: 0.36 ms) and still steps · reverse:
  the 1 m grid (485ddf0).

- 2026-11-18 · CC1 feedback (Ben: "improve resolution of vision"; "the skeleton doesn't move when i click play. it
  snaps into position when i pasue again, but also resets the view. can this view also be shown to the right side of
  the pitch in matches where it's available") · vision drawn exactly as thin polar slices with radial gradients (the
  field is radial(d) x angular(θ) inside a wedge: no grid, any resolution); the skeleton moves into the player: the
  clicked player's pose streams in the payload by chunk, a canvas right of the pitch draws and turns it per frame, the
  view (drag to turn) kept in the player's state; the plotly panel and its Python figure go · plotly rebuilt on each
  pause by Python can't animate and resets its camera · reverse: d7a551b.

- 2026-11-18 · real facing in the chunks · two base-64 characters per player-frame (4095 steps: 0.09°, "__"
  unknown), not JSON numbers, not every other frame · the cap was set before measuring; this halves facing's size
  with no interpolation and no visible loss · reverse: JSON numbers (and raise the cap with Ben).

- 2026-11-18 · cones · Wide Open Gazes' field of view (BSD-3, credited, reimplemented in Python and JS) with the
  facing uncertainty added to its angular spread (Gaussians: variances add), not a hand-made "narrower with speed" ·
  a published, citable model of exactly this; PitchAura is GPL and closed · reverse: a plain ±60° wedge.
- 2026-11-18 · estimated facing uncertainty · a table by speed band (0-1, 1-2, 2-4, 4+ m/s) x ball behind, built
  from both pose matches (both matches' misses: the cross-match check passed), cached; its 80% half-width drawn as an
  arc and its spread added to the cone · C2 · reverse: one global spread.
- 2026-11-18 · real (pose) facing uncertainty · none added: no label-noise figure exists; the legend says so ·
  reverse: a fixed spread.
- 2026-11-18 · ghost repeat rule · a team's own usual spots when its odd vs even matches differ less than it differs
  from the league's shape in that key; else the league's, labelled; one-match teams get the league's · a threshold
  in metres would be a guess; this compares the team with its own noise (C6) · reverse: a fixed 6 m threshold.
- 2026-11-18 · phase source for the scoreboard and ghost · SkillCorner's phases table instances, not the per-frame
  columns · C5: whole instances, no gaps between them · reverse: per-frame columns.

- 2026-11-18 · round C split · 10.1-10.8 in two sub-rounds with a try each (C1 facing/cones/skeleton; C2 ghost,
  phase, camera follow, vertical pitch), not one try at the end · Ben reworked every round so far after seeing it;
  catching that per sub-round costs less · reverse: one confer at the end (C3).

- 2026-11-18 · CB closed (Ben: "keep shares as is, push both, start round c") · takeaway shares stay the mean share
  (empty pitch counts half each); round B pushed with football-analytics' toolkit commits · reverse: n/a.

- 2026-11-18 · defaults (Ben: "looks good - default to space smooth, smoothing most, even white, even 50% only") ·
  `soft` 2 (`geometry.SMOOTH_POWER` 2, player default k 2); smooth, white and 50% only were already the defaults ·
  reverse: k 4.

- 2026-11-18 · Ben: "option to switch between white and black and adjust smoothing and how much is considered
  neutral" · three settings beside the space chip: `even` white/black (the colour the team colours blend through at
  50/50; white = `SPACE_NEUTRAL`), `soft` the smooth mode's power k in dA^k / (dH^k + dA^k) (2 softest ... 8 sharpest,
  default 4; smooth mode only: influence has no such knob, Voronoi none), `band` a share band around 50/50 drawn
  fully even (0, ±5, ±10, ±15, ±20 points; colour ramps from the band's edge). k changes the shares, so the takeaway
  uses it; the band and colour are display only · reverse: drop the three opts.

- 2026-11-18 · Ben on the influence model: "way worse. it should be as granualar as it was before, just with better
  smoothing. see begriffiths and the previous version", then "keep the blobby version as another option though" ·
  three modes: **smooth** (default), **influence**, **voronoi**. Smooth is back to nearest-player distances, chosen
  from five variants rendered on frame 44600 (scratchpad `variants.png`): home share = dA⁴ / (dH⁴ + dA⁴) (the
  softness grows with distance: sharp near players, pale far from everyone, like Griffis' frames) on a 0.5 m grid,
  coloured through a pale neutral (`style.SPACE_NEUTRAL`) at one alpha, so 50/50 lines are light, not the dark creases
  of fade-to-clear. Node: 1.2 ms a frame at 0.5 m (0.25 m 4.4 ms). Influence keeps its model and takes the same
  colouring · reverse: a0fc7d7 (influence default) or 40ca935 (first smooth).

- 2026-11-18 · Q3 answered (Ben, CB) · "Influence model" and "Team colours": the smooth mode becomes Fernández &
  Bornn 2018's influence model with databallpy's parameters (MIT, credited): per player a Gaussian centred at
  p + 0.5 v, axes R(1 + r) and max(R(1 - r), 0.001) along and across his velocity (r = min(speed, 13)² / 13²),
  R = min(4 + d³/972, 10) with d his distance to the ball, normalised to peak 1 on the grid; home share =
  sigmoid(Σhome - Σaway). Palette switch and `bwr` dropped; team colours fade to clear at 50/50. `scale` dropped (no
  softness in this model); `project` stays for Voronoi only (the influence model already looks 0.5 s ahead). PLAN.md's
  "pitch-control models stay out of the viewer" is reversed by Ben here: published parameters, nothing fitted on this
  data, labelled so · reverse: restore 40ca935's smooth mode.
- 2026-11-18 · influence grid 1 m (105×68) · node 1.3-1.9 ms a frame at 1 m vs ~5 ms at 0.5 m (bar 8 ms with every
  layer); a Gaussian surface is smooth, so scaling it up with smoothing should not look blocky (the old look came from
  the kinks of nearest-distance), checked in the browser · reverse: `step` 0.5.
- 2026-11-18 · ball unknown · radius takes its maximum (10 m) · never happens in the Cup (0 of 878,863 tracked frames
  lack a ball) but another source may · reverse: minimum radius.
- 2026-11-18 · grid · our cell centres (`grid_centres`, tiling the pitch) rather than databallpy's linspace that puts
  centres on the touchlines · the share weights and drawing assume tiles · reverse: n/a.

- 2026-11-18 · order of 9.4-9.7 · the agreement half of 9.5 and all of 9.6 run before the browser, then one session
  on 8602 checks 9.4's drawing, 9.5's speed and 9.7's screenshot · each browser session writes to Ben's shared
  `pitchside_state.json` (backed up to the session scratchpad first) · reverse: n/a.
- 2026-11-18 · space control under "seen only" · counts goalkeepers too (team layers count outfielders) · space is
  split among everyone, and a keeper out of view is common when play is at the other end · reverse: use
  `teamOutfield`'s count.

- 2026-11-18 · round B detail · task 9 split into 9.1-9.7 (Section B), plan agreed in chat (plan mode) · round B was
  "detailed when it starts" · reverse: n/a.
- 2026-11-18 · Voronoi in JS · hand-written half-plane clipping, not d3-delaunay vendored (PLAN.md's plan) ·
  `st.components.v2` takes player.js as one string (no imports), so vendoring means pasting d3-delaunay and delaunator
  in with their import/export lines stripped; for 22 points a cell is the pitch clipped by 21 bisectors (484 clips),
  exact, and the same algorithm runs in Python, as `hull` does; mplsoccer's Voronoi checks it independently ·
  reverse: concatenate the vendored modules into the js string.
- 2026-11-18 · palette `teams` fades to clear, not white, at 50/50 · on the dark navy pitch white would make every
  contested area the brightest thing on screen; `bwr` keeps the spec's white · reverse: fade to white.

- 2026-11-17 · takeaway with the back line on · the "Back line" takeaway gives both teams' drawn back lines (the
  chosen definition) instead of the frame's deepest `match_lines` line, and drops the "usually" comparison then · a
  number beside the pitch that isn't the line drawn on it would read as a bug; the usual height comes from a third
  definition · reverse: keep `moment_base`'s line and add the drawn one after it.

- 2026-11-17 · velocity source · JS central difference, not new vx/vy arrays · keeps the payload under its cap; A1
  checks the two agree · reverse: add `vx`/`vy` to `chunk_json`.
- 2026-11-17 · formation lines in round A · in/out of possession shapes · per-phase shapes need phase runs and the
  repeat check that round C builds · reverse: key lines by phase once round C's data exists.
- 2026-11-17 · camera patch default · stays on (a layer, ticked by default) · it's drawn today; turning it off would
  change what Ben already saw · reverse: drop it from the default layers.
- 2026-11-17 · timebox calibration · not scaled by the prior-plan ratio 0.15 · that ratio comes from 6 of 22 timed
  tasks in the reports-round-2 plan, with 1-3 min actuals for 45-60 min multi-file tasks: the logged stretches
  didn't cover the work. These timeboxes are already my working time; this plan's own ratio takes over after 3
  closed tasks · reverse: multiply every timebox by 0.15.
- 2026-11-17 · flagged jumps (A2 false) · dropped from round A · the smoothed path the player draws has no step at
  the 522 flagged rows bigger than its neighbours', so a mark would point at nothing · reverse: send the flags in
  `chunk_json` and mark them.
- 2026-11-17 · players without a kept role (A3 false, 80 of 583) · each takes the line of the kept role whose spot
  (in that context, `role_shapes`) is nearest his own average spot (`shape_sums`) · a substitute is on the pitch in
  someone's place and should join a line; leaving 14% unjoined would break the lines whenever a sub is on · reverse:
  leave them unjoined and count them in the legend.
- 2026-11-17 · scoreboard phase of play (A4 false) · round A's scoreboard is clock, score and the moment being
  played; the phase comes in round C with the per-frame phase data the typical-shape ghost needs (it will have to
  bridge the null gaps anyway) · the hero chips already show the phase at the paused frame · reverse: add phase
  runs to the strip.

- 2026-11-18 · a player alone in his line (C2 feedback) · drawn as a bar 4 m either side of him across the pitch
  (`lineSegments`, `LONE_BAR`), dashed like him when estimated · a line of one had nothing to join and drew nothing;
  13 of 80 match shapes have a one-player line by formation (lone strikers in 4-2-3-1, 5-4-1, 4-5-1, 3-4-2-1), and
  substitutions make more · reverse: return `[]` for a one-player line in `lineSegments`.

- 2026-11-18 · lines after substitutions (Q2, Ben: re-read) · per spell, with the match shape for spell 0 and a 30%
  cost margin (`SPELL_SWITCH`) before a spell's own reading replaces the carried lines · the same eleven read twice
  keeps all ten lines only 45-67% of the time (first spells of 80 team-match contexts: 2-minute chunks, 4-minute,
  halves), so plain re-reading would move lines at like-for-like subs; at 30% the same eleven switches in 4%, 5%,
  12.5% of those comparisons. Result: of 248 later spell-contexts, 74 re-read, 93 kept, 81 too short · reverse:
  `SPELL_SWITCH = 0` (always re-read) or return spell 0's lines for every spell.
- 2026-11-18 · what else is re-read after subs · the back line ("roles") and takeaways (use the spell's lines); the
  hover role (from the Position section's role over match time, `positions.match_windows`); a "Shape after each
  change" table in the match report Formations · not re-read: the Formations pitches (whole match per phase: Ben,
  16 Nov, short stretches were noise and minutes didn't add up), the "usual" back line (an average over matches), the
  team report · reverse: drop `moves` from the payload, drop the table.
- 2026-11-18 · newcomers' lines · a newcomer takes the line of the player he replaced (paired by spot when several
  change at once; leavers not yet replaced wait in a pool), the hypothesis "shape unchanged" that a re-read must beat ·
  the 17 Nov nearest-role rule put Brisbane's #17 in a back five while he played level with #8 · reverse: pair by
  nearest role spot again.

## Progress log

- 2026-11-17 16:52 · #1 started
- 2026-11-17 16:53 · #1 finished — A1 true (0.01 m/s), A2-A4 false with decisions logged, A5 moved to task 4, A6 not used
- 2026-11-17 16:54 · #2 started
- 2026-11-17 16:58 · #2 finished — geometry.py + player_lines + payload gk/line_in/line_out; 67 tests pass (geometry, window, player, finder)
- 2026-11-17 16:58 · #3 started
- 2026-11-17 17:00 · #3 finished — opts schema + chips row + persistence guard; 57 tests pass
- 2026-11-17 17:00 · #4 started
- 2026-11-17 17:07 · #4 finished — 7 layers drawn, agreement 50 frames pass, draw median 0.7 ms all layers
- 2026-11-17 17:07 · #5 started
- 2026-11-17 17:10 · #5 finished — halo, seen only, incomplete, legend notes; 61 tests pass
- 2026-11-17 17:10 · #6 started
- 2026-11-17 17:14 · #6 finished — draw median 0.9 ms all layers; prefs save fix; ghost style
- 2026-11-17 17:14 · #7 started
- 2026-11-17 17:16 · #7 finished — layer_facts + takeaways; tests check numbers equal geometry.py
- 2026-11-17 17:16 · #8 started
- 2026-11-17 17:19 · #8 finished — suite 182 passed; browser look; docs; C2 to Ben
- 2026-11-18 09:42 · #9.1 started
- 2026-11-18 09:43 · #9.1 finished — B1 all frames 22 players; B2 grid 0.36 ms node; B3 mplsoccer voronoi covers 7140 m²; d3-delaunay not vendored (logged)
- 2026-11-18 09:43 · #9.2 started
- 2026-11-18 09:46 · #9.2 finished — geometry 21 passed; mplsoccer oracle within 0.01 m² on 20 on-pitch frames; commit 6572f51
- 2026-11-18 09:46 · #9.3 started
- 2026-11-18 09:48 · #9.3 finished — space/scale/project/palette opts; clean_opts + check_payload; JS LAYERS + legend note; 71 passed; 9fecb61
- 2026-11-18 09:48 · #9.4 started
- 2026-11-18 09:52 · #9.4 paused — drawing written and node-tested; browser look moved to one session after 9.6 (Decision log)
- 2026-11-18 09:52 · #9.6 started
- 2026-11-18 09:54 · #9.6 finished — space_facts + TK.moment space line; test equals geometry.space_shares in 3 modes; seen-only says not drawn
- 2026-11-18 09:54 · #9.4 resumed
- 2026-11-18 09:56 · #9.4 finished — both modes, both palettes, flip, seen only, settings row checked in browser 8602; node tests pass; 40ca935
- 2026-11-18 09:57 · #9.5 started — worked inside 9.4's stretches (agreement test, browser speed); logged here for the record
- 2026-11-18 09:57 · #9.5 finished — 50 frames: cell areas ≤0.01 m², grid ≤1e-9; draw median smooth 4.1 ms, voronoi 0.9 ms (bar 8)
- 2026-11-18 09:57 · #9.7 started
- 2026-11-18 10:01 · #9.7 finished — suite 198 passed (201 s); docs e1c7301; toolkit 6b2c71a (football-analytics); CB asked
- 2026-11-18 10:12 · #9.8 started — Ben's CB feedback: influence model, team colours
- 2026-11-18 10:24 · #9.8 finished — influence model + team colours; agreement 1e-9 on 50 frames; draw median 3.6 ms; suite 197 passed; a0fc7d7
- 2026-11-18 10:27 · #9.8 resumed — Ben: influence "way worse"; wants old granularity with better smoothing
- 2026-11-18 10:39 · #9.8 finished — smooth back as default (ratio k=4, 0.5 m), influence + Voronoi modes; suite 198 passed; 31c83f8
- 2026-11-18 10:43 · #9.9 started — Ben: even colour white/black, smoothing, neutral band
- 2026-11-18 10:50 · #9.9 finished — even white/black, smoothing k, even band; suite 201 passed; browser checked; 91a2123
- 2026-11-18 10:57 · #9.9 resumed — Ben: defaults set; "it runs a bit laggy as well. improve efficiency"
- 2026-11-18 11:07 · #9.9 finished — defaults (k 2) 70b5583; speed: cache per data frame + multiply powers, ~3x less drawing at 1x; rerun crash fixed + guard; suite 202 passed; 9ba479f
- 2026-11-18 11:11 · #10.1 started — round C starts (Ben, 18 Nov)
- 2026-11-18 11:14 · #10.1 finished — C1 96-98% facing; C2 rule 21.8° median, 80% arcs cover 81.2/78.7% cross-match; C4 0.2 s; C5 phases table steady; C6 3-5 m odd/even; FOV from Wide Open Gazes (BSD-3)
- 2026-11-18 11:14 · #10.2 started
- 2026-11-18 11:25 · #10.2 finished — facing.py rule + miss table (cross-match 81.2/78.7%), real facing in chunks as base64 (worst payload under cap), 97 tests pass
- 2026-11-18 11:25 · #10.3 started
- 2026-11-18 11:31 · #10.3 finished — facing + vision layers; JS = Python (rule 1e-9°, vision grid 1e-12, real facing within a step) on made-up and 20 real frames; browser look at 10.5
- 2026-11-18 11:31 · #10.4 started
- 2026-11-18 11:34 · #10.4 finished — POSE capability + views over cleaned files; pose.skeleton nearest pose frame; 3D skeleton chart under the action bar; 20 tests pass
- 2026-11-18 11:34 · #10.5 started
- 2026-11-18 11:44 · #10.5 finished — browser look on 1996435; has-TDZ bug fixed + fake-DOM smoke test; 1.1/2.8 ms; suite 220 passed; CC1 to Ben
- 2026-11-18 12:43 · #10.5.1 started — logged late: worked from 11:44 (CC1 feedback) to now
- 2026-11-18 12:43 · #10.5.1 finished — vision exact (slices); pose stream + panel right of pitch, animated, drag kept; 650 KB cap (Ben); opening setup; suite 223 passed
- 2026-11-18 13:26 · #10.6 started — logged late: 10.6-10.8 worked together this session (Ben: "do round c part 2 /airtight")
- 2026-11-18 13:26 · #10.6 finished — usual_spots + ghost_key/departures + phases in chunks + ghost_facts/takeaway; JS = Python on 50 frames (key, own, worst to 1 cm); 21 of 168 team-keys own
- 2026-11-18 13:26 · #10.7 started — logged late (with 10.6)
- 2026-11-18 13:26 · #10.7 finished — one view matrix for every drawing (vertical turn, follow zoom/pan held on the pitch); node tests; browser: vertical, follow ball/player, all layers aligned; follow median 4.7 ms hidden pane
- 2026-11-18 13:26 · #10.8 started — browser look done on 8602; docs, full suite, commit
- 2026-11-18 13:37 · #10.8 finished — full suite 241 passed (272 s, slow included); 2c499b6; Ben's 8601 restarted for CC2

## Findings

- 18 Nov, 10.6 (ghost repeat rule, measured before building): odd vs even matches put a role's usual spot a median
  4.0 m apart (3.3-4.7 by key); a team's spots sit a median 2.4 m from the league's (1.9-3.1). So the decided rule
  shows a team's own spots in 21 of 168 team-keys of the 12 teams with 2+ matches (build-up 2, create 3, finish 2,
  high block 0, medium block 0, low block 1 of 12); one team has a single match. A check at equal sample sizes (a
  team's odd half closer to its own even half than to other teams' even halves) passes 94 of 126, but by small margins
  (other teams further in a median 31-73% of cases by key): teams' role spots are only weakly their own, because roles
  are assigned from position templates. Kept the rule (Decision log); for Ben.
- 18 Nov, 10.6: SkillCorner's phase instances touch (6,767 of 8,834 end on the frame the next starts) and never
  overlap; a frame takes the latest instance starting at or before it, as the adapter's ASOF join does. 1-5 instances
  a chunk. `usual` is 4.3 KB a payload; building it the first time in a process takes 2.8 s (every team's role shapes
  and halves), then it's memoised. The pose payload caps still hold with `ph` in the chunks (test_pose, test_facing).
- 18 Nov, 10.6: Python (`ghost_facts`) and player.js agree on 50 frames from 5 matches: the key per team, own or
  league, and the furthest player and his distance to 1 cm (78 of 100 team-frames had a shape; the rest nobody had the
  ball). At 71:00 of 1874553: "Brisbane FC (high block, league's): #7 Rafael Struick 16.8 m from his usual RCF spot;
  Adelaide United (build-up, league's): #12 J. Yull 31.8 m from his usual RW spot"; the hover on #7 says the same.
- 18 Nov, 10.7/10.8 browser (8602, 1874553 at 71:00, 1400 px viewport, pane hidden): usual shape, scoreboard phase
  ("Brisbane FC: high block · Adelaide United: build up"), vertical (480 x 720 px, Brisbane attack ↑, camera patch
  turned, strip 818 px), follow the ball (45 m across, every layer aligned with the dots, space and vision included),
  follow the clicked player (#7 drawn at 410, 277 of 818 x 545). Every layer on: median 4.7 ms a draw following (p90
  7.0), 2.0 ms whole pitch (p90 7.2), stepping 0.37 frames a draw (heavier than 1x); the pane was hidden, so these
  are upper bounds (bar 8 ms met). Long ghost captions ran off the pitch: shortened, the legend explains "league's".
  Saved choices backed up and restored byte for byte.

- 18 Nov, after 10.5.1 (Ben: "i've open sydney vs adeliade and no body pose visible", then "oh it does work"): the
  panel needed a click, and paused at kick-off (frame 10) it showed "no pose" because his first pose was 2 frames on
  and `poseAt` only took a lone side within 1 frame. Fixed (2 frames, tested); the panel now opens by default on the
  player nearest the ball (Ben: "have the body pose panel open by default and make it wider"), about a third of the
  player wide (300-420 px). Browser: fresh open at 23:23 showed #3 B. Vriends, captioned; panel 300 px at 1400 px.

- 18 Nov, 10.5.1: pose streams fit only with a larger cap (Ben chose 650 KB): one player's pose is 21 KB a chunk at
  5 fps as two-character codes (204 KB as JSON numbers); worst windows 639 KB with the heaviest player. Real data: no
  joint more than 1.5 m from the hips (0% of 200,000 sampled rows); feet read a cm or two below the ground (z offset
  added). Browser (8602, 1996435 at 23:23): vision smooth with no steps; Playback opened with goals only and the
  camera view; a click on #17 Cáceres loaded his pose (chunks 45-47) and the panel right of the pitch; playing, his
  limbs moved frame to frame (14042 to 14063); a drag turned him (yaw 1.37) and the turn held through pause and its
  rerun.

- 18 Nov, 10.5 browser (8602, 1996435): at frame 15000 every player and the ball were estimated (ball 57.5 m, past
  the touchline), so the nearest player's facing was a wide-spread guess and his field covered most of the pitch:
  honest, but a poor frame to judge by. At 14042 (16 seen): bright half-rings on seen players, the field from the
  player nearest the ball fading away from him; a click moves it to the clicked player and opens his skeleton (#17
  Cáceres, pose frame 35105). Dashed estimated rings looked like gear teeth: now faint and solid. Every layer on:
  1.1 ms a frame reused, 2.8 ms rebuilt. Found first: `has` used before its declaration in styleControls crashed the
  player; fixed and now caught by the fake-DOM smoke test, which also catches the earlier `el.space` bug (both
  re-introduced and seen to fail). Suite 220 passed. Saved choices restored.

- 18 Nov, 10.2, C3 false: real facing as JSON numbers pushed every pose-match half over the 600 KB cap (largest
  three-chunk windows 611, 605, 604, 601 KB; without facing the largest anywhere is 524 KB). In the worst window
  facing took 87.7 KB (6,904 unknown, 12,896 known values); as 0-359 it would take 84.7 KB, as two base-64 characters
  per player-frame 42.3 KB. Encoded that way, every pose half is under the cap (`test_the_largest_payload_with_
  facing_stays_under_its_cap` checks every half).

- 18 Nov, 10.1 library check: **PitchAura** 0.1.0 (rondo-labs) lists vision cones and blind spots, but it's GPL-3.0,
  Python only and its repo isn't public (GitHub 404): not usable in the browser player or worth its licence here.
  **Wide Open Gazes** (Bekkers, SSAC 2026; `USSoccerFederation/ssac26_visual_exploratory_behavior`, BSD-3,
  © UnravelSports): a field-of-view model from facing and speed inside a 120° wedge (±60°, PLAN.md's default too):
  exp(-c_r (d / 75 m)²) · exp(-c_a (θ / 0.4 rad)²), c_r = min(0.25 v + 0.1, 2.6), c_a = min(0.03 v + 0.2, 0.5), so
  speed shortens and narrows the view; its occlusion map isn't needed. **mplsoccer animate**: camera follow is a
  window around a target per frame (round C2).
- 18 Nov, C1: facing for 96.1% / 97.5% of seen player-frames on 1925299 / 1996435 (1.2-2.3% of estimated ones);
  1,218,360 rows, joining positions on (match, frame, player).
- 18 Nov, C2: `facing_deg` is degrees anticlockwise from +x in the tracking frame (median 14.1° from the movement
  direction above 4 m/s; negated 61.8°, 90 - f 91.4°). The rule (movement above 2 m/s, else face the ball) misses by a
  median 21.8°, 76.5% within 45° (22.3° / 21.2° per match: idea L reproduced). By speed band x ball behind (> 120° from
  the movement), median / 80th percentile of the miss: 0-1 m/s 23.9 / 48.9 (ahead), 25.4 / 60.4 (behind); 1-2 30.4 /
  56.7, 45.1 / 125.0; 2-4 16.0 / 33.0, 85.2 / 149.6; 4+ 13.2 / 25.1, 40.9 / 69.3. Cross-match: 80% arcs from one
  match cover 81.2% and 78.7% on the other (bar 75-85%: met). With the ball behind a jogging player the rule is
  nearly blind (median 85°): the cone must widen there, not pretend.
- 18 Nov, C4: one player's joints at one pose frame read in 0.03-0.19 s straight from the parquet. Pose frames are
  25 fps: pose frame = 25 + 2.5 (tracking frame - 10) (`pose_frames.tracking_frame`).
- 18 Nov, C5 (A4 revisited): per frame the phase is null in 27-29% of tracked frames with ~500 runs a match (A4's
  45.5% and 12,360 runs counted rows, not frames). The phases table: 423-449 instances a match, median 4.7-5.2 s,
  covering 71-73% of tracked frames, median gap 0 s between instances. Usable for the scoreboard and the ghost's key.
- 18 Nov, C6: odd vs even matches, the mean distance between a role's usual spots per team and key: medians 3.3-4.7 m
  across the 14 keys, 75th percentile 3.7-5.6 m, max 8.4 m (12 teams with 2+ matches; 1 team has one).

- 18 Nov, 9.9 speed (Ben: "it runs a bit laggy as well"): the space surface was rebuilt on every animation frame.
  Now cached per data frame and setting, and the smoothing powers are multiplies (grid 1.7 → 0.9 ms in node). Hidden
  pane, match 1874553 at 71:00: no layers 1.8 ms, smooth reused 2.2 ms, smooth rebuilt 12.2 ms; per second of 1x
  playback (10 rebuilds, 50 reuses) about 223 ms of drawing against 708 before (influence 206 vs 606). Found on the
  way: the first version stored the cache as `el.space`, the mode dropdown, and any rerun then crashed the player;
  fixed (`el.spaceCache`) and guarded by a test. Suite 202 passed.

- 18 Nov, 9.9: the three settings work in the browser (8602, 71:00 of 1874553): black with a 40-60% band leaves each
  team clear patches and contested or empty ground dark; white, softest (k = 2), no band is the palest. The legend
  line follows them. Smoothing shows for smooth only; even colour and band for smooth and influence; nothing extra for
  Voronoi. Suite 201 passed. Saved choices restored (only the test's keys had changed).

- 18 Nov, 9.8 (second look): smooth mode rebuilt as dA⁴ / (dH⁴ + dA⁴) on 0.5 m. JS = Python to 1e-12 (made-up) and
  1e-9 (50 real frames). In the player at 71:00 of 1874553 it matches the chosen render: each player's patch, light
  50/50 lines, pale far from everyone. Draw medians with every layer on, visible pane: smooth 3.8 ms (4.0 with 0.5 s
  ahead), influence 3.8, Voronoi ~1. Later runs with the pane hidden were 3-8× slower in every mode (Voronoi 4-8 ms,
  smooth and influence 10-12): the hidden pane runs as a background page, so those numbers aren't the code's. Saved
  choices backed up and restored (only the test's 4 keys had changed).

- 18 Nov, 9.8: influence model built. Python and JS agree to 1e-12 on made-up frames (ball and no ball, a still
  player, one over 13 m/s) and to 1e-9 on the 50 real frames, using the player's own velocities and ball; per-player
  Gaussians equal scipy's multivariate normal built databallpy's way (3 shapes; the 15 m/s case is near-singular and
  skipped). The ball is present in all 878,863 tracked Cup frames. Browser (8602, 71:00 of 1874553): smooth rounded
  zones, no seams; first look was faint (linear fade: a lone player's 0.73 → alpha 0.23), so opacity now rises as
  sqrt(|2v - 1|) to 0.6. Draw time, every layer on, 818 px: influence median 3.6 ms (p90 5.4, max 7.2), Voronoi
  1.1 ms. Takeaway: "Space as drawn (influence): Brisbane FC 53% of the pitch, 46% of Adelaide United's half; Adelaide
  United 47%, 40% of Brisbane FC's half": empty pitch counts 0.5, so shares lean to 50% (for Ben). Saved choices
  backed up and restored byte for byte.

- 18 Nov, 9.4/9.5 browser (`pitchside-check`, 8602; match 1874553, 2nd half, 71:00, frame 44600): Voronoi cells
  clipped to the pitch under the camera patch, estimated players' cells fainter; smooth mode with both palettes; flip
  off turns the image round with the players (home keeper's end stays home colour); "seen only" draws nothing and says
  "Space control incomplete: 10 not seen"; the settings show only while the layer is on, softness only for smooth.
  Draw time with every layer on, 818 px pitch in a 1400 px viewport, 60 draws driven through the speed slider: smooth
  projected median 4.1 ms (p90 5.3, max 7.0), Voronoi median 0.9 ms (p90 1.4). Bar ≤ 8 ms met. Smooth costs ~10×
  node's grid time (0.36 ms): per-cell colour work (`spaceRGBA` parses hex each cell) and the image upload; room to
  cut if needed. Ben's `pitchside_state.json` backed up before and restored byte for byte after.
- 18 Nov, 9.6 browser: the takeaway read "Space as drawn (Voronoi): Brisbane FC 50% of the pitch, 15% of Adelaide
  United's half; Adelaide United 50% …, 15% …". Checked in Python, not a bug: 0.499/0.501 and 0.131/0.134 at 44600,
  0.502/0.498 at 44610. With play in midfield each keeper and back line hold their own end, so the pitch share sits
  near 50%; the share of the attacking half is the number that moves. Worth Ben's view at CB.
- 18 Nov, 9.4: out of scope, parked P-phase-3-overlays-1: round A's two "team layers incomplete" labels overlap at
  narrow pitch widths (800 px pane).

- 18 Nov, 9.2: mplsoccer's Voronoi disagreed on match 1874553 frame 33635 (cells 36.93 vs 38.60 m²): one player at
  y = 34.21, just over the touchline. mplsoccer reflects points across the pitch edges, which assumes every point is
  inside; 0.7% of Cup positions aren't. Ours clips exact bisectors, and the cover-once test (a player off the pitch,
  every grid point in its nearest player's cell) passes. The oracle bar now runs on frames with everyone on the pitch:
  20 frames, 4 matches, all within 0.01 m².

- 18 Nov, 9.1, B1: all 878,863 tracked Cup frames have exactly 22 positions (estimated where unseen); none has fewer.
  So no "missing players" count is needed for the Cup; the layer still draws from whoever is present (another
  source, a red card). Players flagged `qc_off_pitch` can stand outside the pitch: half-plane clipping handles it (a
  cell may be a sliver or empty).
- 18 Nov, 9.1, B2: smooth grid in node, 105×68 cells × 22 players, scale 2 m: median 0.36 ms (p90 0.37) with squared
  distances and one sqrt per team per cell; 2.4 ms with `Math.hypot` per player. The squared form goes in both
  languages.
- 18 Nov, 9.1, B3: mplsoccer 1.8.1 `Pitch(pitch_type='skillcorner', pitch_length=105, pitch_width=68).voronoi` runs
  on a Cup frame: 11 + 11 cells, total area 7140.000 m² = the pitch; dims ±52.5, ±34. Usable as the oracle.

- 18 Nov, checkpoint: correction to the 17 Nov halo-source finding below. The 2025 journal version exists and was
  already recorded: R Soc Open Sci 12(10):251175, row 6 of `football-analytics/reference/data-quality/2026-11-12 broadcast tracking evidence
  review.md` (read in Chrome; PMC blocks fetchers). So the Cup's "Penn et al. 2025" is right; pitchside now cites it.
  Miss: the repo's own evidence review wasn't searched (find.py) before calling the date unconfirmed.

- 18 Nov, task 8.1: spells without any in-play frames exist (6 team-matches): at half-time a leaver's last frame and
  his replacement's first are 10 frames apart. Who's on per spell comes from the lineups, and leavers wait in a pool
  for their replacement; the tests caught the first version handing those newcomers no line.
- 18 Nov, task 8.1: Brisbane (1874553) without the ball now reads 4-2-3-1 → 5-4-1 (#17 on, 54:37) → 3-4-3 (#7, #10
  on, 68:18; back three #4 #15 #21, #3 #8 #17 #26 across midfield) → 5-4-1 (81:27). `match_windows` gives the same
  windows as `player_windows` (tests), 1.4 s for the match against 27 s player by player.

- 18 Nov, C2 (Ben: "why isn't blue dm connected"): match 1874553, 2nd half, Brisbane without the ball. Their match
  shape out of possession is 4-2-3-1 (LCM #8 Shour and RCM #6 Caletti in line 2). #17 Van Der Saag replaced #6 at frame
  34979; his own average spot is nearest RB, so he joined line 1, and #7/#10 (on for #16/#27 at 43128) both joined line
  4. Line 2 was #8 alone, and a one-player line drew nothing. Where they stood in that spell (43128-50723, without the
  ball, m from halfway in the attacking frame): #4 -18.6, #15 -18.3, #21 -16.4, #3 -12.7, #17 -9.3, #8 -8.1, #26 -6.7,
  #23 -0.2, #10 3.3, #7 7.0: a back three with wing-backs, #8 holding. So the match shape no longer describes them
  after the subs; neither the nearest-role rule (#17 in a back five) nor like-for-like (#17 beside #8) draws that. Q2.
  Fixed now: the lone-player bar. Checked in the browser at frame 44600 (a second server on port 8602,
  `pitchside-check`, since Ben's server on 8601 still runs yesterday's player code).

- 17 Nov, task 8: full suite 182 passed (142 s, slow included). Browser, match 1874553 at 69:50 with every layer on:
  both teams' outlines, lines and back lines drawn (Brisbane's dashed through its 3 estimated players); takeaways read
  "Back line as drawn (four deepest): Brisbane FC 10.8 m into the opponents' half; Adelaide United 36.0 m inside their
  own half" and both blocks. Ben's saved layers were set back to the default (camera only) after testing.
- 17 Nov, task 8, not reproduced: once, right after a page load while Streamlit was still running, the canvas still
  showed "seen only" after it was unticked (Brisbane's layers missing). Every later toggle redrew at once (one `draw()`
  per click, checked by count). Cause unknown; if Ben sees a stale pitch after ticking something, this is where to look.

- 17 Nov, task 6: draw time with all nine layers (halo in) on match 1874553 at 69:35, 60 draws driven through the speed
  slider's input event (it calls `draw()` and sends nothing to Python; the pane was hidden, so animation frames
  didn't run): median 0.9 ms, p90 1.4, max 3.1; camera only 0.6 ms. Bar (≤ 8 ms) met.
- 17 Nov, task 6, found in the browser: the player's options (phase 2's too: lead-in, marker types) were saved only on
  the next full run (`prefs.save()` is in main.py); a reload before one lost them. The fragment now saves when the
  player reports options; `test_nav` checks it. Checked: nine layers ticked, reloaded at once, all nine back.
- 17 Nov, task 6: earlier-position rings looked like estimated players (both hollow team rings); now faint discs.

- 17 Nov, task 5: the halo's source. The Cup's QC docs cite "Penn et al. 2025" for "mean error passes ~10 m beyond
  10 s unseen". The paper found is Penn, Donnelly & Bhatt, arXiv 2311.14642 (Nov 2023; a 2025 journal version not
  confirmed, Oxford BDI page 403). Its Fig. 2: *their* method's mean error stays under 10 m with up to 10 s to the
  *nearest* sighting (before or after), 97.5th percentile under 25 m. Not SkillCorner's method, and not time since last
  seen. The halo stays an assumption with that caveat in its legend line and the README credits; the Cup's citation
  date is worth checking there (not changed from here).

- 17 Nov, A1 (3 matches, 300 frames each, 9,467 seen player-frames): the ±0.2 s central difference of `x_s`/`y_s`
  differs from the cleaned `vx`/`vy` by a median 0.01 m/s (p90 0.023): the cleaned velocity *is* that difference.
  Velocity bar (≤ 0.3) met; arrows need no new payload arrays.
- 17 Nov, A2 false: 522 rows flagged `qc_speed_jump` in the Cup. On 80 of them the drawn (smoothed) step at the flagged
  frame is a median 1.29 m against 1.26 m for the steps either side (raw 1.30 m): the flag marks fast stretches, not a
  one-frame jump in what the player draws. Nothing visible to mark.
- 17 Nov, A3 false: 80 of 583 outfield players with positions have no role among the ten `role_shapes` keeps
  (substitutes whose role differs from the starter's), so "role -> line" alone leaves 14% unjoined.
- 17 Nov, A4 false: phase columns are null in 45.5% of frames and switch on and off every few frames (match
  1874553: 12,360 runs over 44,244 tracked frames; 27,569 runs a match at the median counting nulls). Not usable as runs for a live scoreboard without bridging gaps.
- 17 Nov, A5: `draw()` in the browser pane (Playback 818 px wide in a 1400 px viewport), match 1874553, 2nd half:
  camera only, median 0.5 ms (33 draws, p90 0.8); every round A layer on (halo not drawn yet), median 0.7 ms (43
  draws, p90 1.5, max 2.4). Bar (≤ 8 ms) met with room; re-measured with the halo in task 6.
- 17 Nov, task 4: Python-JS agreement test passes on 50 frames from 5 matches (hulls, both back lines, positions to
  the cm, velocity vs cleaned vx/vy). Breaking the JS back line (three deepest) fails it. `_node` now sends the script
  on stdin: a real payload overflowed the Windows command line with `-e` (WinError 206).
- 17 Nov, browser: the player sits in a shadow root (`st.components.v2`); its state is on the root node
  (`host.getRootNode().__psPlayer`), not reachable with `document.querySelector`.
- 17 Nov, browser: a back-line label ran off the canvas at the right edge (now placed on whichever side fits); the
  scoreboard had no moment line for a chart's moment (the seek event carried no label; it does now, tested).
- 17 Nov, A6: prior-plan ratio 0.15, not used (Decision log).

## Parked

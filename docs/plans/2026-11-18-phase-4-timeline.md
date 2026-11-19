# Phase 4: match timeline, team page gaps, saved moments Plan

> **Living document**, worked under the `plan-v2` skill. After every task, and the moment
> anything surprising turns up, update the Handover, the Status board and the logs. If this
> file and memory disagree, this file wins; fix whichever is wrong.

**Goal:** PLAN.md phase 4 (Ben, 18 Nov: "Plan it now", after signing off phase 3): a Timeline section in the match
report that follows each team's back line and block through the match and plays any minute of it; the two team page
gaps (both back-line definitions on the Formations strip, the channels opponents get into the final third through);
and saved moments that reopen exactly as they were seen. Built so the three views of one number (Formations strip,
Timeline, Playback layer) agree, and with the four gaps phase 3 left in PLAN.md's phase 4 spec closed.

**Architecture:** One new module, `football/measures.py`, reads each team's shape numbers at 2 frames a second from
`positions.match_frames` (in-play frames, attacking frame, `detected`) with the frame's spell lines
(`formation_detect.spell_lines`) and measures them with `geometry.back_line` and `geometry.block`, the functions the
Playback layers' Python side already uses. It is disk-cached per (source, fingerprint, match, VERSION), with a league
summary per team, match and context key. The Timeline is a plotly chart built from those rows (house protocol: a
contract frame, cached figure, takeaways vs the league), whose points open Playback through `nav.play`. The Formations
strip's "four deepest" option reads the same summary, so it agrees with the Timeline by construction. Saved moments
extend `app/saved.py` (page "moments") and the strip's extra markers (the event finder's mechanism), and store the
player's whole `opts` plus the selected player, so a reopened moment draws what was saved.

**Confer points:**
- **C1 (now):** this plan. Ben reads it; nothing is built before his yes.
- **C2 (after task 6):** Ben's first look at the Timeline (bin width, shading, what's marked) before the team page
  and saved moments are built. If the R2 bar fails, its numbers are asked here too. Push on his yes.
- **C3 (after task 12):** Ben tries all of phase 4 (timeline for a match he knows, click to a moment, save and reopen
  one, both back-line definitions, the conceded channels); feedback round; push on his yes.

## Handover

- **Now:** plan finished. Ben closed phase 4 (19 Nov: "close it") after two feedback rounds
- **Last done:** round 2 (section order, 2-minute bins); open questions closed (Decision log, 19 Nov)
- **Next:** none here; phase 4b (clip export) gets its own plan
- **Uncommitted:** none
- **Running / locks:** none
- **Waiting on:** nothing

---

## Status board

| # | Task | Timebox | Status | Commit |
|---|------|---------|--------|--------|
| 1 | Library check; A1-A8 measured | 25 min | done | |
| 2 | `measures.py`: per-frame measures, spell-aware, cached; R1 agreement with Playback | 45 min | done | 9405123 |
| 3 | League summary per team, match and key; R2 agreement with the Formations strip | 30 min | done | 3b81d8d |
| 4 | Timeline chart and section: bins, gaps, estimated look, marks, click to play | 60 min | done | 3640395 |
| 5 | Timeline takeaways vs the league | 20 min | done | 3640395 |
| 6 | Speed, browser look (8602), docs, suite, commit (C2) | 30 min | done | 8dd0dd6 |
| 7 | Formations strip: back line by roles or four deepest | 30 min | done | 8dd0dd6 |
| 8 | Out of possession: where opponents' entries arrived, by channel, vs the league | 35 min | done | 8dd0dd6 |
| 9 | Store, `&moment=` bookmark, reopen with saved opts and player | 40 min | done | 8dd0dd6 |
| 10 | ☆ in the player (`save` trigger) and a "saved" marker type on the strip | 40 min | done | 8dd0dd6 |
| 11 | Lists: this match's under Playback, all on Home; notes, delete, export CSV | 35 min | done | 8dd0dd6 |
| 12 | Browser look, docs, toolkit, suite, commit (C3) | 30 min | done | afb952f |
| 12.1 | C3 round 1: section bar in one view (own row, wraps) | 10 min | done | 480492b |
| 12.2 | C3 round 1: Timeline axis labels, dashed links across gaps, goals in team colour with score, legend for shading and subs | 30 min | done | 480492b |
| 12.3 | C3 round 1: match report caching, measured per section first | 45 min | done | 480492b |

- **Status:** `todo` · `doing` · `done`; `parked — {reason} ({P-ID})`; `split — {why}`; `dropped`.
- **Timebox:** in Claude's working time; the script weights progress by it.
- **Sub-tasks found mid-work:** rows `N.1`, `N.2`.
- **Sections:** A Timeline (1-6), B team page gaps (7-8), C saved moments (9-12).

---

## Context

- **Phase 3 is signed off** (Ben, 18 Nov: "push and close it"; pitchside 58e3a80). Its plan:
  `docs/plans/2026-11-17-phase-3-overlays.md`. PLAN.md phase 4's spec (`PLAN.md` "Phase 4") was written 17 Nov,
  before phase 3, so four things phase 3 changed aren't in it (below, "Decisions already taken" 3-6).
- **The Formations strip's back line** (`formation_detect.role_lines`, `formation_detect.py:663`) is the mean x of
  the line-1 roles of the shape read *for that context key* (`read_shape` per key on `role_shapes`, each role's
  frame-weighted average spot over in-play frames, `positions.match_frames` via `shape_sums`). Playback's "roles"
  back line (`window.layer_facts`, `window.py:520`) uses each player's `line_out` (or `line_in` with the ball) from
  the *whole* out-of-possession (in-possession) shape, in the frame's spell (`spell_lines`, `formation_detect.py:590`).
  So the two can disagree in a phase whose own reading has a different back line, and after a substitution that
  re-read the shape. Not measured yet: A3.
- **Playback's "deepest" back line** is `geometry.back_line(how="deepest")`, the 4 outfielders nearest their own goal
  (`geometry.py:48`); no strip uses it today.
- **Frames:** Cup frames are 0.1 s apart within a half; 26% (303,381 of 1,182,244) have no positions (replays, cuts;
  runs of 16 s median, 197 s max) (CLAUDE.md, 17 Nov). Estimated rows: `unseen_s` is NULL for 61,778 of 409,367 in
  1874553, so seen comes from `detected` only (CLAUDE.md gotcha, 17 Nov).
- **`positions.match_frames`** (`positions.py:114`) already gives every outfield player in every in-play frame in his
  team's attacking frame with `detected`, phase, ball x and spell; `shape_sums` caches sums from it ("15 s once" for
  the league, CLAUDE.md 16 Nov). One match's windows read in 0.4-1.4 s (`positions.match_windows`, CLAUDE.md 18 Nov).
- **Saved charts** live in `pitchside_saved.json` via `app/saved.py` (`load(page)`, `add`, `remove`; equality is the
  identity). House protocol: saved things go there (PLAN.md "House protocol", Interaction).
- **Strip markers:** `window.strip_data` is cached and never changed; the finder's playlist joins it through
  `payload(extra_markers=)` as type `finder` (`window.py:408`, player `MARKER_TYPES`, `player/__init__.py:37`).
- **Player options:** `DEFAULT_OPTS` (`player/__init__.py:70`) holds 19 options (lead-in, stop, skip, flip, marker
  types, layers, trail, ghost, back line, seen only, space mode, project, soft, even, band, fov, vertical, follow,
  zoom); `clean_opts` validates them. `prefs.SKIP` keeps `types` and `layers` out of the saved prefs, so every session
  opens with goals and scoreboard + camera (CLAUDE.md, 18 Nov). The selected player rides as payload `selected`;
  clicking him again sends `DESELECTED`.
- **Entries:** `match_charts.entry_zones` (`match_charts.py:615`) counts completed passes and carries into the final
  third or box by where they arrived, on zones that follow the box lines (y edges ±box half-width, ±9.16 m); the team
  page draws it for the team's own entries (`views/team.py:176`).
- **Report speed bars already met:** match report reruns 0.08-0.17 s, chart payloads under 0.2 MB (CLAUDE.md, 16 Nov).
- **PARKED.md** (read 18 Nov): P-phase-3-overlays-1 (labels overlap on a narrow pitch: not touched here),
  P-phase-3-overlays-2 (typical-shape ghost: not in this plan), P-reports-round-2-1 (shot end locations: no).
- **Toolkit** (`../../notes/toolkit.md`, read 18 Nov): floodlight (team metrics) and databallpy (features) are the
  candidates for team-shape measures; no row covers a match timeline of team shape. Checklist §3 (signal vs noise,
  uncertainty), §5 (game state: goals, subs, cards) and §6 (back each claim with an example clip: the timeline's
  click to play) shape the design.

### Assumptions (verified by Task 1)
- **A1** `FR.window` (Playback, `layer_facts`) and `match_frames` read the same smoothed coordinates (`x_s`, `y_s`)
  and the same `detected` — compare one frame's rows from both.
- **A2** `match_frames` + spell lines + measures for one match take ≤ 5 s cold, the league ≤ 60 s — time 3 matches,
  extrapolate.
- **A3** per match × out-of-possession key (with ≥ `MIN_SHAPE_FRAMES`), the mean of the per-frame "roles" back line
  (Playback's lines) is within 0.5 m of `role_lines` — measure the distribution over all 40 team-matches.
- **A4** what the events hold for game state: red cards (type and frame), and whether subs are only in `lineups`
  — query event types.
- **A5** `nav.play(source, match, at=frame, also={...})` can set every `rp_pb_` option and the selected player for one
  run, and lands on the frame itself (no lead-in) — read `nav.play` and run `test_nav`-style.
- **A6** which back-line definition repeats better between a team's odd and even matches (per key) — Spearman over
  teams, as the house protocol's honest-numbers rule asks; the better one is the strip's default.
- **A7** report passes and carries carry `into_final_third`, `into_box`, `complete`, `x1`, `y1` for every team, in
  the passing team's attacking frame, so opponents' entries can be turned into the defending team's view by rotating
  180° — check columns and one known pass.
- **A8** the player can send a new one-run trigger (`save`) the way it sends `clicked` and `goto`, with no rerun loop
  (the trigger is None on later reruns) — read `pitch_player` and the JS send path.

### Decisions already taken
1. Ben, 18 Nov: "Plan it now" (phase 4 before the Cup question, his call; competitions-first noted).
2. PLAN.md phase 4 (17 Nov, agreed with the rewrite): Timeline is a match report section, not a page; measures at
   2 fps, disk-cached, from the defending team's view; click offers "Play this moment"; takeaways vs the league's
   per-match median; team gaps as listed; saved moments with ☆, Home list, CSV export of notes only.
3. **Spells (phase 3 gap 1):** the Timeline follows the frame's spell lines, so it agrees with what Playback draws at
   every frame (R1). The Formations strip stays whole-match per key; how far the two differ is measured (A3, R2).
4. **Honesty (gap 2):** no tracking or too few samples = a gap, never a joined line; bins mostly estimated look
   estimated (hollow), as everywhere else; the seen share is in the hover.
5. **Saved moments store the whole view (gap 3):** `clean_opts` output plus the selected player, not just layers.
6. **A "saved" marker type on the strip (gap 4)**, stepping with ⏮ ⏭ like the finder's list (Claude's proposal in
   chat, 18 Nov; Ben then asked for this plan).

## Requirements

- **R1** One number per frame: the Timeline's back line (both definitions), block length and width at a sampled frame
  equal what Playback's layers measure there (`layer_facts`) — guard: agreement test on 50 frames from 5 matches,
  including frames after a substitution and in both halves.
- **R2** The Timeline agrees with the Formations strip: "four deepest" exactly (the strip reads the Timeline's
  summary); "roles" within the bar below, or the chart says how they differ — guard: test over every match × key.
- **R3** Honest gaps: bins with too few in-play samples aren't drawn and never joined across; mostly-estimated bins
  are hollow; the hover gives the seen share — guard: tests on a synthetic gap and on a real broadcast cut.
- **R4** Orientation: measures are in each team's attacking frame, so they don't jump at half-time — guard: synthetic
  test with the direction flipped by period.
- **R5** Click to play: a point opens Playback at its bin's first sampled frame for that team — guard: `test_nav`
  (customdata → `nav.play`) and `test_pages` (the section, a click, Playback opens there).
- **R6** Takeaways: 2-4 items with numbers, the last vs the league per-match median with rank (`TK.vs_league`) —
  guard: unit test on a fixed frame.
- **R7** Speed and caching: measures disk-cached under `.cache/<source>/<fp>/measures/`, `VERSION` bumped on a
  definition change; bars below — guard: timing harness in `tests/test_pages.py`.
- **R8** Formations strip switch: "back-line roles" or "four deepest", league ranks for both; a new key suffix so an
  old saved value can't override the default — guard: test the deepest values equal the summary's per-key means.
- **R9** Conceded channels: opponents' completed entries into the final third or box, in the defending team's view,
  per match, with lane shares vs the league median (rank) and Wilson 90% intervals; ⚠ under 30 entries — guard: test
  counts against the match report's entries for one match, and the rotation on a known pass.
- **R10** Saved moments round-trip: save → load → reopen gives the same match, half, frame, `opts` and selected
  player — guard: unit test on the store and `test_pages` reopening one.
- **R11** "saved" markers: on the strip for the match's saved moments, a chip like the others, ⏮ ⏭ step through them
  alone when only that chip is ticked — guard: node test on `stepTypes` and `check_payload` accepting the type.
- **R12** Home lists every saved moment (reopen, delete); Playback lists this match's with editable notes; "Export"
  writes `moments/<source>.csv` (no tracking data) — guard: test on the CSV's columns.
- **R13** House protocol throughout (keys, cards, titles say what and on what sample, `pick_many`, credits) — guard:
  `tests/test_layout.py`, full suite, a look in the browser on 8602.

## Bars (set before measuring)

- R1: |Timeline − `layer_facts`| ≤ 1e-9 m on every one of the 50 frames, both definitions — set 18 Nov, before any
  result. Why: same function on the same rows; any gap is a bug.
- R2 deepest: ≤ 1e-9 m (by construction) — set 18 Nov.
- R2 roles: |mean per-frame roles back line − `role_lines`| ≤ 0.5 m in ≥ 90% of match × key cells with ≥
  `MIN_SHAPE_FRAMES`, max ≤ 1.5 m — set 18 Nov, before A3 is measured. Why: 0.5 m is under a dot's radius at the
  report's pitch size, and the strips' ranks move by more than that between teams. A fail is reported at C2, not
  fixed by loosening the bar.
- R3: a bin is drawn only with ≥ 10 s of in-play samples for that team (20 samples at 2 fps); hollow when the mean
  seen share of its players is under 50% — set 18 Nov.
- R7: one match's measures ≤ 5 s cold; the league summary ≤ 60 s cold; the Timeline section's warm rerun ≤ 0.2 s;
  its chart payload ≤ 0.2 MB — set 18 Nov (the report's measured figures, CLAUDE.md 16 Nov).
- R9: lane shares sum to 100% per team; the match counts equal the match report's entries exactly — set 18 Nov.

## Not in this plan

- Phase 4b (clips): its own plan. Noted for it: mplsoccer's layer set has nothing for facing half-rings, vision cones
  or the skeleton, so those need custom artists or stay out of clips.
- Tracker F1 (facing model), the typical-shape ghost (P-phase-3-overlays-2), a model-based ghost.
- Re-reading the Formations pitches per spell: they stay whole-match per phase (Ben, 16 Nov).
- Anything in the Cup entry: pitchside isn't part of it (pitchside CLAUDE.md rules).
- Pushing without Ben's yes.

## File structure

| Path | Change | Why |
|---|---|---|
| `src/pitchside/football/measures.py` | new | per-frame measures, cache, league summary |
| `src/pitchside/football/takeaways.py` | edit | `timeline`, `channels` takeaways |
| `src/pitchside/football/window.py` | edit | `saved` markers through `extra_markers` (strip stays cached) |
| `src/pitchside/app/match_charts.py` | edit | `timeline` figure; `entry_zones` gains a conceded view |
| `src/pitchside/app/views/report.py` | edit | "Timeline" section |
| `src/pitchside/app/views/team.py` | edit | conceded channels card in Out of possession |
| `src/pitchside/app/formation_ui.py` | edit | back-line definition switch on the strip |
| `src/pitchside/app/saved.py` | edit | page "moments": update a note, CSV export |
| `src/pitchside/app/playback_ui.py` | edit | handle `save`, this match's list, reopen with `&moment=` |
| `src/pitchside/app/nav.py` | edit | only if A5 shows `play` can't carry opts and the selected player |
| `src/pitchside/app/views/home.py` | edit | saved moments list |
| `src/pitchside/player/__init__.py`, `player.js`, `player.css` | edit | ☆ control, `save` trigger, `saved` marker type |
| `tests/test_measures.py` | new | R1-R4, R7 |
| `tests/test_moments.py`, `test_player.py`, `test_nav.py`, `test_pages.py` | edit | R5, R10-R12 |
| `PLAN.md`, `CLAUDE.md`, `README.md`, `app/views/roadmap.py`, `../../notes/toolkit.md` | edit | status, decisions, credits |

## Design

**Measures row** (per sampled frame × team): `frame, period, clock_s, team_id, in_poss, phase, key, spell,
back_deepest, back_roles, back_roles_n, length, width, outfield, seen` (seen = share of the outfielders with
`detected`). Sampled frames: every 5th frame of each half, counted from the half's first frame, so the samples line
up with Playback's frames. Only in-play frames (`match_frames`), so cuts and stoppages are absent rows, not zeros.

**Timeline chart:** x = match clock (both halves side by side, half-time a gap), y = metres from halfway in each
team's attacking frame. Two panels: back line height and block width; one line per team in the match report's pair.
Bins of 1 minute by default (30 s, 2 min and 5 min as options, Ben picks at C2), the mean of the team's
out-of-possession samples in the bin ("with the ball too" as an option). Marks along the top: goals ⚽, substitutions
(spell cuts, with "shape re-read" where `spell_lines` says so), red cards if A4 finds them. Background: who had the
ball, faint, by default; the defending team's phase of play as the alternative (Q1). The strip's average for each
team (deepest: exact; roles: `role_lines`) as a dashed reference line.

**Saved moment entry** (`pitchside_saved.json`, page "moments"): `{page, id, source, match, period, frame, opts,
selected, note, title, created}`; `id` is a short hash of (source, match, frame, created), and the URL gets
`&moment=<id>`.

| How it breaks | Handling |
|---|---|
| A half with no tracking for minutes | absent rows → gap bins (R3); the caption says how many minutes had none |
| A sub at half-time with an empty spell | spells come from lineups (`spell_lines`), so the next bin has the new lines |
| Fewer than 4 outfielders seen (deepest) or nobody in line 1 (roles) | `back_line` returns None: the sample is skipped, never counted as 0 |
| A red card (10 outfielders → 9) | the deepest-four still works; roles uses who is on; the mark explains the change |
| Cache from an older definition | `VERSION` in the path; a test fails if a definition changes without a bump |
| Saved moment for a match no longer in the source | listed greyed with "match not found", delete only |
| Saved `opts` from an older player version | `clean_opts` fills or drops keys on load |
| Two saves of the same frame | allowed (different notes, different `created`) |
| `save` trigger repeated on a rerun | one-run trigger, None afterwards (A8), and `id` dedups |

---

## Section A: Timeline

### Task 1: Library check; A1-A8
**Timebox:** 25 min. **Done when:** each of A1-A8 has a measured answer in Findings; floodlight and databallpy
checked for team-shape time series and the toolkit decision logged. **Serves:** R1-R4, R8-R11.
- [ ] Read first: `positions.match_frames`, `FR.window`, `nav.play`, `pitch_player`, the player's send path.
- [ ] Measure A1-A8 with scratch scripts (session scratchpad, not kept).
- [ ] Verify: Findings has a line per assumption with numbers.

### Task 2: measures.py
**Timebox:** 45 min. **Done when:** `measures.team_measures(db, mid)` returns the rows above, cached; R1 and R4 tests
pass. **Serves:** R1, R3, R4, R7.
- [ ] Failing tests: synthetic frame (known heights); direction flipped by period; 50-frame agreement with
  `layer_facts` (both definitions, frames after a sub).
- [ ] Implement with `geometry.back_line`/`block` on `match_frames` + `spell_lines`.
- [ ] Verify: `pytest tests/test_measures.py -q` → pass.

### Task 3: League summary; strip agreement
**Timebox:** 30 min. **Done when:** `measures.summary(db)` gives per team × match × key means (both definitions,
length, width, frames, seen share), cached; R2 test passes or its bar fail is recorded for C2. **Serves:** R2, R7, R8.
- [ ] Failing test: deepest per key equals the per-frame mean; roles vs `role_lines` against the R2 bar.
- [ ] Implement (keys from `formation_detect`'s `_keyed`, so they match the strips).
- [ ] Verify: `pytest tests/test_measures.py -q`; time the cold build against R7.

### Task 4: Timeline chart and section
**Timebox:** 60 min. **Done when:** the match report's "Timeline" section draws both panels for a real match with
gaps, hollow bins, marks, reference lines and clickable points; R3 and R5 tests pass. **Serves:** R3, R5, R13.
- [ ] Failing tests: binning (gap under 20 samples, hollow under 50% seen); customdata → `nav.play` frame;
  `test_pages` opens the section and clicks through.
- [ ] Implement `match_charts.timeline` (contract frame, `cache_figures`) and the section (keys `rp_tl_`).
- [ ] Verify: `pytest tests/test_measures.py tests/test_nav.py tests/test_pages.py -q`.

### Task 5: Takeaways
**Timebox:** 20 min. **Done when:** `TK.timeline` gives 2-4 items with numbers (each team's mean height without the
ball; the biggest change between halves or around a goal or sub; vs the league per-match median with rank).
**Serves:** R6.
- [ ] Failing test on a fixed frame; implement; verify `pytest tests/test_takeaways.py -q` (or where TK tests live).

### Task 6: Speed, look, docs, commit (C2)
**Timebox:** 30 min. **Done when:** R7 bars measured; a screenshot of the Timeline on a real match (8602); PLAN.md,
CLAUDE.md, README, Roadmap updated; full suite green; committed; C2 asked. **Serves:** R7, R13.

## Section B: team page gaps

### Task 7: Back-line definition on the Formations strip
**Timebox:** 30 min. **Done when:** the strip switches between roles and four deepest with league ranks; default is
the one A6 found repeats better; R8 test passes. **Serves:** R8, R13.

### Task 8: Where opponents' entries arrived
**Timebox:** 35 min. **Done when:** Out of possession has the conceded entries card (zones as `entry_zones`, turned
to the team's view), lane shares vs the league median with ranks and intervals, ⚠ under 30; R9 tests pass.
**Serves:** R9, R13.

## Section C: saved moments

### Task 9: Store and reopen
**Timebox:** 40 min. **Done when:** `saved.py` handles page "moments" (add, update note, remove, CSV); `&moment=`
reopens with the saved `opts` and selected player; R10 tests pass. **Serves:** R10, R12.

### Task 10: ☆ and the "saved" marker type
**Timebox:** 40 min. **Done when:** the player has a ☆ control sending `save` (frame, half) once; Python stores the
moment with the current `opts` and selected player; "saved" markers show on the strip with their chip and step
alone; node and payload tests pass. **Serves:** R10, R11.

### Task 11: Lists and export
**Timebox:** 35 min. **Done when:** Playback lists this match's saved moments (note editable, delete, play); Home
lists all (reopen, delete, greyed if the match is gone); "Export" writes `moments/<source>.csv`; R12 test passes.
**Serves:** R12, R13.

### Task 12: Look, docs, suite, commit (C3)
**Timebox:** 30 min. **Done when:** browser look on 8602 of every part; PLAN.md, CLAUDE.md, README (status, credits,
tools), Roadmap and toolkit updated; full suite green; committed; C3 asked. **Serves:** R13.

---

## Open questions

- **Q1** Timeline background: who had the ball, or the defending team's phase of play? — Ben at C2; default possession.
- **Q2** Conceded channels drawn in the defending team's view (its goal on the left, its own left and right) rather
  than the attackers' — Claude's pick (lanes read as "down our left"); Ben can reverse at C3.
- **Q3** Should `moments/<source>.csv` be committed or gitignored? — Ben; written but not committed until he says.
- **Q4** (18 Nov, from task 1) R2 roles bar failed: the Timeline's roles back line and the Formations strip's differ by
  up to 4.7 m (high block). Keep both as they are (each says what it reads), or make the strip read per frame like
  the Timeline? — Ben at C3; a method change, so not decided here.

## Decision log

- 2026-11-18 · Timeline vs strip after subs · follow the frame's spell (as Playback), measure the gap to the
  whole-match strip (A3, R2) · Playback is what a click opens, so the two must agree exactly · reverse: read
  `player_lines` (spell 0) instead of `spell_lines` in `measures.py`.
- 2026-11-18 · Saved moment contents · whole `clean_opts` + selected player instead of PLAN.md's {layers} · phase 3
  added 17 view options a moment depends on · reverse: store `layers` only.
- 2026-11-18 · Moments store · `app/saved.py` page "moments", not a new file · house protocol: one place for saved
  things · reverse: split into `pitchside_moments.json`.
- 2026-11-18 · Bin default · 1 minute with 30 s / 2 / 5 min options · 30 s chunks align but are noisy; Ben picks by
  seeing (memory: visual variants as options) · reverse: change the default key.
- 2026-11-18 · Timeboxes · scaled by 0.139, plan-v2's Actual ÷ Timebox over prior plans (`progress.mjs --json`, calSource "prior plans"; rule: ratio under 0.5 → multiply) · totals 400 → 58 min · reverse: divide by 0.139.
- 2026-11-18 · C1 and C2 under /proceed · Ben installed the `proceed` skill and said to apply it: C1 counts as his
  yes; C2 (a look before B and C) is folded into C3, since B and C don't depend on the Timeline's look · reverse:
  stop after task 6 for a separate look.
- 2026-11-18 · Timeline reference line after A3 · the team's own match mean of what is drawn (same definition), not
  `role_lines`: A3 showed the roles strip differs by up to 4.7 m in a high block, so a strip line would sit off the
  drawn line for a reason the chart can't show · reverse: draw `role_lines` per key instead.
- 2026-11-18 · Strip default after A6 · keep "back-line roles" (today's), add "four deepest" as the option · A6 found
  no clear winner over 12 teams (0.59 vs 0.64 overall; roles better in medium and low blocks, deepest in a high
  block); a default change needs a clear one · reverse: `init` the new key with "deepest".
- 2026-11-18 · Timeboxes back to the written ones · `progress.mjs` already scales expected time by the prior-plan
  pace (0.14), so the earlier multiply applied it twice: expected time for #1 came out at 0.4 min and the 2x flag
  fired at once · reverse: multiply again (not advised).
- 2026-11-18 · Timeline "without the ball" · not in possession and a SkillCorner defending phase, not possession
  alone · possession alone counted a team's own dead-ball corners (+34 m bins) · reverse: `measures.sample` back to
  `~t.in_poss`. The Formations strip's "Out of possession" keys stay possession-based, as before.
- 2026-11-18 · Docs for section A · written with B and C in task 12, one pass, so PLAN.md, CLAUDE.md, README and the
  Roadmap are written once · reverse: none needed.
- 2026-11-18 · Q2, conceded channels' orientation · drawn as the opponents attack (left to right), lanes named
  both ways in the takeaways ("down their right (down the left as they attack)") · `entry_zones` builds its zones on
  the +x final third, and the team's own entries chart beside it is drawn the same way; a turned copy would need a
  second zone layout · reverse: rotate x1, y1 by 180° and give `entry_zones` a defending layout.
- 2026-11-18 · C3 round 1 (Ben's look: "make it so all these are clickable without having to scroll"; axis labels
  overlapping; "if there's a gap, connect with dashed line"; what the shading and dotted lines are; goals don't show
  the team; "improve caching, especially on match report page") · sub-tasks 12.1-12.3 · reverse: per sub-task.
- 2026-11-18 · Dashed links cross every break, half-time included · Ben's words cover any gap; the half-time line and
  its "HT" label stay, so the dash across it reads as a jump between halves · reverse: skip links where the period
  changes (`timeline`'s `r.period != prev.period`).
- 2026-11-18 · Segmented controls wrap everywhere (theme CSS), not only section bars · every segmented control in a
  narrow column scrolled the same way · reverse: scope the rule to a keyed container around `UI.section`.
- 2026-11-18 · Red card marks · dropped: A4 found no card events in this source · reverse: add when a source has them.
- 2026-11-19 · C3 round 2 (Ben: "organise these into an intuitive order"; "default 2 min bin width") · sections in
  reading order (glance, how it unfolded, watch it, with the ball and its shots, without it, shape, one player,
  export); 2-minute bins under a new key · reverse: `report.SECTIONS` order; `measures.BIN_DEFAULT` back to 60.
- 2026-11-19 · Open questions at close (Ben: "close it", taking Claude's picks) · Q4 / R2: both back-line readings stay
  (the Timeline follows Playback's lines per frame; the Formations strip reads a shape per phase), the R2 bar stays
  failed and recorded (`test_r2_roles_bar`, strict xfail); Q3: `moments/` gitignored (Ben's notes); the
  conceded-entries card keeps its half-width place; Q1: shading shows who had the ball, with a legend; Q2: entries
  drawn as the opponents attack · reverse: per item.

## Progress log

- 2026-11-18 16:32 · #1 started
- 2026-11-18 16:35 · #1 finished — A1-A8 measured (Findings); A3 fails R2 roles bar (56% within 0.5 m, max 4.7 m), reported for C3
- 2026-11-18 16:35 · #2 started
- 2026-11-18 16:40 · #2 finished — R1 50 frames exact (both defs, both halves, after subs); mutation (line_out always) fails it; build 0.9-3.8 s/match warm; 9405123
- 2026-11-18 16:40 · #3 started
- 2026-11-18 16:43 · #3 finished — summary cold 36 s (bar 60); deepest exact; roles R2 bar fails, xfail strict + guard
- 2026-11-18 16:43 · #4 started
- 2026-11-18 16:47 · #4 paused — page test running in background; starting #5 meanwhile
- 2026-11-18 16:47 · #5 started
- 2026-11-18 16:47 · #5 finished — TK.timeline: means, half-time change, vs league with rank; test passes
- 2026-11-18 16:47 · #4 resumed
- 2026-11-18 16:47 · #4 finished — R3/R5 tests pass (gaps, hollow, from-frame clicks); all report sections incl. Timeline run in AppTest
- 2026-11-18 16:47 · #6 started
- 2026-11-18 16:52 · #6 paused — full suite running in background; starting #7
- 2026-11-18 16:52 · #7 started
- 2026-11-18 16:54 · #7 paused — code and quick tests done; slow page test waits for the suite run to finish
- 2026-11-18 16:54 · #8 started — built alongside #7 (logged late)
- 2026-11-18 17:04 · #6 resumed
- 2026-11-18 17:04 · #6 finished — browser look 8602: two fixes (defending sample, gap join); R7 0.14 s / 54-70 KB; docs moved to #12
- 2026-11-18 17:04 · #7 resumed
- 2026-11-18 17:04 · #7 finished — strip switch roles/deepest, default roles (A6); page test passes; 8dd0dd6
- 2026-11-18 17:04 · #8 finished — conceded entries = other team's entries exactly (test); lanes, Wilson ranges, league rank; seen in browser; 8dd0dd6
- 2026-11-18 17:04 · #9 started — built with 10-11 (logged late)
- 2026-11-18 17:04 · #9 finished — store round-trip, moment_state, &moment= URL; tests pass; 8dd0dd6
- 2026-11-18 17:04 · #10 started
- 2026-11-18 17:04 · #10 finished — star + S key + save trigger; saved markers, chip auto-ticks; node and payload tests; save worked in browser
- 2026-11-18 17:04 · #11 started
- 2026-11-18 17:04 · #11 finished — lists under Playback and on Home, notes, delete (checked in browser), CSV export test
- 2026-11-18 17:04 · #12 started
- 2026-11-18 17:18 · #12 finished — docs done; suite 258 pass, 1 xfail, 1 timing outlier (passed alone); afb952f
- 2026-11-18 17:29 · #12.3 started — 12.1 and 12.2 built first (logged with this); timing all sections cold and warm
- 2026-11-18 17:47 · #12.3 finished — first visits: Timeline 0.27-0.44 s (was 3.6-8.8), Playback 0.9-2.2 (2.5-5.4); suite 261 pass, 1 xfail; 480492b

## Findings

- 18 Nov, task 1 (scratch script `t1_measure.py` in the session scratchpad, not kept; all 20 Cup matches):
  - **A1 holds:** `FR.window` reads `x_s AS x, y_s AS y, detected::INT AS seen` (`frames.py:92-94`); `match_frames`
    reads `x_s * d`, `y_s * d`, `detected` (`positions.py:120`). Same positions; `match_frames` keeps in-play frames
    only and drops NULL `x_s`.
  - **A2:** the scratch pass (match_frames + spell lines + a pandas groupby per frame) took 2.5-6.9 s a match, 75 s
    for 20. Not yet the R7 bars (5 s / 60 s); `measures.py`'s own timing is measured in tasks 2-3.
  - **A3 fails the R2 roles bar:** per-frame roles back line (Playback's lines, all spells) vs `role_lines`, 153
    match x key cells with >= 1200 frames: median 0.39 m, p90 1.47 m, max 4.71 m, 56% within 0.5 m (bar 90%, max
    1.5 m). Worst cells are all high block (4.7, 3.6, 3.4, 3.4, 3.2 m): the strip reads a shape per phase, Playback
    uses each player's line in the whole out-of-possession shape. Spell 0 only is worse (median 0.85 m, 35%). Reported
    at C3, not fixed by moving the bar.
  - **A4:** events hold only `passing_option`, `player_possession`, `on_ball_engagement`, `off_ball_run`: no cards.
    Subs come from `lineups` (spell cuts). No red card marks possible from this source.
  - **A5 holds:** `nav.play(source, match, frame)` lands exactly on `frame` (`at=` adds the lead-in and stop);
    `also` sets any session key, including `rp_pb_<opt>_<source>` and `nav__pb_clicked_<source>` (the selected
    player, `playback_ui.py:47, 404-420`).
  - **A6:** odd vs even matches, Spearman over teams (10-12 teams per key): deepest / roles = out of possession 0.64
    / 0.59, high block 0.50 / -0.02, medium 0.16 / 0.25, low 0.25 / 0.30. Neither repeats clearly better overall
    (n = 12); deepest is much steadier in a high block.
  - **A7 holds:** `R.passes` has `team_id, x1, y1, complete, into_final_third, into_box` for both teams, x1 -50.5 to
    49.1 (the passing team's attacking frame); `R.carries` has `x1, y1, into_final_third, into_box`. Opponents'
    entries turn into the defending team's view by (x, y) -> (-x, -y).
  - **A8 holds:** triggers are `setTriggerValue(name, v)` in player.js (`clicked`, line 928) read through
    `on_<name>_change` in `pitch_player` (`player/__init__.py:313-316`); a `save` trigger fits the same path.
  - **Library check:** floodlight's `models.geometry` has only `CentroidModel` (centroid, distance to it, stretch
    index; docs v1.2.0); databallpy's docs list no team line or block feature. Neither reads a back line by either
    definition; `geometry.py` (already agreement-tested with the player) is the measure. Toolkit row in task 12.

- 18 Nov, task 2: `measures._build` with a pandas groupby loop took 5.7-11.2 s a match; walking the (frame, team)
  slices as plain arrays: 0.9 s warm (3.8 s for the first match of a process, which also loads the shared position
  tables). R1 holds exactly on 50 frames; a planted fault (always `line_out`) fails it.
- 18 Nov, task 3: league summary cold 36.3 s for 20 matches (bar 60 s), 560 rows; warm from disk 0.00 s. The R2 roles
  bar is an `xfail(strict=True)` test (`test_r2_roles_bar`) plus a regression guard on today's gap (median <= 0.5 m,
  max <= 5 m), so a definition change or a fix both show.

- 18 Nov, task 6 (browser, 8602, match 1874553): the first look drew roles back-line bins up to +34 m "without
  the ball". By `in_poss` alone, 9% of a team's samples were in its own in-possession phases (create, finish,
  build-up, set play: its dead-ball corners, back lines 25-31 m upfield) and 9% in "chaotic". Fixed by `sample`:
  without the ball = not in possession *and* a defending phase. After: no drawn bin above 0 m; guarded by
  `test_without_the_ball_means_defending` (< 15 m).
- 18 Nov, task 6: a line joined two drawn bins across an undrawn one (thin) between them: the gap logic reset on the
  undrawn bin and forgot where the line was. Fixed; the chart test now checks every joined pair is consecutive, and
  fails on the old code.
- 18 Nov, task 6, R7 met: Timeline warm rerun 0.138 s (1 min bins), 0.147 s (30 s); charts 54 KB and 70 KB (bars 0.2 s,
  0.2 MB); `test_the_timeline_is_quick_and_light`.

- 18 Nov, task 8 (browser): the conceded-entries card sits in the left half of its row with the right half empty
  (the next card, time without the ball, is full width). Left for Ben's look (C3): a layout choice, easy either way.
- 18 Nov, task 10 (browser, 8602): ☆ saved the moment with its options (layers score + camera, no clicked player);
  the "Saved moments" chip appeared unticked, so the star didn't show: the chip now ticks itself after a save, as
  the finder's does after a new list. Delete in the list removed it; Ben's `pitchside_state.json` was restored from
  a copy and the test-only `pitchside_saved.json` removed (it didn't exist before).
- 18 Nov, task 11: a mid-run full suite (started while tasks 7-9 were being edited) showed 4 failures; three were the
  edits in flight, one was real: a new `takeaways._where` replaced the existing one and broke the Playback
  takeaways. Renamed; `test_no_module_defines_a_top_level_name_twice` guards the class (fails on the old code).

- 18 Nov, task 12: full suite 258 passed, 1 xfailed (R2), 1 failed: `test_every_report_section_runs` saw the team
  report's Shots warm rerun at 2.03 s (bar 2.0). Measured alone: 0.15-0.21 s over five reruns (Out of possession
  0.20-0.28 s), and the test passed when run again by itself (78 s). One slow rerun inside an 8-minute suite, not a
  regression; phase 4 adds nothing to the Shots section.

- 18 Nov, 12.3 (AppTest, three matches not yet visited in the process; seconds): warm reruns were all 0.13-0.32,
  so "slow" is the first visit to a section for a match. Cold: Overview 0.8-4.9, Playback 2.5-5.4, Timeline 3.6-8.8,
  In possession 1.1-1.6, Out of possession 0.4-0.6, Formations 0.9-4.2, Shots 0.2-0.7, Player focus 0.7-1.0, One
  figure 1.9-8.1 (a matplotlib PNG, kept on disk after its first draw).
- 18 Nov, 12.3, profiled: the Timeline's cold cost was plotly, not data: `add_vrect` per possession bin (60-200 of
  them) re-validates the layout every call, 16.8 of 19.0 s under the profiler. Shapes and annotations are now built as
  lists and assigned once: Timeline cold 19.0 -> 2.4 s under the profiler. Playback's was `window.players`: the
  match's position windows (1.9 s) and spell lines (1.1 s), memoised in-process only, so recomputed after every
  server restart. Both now kept on disk per match (`R.disk`, versioned; equal to a fresh build: test), and
  `pitchside cache build` fills them for every match (`football/warm.py`), with the shape measures and their summary.
- 18 Nov, 12.3: One figure's PNG isn't warmed: its disk path is the app's (`state.figure`), and writing it from the
  football layer would be a second way to the same file. It is drawn once per match and kept.

## Parked

IDs only; the entries live in `docs/plans/PARKED.md`.

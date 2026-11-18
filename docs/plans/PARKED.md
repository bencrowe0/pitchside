# Parked

Every plan's parked and out-of-scope items, in one place, so the next plan reads one file
instead of every plan. Plans keep only the IDs. Newest last. Nothing is deleted: when an item
is picked up or resolved, its **Status** line changes and says where it went.

> **Entry shape.** ID = P-{plan file name without its date prefix or .md}-{n}, e.g. 2026-09-29-venue-images.md → P-venue-images-1.

## P-reports-round-2-1 · Shot end location from ball tracking

- **From:** `docs/plans/2026-11-16-reports-round-2.md`, task #1 · 2026-11-16
- **Status:** parked
- **Known:** frames carry `ball_x, ball_y, ball_z, ball_detected`. Within 2 s (50 frames) of each of 526 shots, the
  ball crosses the goal line in 59.5% (goal kicks 88%, corners 89%, goals 92%, no stoppage 18%). Of 56 goals with a
  crossing, 80% land inside the goal mouth (|y| ≤ 3.96, z ≤ 2.74); y spread sd 6.7 m, max 34 m: broadcast ball
  tracking is interpolated around shots.
- **Tried:** first frame with |ball_x| ≥ half length after the shot frame.
- **Would unblock:** a source with shot end coordinates (StatsBomb, Opta), or detecting blocks (sudden ball
  direction change near a defender) plus only using detected ball frames. Bar: ≥70% of shots, ≥90% of goals in mouth.
- **Went to:** nowhere yet; the shot map contract has optional `end_y`, `end_z` columns for a source that has them.

## P-phase-3-overlays-1 · "Incomplete" labels overlap on a narrow pitch

- **From:** `docs/plans/2026-11-17-phase-3-overlays.md`, task 9.4 (browser look) · 2026-11-18
- **Status:** parked (out of scope for round B; round A's labels)
- **Known:** with "seen only" on and both teams partly out of view, `drawLayers` writes each team's "team layers
  incomplete, N not seen" at the bottom left (home) and bottom right (away) of the canvas, same baseline. In the
  browser pane at ~370 px of pitch (an 800 px pane) the two run into each other. At 818 px (1400 px viewport) they
  fit. Round B's "Space control incomplete" sits centred one line above and doesn't collide.
- **Tried:** nothing.
- **Would unblock:** stack the labels (one line per team) or shorten them when they'd overlap (`ctx.measureText`).
- **Went to:** nowhere yet.

## P-phase-3-overlays-2 · Typical-shape ghost ("Usual shape" layer)

- **From:** `docs/plans/2026-11-17-phase-3-overlays.md`, task 10.6 · 2026-11-18
- **Status:** parked (Ben, 18 Nov: "remove the usual shape layer for now", after asking what it was for)
- **Known:** built and removed the same day; the whole build is commit `2c499b6` (Python `formation_detect.usual_spots`
  and `league_spots`, `geometry.ghost_key` and `departures`, `window.ghost_facts`, the takeaway; the player's
  `ghostKey`, `ghostAt`, `drawUsual`; tests that compared Python and JS on 50 frames). It drew each role's usual spot
  for the team's phase with a dashed line from each player to his spot. Its weakness: a team's own spots repeated
  between its odd and even matches in only 21 of 168 team-keys, so most frames showed the league's spots for the
  team's roles, and those sit only 2.4 m (median) from the team's own, because roles are assigned from position
  templates. So it showed a generic "where an RB usually is".
- **Tried:** the repeat rule (own spots when odd vs even < team vs league); an equal-sample check (a team's halves
  closer to each other than to other teams') passed 94 of 126 but by small margins.
- **Would unblock:** a ghost that says something the formation lines and back line don't: the team's own spots
  always, with their odd/even gap shown; or per-instance shapes once they're steadier; or a model-based ghost
  ("where he should be", an idea in PLAN.md).
- **Went to:** nowhere yet; the phase instances it needed stay in the chunks for the scoreboard.

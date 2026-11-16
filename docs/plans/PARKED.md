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

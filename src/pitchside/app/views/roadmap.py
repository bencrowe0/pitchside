"""Roadmap page: what's built, what's next, what to check on each page. Mirrors PLAN.md (the source of truth)."""
import streamlit as st

st.title("Roadmap")
st.caption("What's built and what's planned. The full plan, with each phase's checks, is PLAN.md in the repo.")

PHASES = [
    ("Phase 1: data, tables, charts, SQL", "Built (13 Nov)", [
        "Table: rows, completeness, completeness by group (e.g. which event columns apply to which event type), "
        "column filters, CSV export.",
        "Explore: pick 1-3 columns, choose a chart that suits them (histogram, box, violin, bars, scatter, density, "
        "heatmaps...). Charts of columns only, no pitch drawings yet.",
        "SQL: read-only DuckDB queries over every table.",
        "Sidebar filters (matches, team, half, phases) applied wherever a table has the column.",
    ]),
    ("Positions and formations from tracking", "Built (16 Nov), to try", [
        "Player report, Position section: where he stands in his team's shape (whole match, with and without the "
        "ball, per phase of play), the SkillCorner role it looks most like and how clear that is, match by match. "
        "Method after Hadi Sotudeh's position maps (Analytics Cup 1.0).",
        "Player report, 'Positions from': group players and pick their roles by the tracking role instead of "
        "SkillCorner's hand-tagged label (an option: it made role scores less steady).",
        "Team report, Formations section: the shapes the team took with and without the ball, by phase of play or "
        "by where the ball was (own, middle, final third), with the average shape on the pitch for each.",
        "After Ben's first look: minutes that add up, wing-backs named as wing-backs, shirt numbers and a player to "
        "follow on the pitches, back line and length against the league, readable bars.",
        "Everywhere: hover boxes open from the point away from the chart's centre; a Home page; curved arrows for "
        "the pass network by direction.",
        "Third look: the same ten roles on every pitch, so each can be followed phase to phase; how the shape "
        "progresses from build-up to finish (and high to low block); back line and length as strips with ranks; "
        "formations in the match report and player focus; takeaway lists one item per line, comparisons as tables.",
        "Fourth look: shapes read per match and phase (few-second readings were noise), each match's progression "
        "in a table, pitches showing the most common (or 2nd, 3rd) shape, roles or shirt numbers on the dots, back "
        "line and length as blocks on a pitch; a player's position through each match and a heatmap per position.",
    ]),
    ("Reports, round 5 (Ben's feedback)", "Built (16 Nov)", [
        "Faster clicks: built charts and match frames are remembered (match report reruns 0.1-0.2 s).",
        "Role scores weight each metric by how well it repeats from match to match; roles too close to call are "
        "marked.",
        "Both pass networks on one scale; comparisons coloured green, yellow, red; more takeaways in player focus; "
        "line-breaking passes on the player's pass map; pizza comparisons side by side.",
    ]),
    ("Reports, round 4 (Ben's feedback)", "Built (16 Nov)", [
        "Takeaways easier to scan (names bold, lists as chips) and each ends with a comparison: players against "
        "their group's median, teams against the league's.",
        "Clicked players: report, player focus in this match, or compare, on readable buttons. Hover boxes no longer "
        "cut off; one green-to-red heat scale; heatmaps stop at the pitch lines.",
        "Beeswarm dots sit on their interval; where he received the ball; where a team won the ball back; clearer "
        "pass flow arrows; solid carries.",
    ]),
    ("Reports, round 3 (Ben's feedback)", "Built (16 Nov)", [
        "The browser's back button steps back through the players, matches and teams you opened; a bookmark of a "
        "report's URL opens that report; your last choices come back next visit.",
        "Role scores only for the positions he played; percentile dots in the player's colour; scatters fit the "
        "points and never overlap names; player circles never cover each other.",
        "Charts in cards with their takeaways; most threatening passes; entry zones from the final-third line; shot "
        "zones under the shot map; goal lines on game control; a clear button for comparisons.",
    ]),
    ("Reports, round 2 (Ben's feedback)", "Built (16 Nov)", [
        "Interactive pitch charts: hover for detail; click a player, match or team to open it or compare; Back "
        "returns to where you were.",
        "Match report in sections; match facts with comparison bars (the side that did worse muted); goals as ⚽ "
        "with number, name and minute on game control and xThreat flow; takeaways under each chart; shot map ready "
        "for xG; player focus with ranks, coloured cells, a choice of comparison group and his actions highlighted.",
        "Player report in sections (overview, passing and progression, chance creation and shots, movement, "
        "defending, physical, match by match, your charts); every role scored, best fit first; saved charts.",
        "Team report in sections; shape per formation by slot with who played there; squad minutes; saved charts.",
    ]),
    ("Match, player and team reports", "Built (13 Nov)", [
        "Match report: summary in large type, game control, xThreat flow, threat leaders, and per team: pass "
        "network, average shape in and out of possession, passes into the final third and box, xThreat zones, "
        "engagements, shots. Player focus: one player in the match against his average and his role group, with "
        "heatmap, passes and carries, runs, defending. One-figure PNG to share. Click any picture to enlarge it.",
        "Player report: percentile pizza, role scores, metric groups, percentiles with 90% intervals, beeswarm, "
        "quadrant scatter, match-by-match history, similar players, maps across matches. Compare with up to 3 "
        "players; choose the comparison group and minutes threshold. Noisy values are marked.",
        "Team report: profile against the league with intervals and ranks, form, team scatter, average shape, pass "
        "flow, xThreat zones, shots for and against, squad and matches. Compare with up to 3 teams.",
        "Ideas that need more data (other leagues, seasons, xG): docs/report-ideas.md.",
        "Not yet: zone-to-zone pass flows, line height and block length per phase (phase 4's measures).",
    ]),
    ("Phase 2: pitch view and playback", "Built (17 Nov)", [
        "Playback, a section of the match report (built 17 Nov; its own page until your first look): pick a "
        "half, or type a match time. "
        "Broadcast replays and camera cuts (a quarter of the frames have no tracking) are named on the pitch, not "
        "left blank.",
        "Plays on through the whole half from any moment: frames arrive in 30 s chunks, the next one already loaded, "
        "so a match is never sent to the browser at once.",
        "Built 17 Nov: 'Play this moment' when you click an event on a report chart (shots, goals, threatening "
        "passes, entries, carries, runs, engagements) in the match, player and team reports. It opens Playback a "
        "lead-in before the action, stops where it ends and draws its arrow; Back returns to the chart.",
        "Built 17 Nov, to try: an event finder under the pitch. Every event in the match (about 2,400) by type, "
        "team, player and half; pick a row to play it like 'Play this moment'. With any filter set the list is a "
        "playlist: accent dots on the strip, and previous/next or [ ] step through it alone ('all of his runs in "
        "behind').",
        "Built 17 Nov, to try: 'His moments in this match' in the match report's player focus. His shots, entries, "
        "runs in behind, line-breaking passes and regains in time order (the best 12 by default, or all); pick a row "
        "for 'Play this moment'. 'All in Playback' opens Playback on his first one with the finder set to him, so "
        "⏮ ⏭ step through his moments.",
        "Pitch in a card, like the reports: shirt numbers in the dots, team colours as in the match report, "
        "estimated players hollow and fading, ball, camera view, event arrow; hover with name, role and time unseen.",
        "Play at real speed with a 0.1x-10x slider, scrub, pause; click a player for his report or focus; takeaways "
        "under the pitch (back line height vs usual, defenders goal-side).",
        "Getting around the match: a strip of the whole match, both halves (possession, no-tracking stretches, markers for goals, "
        "shots, line-breaking passes, runs in behind, regains); jump to 5, 10 or 30 s before any of them and stop on "
        "the event; previous and next event; skip 10 s, 5 s or 30 s by key, or a frame at a time; skip broadcast "
        "replays; go to a match time; replay.",
        "The URL holds the moment, so the back button and bookmarks work.",
    ]),
    ("Phase 3: overlays and ghosts", "Built (18 Nov)", [
        "Built 17 Nov, to try (round A): a Layers row in the player. Trails (2, 3 or 5 s), velocity arrows, block "
        "outline, formation lines (this match's shape, as the Formations section reads it), back line (four deepest "
        "or back-line roles, labelled in metres from halfway), earlier positions (1-3 s), an uncertainty ring round "
        "estimated players (an assumption, says so), a scoreboard, the camera view; 'Seen only' hides estimated "
        "players and a team with anyone hidden says 'incomplete' instead of drawing a false shape. A line under the "
        "player says what each layer shows; with the back line or block on, the takeaways give the drawn numbers.",
        "After your first look (18 Nov): a player alone in his line gets a short bar; formation lines, the back line, "
        "the takeaways and the hover role are re-read after each substitution when the new eleven plays another "
        "shape; the match report's Formations lists the shape after each change.",
        "Built 18 Nov, to try (round B): a 'Space control' layer, drawn under everything, in team colours blending "
        "through a pale neutral where it's even. Smooth (the default, after your look: each player's own patch like a "
        "Voronoi, softer and paler the further from everyone), influence (rounded zones: Fernández & Bornn's model as "
        "databallpy has it) or Voronoi; smooth and Voronoi optionally 0.5 s ahead. Settings: the even colour (white or "
        "black), smoothing (smooth mode) and how wide a band around 50% counts as even. With it on, the takeaways give each "
        "team's share of the pitch and of the half it attacks; 'Seen only' says 'incomplete' instead of drawing.",
        "Built 18 Nov, to try (round C, first part): 'Facing' (a half-ring on each dot: bright where body pose "
        "measured it, on 2 matches; faint where estimated from his run or the ball, a rule that misses by a median "
        "22°), 'Vision' (the clicked player's field of view, else the one nearest the ball: Wide Open Gazes' model, "
        "wider where his facing is a guess; ±60° or ±90°), and, when you click a player on the 2 pose matches, his "
        "body pose in a panel right of the pitch that moves with playback; drag it to turn it. After your first "
        "look: vision drawn exactly, Playback opens with goals and the camera view only.",
        "Built 18 Nov (round C, second part): each team's phase of play on the scoreboard, a vertical pitch, and a "
        "camera that zooms in and follows the ball or the clicked player. After your look: Overview first, the "
        "scoreboard on, a clicked player keeps his box until you click him again, layers in groups. The typical-shape "
        "ghost was built and taken out for now (it mostly showed the league's spots, not the team's).",
        "Tick any of: trails, formation lines (the same lines as the Formations pitches), back line (two "
        "definitions), block outline, velocity arrows, facing, vision cones, camera footprint, Voronoi or smooth "
        "space control, scoreboard; camera follow; vertical pitch. Skeleton panel for the 2 body pose matches.",
        "Ghosts: the same players 1-3 s earlier. The team's typical shape for each phase was built and parked "
        "(18 Nov): it rarely repeated from match to match, so it mostly showed the league's.",
    ]),
    ("Phase 4: match timeline, team page gaps, saved moments", "Built (18 Nov), to try", [
        "Match report Timeline: each team's back line (back-line roles, re-read after substitutions, or the four "
        "deepest) and block width through the match, twice a second, in bins of 30 s, 1, 2 or 5 min, without the ball "
        "(a defending phase) or over all play. Gaps where a bin had under 10 s of play, hollow points where positions "
        "were mostly estimated; goals, substitutions and who had the ball marked. Click a point to play from it. "
        "The numbers are exactly what Playback's layers draw at those frames.",
        "Team report: the Formations strip's back line by the shape's back-line roles or the four deepest; where "
        "opponents' entries into the final third arrived, by lane, with 90% ranges and a league rank.",
        "Saved moments: ☆ (or S) under the pitch saves the frame with its layers, options and clicked player. Stars on "
        "the strip, a list under the player and on Home with notes, Open (exactly as saved) and Delete; the URL "
        "bookmarks it; export the notes to CSV.",
        "After your first look (18 Nov): section bars wrap instead of scrolling; the Timeline's legend explains the "
        "shading (who had the ball), the dotted lines (substitutions) and a dashed link across each gap; goals sit on "
        "the scoring team's colour with the score; no overlapping minute labels. First visits to a match are faster "
        "(Timeline under half a second, Playback about 1-2 s): per-match tables are kept on disk and `pitchside cache "
        "build` prepares them.",
        "Already built in the reports: formations and shape per phase, back line and length vs the league, time "
        "without the ball by phase.",
    ]),
    ("Phase 4b: clip export", "Planned", [
        "MP4 (default) or GIF of any moment with the ticked layers, in the app's look, titled with what's shown "
        "and the source.",
    ]),
    ("Phase 5: finish", "Planned", [
        "README screenshots, adapter guide, toolkit rows, portfolio tags; notes on the next data source "
        "(kloppy or fast-forward).",
    ]),
]

st.caption("Phases 2-5 were rewritten on 17 Nov to follow what the reports settled (look, clicks, bookmarks, "
           "takeaways, noise checks): PLAN.md, 'House protocol'. Each phase ends with Ben trying it and a feedback "
           "round.")

for title, status, items in PHASES:
    colour = "green" if status.startswith("Built") else {"Next": "orange"}.get(status, "gray")
    st.markdown(f"#### {title}  :{colour}-badge[{status}]")
    for it in items:
        st.markdown(f"- {it}")

st.markdown("#### What to check now")
st.markdown("""
- **Table:** does every table you expect open; are completeness and the by-group view useful; do filters behave.
- **Explore:** try a few column pairs and switch between the charts offered; is anything you'd want missing?
- **SQL:** try a query of your own (examples on the page).
- **Match report:** open a few matches you know; do the numbers and panels make sense; what's missing or unclear?
- **Player and team reports:** pick players and teams you know; compare a few; click players and matches in the
  charts and come back. Are the pre-chosen plots per section the right ones? Are the role weights
  (football/stats.py ROLES) roughly right? Does the formation view of the team shape read well?
- **Positions and formations:** a player you know in the Position section; a team's Formations by phase.
- **Playback (match report):** play a half at a few speeds; click markers on the strip and use previous/next; try the keys (click
  the pitch first); hover and click players; pause and check the takeaways; bookmark a moment and reopen it. Is the
  look right before "Play this moment" goes into every report? The event finder under the pitch: filter to one
  player's runs in behind and step through them with ⏭; pick rows from the table. In player focus, "His moments
  in this match": play a row, then "All in Playback" and step through them with ⏭.
- Anything slow, confusing or missing: say so before phase 2. Phase 2 copies the reports' look and clicks, so
  anything you'd change there is cheaper to change now.
""")

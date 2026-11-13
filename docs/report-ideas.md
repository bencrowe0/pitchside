# Report ideas: what to add when a project has more data

The match, player and team reports (13 Nov 2026) are built for the Analytics Cup data: SkillCorner A-League 2024/25,
20 matches, 13 teams with 1-7 matches each, most players under 180 minutes, no xG. Some things worth having need
more than that. This file keeps them, with what each needs, so a later project with more data can pick them up.

Sources: Ben's reference image (Ben Griffis' player report, sent 13 Nov), a survey of Ben's own charts across his
projects (13 Nov), and the toolkit's "Don't rebuild these" table.

## Built now, and why it looks the way it does

- **Uncertainty on every per-90 value** (Ben asked for a warning mark or confidence intervals, 13 Nov):
  - counts get an exact Poisson interval, shares a Wilson interval, and distance and xThreat the spread across
    matches. All are 90% intervals;
  - the interval is mapped onto the comparison group to give a percentile range;
  - **noisy** = the range is wider than 50 points, or the player is under the minutes threshold.
  
  The pizza hatches noisy slices and adds "!". The bars show the range as a line, with a hollow dot and ⚠. Team
  ranks get ⚠ when the 90% interval includes the league median. At this sample size most values are noisy, and that
  is the honest picture.
- **Role scores**: a weighted mean of percentiles. The weights are a first draft (`stats.ROLES`), not fitted or
  agreed.
- **Similar players**: cosine similarity on z-scored per-90 values within the comparison group.

## Needs more data

| Idea (from) | What it shows | Needs | Notes |
|---|---|---|---|
| League "next move" chart (Griffis) | Leagues by level difference (pi-ratings, Constantinou 2019) vs style distance | Many leagues, team ratings, league style profiles | A project on football.duckdb could build league style vectors from event data |
| Similar players one step up / same level (Griffis) | Similar players in stronger or equal leagues | Several leagues, a league-strength adjustment | League-strength adjustment is a gap with no library (toolkit) |
| Player history by season (Griffis) | Role scores per season with minutes, level of league | Multiple seasons | Here it's match by match instead, and per-match per-90 values swing a lot |
| Age, foot, height, contract, nationality (Griffis header) | Context for recruitment | A player-bio source (licence checked) | Not in SkillCorner open data |
| xG, npxG, npxG/shot, goal conversion, shot assists, xA (Griffis) | Finishing and chance quality | An xG model or event data with xG | Shots here are unweighted. SkillCorner's `xshot` is only on engagements. An own xG model on tracking (shooter's space, keeper position) would be a project of its own |
| Aerial duels and win %, tackles, possession-adjusted interceptions (Griffis) | Duels and defending | Event data with duels and tackles | SkillCorner engagements cover pressure, not duel outcomes |
| Set-piece duties (Griffis) | Who takes corners and free kicks | Set-piece tagging | wa-setpieces (toolkit) for event data |
| Metric-group balance with a large group (Griffis) | Avg and range per group | 40+ players per role with 900+ minutes | Built, but "Uneven" means little with intervals this wide |
| Role ranks within a league (Griffis "#1/28") | Rank among role peers | A big enough group | Built; ranks among 10-27 players are fragile |
| Next matches (Griffis header) | Fixtures | A fixtures feed | Not relevant to a closed dataset |

## From Ben's own projects (survey, 13 Nov)

Built into the reports:
- the progression heatmap with pass and carry arrows (`2024-07_progression-heatmaps`), on the player panels;
- the flow field (`2024-06_statsbomb-villa-leicester-15-16`), on the team page;
- the xT-from-passes bar chart (Villa-City), as "Threat leaders" on the match report;
- the xG flow chart, redone as xThreat flow;
- the beeswarm (`2024-09_beeswarm-prog-passes`) and the quadrant scatter and percentile bars (Villa 22-23 visuals),
  on the player page.

Not built yet:
- **Pass flow between zones and k-means pass clusters** (Villa-City): "how they built up", split by phase of play.
  Fits the match and team pages.
- **Waffle of pass end zones** (Villa-City): a small match-page extra.
- **Voronoi on a frame** (Villa-City): waits for phase 2/3, the pitch view.
- **Grouped bars of pass length and completion per player** (Villa 22-23): team squad view.
- **Stacked area of touches by third over time** (Villa 22-23): needs seasons.
- **Pass sonar** (notes' chart catalogue to-do): player page, with pass angles from events.
- **Radar in Python** (Ben's radars are R `fmsb`): the pizza covers it for now.

## Thresholds to revisit with more data

- Minutes threshold (default 180, adjustable on the page): 540-900 is usual with a full season.
- Noisy range (50 percentile points): with bigger samples a tighter cut (30) would be fairer.
- Pizza metric set (18, `player_fig.PIZZA_KEYS`): one set for all roles. Role-specific sets are the usual design once
  role groups are large enough.

---
title: pitchside, a football tracking and event data viewer
date: 2026-11
status: in progress
skills: [python, sql, databases, etl, data-visualisation]
football: [tracking-data, event-data, match-analysis, team-analysis, player-profiling, passing-analysis, xt, pitch-control]
tools: [streamlit, plotly, duckdb, pandas, pyarrow, scipy, mplsoccer, matplotlib, javascript, pytest]
repo: https://github.com/bencrowe0/pitchside
---

# pitchside: portfolio summary

This file feeds the skills matrix in the `football-analytics` repo (`tools/skills_matrix.py` reads the tags above).
This repo lives in `football-analytics/projects/`, but football-analytics doesn't track it. The write-up is
`README.md`; the plan is `PLAN.md`.

A local Streamlit app for exploring football tracking and event data: a generic table layer over any parquet folder
or DuckDB file, a standard tracking model that provider adapters convert into (SkillCorner first, checked by an
adapter contract), a frame-sorted on-disk cache, table/explore/SQL pages with linked filters and pitch charts.
Match, player and team reports (interactive pitch charts with click-through, takeaways against the league,
positions and formations read from tracking), and playback in the match report: a custom canvas component fed in
30 s chunks, with a strip of the whole match, "Play this moment" from any report chart, an event finder whose
filtered list becomes a playlist, and each player's key moments in a match as his own playlist. Layers on the
playback pitch (Nov 2026): trails, velocity, block outline, formation lines re-read after substitutions, back line,
space control (Voronoi, a smooth nearest-distance surface, Fernández & Bornn's influence model), facing from body pose
or a calibrated estimate, vision cones (Wide Open Gazes' field of view), and the clicked player's body pose moving
beside the pitch, a scoreboard with each team's phase of play, a vertical pitch and a camera that zooms in and follows
the ball or a clicked player; every measure computed in Python and JavaScript and tested to agree. A match timeline
(Nov 2026) follows each team's back line and block width twice a second through the match, equal to what the playback
layers draw at every sampled frame, with honest gaps, goals and substitutions marked and any minute playable; the team
report shows where opponents got into the final third; moments can be saved with their whole view and reopened. Clip
export is planned (PLAN.md); a typical-shape ghost was built and parked (it mostly showed the league's role spots).

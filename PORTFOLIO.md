---
title: pitchside, a football tracking and event data viewer
date: 2026-11
status: in progress
skills: [python, sql, databases, etl, data-visualisation]
football: [tracking-data, event-data]
tools: [streamlit, plotly, duckdb, pandas, pyarrow, pytest]
repo: https://github.com/bencrowe0/pitchside
---

# pitchside: portfolio summary

This file feeds the skills matrix in the `football-analytics` repo (`tools/skills_matrix.py` reads the tags above).
This repo lives in `football-analytics/projects/`, but football-analytics doesn't track it. The write-up is
`README.md`; the plan is `PLAN.md`.

A local Streamlit app for exploring football tracking and event data: a generic table layer over any parquet folder
or DuckDB file, a standard tracking model that provider adapters convert into (SkillCorner first, checked by an
adapter contract), a frame-sorted on-disk cache, table/explore/SQL pages with linked filters and pitch charts.
Playback with overlays, team measures, a match report and clip export are planned (PLAN.md).

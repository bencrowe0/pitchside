"""Explore page: pick 1-3 columns; the chart follows their kinds. Third column (or 'colour by') colours the chart."""
from __future__ import annotations

import streamlit as st

from pitchside.app import charts, sidebar, state
from pitchside.app.colfilters import column_filters
from pitchside.app.widgets import init, pick_many
from pitchside.core.db import quote
from pitchside.core.filters import build_where

name, side_filters = sidebar.current()
src = state.source(name)

st.title("Explore")
init("ex_view", "events" if "events" in src.views() else src.views()[0], src.views())
view = st.selectbox("Table", src.views(), key="ex_view")
cols = state.query(name, f"DESCRIBE SELECT * FROM {quote(view)}")[["column_name", "column_type"]]
kinds = {c: ("category" if state.is_id(c, t) else charts.kind_of(t)) for c, t in zip(cols.column_name, cols.column_type)}
usable = [c for c in cols.column_name if kinds[c] != "other"]
prof = state.profile(name, view, build_where([], set(cols.column_name))).set_index("column")
low_card = [c for c in usable if charts.is_cat(kinds[c]) and (prof.at[c, "distinct_approx"] or 0) <= 30]
low_card += [c for c in ("team_id", "period") if c in usable and c not in low_card]
low_card = list(dict.fromkeys(low_card))
types = dict(zip(cols.column_name, cols.column_type))
fkinds = {c: ("id" if state.is_id(c, tp) else charts.kind_of(tp)) for c, tp in types.items()}
page_filters = column_filters(name, view, types, fkinds, prof, key="ef", side_filters=side_filters)

c1, c2, c3 = st.columns([4, 2, 2])
with c1:
    picked = pick_many("Columns (1-3)", usable, key=f"ex_cols_{name}_{view}", max_n=3,
                       format_func=lambda c: f"{c}  ·  {kinds[c]}")
colour = c2.selectbox("Colour by", ["(none)"] + low_card, key=f"ex_colour_{view}")
colour = None if colour == "(none)" else colour
init("ex_sample", 100_000)
sample_n = c3.select_slider("Sample (point charts)", [10_000, 50_000, 100_000, 250_000, 500_000],
                            key="ex_sample")
if not picked:
    st.info("Pick one to three columns, then choose a chart from those that suit them. A third column colours the "
            "chart. This page charts columns; pitch views (playback, Voronoi, overlays) come in phases 2 and 3: "
            "see the Roadmap page.")
    st.stop()

if len(picked) == 3 and colour is None:
    colour = picked[2]
x = picked[0]
y = picked[1] if len(picked) > 1 else None
pk = [kinds[c] for c in picked[:2]]

# ---- pitch coordinates ------------------------------------------------------------------------------------------
X_COORDS = {"x", "x_s", "start_x", "end_x", "ball_x"}
Y_COORDS = {"y", "y_s", "start_y", "end_y", "ball_y"}
TEAM_RELATIVE = {"x", "y", "x_s", "y_s", "vx", "vy", "start_x", "start_y", "end_x", "end_y"}
on_pitch = y is not None and x in X_COORDS and y in Y_COORDS
can_flip = ({"team_id", "period", "match_id"} <= set(types) and "matches" in src.views()
            and any(c in TEAM_RELATIVE for c in picked))
flip = False
if can_flip:
    init("ex_flip", True)
    flip = st.toggle("Same attacking direction: every team attacks left to right", key="ex_flip",
                     help="Teams swap ends at half time, so raw coordinates mix both directions. On: each row's x, y "
                          "(and velocity) are turned round for the team attacking right to left in that half.")
rel = quote(view)
if flip:
    flipped = [c for c in types if c in TEAM_RELATIVE]
    inner = (f"SELECT v0.*, CASE WHEN (v0.team_id = m.home_team_id) = ((CASE v0.period WHEN 1 THEN m.home_side_1 "
             f"ELSE m.home_side_2 END) = 'left_to_right') THEN 1 ELSE -1 END AS __f "
             f"FROM {quote(view)} v0 JOIN matches m ON m.match_id = v0.match_id")
    rel = (f"(SELECT * EXCLUDE (__f) REPLACE ({', '.join(f'{quote(c)} * __f AS {quote(c)}' for c in flipped)}) "
           f"FROM ({inner})) AS t")

chart = st.radio("Chart", charts.options(pk, on_pitch), horizontal=True,
                 key=f"ex_chart_{charts.pattern(pk)}{'_pitch' if on_pitch else ''}")
cat = num = None
if charts.pattern(pk) == "cat,num":
    cat, num = (x, y) if charts.is_cat(kinds[x]) else (y, x)
where = build_where(side_filters + page_filters, set(cols.column_name))
needed = [c for c in dict.fromkeys([x, y, colour]) if c]
notnull = " AND ".join(f"{quote(c)} IS NOT NULL" for c in needed if c != colour)
w_sql = where.sql() + (" AND " if where.clauses else "WHERE ") + notnull
n_total = int(state.query(name, f"SELECT count(*) n FROM {rel} {w_sql}", where.params).n.iloc[0])
if n_total == 0:
    st.warning("No rows with values in those columns under the current filters.")
    st.stop()

pitch = (105.0, 68.0)
if on_pitch and "matches" in src.views():
    mcols = set(state.query(name, "DESCRIBE SELECT * FROM matches").column_name)
    mw = build_where(side_filters + page_filters, mcols)
    dims = state.query(name, f"SELECT median(pitch_length) l, median(pitch_width) w FROM matches {mw.sql()}", mw.params)
    if len(dims) and dims.l.iloc[0] == dims.l.iloc[0]:
        pitch = (float(dims.l.iloc[0]), float(dims.w.iloc[0]))

sel = ", ".join(quote(c) for c in needed)


def as_label(series, c):
    """Ids -> names; categories -> plain text with '(none)' for missing, so charts never see NaN groups."""
    lab = state.labels(name, c)
    return [("(none)" if v is None or v != v else str(lab.get(v, v))) for v in series]


def labelled(df):
    for c in df.columns:
        if c not in kinds or (c in (x, y) and kinds[c] == "numeric"):
            continue
        if c == colour or charts.is_cat(kinds[c]):
            df = df.assign(**{c: as_label(df[c], c)})
    return df


colour_arg = colour if colour not in (x, y) else None
if chart in ("Bar of mean", "Bar of median"):
    fn = "avg" if chart == "Bar of mean" else "median"
    keys = ", ".join(quote(c) for c in dict.fromkeys([cat, colour]) if c)
    df = labelled(state.query(name, f"SELECT {keys}, {fn}({quote(num)}) AS value, count(*) rows FROM {rel} "
                                    f"{w_sql} GROUP BY ALL ORDER BY rows DESC LIMIT 400", where.params))
    sub = f"All {n_total:,} rows with values (top categories shown)"
    title = f"{'Mean' if fn == 'avg' else 'Median'} {num} by {cat}"
elif chart in charts.AGGREGATED:
    group = ", ".join(quote(c) for c in needed)
    df = labelled(state.query(name, f"SELECT {group}, count(*) rows FROM {rel} {w_sql} GROUP BY ALL "
                                    f"ORDER BY rows DESC LIMIT 400", where.params))
    sub = f"All {n_total:,} rows with values (top categories shown)"
    title = f"Rows by {x}" + (f" and {y}" if y else "") + (f", coloured by {colour}" if colour_arg else "")
else:
    df = labelled(state.query(name, f"SELECT * FROM (SELECT {sel} FROM {rel} {w_sql}) "
                                    f"USING SAMPLE reservoir({int(sample_n)} ROWS) REPEATABLE (42)", where.params))
    sampled = len(df) < n_total
    sub = (f"Random sample of {len(df):,} of {n_total:,} rows (seed 42)" if sampled else f"All {n_total:,} rows")
    if cat:
        top = df[cat].value_counts().head(20).index
        df = df[df[cat].isin(top)]
        sub += "; top 20 categories"
        title = f"{num} by {cat}"
    elif y:
        title = f"{y} against {x}" if not on_pitch else f"Where: {x}, {y}"
        if chart in ("Scatter", "Pitch scatter") and len(df) > charts.SCATTER_CAP:
            sub += f"; {charts.SCATTER_CAP:,} points drawn"
    else:
        title = f"Distribution of {x}"
if flip:
    sub += "; each team attacking left to right"
if on_pitch:
    sub += f"; pitch {pitch[0]:g} x {pitch[1]:g} m"

fig = charts.make(chart, df, x, y, colour_arg, cat, num, pitch=pitch)
st.plotly_chart(charts.style(fig, title, sub, f"Source: {src.label}, table {view}. {sidebar.filters_note(where)}"),
                width="stretch")

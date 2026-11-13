"""Explore page: pick 1-3 columns; the chart follows their kinds. Third column (or 'colour by') colours the chart."""
from __future__ import annotations

import streamlit as st

from pitchside.app import charts, sidebar, state
from pitchside.core.db import quote
from pitchside.core.filters import build_where

name, side_filters = sidebar.current()
src = state.source(name)

st.title("Explore")
view = st.selectbox("Table", src.views(), index=src.views().index("events") if "events" in src.views() else 0,
                    key="ex_view")
cols = state.query(name, f"DESCRIBE SELECT * FROM {quote(view)}")[["column_name", "column_type"]]
kinds = {c: charts.kind_of(t) for c, t in zip(cols.column_name, cols.column_type)}
usable = [c for c in cols.column_name if kinds[c] != "other"]
prof = state.profile(name, view, build_where([], set(cols.column_name))).set_index("column")
low_card = [c for c in usable if charts.is_cat(kinds[c]) and (prof.at[c, "distinct_approx"] or 0) <= 30]
low_card += [c for c in ("team_id", "period") if c in usable and c not in low_card]

c1, c2, c3 = st.columns([4, 2, 2])
picked = c1.multiselect("Columns (1-3)", usable, max_selections=3, key=f"ex_cols_{view}")
colour = c2.selectbox("Colour by", [None] + low_card, key=f"ex_colour_{view}")
sample_n = c3.select_slider("Sample (point charts)", [10_000, 50_000, 100_000, 250_000, 500_000], 100_000,
                            key="ex_sample")
if not picked:
    st.info("Pick one to three columns. One numeric column gives a histogram, one category a bar chart, two numerics "
            "a scatter (or density), a category and a numeric a box plot, two categories a heatmap of counts.")
    st.stop()

if len(picked) == 3 and colour is None:
    colour = picked[2]
x = picked[0]
y = picked[1] if len(picked) > 1 else None
chart = charts.choose([kinds[c] for c in picked])
where = build_where(side_filters, set(cols.column_name))
needed = [c for c in dict.fromkeys([x, y, colour]) if c]
notnull = " AND ".join(f"{quote(c)} IS NOT NULL" for c in needed if c != colour)
w_sql = where.sql() + (" AND " if where.clauses else "WHERE ") + notnull
n_total = int(state.query(name, f"SELECT count(*) n FROM {quote(view)} {w_sql}", where.params).n.iloc[0])
if n_total == 0:
    st.warning("No rows with values in those columns under the current filters.")
    st.stop()

sel = ", ".join(quote(c) for c in needed)
team_names = None
if "team_id" in needed and "teams" in src.views():
    team_names = dict(state.query(name, "SELECT team_id, short_name FROM teams").values)


def labelled(df):
    if team_names is not None and "team_id" in df:
        df = df.assign(team_id=df.team_id.map(team_names).fillna(df.team_id.astype(str)))
    if colour and colour in df and df[colour].dtype != object:
        df = df.assign(**{colour: df[colour].astype(str)})
    return df


if chart in ("bar", "heatmap"):
    group = ", ".join(quote(c) for c in needed)
    df = labelled(state.query(name, f"SELECT {group}, count(*) rows FROM {quote(view)} {w_sql} GROUP BY ALL "
                                    f"ORDER BY rows DESC LIMIT 400", where.params))
    sub = f"All {n_total:,} rows with values (top categories shown)"
    if chart == "bar":
        fig = charts.bar(df, x, colour if colour != x else None)
        title = f"Rows by {x}" + (f" and {colour}" if colour and colour != x else "")
    else:
        fig = charts.heatmap(df, x, y, "rows")
        title = f"Rows by {x} and {y}"
else:
    df = labelled(state.query(name, f"SELECT * FROM (SELECT {sel} FROM {quote(view)} {w_sql}) "
                                    f"USING SAMPLE reservoir({int(sample_n)} ROWS) REPEATABLE (42)", where.params))
    sampled = len(df) < n_total
    sub = (f"Random sample of {len(df):,} of {n_total:,} rows (seed 42)" if sampled else f"All {n_total:,} rows")
    if chart == "histogram":
        fig, title = charts.histogram(df, x, colour), f"Distribution of {x}"
    elif chart == "scatter":
        fig, title = charts.scatter(df, x, y, colour), f"{y} against {x}"
        if len(df) > 20_000 and colour is None:
            sub += "; shown as density"
        elif len(df) > 20_000:
            sub += "; first 20,000 points drawn"
    else:
        cat, num = (x, y) if charts.is_cat(kinds[x]) else (y, x)
        top = df[cat].value_counts().head(20).index
        df = df[df[cat].isin(top)]
        fig, title = charts.box(df, cat, num, colour if colour not in (cat, num) else None), f"{num} by {cat}"
        sub += "; top 20 categories"

filters_note = f"{len(where.clauses)} filter(s) on" if where.clauses else "no filters"
st.plotly_chart(charts.style(fig, title, sub, f"Source: {src.label}, table {view}, {filters_note}."),
                width="stretch")

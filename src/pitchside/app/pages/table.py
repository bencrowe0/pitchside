"""Table page: size, rows, completeness (overall and by group), column filters, CSV export."""
from __future__ import annotations

import streamlit as st

from pitchside.app import sidebar, state
from pitchside.app.charts import kind_of
from pitchside.app.widgets import pick_many
from pitchside.core.db import quote
from pitchside.core.filters import Filter, build_where

name, side_filters = sidebar.current()
src = state.source(name)
db = state.db(name)


def compact(n: int) -> str:
    return f"{n / 1e6:.1f} M" if n >= 1e6 else f"{n:,}"


st.title("Table")
views = src.views()
view = st.selectbox("Table", views, index=views.index("events") if "events" in views else 0, key=f"table_view_{name}")
cols = state.query(name, f"DESCRIBE SELECT * FROM {quote(view)}")[["column_name", "column_type"]]
colnames = cols.column_name.tolist()
types = dict(zip(cols.column_name, cols.column_type))
kinds = {c: ("id" if state.is_id(c, t) else kind_of(t)) for c, t in types.items()}
prof_idx = state.profile(name, view, build_where([], set(colnames))).set_index("column")

# ---- column filters ------------------------------------------------------------------------------------------
page_filters: list[Filter] = []
with st.expander("Column filters", expanded=False):
    fcols = pick_many("Filter on", colnames, key=f"tf_cols_{name}_{view}",
                      format_func=lambda c: f"{c}  ·  {types[c].lower()}")
    for c in fcols:
        k = kinds[c]
        distinct = prof_idx.at[c, "distinct_approx"] if c in prof_idx.index else None
        few = distinct is not None and distinct == distinct and distinct <= 500
        if k == "id" or k == "boolean" or (k == "category" and few):
            vals = state.query(name, f"SELECT DISTINCT {quote(c)} v FROM {quote(view)} WHERE {quote(c)} IS NOT NULL "
                                     f"ORDER BY 1 LIMIT 2000").v.tolist()
            names = state.labels(name, c)
            pick = pick_many(c, vals, key=f"tf_{name}_{view}_{c}",
                             format_func=lambda v, n=names: f"{n[v]}  ·  {v}" if v in n else str(v))
            if pick:
                page_filters.append(Filter(c, "in", pick, label=f"{c} ({len(pick)})"))
        elif k == "numeric":
            lo, hi = float(prof_idx.at[c, "min"]), float(prof_idx.at[c, "max"])
            if lo == hi:
                st.caption(f"{c}: a single value ({lo:g})")
                continue
            a, b = st.columns([4, 1])
            rng = a.slider(c, lo, hi, (lo, hi), key=f"tf_{name}_{view}_{c}")
            keep = b.checkbox("keep missing", True, key=f"tf_{name}_{view}_{c}_null",
                              help="Rows with no value aren't outside the range, they're unknown")
            if rng != (lo, hi) or not keep:
                page_filters.append(Filter(c, "range", rng, keep_nulls=keep, label=f"{c} range"))
        else:
            text = st.text_input(f"{c} contains", key=f"tf_{name}_{view}_{c}")
            if text:
                page_filters.append(Filter(c, "contains", text, label=f"{c} contains '{text}'"))

where = build_where(side_filters + page_filters, set(colnames))
n_rows = int(state.query(name, f"SELECT count(*) n FROM {quote(view)} {where.sql()}", where.params).n.iloc[0])
size = state.files_size(name, view)
m1, m2, m3, m4 = st.columns(4)
m1.metric("Rows", compact(n_rows), help=f"{n_rows:,} rows after filters")
m2.metric("Columns", f"{len(colnames)}")
m3.metric("On disk", (f"{size / 1e6:,.0f} MB" if size >= 1e7 else f"{size / 1e3:,.0f} KB") if size else "n/a")
m4.metric("Filters on", f"{len(where.applied)}")
st.caption(f"Source: {src.label}. {sidebar.filters_note(where)}")

tab_rows, tab_comp, tab_group = st.tabs(["Rows", "Completeness", "Completeness by group"])

with tab_rows:
    c1, c2, c3, c4 = st.columns([3, 2, 1, 2])
    with c1:
        show = pick_many("Columns to show", colnames, key=f"tr_show_{name}_{view}", default=colnames[:20])
    order = c2.selectbox("Sort by", [None] + colnames, key=f"tr_order_{name}_{view}", label_visibility="collapsed",
                         format_func=lambda c: "Sort by: none" if c is None else f"Sort by: {c}")
    desc = c3.checkbox("Desc.", key=f"tr_desc_{name}_{view}")
    limit = c4.selectbox("Rows", [100, 1_000, 10_000, 50_000], index=1, key=f"tr_limit_{name}_{view}",
                         label_visibility="collapsed", format_func=lambda n: f"Show {n:,} rows")
    names_on = st.toggle("Add names next to ids", True, key=f"tr_names_{name}",
                         help="Match label, team and player names beside their id columns (display only)")
    shown_cols = show or colnames
    sel = ", ".join(quote(c) for c in shown_cols)
    order_sql = f"ORDER BY {quote(order)} {'DESC' if desc else 'ASC'} NULLS LAST" if order else ""
    rows = state.query(name, f"SELECT {sel} FROM {quote(view)} {where.sql()} {order_sql} LIMIT {int(limit)}",
                       where.params)
    if names_on:
        for c in [c for c in shown_cols if kinds[c] == "id"]:
            lab = state.labels(name, c)
            if lab:
                pos = rows.columns.get_loc(c) + 1
                rows.insert(pos, f"{c} ·name", rows[c].map(lab))
    st.dataframe(rows, width="stretch", hide_index=True, height=520)
    st.caption(f"Showing {len(rows):,} of {n_rows:,} rows.")

    @st.fragment
    def export():
        cap = 1_000_000
        if st.button(f"Prepare CSV of the filtered rows (up to {cap:,})", key=f"csv_{name}_{view}"):
            out = db.df(f"SELECT {sel} FROM {quote(view)} {where.sql()} {order_sql} LIMIT {cap}", where.params)
            st.download_button(f"Download {len(out):,} rows", out.to_csv(index=False).encode("utf-8"),
                               file_name=f"{name}_{view}.csv", mime="text/csv", key=f"dl_{name}_{view}")
    export()

with tab_comp:
    prof = state.profile(name, view, where)
    st.dataframe(
        prof, width="stretch", hide_index=True, height=560,
        column_config={"filled_pct": st.column_config.ProgressColumn("Filled", format="%.1f%%", min_value=0,
                                                                     max_value=100),
                       "distinct_approx": st.column_config.NumberColumn("Distinct (approx.)", format="localized"),
                       "rows": st.column_config.NumberColumn("Rows", format="localized", width="medium")})
    st.caption("Filled = share of rows with a value. Columns that apply only to some rows (e.g. one event type) are "
               "missing by design: see 'Completeness by group'.")

with tab_group:
    def few_values(c):
        d = prof_idx.at[c, "distinct_approx"] if c in prof_idx.index else None
        return d is not None and d == d and d <= 40

    candidates = [c for c in colnames if kinds[c] in ("category", "boolean", "id") and few_values(c)]
    default = next((c for c in ("type", "event_type", "phase_out_of_possession", "period") if c in candidates),
                   candidates[0] if candidates else None)
    if not default:
        st.info("No column with few enough distinct values to group by.")
    else:
        group = st.selectbox("Group by", candidates, index=candidates.index(default), key=f"tg_{name}_{view}")
        table = state.completeness_by(name, view, group, where)
        lab = state.labels(name, group)
        if lab:
            table.columns = [f"{lab.get(int(g), g) if str(g).lstrip('-').isdigit() else g}" for g in table.columns]
        rows_line = table.loc["(rows)"]
        body = table.drop(index="(rows)")
        st.caption("Rows per group: " + ", ".join(f"{g} {int(n):,}" for g, n in rows_line.items()))
        if st.checkbox("Hide columns filled in every group", True, key=f"tg_hide_{name}_{view}"):
            body = body[(body < 100).any(axis=1)]
        st.dataframe(body, width="stretch", height=560,
                     column_config={str(g): st.column_config.ProgressColumn(str(g), format="%.0f%%", min_value=0,
                                                                            max_value=100) for g in body.columns})

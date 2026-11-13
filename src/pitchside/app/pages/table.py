"""Table page: size, completeness (overall and by group), column filters, rows, CSV export."""
from __future__ import annotations

import streamlit as st

from pitchside.app import sidebar, state
from pitchside.app.charts import kind_of
from pitchside.core.db import quote
from pitchside.core.filters import Filter, build_where

name, side_filters = sidebar.current()


def compact(n: int) -> str:
    return f"{n / 1e6:.1f} M" if n >= 1e6 else f"{n:,}"

src = state.source(name)
db = state.db(name)

st.title("Table")
view = st.selectbox("Table", src.views(), key="table_view")
cols = state.query(name, f"DESCRIBE SELECT * FROM {quote(view)}")[["column_name", "column_type"]]
colnames = cols.column_name.tolist()
kinds = {c: kind_of(t) for c, t in zip(cols.column_name, cols.column_type)}

# ---- column filters ------------------------------------------------------------------------------------------
base_where = build_where(side_filters, set(colnames))
prof_all = state.profile(name, view, build_where([], set(colnames)))
prof_idx = prof_all.set_index("column")
page_filters: list[Filter] = []
with st.expander("Column filters", expanded=False):
    fcols = st.multiselect("Filter on", colnames, key=f"tf_cols_{view}")
    for c in fcols:
        k = kinds[c]
        if k == "numeric":
            lo, hi = float(prof_idx.at[c, "min"]), float(prof_idx.at[c, "max"])
            if lo == hi:
                st.caption(f"{c}: a single value ({lo:g})")
                continue
            a, b = st.columns([4, 1])
            rng = a.slider(c, lo, hi, (lo, hi), key=f"tf_{view}_{c}")
            keep = b.checkbox("keep missing", True, key=f"tf_{view}_{c}_null",
                              help="Rows with no value aren't outside the range, they're unknown")
            if rng != (lo, hi) or not keep:
                page_filters.append(Filter(c, "range", rng, keep_nulls=keep))
        elif k == "boolean" or (k == "category" and (prof_idx.at[c, "distinct_approx"] or 0) <= 200):
            vals = state.query(name, f"SELECT DISTINCT {quote(c)} v FROM {quote(view)} WHERE {quote(c)} IS NOT NULL "
                                     f"ORDER BY 1 LIMIT 500").v.tolist()
            pick = st.multiselect(c, vals, key=f"tf_{view}_{c}")
            if pick:
                page_filters.append(Filter(c, "in", pick))
        else:
            text = st.text_input(f"{c} contains", key=f"tf_{view}_{c}")
            if text:
                page_filters.append(Filter(c, "contains", text))

where = build_where(side_filters + page_filters, set(colnames))
n_rows = int(state.query(name, f"SELECT count(*) n FROM {quote(view)} {where.sql()}", where.params).n.iloc[0])
size = state.files_size(name, view)
m1, m2, m3, m4 = st.columns(4)
m1.metric("Rows (filtered)", compact(n_rows), help=f"{n_rows:,}")
m2.metric("Columns", f"{len(colnames)}")
m3.metric("On disk", (f"{size / 1e6:,.0f} MB" if size >= 1e7 else f"{size / 1e3:,.0f} KB") if size else "n/a")
m4.metric("Filters on", f"{len(where.clauses)}")
st.caption(f"Source: {src.label}. Filters from the sidebar apply where the table has the column.")

tab_rows, tab_comp, tab_group = st.tabs(["Rows", "Completeness", "Completeness by group"])

with tab_rows:
    c1, c2, c3 = st.columns([5, 2, 1])
    show = c1.multiselect("Columns to show", colnames, default=colnames[:20], key=f"tr_show_{view}")
    order = c2.selectbox("Sort by", [None] + colnames, key=f"tr_order_{view}")
    desc = c3.checkbox("Descending", key=f"tr_desc_{view}")
    limit = st.select_slider("Rows to show", [100, 1_000, 10_000, 50_000], 1_000, key=f"tr_limit_{view}")
    sel = ", ".join(quote(c) for c in (show or colnames))
    order_sql = f"ORDER BY {quote(order)} {'DESC' if desc else 'ASC'} NULLS LAST" if order else ""
    rows = state.query(name, f"SELECT {sel} FROM {quote(view)} {where.sql()} {order_sql} LIMIT {int(limit)}",
                       where.params)
    st.dataframe(rows, width="stretch", hide_index=True, height=480)
    st.caption(f"Showing {len(rows):,} of {n_rows:,} rows.")

    @st.fragment
    def export():
        cap = 1_000_000
        if st.button(f"Prepare CSV of the filtered rows (up to {cap:,})", key=f"csv_{view}"):
            out = db.df(f"SELECT {sel} FROM {quote(view)} {where.sql()} {order_sql} LIMIT {cap}", where.params)
            st.download_button(f"Download {len(out):,} rows", out.to_csv(index=False).encode("utf-8"),
                               file_name=f"{name}_{view}.csv", mime="text/csv", key=f"dl_{view}")
    export()

with tab_comp:
    prof = state.profile(name, view, where)
    st.dataframe(
        prof, width="stretch", hide_index=True, height=520,
        column_config={"filled_pct": st.column_config.ProgressColumn("Filled", format="%.1f%%", min_value=0,
                                                                     max_value=100),
                       "distinct_approx": st.column_config.NumberColumn("Distinct (approx.)", format="localized"),
                       "rows": st.column_config.NumberColumn("Rows", format="localized", width="medium")})
    st.caption("Filled = share of rows with a value. Columns that apply only to some rows (e.g. one event type) are "
               "missing by design: see 'Completeness by group'.")

with tab_group:
    candidates = [c for c in colnames if kinds[c] in ("category", "boolean")
                  and (prof_idx.at[c, "distinct_approx"] or 0) <= 40]
    default = next((c for c in ("type", "event_type", "phase_out_of_possession", "period") if c in candidates),
                   candidates[0] if candidates else None)
    if not default:
        st.info("No column with few enough distinct values to group by.")
    else:
        group = st.selectbox("Group by", candidates, index=candidates.index(default), key=f"tg_{view}")
        table = state.completeness_by(name, view, group, where)
        rows_line = table.loc[["(rows)"]]
        body = table.drop(index="(rows)")
        st.caption("Rows per group: " + ", ".join(f"{g} {int(n):,}" for g, n in rows_line.iloc[0].items()))
        hide_full = st.checkbox("Hide columns filled in every group", True, key=f"tg_hide_{view}")
        if hide_full:
            body = body[(body < 100).any(axis=1)]
        st.dataframe(body, width="stretch", height=560,
                     column_config={g: st.column_config.ProgressColumn(str(g), format="%.0f%%", min_value=0,
                                                                       max_value=100) for g in body.columns})

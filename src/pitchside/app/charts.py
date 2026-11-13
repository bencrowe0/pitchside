"""Explore-page charts, chosen by the kinds of the columns picked (checklist §6: the chart follows the data).

Counts and category tables are computed in SQL over the full filtered data; point-level charts (histograms,
scatters, boxes) use a seeded random sample, and say so on the chart.
"""
from __future__ import annotations

import pandas as pd
import plotly.express as px

PALETTE = px.colors.qualitative.Safe  # colour-blind safe
NUMERIC = ("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "UTINYINT", "USMALLINT", "UINTEGER", "UBIGINT",
           "FLOAT", "DOUBLE", "REAL", "DECIMAL")


def kind_of(duck_type: str) -> str:
    t = str(duck_type).upper()
    if t == "BOOLEAN":
        return "boolean"
    if t.startswith(NUMERIC):
        return "numeric"
    if t.startswith(("TIMESTAMP", "DATE", "TIME")):
        return "time"
    if t.startswith(("VARCHAR", "ENUM")):
        return "category"
    return "other"


def is_cat(kind: str) -> bool:
    return kind in ("category", "boolean", "time")


OPTIONS = {
    "num": ["Histogram", "Box", "Violin", "Cumulative share (ECDF)"],
    "cat": ["Bar of counts", "Horizontal bar of counts", "Treemap"],
    "num,num": ["Scatter (density when large)", "Density heatmap", "Density contours", "Binned average (line)"],
    "cat,num": ["Box", "Violin", "Strip (points)", "Bar of mean", "Bar of median"],
    "cat,cat": ["Heatmap of counts", "Stacked bar", "Grouped bar", "100% stacked bar"],
}
# charts computed in SQL over every filtered row; the rest draw a seeded sample
AGGREGATED = {"Bar of counts", "Horizontal bar of counts", "Treemap", "Heatmap of counts", "Stacked bar",
              "Grouped bar", "100% stacked bar", "Bar of mean", "Bar of median"}


def pattern(kinds: list[str]) -> str:
    k = [("cat" if is_cat(x) else "num") for x in kinds[:2]]
    return "cat,num" if sorted(k) == ["cat", "num"] else ",".join(k)


def options(kinds: list[str]) -> list[str]:
    """Charts that suit 1-2 columns of these kinds (a third column colours the chart); the first is the default."""
    return OPTIONS[pattern(kinds)]


def choose(kinds: list[str]) -> str:
    return options(kinds)[0]


def style(fig, title: str, subtitle: str, source: str):
    # source sits under the title, so it travels with an exported image and never collides with axis labels
    fig.update_layout(title={"text": f"{title}<br><sup>{subtitle}<br>{source}</sup>"}, colorway=PALETTE,
                      margin={"t": 100}, legend={"title": None})
    return fig


def histogram(df: pd.DataFrame, x: str, colour: str | None):
    return px.histogram(df, x=x, color=colour, barmode="overlay", opacity=0.75, nbins=60)


def bar(df: pd.DataFrame, x: str, colour: str | None):
    return px.bar(df, x=x, y="rows", color=colour, barmode="stack")


def scatter(df: pd.DataFrame, x: str, y: str, colour: str | None):
    if len(df) > 20_000 and colour is None:
        return px.density_heatmap(df, x=x, y=y, nbinsx=60, nbinsy=60, color_continuous_scale="Blues")
    return px.scatter(df.head(20_000), x=x, y=y, color=colour, opacity=0.5, render_mode="webgl")


def box(df: pd.DataFrame, cat: str, num: str, colour: str | None):
    return px.box(df, x=cat, y=num, color=colour, points=False)


def heatmap(df: pd.DataFrame, x: str, y: str, value: str):
    wide = df.pivot_table(index=y, columns=x, values=value, aggfunc="sum")
    return px.imshow(wide, aspect="auto", color_continuous_scale="Blues", text_auto=True)


def make(chart: str, df: pd.DataFrame, x: str, y: str | None, colour: str | None, cat: str | None = None,
         num: str | None = None):
    """Build the chosen chart. For category x number charts pass cat/num; aggregated charts expect a 'rows' column
    (counts) or a 'value' column (mean/median) from SQL."""
    if chart == "Histogram":
        return histogram(df, x, colour)
    if chart == "Box" and y is None:
        return px.box(df, y=x, color=colour, points=False)
    if chart == "Violin" and y is None:
        return px.violin(df, y=x, color=colour, box=True, points=False)
    if chart == "Cumulative share (ECDF)":
        return px.ecdf(df, x=x, color=colour)
    if chart == "Bar of counts":
        return px.bar(df, x=x, y="rows", color=colour, barmode="stack")
    if chart == "Horizontal bar of counts":
        return px.bar(df.sort_values("rows"), y=x, x="rows", color=colour, orientation="h", barmode="stack")
    if chart == "Treemap":
        path = [x] + ([colour] if colour and colour != x else [])
        return px.treemap(df, path=path, values="rows")
    if chart == "Scatter (density when large)":
        return scatter(df, x, y, colour)
    if chart == "Density heatmap":
        return px.density_heatmap(df, x=x, y=y, nbinsx=60, nbinsy=60, color_continuous_scale="Blues")
    if chart == "Density contours":
        return px.density_contour(df, x=x, y=y, color=colour)
    if chart == "Binned average (line)":
        d = df.assign(_bin=pd.cut(df[x], 30))
        g = d.groupby(["_bin"] + ([colour] if colour else []), observed=True)[y].mean().reset_index()
        g[x] = g["_bin"].apply(lambda b: b.mid).astype(float)
        return px.line(g, x=x, y=y, color=colour, markers=True)
    if chart == "Box":
        return box(df, cat, num, colour)
    if chart == "Violin":
        return px.violin(df, x=cat, y=num, color=colour, box=True, points=False)
    if chart == "Strip (points)":
        return px.strip(df.head(20_000), x=cat, y=num, color=colour)
    if chart in ("Bar of mean", "Bar of median"):
        return px.bar(df, x=cat, y="value", color=colour, barmode="group",
                      labels={"value": f"{'mean' if 'mean' in chart else 'median'} {num}"})
    if chart == "Heatmap of counts":
        return heatmap(df, x, y, "rows")
    if chart == "Stacked bar":
        return px.bar(df, x=x, y="rows", color=y, barmode="stack")
    if chart == "Grouped bar":
        return px.bar(df, x=x, y="rows", color=y, barmode="group")
    if chart == "100% stacked bar":
        d = df.assign(share=100 * df.rows / df.groupby(x).rows.transform("sum"))
        return px.bar(d, x=x, y="share", color=y, barmode="stack", labels={"share": "% of rows"})
    raise ValueError(chart)

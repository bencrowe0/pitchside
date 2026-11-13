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


def choose(kinds: list[str]) -> str:
    """Chart type for 1-3 columns of these kinds (third column = colour)."""
    k = [("cat" if is_cat(x) else "num") for x in kinds[:2]]
    if len(k) == 1:
        return "bar" if k[0] == "cat" else "histogram"
    if k == ["num", "num"]:
        return "scatter"
    if k == ["cat", "cat"]:
        return "heatmap"
    return "box"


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

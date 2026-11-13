import duckdb

from pitchside.core.filters import Filter, build_where


def test_filters_skip_missing_columns_and_build_params():
    w = build_where([Filter("team_id", "eq", 5), Filter("match_id", "in", [1, 2]), Filter("nope", "eq", 1)],
                    {"team_id", "match_id"})
    assert len(w.clauses) == 2 and w.params == [5, [1, 2]]
    assert w.sql().startswith("WHERE ")


def test_range_keeps_nulls_unless_asked():
    con = duckdb.connect()
    con.execute("CREATE TABLE t AS SELECT * FROM (VALUES (1), (5), (NULL), (9)) v(x)")
    keep = build_where([Filter("x", "range", (0, 6))], {"x"})
    drop = build_where([Filter("x", "range", (0, 6), keep_nulls=False)], {"x"})
    assert con.execute(f"SELECT count(*) FROM t {keep.sql()}", keep.params).fetchone()[0] == 3
    assert con.execute(f"SELECT count(*) FROM t {drop.sql()}", drop.params).fetchone()[0] == 2


def test_empty_in_filter_is_ignored():
    assert build_where([Filter("a", "in", [])], {"a"}).clauses == []

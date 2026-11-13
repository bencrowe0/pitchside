from pitchside.core.sqlguard import check


def test_allows_read_only_queries():
    assert check("SELECT * FROM events") is None
    assert check("with x as (select 1) select * from x;") is None
    assert check("SELECT * FROM phases WHERE in_possession_phase = 'create'") is None  # word inside a string
    assert check("DESCRIBE events") is None


def test_blocks_writes_and_multiple_statements():
    assert check("COPY events TO 'x.csv'")
    assert check("SELECT 1; DROP VIEW events")
    assert check("SELECT * FROM events WHERE 1 = 1 UNION SELECT * FROM (ATTACH 'x.db')")
    assert check("INSTALL httpfs")
    assert check("")

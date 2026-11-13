"""Against the real Cup data (skipped on machines without it)."""
import pyarrow.parquet as pq

from pitchside.football.contract import check_adapter


def test_contract_passes(cup):
    src, db = cup
    df = check_adapter(db)
    assert df.ok.all(), df[~df.ok].to_string()


def test_row_counts_match_the_cleaned_files(cup):
    src, db = cup
    for mid in src.match_ids()[:3]:
        n_clean = pq.ParquetFile(src.clean_file(mid, "players")).metadata.num_rows
        assert db.scalar("SELECT count(*) FROM positions WHERE match_id = ?", [mid]) == n_clean
        n_ev = pq.ParquetFile(src.clean_file(mid, "events")).metadata.num_rows
        assert db.scalar("SELECT count(*) FROM events WHERE match_id = ?", [mid]) == n_ev


def test_a_window_reads_at_most_two_row_groups(cup):
    """Positions are cached sorted by frame, so a +-5 s window falls in one or two row groups (of ~45 per match)."""
    src, _ = cup
    f = pq.ParquetFile(src.cache.path(f"positions/{src.match_ids()[0]}"))
    col = f.schema_arrow.get_field_index("frame")
    ranges = [(f.metadata.row_group(i).column(col).statistics.min, f.metadata.row_group(i).column(col).statistics.max)
              for i in range(f.num_row_groups)]
    assert all(a[1] <= b[0] for a, b in zip(ranges, ranges[1:]))  # sorted, not overlapping
    mid_frame = ranges[len(ranges) // 2][0] + 300
    lo, hi = mid_frame - 50, mid_frame + 50
    touched = sum(1 for a, b in ranges if a <= hi and b >= lo)
    assert 1 <= touched <= 2 and f.num_row_groups > 20


def test_events_use_tracking_coordinates(cup):
    """start_x is the cleaned *_trk column (raw x_start is normalised to the attacking direction)."""
    _, db = cup
    d = db.df("""SELECT avg(abs(e.start_x - p.x)) gap FROM events e
                 JOIN positions p ON p.match_id = e.match_id AND p.frame = e.frame_start AND p.player_id = e.player_id
                 WHERE e.type = 'player_possession'""")
    assert d.gap.iloc[0] < 1.5

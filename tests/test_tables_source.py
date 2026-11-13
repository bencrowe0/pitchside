import pandas as pd

from pitchside.core.config import Config, SourceConfig
from pitchside.core.db import Database
from pitchside.core.profile import completeness_by, profile
from pitchside.core.tables import TablesSource


def make(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    pd.DataFrame({"kind": ["a", "a", "b"], "v": [1.0, None, 3.0], "w": [None, None, 2.0]}).to_parquet(data / "Ev Ents.parquet")
    pd.DataFrame({"x": [1, 2]}).to_csv(data / "small.csv", index=False)
    cfg = Config(tmp_path / "pitchside.toml", tmp_path / ".cache",
                 {"t": SourceConfig("t", "tables", {"path": data})})
    return TablesSource(cfg.sources["t"], cfg)


def test_folder_files_become_views(tmp_path):
    src = make(tmp_path)
    assert sorted(src.views()) == ["ev_ents", "small"]
    db = Database(src)
    assert db.scalar("SELECT count(*) FROM ev_ents") == 3
    assert db.scalar("SELECT sum(x) FROM small") == 3


def test_profile_and_completeness_by_group(tmp_path):
    db = Database(make(tmp_path))
    p = profile(db, "ev_ents").set_index("column")
    assert p.at["v", "filled_pct"] == round(100 * 2 / 3, 2)
    c = completeness_by(db, "ev_ents", "kind")
    assert c.at["w", "a"] == 0 and c.at["w", "b"] == 100
    assert c.at["(rows)", "a"] == 2

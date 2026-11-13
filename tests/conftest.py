import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture(scope="session")
def cup():
    """The configured Cup source and its database, or skip when this machine doesn't have the data."""
    cfg_path = ROOT / "pitchside.toml"
    if not cfg_path.exists():
        pytest.skip("no pitchside.toml")
    import pitchside.football.adapters  # noqa: F401
    from pitchside.core.config import load_config
    from pitchside.core.db import Database
    from pitchside.core.sources import load_sources
    sources = load_sources(load_config(cfg_path))
    if "cup" not in sources or not sources["cup"].match_ids():
        pytest.skip("no Cup data configured")
    src = sources["cup"]
    return src, Database(src)

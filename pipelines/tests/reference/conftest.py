import pytest

from reference.core import paths
from reference.core.dump import Dump


@pytest.fixture(scope="session")
def dump() -> Dump:
    if not (paths.CSV / "csv_logic" / "cards.json").exists():
        pytest.skip("data/raw/brawlify/ is empty: run `uv run reference fetch` first")
    return Dump()

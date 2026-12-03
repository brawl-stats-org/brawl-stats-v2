import pytest
from pinned import NoPinnedDump, pinned_dump

from reference.core.dump import Dump


@pytest.fixture(scope="session")
def dump() -> Dump:
    try:
        return Dump(pinned_dump())
    except NoPinnedDump as error:
        pytest.skip(str(error))

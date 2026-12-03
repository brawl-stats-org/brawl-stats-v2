"""Where the reference pipeline reads and writes, built from the common roots.

Raw data stays named by its source (`brawlify`), derived data by its domain.
"""

from common import paths

DATA = paths.RAW / "brawlify"
"""Layer [1]: the raw BrawlAPI dump. Written by `fetch` only."""

CSV = DATA / "csv"
HISTORY = DATA / "history"
HISTORY_INDEX = HISTORY / "index.json"
ETAGS = DATA / "etags.json"

DERIVED = paths.REFERENCE
"""Layer [2]: every file here is served to the front, and nothing else is."""

BUILD = paths.BUILD / "brawlify"
"""Intermediates read by other steps, never served."""

TEST = paths.DATA / "test" / "brawlify"
"""Dump versions pinned for the tests, rebuilt from the history. Never served."""

INPUTS = paths.INPUTS / "reference"
"""Hand-written, versioned inputs."""

REVIEW = INPUTS / "review"
LITERALS = INPUTS / "literals.json"

REFERENCE_PREFIX = paths.remote_prefix(DERIVED)
HISTORY_PREFIX = paths.remote_prefix(HISTORY)
HISTORY_INDEX_KEY = paths.remote_key(HISTORY_INDEX)

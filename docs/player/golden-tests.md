# Golden tests

`pipelines/tests/player/test_player_golden.py` runs `player derive` on a fixed set of raw
days and compares what it builds with expected artifacts committed in the repository. Its
input is real raw data, anonymized. This page says what it checks, how it is built, and
what to do when it fails.

## What it checks, and what it does not

A golden test freezes the output of a program on a fixed input, and fails as soon as that
output changes, whatever the reason. It does not say the output is **right**, only that it
is **the same as before**. Whether it was right was checked when the expected files were
first written (every value of the artifacts rebuilt and compared with the raw data, the
tricky cases looked at one by one); the golden test keeps that state from moving without
anyone noticing.

The unit tests check each function on a few lines written by hand. The golden test checks
the whole build on real data, including what only happens between stages and files:

- the tracked players found by the snapshot stage and used by the battles stage;
- the copies of a battle, from several tracked players and several daily files, merged;
- an October battle found in November's first files (the 48-hour window);
- the order of rows and lists, the encoding, `names.json.gz` fed by both stages;
- shapes no one thinks of writing by hand: thousands of players, every mode, the API's
  oddities.

It does not cover collection or uploads (their unit tests do), nor any case missing from
its days.

## The input: real days, anonymized

`golden/raw/{battlelogs,snapshots}/` holds 13 days of raw data for 5 tracked players, picked
to cover what matters (the list, with the reason for each day, is at the top of
`anonymize_player_golden.py`):

- four players who play together, so the same battle has copies in several battlelogs;
- a fifth player tracked from 2026-09-06 on, absent from the earlier snapshots;
- v1 snapshots and the GLOWBERT to GLOWY rename (April), the only battle with a single team
  (August), megaBoss20P (September), a month boundary (October 31 to November 2),
  end-of-game stats becoming public (November 10 and 11), stats and bans (December).

The raw data holds the players' tags, names and play history, which a public repository
would keep forever (decision record 0004: no real player data in the repository). So the
fixtures are anonymized:

- every tag (owners, every participant, star players, clubs) becomes a fake one, in the same
  alphabet and of the same length; every name becomes `Player N` or `Club N`;
- ids, trophies, stats, times, maps, modes and brawler names stay as they are;
- a fake value depends only on the **position** where its real value first appears (days,
  then snapshots, then battlelogs by owner, then battles), never on the value itself: the
  same days always give the same fixtures, and knowing how they are built says nothing of
  who is behind them. A hash of the real tag would be checkable by anyone holding a tag.
- the script fails if any real tag is left anywhere, or any real name on a player or club.

## The expected output

`golden/expected/` holds what `derive` must build from that input: every artifact,
decompressed and written as indented JSON, so a change to the output reads as a line diff.
The test compares the JSON, not the gzipped bytes: a new version of the compressor
(`zlib-ng`) changes the bytes, not the content.

Input and expected output together are about 2 MB.

## When the test fails

1. **The change was not meant**: it is a bug, found before the merge. Fix the code.
2. **The change was meant** (a new column, a fix of the output): regenerate the expected
   files, **read their diff**, and commit it with the code change. The pull request then
   shows what the change does to real data.

```bash
uv run python pipelines/tests/player/regenerate_player_golden.py
git diff pipelines/tests/player/golden/expected/
```

**Never regenerate just to turn the test green.** A test regenerated without reading the
diff protects nothing: it freezes whatever the code does, bugs included. The diff of
`expected/` is the review.

## Changing the input

Rare: when a case is missing (a new mode, a new API field, a quirk found in the raw data), or
when the raw format changes. Add the day to `DAYS` (or a player to `PLAYERS`) in
`anonymize_player_golden.py`, then, with the real raw data in `data/raw/`
(`sync_from_r2.py`):

```bash
uv run python pipelines/tests/player/anonymize_player_golden.py
uv run python pipelines/tests/player/regenerate_player_golden.py
```

The anonymizing is deterministic: run again on the same days, it changes nothing. A new day
or player shifts the position of everything after it, so most fake tags change and
`golden/raw/` shows a large diff; that is expected. Review the new expected files as for any
output change.

## Under mutation testing

The build runs once per test module normally (about 0.2 s), and once per test under mutmut
(`artifacts_scope`, as in the reference goldens): mutmut only reruns the tests that called
the mutated code, and a build shared by the module would be credited to its first test only.

# Architecture

## Layers

```
data/raw/brawlify/      [1] raw BrawlAPI dump. Written by `reference fetch` only. Git-ignored.
data/build/brawlify/    intermediates read by other steps, never served. Git-ignored.
data/reference/         [2] what the front receives, and only that. Git-ignored, served from R2
                        (`reference/`).
data/test/brawlify/     the dump version pinned for the tests (see Tests). Git-ignored.
pipelines/inputs/reference/   hand-written inputs: review/*.done, literals.json. Versioned.
```

`data/reference/` is fully regenerable from `data/raw/brawlify/` with `reference derive`.
Entities carry IDs and TIDs, never text; the resolved text lives in `tid.<locale>.json`.
A number is computed in exactly one place. Its expected content for the current dump is
versioned as a test fixture in `pipelines/tests/reference/golden/derived/`.

## Package map

```
pipelines/src/reference/
  cli.py            the only entry point (`reference <command>`). Nothing imports it.
  upload.py         what goes to remote storage, through `common.storage`
  core/
    paths.py        layout below the `common.paths` roots, remote prefixes
    log.py          terminal output (header / done / warn / fail / progress)
    store.py        JSON read, canonical serialisation, atomic write
    dump.py         Dump: read-only, cached access to data/raw/brawlify/; cdn_url()
    game.py         shared game facts: MetaType, kit kinds, colour tags, buffie owners
  fetch/
    http.py         conditional GET, CDN listing
    schema.py       column changes between two /v2/raw payloads
    history.py      data/raw/brawlify/history/ archive and its index
    run.py          FetchRun: download, archive, write, report
  tokens/           description token engine (docs/reference/tokens/engine.md)
    primitives.py   Unresolved, Roots/Tables, cell helpers. Leaf module.
    schema.py       HOPS, ALIASES, ROOT_TABLES, constants. Data only.
    modifiers.py    segments that transform a number
    virtual_reads.py segments computed from a row
    walker.py       Walker: walks one path
    combinators.py  Percent / Share / Ratio / Loss / Div / Delta, value_of
    recipes.py      RECIPES and OVERRIDES, hand-written per card
    literals.py     literals.json, the last resort
    resolve.py      corpus of descriptions, Resolver
  derive/           one module per artifact family, each `build(dump) -> {name: payload}`
    brawlers.py kits.py buffies.py prices.py gears.py maps.py texts.py
    pipeline.py     runs the steps in memory, then writes
  tools/            read-only diagnostics, plus review/ and literals.json editors
    review.py trace.py coverage.py check_texts.py literals.py
pipelines/tests/reference/
  test_golden.py    byte-for-byte regression on golden/ (derived/, corpus, tokens) + review answers
  test_walker.py    engine unit tests on synthetic tables
  test_fetch.py     schema diff and history archive
  test_history.py   rebuilding a past dump version from the history
  pinned.py         the dump version the tests run on (TEST_RUN), rebuilt on first use
  regenerate_golden.py  rewrites golden/ after an intended output change
```

## Tests

What is tested, what is not, and how it is measured: `docs/decisions/0004-testing-policy.md`.

The tests that need the dump (goldens, review answers, reward odds) run on one pinned
version, `TEST_RUN` in `pipelines/tests/reference/pinned.py`: a run of R2's history,
add-only, so it never changes. Local runs and CI use the same data.

On first use, `pinned_dump()` rebuilds it into `data/test/brawlify/<run>/` with
`history checkout`: from the local history when it has the run, otherwise from the history
downloaded from R2. Without the run locally and without R2 credentials, those tests skip.
In CI, a read-only R2 token comes from the repo secrets and the dump is cached by the pin.

**Bumping the version** is its own PR: set `TEST_RUN` to the new run, regenerate the
goldens (`regenerate_golden.py`), review the diff. The in-game review answers
(`review/*.done`) describe one version of the game: update them in the same PR, so the
pin, the goldens and the answers always agree.

Imports only go downward: `cli` -> `tools` / `derive` / `fetch` -> `tokens` -> `core`.
Inside `tokens`: `walker` -> `modifiers`, `virtual_reads` -> `schema`, `primitives`.
Modifiers need the walker only through `ctx.walker`, so there is no cycle.

## Pipeline

`derive/pipeline.py` runs, in order:

1. `tokens` — resolves every description token of the corpus -> `data/build/brawlify/tokens.json`
2. entity steps — `brawler_stats`, `brawler_kits`, `buffies`, `prices` (3 files),
   `gears`, `maps` (2 files), `reward_odds` (`reward_containers`, `reward_rolls`)
   -> `data/reference/`
3. one `tid <locale>` step per locale — translates every TID referenced by the
   artifacts of step 2 (any top-level key ending in `tid`) and substitutes tokens

Steps receive the shared `Dump` and the artifacts built so far, and return
`{name: payload}`. Nothing is read back from disk between steps, so a stale file in
`data/reference/` cannot leak into the texts. `build_all()` yields the artifacts in memory:
the golden tests use it without writing anything.

## Rules

- **One entry point.** A module run as a script is loaded as `__main__`; a sibling
  importing it by name then gets a second copy with its own classes and globals.
  That bug happened (`Unresolved` raised by one copy, not caught by the other).
  `cli.py` is the only entry point and nothing imports it.
- **No module-level mutable state.** The pipeline owns its counters; literal use is
  tracked on the `Resolver` instance.
- **`Dump` objects are shared.** Every step reads the same parsed tables. Never mutate them.
- **A served artifact is a list of dicts.** `texts.referenced_tids` walks every served
  payload as `for entry in payload: entry.items()`, so a dict payload (e.g.
  `{"rolls": [...], "containers": [...]}`) crashes the `tid` steps. Two related lists
  are two artifacts from the same `build()` (`reward_odds.py` returns
  `reward_containers` and `reward_rolls`). Only top-level keys of an entry are scanned
  for TIDs: a TID nested deeper is not translated.
- **Behaviour changes are separate from refactors.** A refactor keeps `pytest` green
  byte for byte; an intended output change regenerates the goldens in its own commit.

## Adding things

| what | where |
|---|---|
| a hop or column alias | `tokens/schema.py` |
| a modifier or virtual read | `tokens/modifiers.py` / `tokens/virtual_reads.py`, then `docs/reference/tokens/modifiers.md` |
| a recipe shape | `tokens/combinators.py` |
| a card's `<VALUEn>` | `tokens/recipes.py` `RECIPES`; reasoning in `docs/reference/tokens/recipe-notes.md` |
| a `<!path>` the csv answers wrongly | `tokens/recipes.py` `OVERRIDES` |
| a number the csv does not hold | `reference literals set` (last resort, `docs/reference/tokens/literals.md`) |
| a new artifact | a `derive/` module with `build()`, registered in `pipeline.ENTITY_STEPS` |
| a number the csv does not hold | `reference literals set` (last resort, `docs/reference/tokens/literals.md`) |
| a new artifact | a `derive/` module with `build()` returning lists (see Rules), registered in `pipeline.ENTITY_STEPS` |
| a new command | `cli.py` |

# Reference package overview

`pipelines/src/reference/` pulls the BrawlAPI dump and builds the reference data
(brawlers, kits, texts, prices, maps, reward odds) that the rest of brawl-stats joins
against. It was imported from the `brawlify-api` sandbox (#39). The architecture it
serves: `docs/README.md`.

## Map

- Code: `pipelines/src/reference/`, one CLI: `uv run reference <command>`
  (`commands.md`).
- Package layout, pipeline order, where to add things: `architecture.md`.
- Every other doc: `README.md`.
- Stack: Python 3.14, `uv`, `httpx`; dev: `ruff`, `basedpyright`, `pytest`.

## Code conventions

- Comments only for obscure algorithms, complex logic or convoluted abstractions. A small
  helper that makes the comment unnecessary is preferred.
- Docstrings on public modules, classes and functions. Module docstrings are short.
- Long-form knowledge lives in `docs/reference/`, not in code.
- A refactor keeps `uv run pytest` green byte for byte. An intended output change comes
  in its own PR, with regenerated goldens (`pipelines/tests/reference/regenerate_golden.py`)
  and a reviewed diff.

## Token rules

These keep the numbers in descriptions right across game updates.

- **A recipe holds no number, only a path.** It self-corrects on the next dump.
- **`0` means unset** in this csv, never zero. It is never emitted.
- **No default without proof.** Positional defaults cover MetaType 4 and 6 only. A wrong
  number is invisible on the site, a missing one is not.
- **A card listed in `RECIPES` is described entirely there.** A missing slot is deliberate.
- **Every recipe is checked in game.** The value seen in game is recorded in
  `pipelines/inputs/reference/review/*.done`.
- **`Unresolved` is the only caught exception**, so real bugs surface.
- **`<VALUEn>` cannot be derived automatically**: the client fills it from code. Ranking
  candidate paths automatically was tried and failed; values are found by hunting
  (`tokens/findings.md`).

## When a token is wrong

A wrong value is usually found in this order:

1. `uv run reference trace <DESC_TID> <token>` shows where the walk goes.
2. The value is often there in another unit: x20 ticks, x1000 ms, x100 ammo, x40 ulti
   charge, /2 level.
3. The dump lags the game: `metadata.generatedAt` and `tokens/balance-changes.md` tell
   whether the game changed since.

## Irreplaceable files

- `pipelines/inputs/reference/review/*.done` (in-game measurements) and
  `pipelines/inputs/reference/literals.json`: versioned, never regenerated.
- `data/raw/brawlify/history/`: archived dumps, they exist nowhere upstream. Git-ignored,
  backed up to R2 `raw/brawlify/history/` (add-only) by `vm.py --reference --upload-r2`.

# Reward simulator

What you get from opening Starr Drops, Chaos Drops and the like: the exact average, and one
seeded run from a real or made-up account. Framework-free TypeScript, run in the browser
by the site (no server) and from the command line here. Why it is built this way:
[ADR 0005](../../docs/decisions/0005-reward-simulator.md). Where the odds come from and
what is still a guess: [reward-simulator-notes.md](../../docs/reference/reward-simulator-notes.md).

## Use it

Needs node 22.18+ (it runs the `.ts` files directly, stripping their types) and the local
`data/reference/` (`uv run reference derive`).

```bash
npm install
npm run sim -- list                                 # the catalog, checked against data/reference/
npm run sim -- loot mega-box                        # each reward and its chance per opening
npm run sim -- expected mega-box --openings 10      # the exact average, before fallbacks
npm run sim -- simulate random-chaos-drop --openings 100            # one run, from a new account
npm run sim -- simulate random-starr-drop --seed 42 --account 8uryq02p9    # from that player
npm run sim -- simulate ultra-chaos-drop --account full             # from an account that owns everything
npm run check                                       # typecheck, then the tests (vitest)
```

One subcommand per function, like `uv run reference`. `npm run sim` alone prints the usage.
`--openings` defaults to 1. `--seed` defaults to a random one, printed so the run can be
replayed. `--account` is a player tag (latest raw snapshot; any case, `#` optional), `full`,
or left out for a brand-new account.

## How it thinks

- **Catalog** (`src/catalog.ts`): what can be opened, with in-game names. The reference
  data has every container of the game files under internal names (`UltraSplittingStar`),
  including event boxes that are rarely or never in the game. An entry is added by hand,
  once checked against the game.
- **Container**: one drop or box and its reward table (an Epic Starr Drop, a Mega Box).
  Opening it makes one or more draws; each draw picks one reward by tickets.
- **Pool**: "a random X". It rolls which container first (the rarity), then opens it. A
  Chaos Drop opened from a pool can split into 2, 4 or 8 drops of its rarity; a Chaos Drop
  of a known rarity never splits.
- **Account** (`Collection`): brawlers with their power level, and the gadgets, star powers,
  hypercharges and buffies owned. A brawler, kit or buffie draw gives one not owned yet;
  when none is left, it gives its fallback (coins, credits...). Gadgets need the brawler at
  power 7, star powers at power 9, hypercharges any level. Brawlers do not level up during
  a run.
- **Buffies** ("Buddy" in the data): one per brawler and kind (gadget, star power,
  hypercharge), for an owned brawler only, at any level and with or without the kit. A new
  account does not track them: they count as new, like cosmetics. Known limit: the API gives
  buffies only in snapshots from 2026-05-09 on, and `collectionOf()` fails on older ones
  (#174). The CLI reads the latest snapshot, so it is not affected.
- **Cosmetics** (skins, pins, sprays): the official API cannot tell if they are owned, so
  they always count as new, with a note of their fallback.

## What a run returns

| field | meaning |
|---|---|
| `opened` | containers opened, by name: the rarities rolled, Chaos Drop splits included |
| `totals` | what the account receives, fallbacks included |
| `drawn` | what came out before fallbacks: its mean over many runs is `expected()` |
| `gained` | brawlers, kits and buffies new to the account, in order |
| `fallbacks` | draws that fell back: one entry per reward type, rarity and fallback, with the count and what each gave |
| `unchecked` | items counted as new without checking, same entries: what each would give if owned |

`expected()` is exact (no sampling): odds x draws x openings, before fallbacks.

`lootPool()` is the loot pool screen, exact too: each reward row with its amount, fallback,
and chance of coming out at least once per opening (all 10 draws of a Mega Box counted). A
pool is nested by rarity: the chance of each container, then its rows. A Chaos Drop rolled
from a pool counts its splits, so its rows are likelier than a Chaos Drop of a known rarity.

## Files

| file | role |
|---|---|
| `src/index.ts` | the public API |
| `src/catalog.ts` | what can be opened, and its in-game name |
| `src/draws.ts` | the rules of one opening: splits, draw counts, premium draws |
| `src/expected.ts` | the exact average |
| `src/loot.ts` | the loot pool: each reward and its chance per opening |
| `src/simulate.ts` | one seeded run, with fallbacks |
| `src/collection.ts` | accounts: from the API, new, full; which brawler or kit a draw can give |
| `src/random.ts` | seeded random numbers (mulberry32), weighted picks |
| `src/names.ts` | in-game names of rarities and reward types (`Overcharge` is a Hypercharge) |
| `src/types.ts` | the shape of `data/reference/` files read here |
| `src/fixture.ts` | a hand-sized reference for the tests |
| `scripts/run.ts` | the command line: arguments, errors, which command runs |
| `scripts/data.ts` | reads the local `data/`: the reference and the latest raw snapshot |
| `scripts/print.ts` | what each command prints |

## Add a catalog entry

1. Find the container (`data/reference/reward_containers.json`) or pool
   (`reward_rolls.json`, by `draw` and `group`).
2. Check it is in the game, and its odds against the in-game probability screen if it has
   one.
3. Add it to `CATALOG`, then run `npm run sim -- list`: every entry must say `ok`.

# Reward simulator

What you get from opening Starr Drops, Chaos Drops and the like: the exact average, and one
seeded run from a real or made-up account. Framework-free TypeScript, run in the browser
by the site (no server) and from the command line here. Why it is built this way:
[ADR 0005](../../docs/decisions/0005-reward-simulator.md). Where the odds come from and
what is still a guess: [reward-simulator-notes.md](../../docs/reference/reward-simulator-notes.md).

## Use it

Needs node 22+ and the local `data/reference/` (`uv run reference derive`).

```bash
npm install
npm run sim                                         # the catalog, checked against data/reference/
npm run sim -- random-chaos-drop 100                # 100 Chaos Drops, from a new account
npm run sim -- random-starr-drop 100 42 '#8URYQ02P9'  # seed 42, from that player (latest raw snapshot)
npm run sim -- ultra-chaos-drop 10 1 full           # from an account that owns everything
npm test                                            # vitest
npm run typecheck
```

Arguments: `<catalog id> [openings] [seed] [account]`. The account is a player tag, `full`,
or nothing for a brand-new account.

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
  account does not track them: they count as new, like cosmetics.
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

## Files

| file | role |
|---|---|
| `src/index.ts` | the public API |
| `src/catalog.ts` | what can be opened, and its in-game name |
| `src/draws.ts` | the rules of one opening: splits, draw counts, premium draws |
| `src/expected.ts` | the exact average |
| `src/simulate.ts` | one seeded run, with fallbacks |
| `src/collection.ts` | accounts: from the API, new, full; which brawler or kit a draw can give |
| `src/random.ts` | seeded random numbers (mulberry32), weighted picks |
| `src/types.ts` | the shape of `data/reference/` files read here |
| `src/fixture.ts` | a hand-sized reference for the tests |
| `scripts/run.ts` | the command line, on the local `data/` |

## Add a catalog entry

1. Find the container (`data/reference/reward_containers.json`) or pool
   (`reward_rolls.json`, by `draw` and `group`).
2. Check it is in the game, and its odds against the in-game probability screen if it has
   one.
3. Add it to `CATALOG`, then run `npm run sim`: every entry must say `ok`.

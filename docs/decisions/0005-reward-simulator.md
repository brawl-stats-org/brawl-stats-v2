# 0005: Reward simulator

- **Status**: Proposed
- **Date**: 2026-12-18
- **Deciders**: Lucas
- **Implemented by**: #105

This record says where the reward simulator's rules live, what it lets users open, and
how it models an account. How to use it: `web/sim/README.md`. The odds, and which rules
are still guesses: `docs/reference/reward-simulator-notes.md`.

## Context

The reference pipeline (#104) derives the odds of every reward container from the game
files: `data/reference/reward_containers.json` and `reward_rolls.json`. The site wants to
answer "what do I get from 100 Starr Drops, from my account?". Three things make it more
than a table of odds:

- **Fallbacks depend on the account.** An owned brawler or gadget gives coins or credits
  instead, and each draw changes what the next one can give.
- **The game files are not the game.** They hold every container ever made, many of them
  event boxes, under internal names (`UltraSplittingStar` for an Ultra Chaos Drop). Two
  pools share the draw name `winGames`: one rolls Starr Drops, the other Chaos Drops.
- **The site has no server**: it reads static files from the R2 CDN.

## Decision

### 1. One TypeScript module, run in the browser

`web/sim/` is framework-free TypeScript: `expected()` gives the exact average, and
`simulate()` one seeded run (the same seed gives the same run, so a result can be shared).
It is the only copy of the rules: the pipeline only provides the odds. `expected()` and
`simulate()` read the rules of an opening from the same function (`draws.ts`), so they
cannot disagree.

### 2. A catalog written by hand

The simulator only opens what `src/catalog.ts` lists: a stable id, the in-game name, and
the container or pool (a pool is found by `draw` and `group`). An entry is added once
checked against the game. The derived files keep the internal names, so they still match
the game files line for line.

### 3. Accounts are real or made up, with levels

A run starts from a `Collection`: brawlers with their power level, and the kits and
buffies owned. It comes from the official API (a player), or is made up: a brand-new
account (Shelly at power 1) or a full one (everything at power 11). A kit is only given
for a brawler at its level (gadgets 7, star powers 9, hypercharges any level, as the
snapshots show). A buffie is only given for an owned brawler, at any level and with or
without the kit (the snapshots show both). A new account does not track buffies: they
count as new. Cosmetics are not in the API: they count as new, with a note of their
fallback.

Fallbacks and unchecked items are returned as data, one entry per reward type, rarity and
fallback (an Epic brawler gives 500 Credits, a Mythic one 1000): the UI formats them.

## Alternatives considered

- **Compute in the pipeline and serve results.** The answer depends on the account and on
  the number of openings: it cannot be precomputed per player and per question.
- **Rename in the pipeline** (`winGames` to `starrDrops`). The derived files would no longer
  match the game files, which is how odds are checked, and renaming does not decide which
  containers are worth offering.
- **"Blank" account that ignores fallbacks.** Its runs average exactly to the odds, but it
  is an account that cannot exist: a new account owns nothing, so its first gadget draws
  fall back.

## Consequences

- Users see game names and only checked containers.
- One copy of the rules, tested on a hand-sized fixture: the mean of many runs must match
  `expected()`.
- **The catalog goes stale.** A new drop in a game update is not offered until someone adds
  it. `npm run sim -- list` checks every entry against the data, so a renamed or removed container
  shows up; nothing yet lists new containers to review.
- **Names are English only**, written in the catalog. The rest of the reference data keeps
  TIDs and translates them; pools have no TID.
- **Some rules are guesses** (premium draws, how a Chaos Drop splits, uniform picks among
  unowned items), marked in the code and in the notes. Results are only as good as them.
- **Brawlers do not level up during a run**: a new account never gets a gadget, however
  many drops it opens.

## Revisit when

- The frontend needs other languages: move the names to TIDs, or add our own TIDs.
- Game updates add drops often: move the catalog to the reference pipeline, with a pytest
  check and a list of new containers to review.
- Users want presets ("all brawlers at power 11") or a custom account.

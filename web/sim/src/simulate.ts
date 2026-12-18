import { candidates, copyCollection, isTracked, own, type Collection } from "./collection.ts";
import { containersOf, drawGroups, isItem, type Source } from "./draws.ts";
import type { Totals } from "./expected.ts";
import { pickUniform, pickWeighted, rollInt, seeded, type Random } from "./random.ts";
import type { Fallback, Kit, Reference, Reward } from "./types.ts";

export type Run = {
  /**
   * By container name: how many were opened (from a pool: the rarities rolled). A Chaos Drop
   * from scratch counts every drop it split into: 100 of them open 158 drops on average.
   */
  opened: Totals;
  /** What was received, fallbacks included. Same units as expected(). */
  totals: Totals;
  /** What was drawn, before fallbacks: the mean of many runs is expected(), whatever the collection. */
  drawn: Totals;
  /**
   * Brawlers, kits and buffies picked, in order. A buffie ("Buddy") has `id` its brawler and
   * `kind` the kits it upgrades.
   */
  gained: { type: string; id: number; kind?: Kit["kind"] }[];
  /**
   * Draws that gave `fallback` (each, already in totals) instead, because everything was
   * owned or no owned brawler had the level for the kit.
   */
  fallbacks: Note[];
  /**
   * Items the API cannot tell are owned (skins, pins, sprays...), and buffies on a
   * collection without them (a new account): counted as new.
   * A player who owns every one of them gets `fallback` instead.
   */
  unchecked: Note[];
};

/**
 * `count` draws of one reward type, and what each gives when it falls back. One note per
 * distinct fallback: a type can have several (Epic brawlers 500 Credits, Mythic 1000).
 */
export type Note = { type: string; rarity?: number; count: number; fallback?: Fallback };

/**
 * One seeded run of `n` openings: the same seed gives the same run.
 *
 * A brawler or kit draw picks an item not owned yet, which counts as owned for the next
 * draws; when none is left, the draw gives its fallback. For a brand-new account, pass
 * newAccount().
 */
export function simulate(
  reference: Reference,
  collection: Collection,
  source: Source,
  n: number,
  seed: number,
): Run {
  const random = seeded(seed);
  const owned = copyCollection(collection);
  const run: Run = { opened: {}, totals: {}, drawn: {}, gained: [], fallbacks: [], unchecked: [] };
  const containers = containersOf(reference, source);

  for (let opening = 0; opening < n; opening++) {
    const { container, copies } = pickWeighted(containers, random);
    const { count: drops } = pickWeighted(copies, random);
    add(run.opened, container.name, drops);
    for (let drop = 0; drop < drops; drop++) {
      for (const group of drawGroups(container)) {
        const { count } = pickWeighted(group.counts, random);
        for (let draw = 0; draw < count; draw++) {
          const reward = pickWeighted(group.rewards, random);
          receive(run, reward, owned, reference, random);
        }
      }
    }
  }
  return run;
}

function receive(
  run: Run,
  reward: Reward,
  owned: Collection,
  reference: Reference,
  random: Random,
): void {
  if (!isItem(reward)) {
    const amount = rollInt(reward.amount.min, reward.amount.max, random);
    add(run.drawn, reward.type, amount);
    add(run.totals, reward.type, amount);
    return;
  }
  add(run.drawn, reward.type, 1);
  if (!isTracked(reward, owned)) {
    add(run.totals, reward.type, 1);
    if (reward.fallback !== undefined) note(run.unchecked, reward);
    return;
  }
  const left = candidates(reward, owned, reference);
  if (left.length === 0) {
    note(run.fallbacks, reward);
    if (reward.fallback !== undefined) add(run.totals, reward.fallback.type, reward.fallback.amount);
    return;
  }
  const item = pickUniform(left, random);
  own(owned, item);
  run.gained.push({ type: reward.type, id: item.id, ...("buffie" in item && { kind: item.buffie }) });
  add(run.totals, reward.type, 1);
}

function note(notes: Note[], reward: Reward): void {
  const { type, rarity, fallback } = reward;
  const same = (n: Note) =>
    n.type === type &&
    n.rarity === rarity &&
    n.fallback?.type === fallback?.type &&
    n.fallback?.amount === fallback?.amount;
  const entry = notes.find(same);
  if (entry !== undefined) {
    entry.count += 1;
    return;
  }
  notes.push({
    type,
    ...(rarity !== undefined && { rarity }),
    count: 1,
    ...(fallback !== undefined && { fallback }),
  });
}

function add(totals: Totals, type: string, value: number): void {
  totals[type] = (totals[type] ?? 0) + value;
}

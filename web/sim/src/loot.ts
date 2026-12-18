// What an opening can give, and the chance of each: the loot pool screen. Exact, like expected().

import { containersOf, drawGroups, type Source } from "./draws.ts";
import type { Amount, DrawCount, Fallback, Reference, Reward } from "./types.ts";

/** One reward row of a container, and the chance of getting it at least once per opening. */
export type LootRow = {
  type: string;
  amount: Amount;
  /** Brawler rarity (1 Rare .. 6 Ultra Legendary), on Brawler rows. */
  rarity?: number;
  /** Given instead when the item is already owned. */
  fallback?: Fallback;
  /** 0..1: at least once in the opening, all its draws counted (10 for a Mega Box). */
  chance: number;
};

/** A container a source can open, the chance it is the one (1 for a known container), and its rows. */
export type LootContainer = {
  container: string;
  rarity?: number;
  chance: number;
  /** Chaos Drops from a pool only: the chance of opening as 1, 2, 4 or 8 drops. */
  drops?: { count: number; chance: number }[];
  rows: LootRow[];
};

/**
 * The loot pool of a source, nested by rarity for a pool (Random Starr Drop: Rare 50%, ...).
 * A Chaos Drop rolled from a pool counts its splits: up to 8 drops make a reward likelier
 * than in a Chaos Drop of a known rarity, which never splits.
 */
export function lootPool(reference: Reference, source: Source): LootContainer[] {
  const containers = containersOf(reference, source);
  const total = sumTickets(containers);
  return containers.map(({ container, tickets, copies }) => {
    const chances = new Map<Reward, number>();
    for (const group of drawGroups(container)) {
      const groupTickets = sumTickets(group.rewards);
      for (const reward of group.rewards) {
        const miss = 1 - reward.tickets / groupTickets;
        // Missed in one drop: over its rolled draw count. Then over the drops it split into.
        const missOneDrop = weighted(group.counts, (count) => miss ** count);
        chances.set(reward, 1 - weighted(copies, (drops) => missOneDrop ** drops));
      }
    }
    const copyTickets = sumTickets(copies);
    return {
      container: container.name,
      ...(container.rarity !== undefined && { rarity: container.rarity }),
      chance: tickets / total,
      ...(copies.length > 1 && {
        drops: copies.map(({ count, tickets }) => ({ count, chance: tickets / copyTickets })),
      }),
      rows: container.rewards.map((reward) => row(reward, chances.get(reward) ?? 0)),
    };
  });
}

function row(reward: Reward, chance: number): LootRow {
  const { type, amount, rarity, fallback } = reward;
  return {
    type,
    amount,
    ...(rarity !== undefined && { rarity }),
    ...(fallback !== undefined && { fallback }),
    chance,
  };
}

/** The mean of `value(count)` over counts weighted by tickets. */
function weighted(counts: DrawCount[], value: (count: number) => number): number {
  return counts.reduce((sum, c) => sum + c.tickets * value(c.count), 0) / sumTickets(counts);
}

function sumTickets(items: { tickets: number }[]): number {
  return items.reduce((sum, item) => sum + item.tickets, 0);
}

import { containersOf, drawGroups, isItem, type Source } from "./draws.ts";
import type { DrawCount, Reference, Reward } from "./types.ts";

/** By reward type: the amount (coins, power points...), or the number of items (brawlers, skins...). */
export type Totals = Record<string, number>;

/**
 * Exact expected rewards of `n` openings, before fallbacks: the mean of simulate()'s `drawn`.
 * Amounts rolled in a range count as their midpoint.
 */
export function expected(reference: Reference, source: Source, n: number): Totals {
  const totals: Totals = {};
  const containers = containersOf(reference, source);
  const containerTickets = sumTickets(containers);
  for (const { container, tickets, copies } of containers) {
    const openings = (n * tickets * meanCount(copies)) / containerTickets;
    for (const group of drawGroups(container)) {
      const perOpening = meanCount(group.counts);
      const rewardTickets = sumTickets(group.rewards);
      for (const reward of group.rewards) {
        const value = (openings * perOpening * reward.tickets * meanValue(reward)) / rewardTickets;
        totals[reward.type] = (totals[reward.type] ?? 0) + value;
      }
    }
  }
  return totals;
}

function meanCount(counts: DrawCount[]): number {
  return counts.reduce((sum, c) => sum + c.count * c.tickets, 0) / sumTickets(counts);
}

function meanValue(reward: Reward): number {
  return isItem(reward) ? 1 : (reward.amount.min + reward.amount.max) / 2;
}

function sumTickets(items: { tickets: number }[]): number {
  return items.reduce((sum, item) => sum + item.tickets, 0);
}

// What one opening draws: shared by expected() and simulate(), so the two apply the same rules.
// Rules marked "guess" are unconfirmed (docs/reference/reward-simulator-notes.md).

import type { Container, DrawCount, Reference, Reward, RollPool } from "./types.ts";

/** What gets opened: a known container, or a rarity roll first (a Starr Drop of unknown rarity). */
export type Source = { container: string } | { pool: RollPool };

/** `count` draws (rolled from `counts`), each picking one of `rewards` by tickets. */
export type DrawGroup = {
  counts: DrawCount[];
  rewards: Reward[];
};

/**
 * The containers a source opens: `tickets` to pick one, then `copies` to roll how many of it.
 *
 * `splitTickets` (splitting stars, "Chaos Drops" in game): tickets of 0..3 splits while a
 * Chaos Drop is opened from scratch. Each split doubles it, so up to 8 drops of one rarity.
 * A named container is a drop already split: it never splits again. Splits are rolled apart
 * from the rarity, which is final like a Starr Drop's (guess: in game, taps may upgrade it).
 */
export function containersOf(
  reference: Reference,
  source: Source,
): { container: Container; tickets: number; copies: DrawCount[] }[] {
  if ("container" in source) {
    return [{ container: findContainer(reference, source.container), tickets: 1, copies: fixed(1) }];
  }
  return source.pool.containers.map(({ name, tickets }) => {
    const container = findContainer(reference, name);
    const copies =
      container.splitTickets?.map((t, splits) => ({ count: 2 ** splits, tickets: t })) ?? fixed(1);
    return { container, tickets, copies };
  });
}

function findContainer(reference: Reference, name: string): Container {
  const container = reference.containers.find((c) => c.name === name);
  if (container === undefined) throw new Error(`unknown container: ${name}`);
  return container;
}

/**
 * The draws of one opening.
 *
 * - `drawCountTickets`: the number of draws is rolled (Nano and Wind drops).
 * - `premiumDraws` (guess): that many draws pick from the premium rewards only, the others
 *   from the rest. Without it, or without premium rewards (GraffitiBox), every draw picks
 *   from all rewards.
 * - Draws are independent (guess).
 * - Splits (Chaos Drops) happen before, in containersOf().
 */
export function drawGroups(container: Container): DrawGroup[] {
  if (container.drawCountTickets !== undefined) {
    return [{ counts: container.drawCountTickets, rewards: container.rewards }];
  }
  const premiumDraws = container.premiumDraws ?? 0;
  const premium = container.rewards.filter((r) => r.premium);
  if (premiumDraws === 0 || premium.length === 0) {
    return [{ counts: fixed(container.draws), rewards: container.rewards }];
  }
  return [
    { counts: fixed(premiumDraws), rewards: premium },
    {
      counts: fixed(container.draws - premiumDraws),
      rewards: container.rewards.filter((r) => !r.premium),
    },
  ];
}

function fixed(count: number): DrawCount[] {
  return [{ count, tickets: 1 }];
}

/** Rewards with no amount (a brawler, a skin, a pin) are one item each. */
export function isItem(reward: Reward): boolean {
  return reward.amount.max === 0;
}

import { describe, expect, it } from "vitest";

import { CHAOS_DROP, container, REFERENCE, reward, STARR_DROP } from "./fixture.ts";
import { lootPool } from "./loot.ts";
import type { Container, Reference } from "./types.ts";

const coins = (amount: number) => ({ amount: { min: amount, max: amount } });

/** The fixture with `extra` containers, to open by name. */
const withContainers = (...extra: Container[]): Reference => ({
  ...REFERENCE,
  containers: [...REFERENCE.containers, ...extra],
});

/** The chances of one opening, by reward type, rounded to 4 places. */
const chances = (reference: Reference, name: string) =>
  Object.fromEntries(
    lootPool(reference, { container: name })[0]!.rows.map((row) => [row.type, Math.round(row.chance * 1e4) / 1e4]),
  );

describe("lootPool", () => {
  it("lists each reward of a one-draw container with its chance, amount and fallback", () => {
    expect(lootPool(REFERENCE, { container: "Mythic" })).toEqual([
      {
        container: "Mythic",
        chance: 1,
        rows: [
          {
            type: "Brawler",
            amount: { min: 0, max: 0 },
            rarity: 4,
            fallback: { type: "Credits", amount: 1000 },
            chance: 0.25,
          },
          { type: "Gadget", amount: { min: 0, max: 0 }, fallback: { type: "Coins", amount: 500 }, chance: 0.25 },
          { type: "Skin", amount: { min: 0, max: 0 }, fallback: { type: "Bling", amount: 500 }, chance: 0.5 },
        ],
      },
    ]);
  });

  it("gives the chance of at least one in a box of several draws", () => {
    const box = container("TwoDraws", [reward("Coins", 1, coins(10)), reward("Gems", 1, coins(5))], { draws: 2 });
    // 1 - (1/2)^2
    expect(chances(withContainers(box), "TwoDraws")).toEqual({ Coins: 0.75, Gems: 0.75 });
  });

  it("draws premium rewards from the premium draws only", () => {
    const box = container(
      "Premium",
      [reward("Coins", 1, coins(10)), reward("Bling", 1, coins(10)), reward("Gems", 1, { ...coins(5), premium: true })],
      { draws: 3, premiumDraws: 1 },
    );
    // Gems: the one premium draw. Coins and Bling: 2 draws at 1/2, 1 - (1/2)^2.
    expect(chances(withContainers(box), "Premium")).toEqual({ Coins: 0.75, Bling: 0.75, Gems: 1 });
  });

  it("weighs rolled draw counts", () => {
    const drop = container("Rolled", [reward("Coins", 1, coins(10)), reward("Gems", 1, coins(5))], {
      drawCountTickets: [
        { count: 1, tickets: 3 },
        { count: 3, tickets: 1 },
      ],
    });
    // 3/4 x 1/2 + 1/4 x (1 - (1/2)^3)
    expect(chances(withContainers(drop), "Rolled")).toEqual({ Coins: 0.5938, Gems: 0.5938 });
  });

  it("nests a pool by rarity: the chance of each container, then its rewards", () => {
    const pool = lootPool(REFERENCE, STARR_DROP);
    expect(pool.map(({ container, chance }) => [container, chance])).toEqual([
      ["Rare", 0.75],
      ["Mythic", 0.25],
    ]);
    expect(pool[1]!.rows.map((row) => row.chance)).toEqual([0.25, 0.25, 0.5]);
  });

  it("counts Chaos Drop splits from a pool, never for a known rarity", () => {
    const chaos = container("Chaos", [reward("Coins", 1, coins(10)), reward("Gems", 1, coins(5))], {
      rarity: 3,
      splitTickets: [1, 1],
    });
    const reference: Reference = {
      ...withContainers(chaos),
      rolls: [{ draw: "x", containers: [{ id: chaos.id, name: "Chaos", tickets: 1 }], totalTickets: 1 }],
    };
    // 1 or 2 drops, half and half: 1/2 x 1/2 + 1/2 x (1 - (1/2)^2)
    const [fromPool] = lootPool(reference, { pool: reference.rolls[0]! });
    expect(fromPool).toMatchObject({ container: "Chaos", rarity: 3, chance: 1 });
    expect(fromPool!.rows.map((row) => row.chance)).toEqual([0.625, 0.625]);
    expect(chances(reference, "Chaos")).toEqual({ Coins: 0.5, Gems: 0.5 });
  });

  it("gives the odds of each split, only where a split can happen", () => {
    const [fromPool] = lootPool(REFERENCE, CHAOS_DROP);
    expect(fromPool!.drops).toEqual([
      { count: 1, chance: 0.7 },
      { count: 2, chance: 0.2 },
      { count: 4, chance: 0.08 },
      { count: 8, chance: 0.02 },
    ]);
    expect(lootPool(REFERENCE, { container: "Splitting" })[0]!.drops).toBeUndefined();
    expect(lootPool(REFERENCE, STARR_DROP).every((c) => c.drops === undefined)).toBe(true);
  });
});

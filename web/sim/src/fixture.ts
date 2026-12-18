// A hand-sized reference for the tests: every expected number can be checked by hand.

import type { Container, Reference, Reward } from "./types.ts";

let nextId = 1;

export function reward(type: string, tickets: number, extra: Partial<Reward> = {}): Reward {
  return {
    id: nextId++,
    name: type,
    type,
    tickets,
    amount: { min: 0, max: 0 },
    premium: false,
    ...extra,
  };
}

export function container(name: string, rewards: Reward[], extra: Partial<Container> = {}): Container {
  return {
    id: nextId++,
    name,
    draws: 1,
    totalTickets: rewards.reduce((sum, r) => sum + r.tickets, 0),
    rewards,
    ...extra,
  };
}

const coins = (min: number, max: number) => ({ amount: { min, max } });

export const RARE = container("Rare", [
  reward("Coins", 3, coins(50, 50)),
  reward("PowerPoints", 1, coins(20, 30)),
]);

export const MYTHIC = container("Mythic", [
  reward("Brawler", 1, { rarity: 4, fallback: { type: "Credits", amount: 1000 } }),
  reward("Gadget", 1, { fallback: { type: "Coins", amount: 500 } }),
  reward("Skin", 2, { fallback: { type: "Bling", amount: 500 } }),
]);

export const BOX = container(
  "Box",
  [
    reward("Coins", 1, coins(10, 30)),
    reward("Gems", 1, { ...coins(30, 30), premium: true }),
  ],
  { draws: 4, premiumDraws: 1 },
);

/** premiumDraws without premium rewards, like GraffitiBox in the 2026-10-03 dump. */
export const BOX_WITHOUT_PREMIUM = container("BoxWithoutPremium", [reward("Coins", 1, coins(10, 10))], {
  draws: 3,
  premiumDraws: 1,
});

export const DROP = container("Drop", [reward("Coins", 1, coins(10, 10))], {
  drawCountTickets: [
    { count: 1, tickets: 3 },
    { count: 5, tickets: 1 },
  ],
});

export const SPLITTING = container("Splitting", [reward("Coins", 1, coins(1, 1))], {
  splitTickets: [70, 20, 8, 2],
});

export const ONLY_MYTHIC_BRAWLER = container("OnlyMythicBrawler", [
  reward("Brawler", 1, { rarity: 4, fallback: { type: "Credits", amount: 1000 } }),
]);

/** Two brawler rarities with different fallbacks, like the game's (Epic 500, Legendary 1000). */
export const TWO_BRAWLER_RARITIES = container("TwoBrawlerRarities", [
  reward("Brawler", 1, { rarity: 4, fallback: { type: "Credits", amount: 1000 } }),
  reward("Brawler", 1, { rarity: 5, fallback: { type: "Credits", amount: 1500 } }),
]);

export const ONLY_GADGET = container("OnlyGadget", [
  reward("Gadget", 1, { fallback: { type: "Coins", amount: 500 } }),
]);

export const ONLY_HYPERCHARGE = container("OnlyHypercharge", [
  reward("Overcharge", 1, { fallback: { type: "Coins", amount: 1000 } }),
]);

export const ONLY_STAR_POWER = container("OnlyStarPower", [
  reward("StarPower", 1, { fallback: { type: "Coins", amount: 1000 } }),
]);

/** "Buddy" in the data: a buffie. */
export const ONLY_BUFFIE = container("OnlyBuffie", [
  reward("Buddy", 1, { fallback: { type: "PowerPoints", amount: 1000 } }),
]);

export const REFERENCE: Reference = {
  containers: [
    RARE,
    MYTHIC,
    BOX,
    BOX_WITHOUT_PREMIUM,
    DROP,
    SPLITTING,
    ONLY_MYTHIC_BRAWLER,
    TWO_BRAWLER_RARITIES,
    ONLY_GADGET,
    ONLY_HYPERCHARGE,
    ONLY_STAR_POWER,
    ONLY_BUFFIE,
  ],
  rolls: [
    {
      draw: "winGames",
      containers: [
        { id: RARE.id, name: RARE.name, tickets: 3 },
        { id: MYTHIC.id, name: MYTHIC.name, tickets: 1 },
      ],
      totalTickets: 4,
    },
    {
      draw: "winGames",
      group: "SPLITTING_STAR",
      containers: [{ id: SPLITTING.id, name: SPLITTING.name, tickets: 1 }],
      totalTickets: 1,
    },
  ],
  brawlers: [
    { id: 100, rarity: "mega_epic" },
    { id: 101, rarity: "mega_epic" },
    { id: 200, rarity: "legendary" },
  ],
  kits: [
    { brawlerId: 100, kind: "gadget", id: 1001 },
    { brawlerId: 100, kind: "gadget", id: 1002 },
    { brawlerId: 101, kind: "gadget", id: 1011 },
    { brawlerId: 100, kind: "hypercharge", id: 1003 },
    { brawlerId: 100, kind: "starPower", id: 1004 },
  ],
  // Brawler 100 has two buffies: one for its gadgets (one entry per gadget, as in the game
  // data) and one for its hypercharge. Brawler 101 has none.
  buffies: [
    { id: 5001, cardId: 1001 },
    { id: 5002, cardId: 1002 },
    { id: 5003, cardId: 1003 },
  ],
};

export const STARR_DROP = { pool: REFERENCE.rolls[0]! };

/** A Chaos Drop opened from scratch: rarity roll, then splits. */
export const CHAOS_DROP = { pool: REFERENCE.rolls[1]! };

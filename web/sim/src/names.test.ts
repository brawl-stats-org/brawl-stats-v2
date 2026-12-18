import { describe, expect, it } from "vitest";

import { rarityName, rewardName } from "./names.ts";

describe("rarityName", () => {
  it("names the rarities of the data, 1 Rare to 6 Ultra Legendary", () => {
    expect([1, 2, 3, 4, 5, 6].map(rarityName)).toEqual([
      "Rare",
      "Super Rare",
      "Epic",
      "Mythic",
      "Legendary",
      "Ultra Legendary",
    ]);
  });

  it("keeps the number of a rarity it does not know", () => {
    expect(rarityName(9)).toBe("rarity 9");
  });
});

describe("rewardName", () => {
  it("gives the in-game name of a reward type", () => {
    expect(["Overcharge", "StarPower", "PowerPoints", "Buddy", "Coins"].map(rewardName)).toEqual([
      "Hypercharge",
      "Star Power",
      "Power Points",
      "Buffie",
      "Coins",
    ]);
  });

  it("keeps the type of a reward it does not know", () => {
    expect(rewardName("NewThing")).toBe("NewThing");
  });
});

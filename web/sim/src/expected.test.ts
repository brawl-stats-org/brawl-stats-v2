import { describe, expect, it } from "vitest";

import { expected } from "./expected.ts";
import { CHAOS_DROP, REFERENCE, STARR_DROP } from "./fixture.ts";

describe("expected", () => {
  it("weighs each reward by its tickets, ranges by their midpoint", () => {
    // Coins 3/4 x 50, PowerPoints 1/4 x 25
    expect(expected(REFERENCE, { container: "Rare" }, 2)).toEqual({
      Coins: 75,
      PowerPoints: 12.5,
    });
  });

  it("counts items one each", () => {
    expect(expected(REFERENCE, { container: "Mythic" }, 4)).toEqual({
      Brawler: 1,
      Gadget: 1,
      Skin: 2,
    });
  });

  it("rolls the container first from a pool", () => {
    // 3/4 Rare, 1/4 Mythic
    expect(expected(REFERENCE, STARR_DROP, 4)).toEqual({
      Coins: 112.5,
      PowerPoints: 18.75,
      Brawler: 0.25,
      Gadget: 0.25,
      Skin: 0.5,
    });
  });

  it("keeps premium rewards to the premium draws", () => {
    // 1 premium draw: Gems 30; 3 other draws: Coins 20 each
    expect(expected(REFERENCE, { container: "Box" }, 1)).toEqual({ Coins: 60, Gems: 30 });
  });

  it("draws from every reward when premium draws have no premium reward", () => {
    expect(expected(REFERENCE, { container: "BoxWithoutPremium" }, 1)).toEqual({ Coins: 30 });
  });

  it("rolls the number of draws when the container says so", () => {
    // (3 x 1 + 1 x 5) / 4 = 2 draws of 10 coins
    expect(expected(REFERENCE, { container: "Drop" }, 1)).toEqual({ Coins: 20 });
  });

  it("doubles a Chaos Drop opened from scratch up to 3 times", () => {
    // 0..3 splits at 70/20/8/2: (70 x 1 + 20 x 2 + 8 x 4 + 2 x 8) / 100 = 1.58 drops of 1 coin
    expect(expected(REFERENCE, CHAOS_DROP, 100)).toEqual({ Coins: 158 });
  });

  it("never splits a Chaos Drop of a known rarity", () => {
    expect(expected(REFERENCE, { container: "Splitting" }, 100)).toEqual({ Coins: 100 });
  });

  it("refuses unknown containers", () => {
    expect(() => expected(REFERENCE, { container: "Nope" }, 1)).toThrow(/unknown container: Nope/);
  });
});

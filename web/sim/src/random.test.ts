import { describe, expect, it } from "vitest";

import { randomSeed } from "./random.ts";

describe("randomSeed", () => {
  it("gives a 32-bit unsigned integer, a new one each time", () => {
    const seeds = Array.from({ length: 20 }, randomSeed);
    for (const seed of seeds) {
      expect(Number.isInteger(seed)).toBe(true);
      expect(seed).toBeGreaterThanOrEqual(0);
      expect(seed).toBeLessThan(2 ** 32);
    }
    expect(new Set(seeds).size).toBeGreaterThan(1);
  });
});

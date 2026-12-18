import { describe, expect, it } from "vitest";

import { fullCollection, newAccount, type Collection } from "./collection.ts";
import type { Source } from "./draws.ts";
import { expected } from "./expected.ts";
import { CHAOS_DROP, REFERENCE, STARR_DROP } from "./fixture.ts";
import { simulate, type Note } from "./simulate.ts";

/** How many draws of `type` the notes count, all rarities and fallbacks together. */
const countOf = (notes: Note[], type: string) =>
  notes.filter((note) => note.type === type).reduce((sum, note) => sum + note.count, 0);

/** Brawlers at power 11 unless given as [id, power]. */
function owning(brawlers: (number | [number, number])[], gadgets: number[] = []): Collection {
  return {
    brawlers: new Map(brawlers.map((b) => (typeof b === "number" ? [b, 11] : b))),
    gadgets: new Set(gadgets),
    starPowers: new Set(),
    hypercharges: new Set(),
    buffies: { gadget: new Set(), starPower: new Set(), hypercharge: new Set() },
  };
}

describe("simulate", () => {
  it("gives the same run for the same seed", () => {
    const run = () => simulate(REFERENCE, owning([100]), STARR_DROP, 200, 42);
    expect(run()).toEqual(run());
    expect(simulate(REFERENCE, newAccount(), STARR_DROP, 200, 43)).not.toEqual(
      simulate(REFERENCE, newAccount(), STARR_DROP, 200, 42),
    );
  });

  it.each<[string, Source]>([
    ["a pool", STARR_DROP],
    ["premium draws", { container: "Box" }],
    ["premium draws without premium rewards", { container: "BoxWithoutPremium" }],
    ["rolled draw counts", { container: "Drop" }],
    ["a Chaos Drop from scratch", CHAOS_DROP],
    ["a Chaos Drop of a known rarity", { container: "Splitting" }],
  ])("draws on average what expected says (%s)", (_, source) => {
    const n = 20_000;
    const { drawn } = simulate(REFERENCE, newAccount(), source, n, 7);
    const mean = expected(REFERENCE, source, n);
    expect(Object.keys(drawn).sort()).toEqual(Object.keys(mean).sort());
    for (const [type, value] of Object.entries(mean)) {
      expect(drawn[type]! / value).toBeCloseTo(1, 1);
    }
  });

  it("counts the containers it opens", () => {
    const { opened } = simulate(REFERENCE, newAccount(), STARR_DROP, 400, 1);
    expect(Object.keys(opened).sort()).toEqual(["Mythic", "Rare"]);
    expect(opened.Rare! + opened.Mythic!).toBe(400);
  });

  it("counts the drops a Chaos Drop splits into, and never splits a known rarity", () => {
    const fromScratch = simulate(REFERENCE, newAccount(), CHAOS_DROP, 400, 1);
    expect(fromScratch.opened.Splitting).toBe(fromScratch.drawn.Coins);
    expect(fromScratch.opened.Splitting).toBeGreaterThan(400);
    const known = simulate(REFERENCE, newAccount(), { container: "Splitting" }, 400, 1);
    expect(known.opened).toEqual({ Splitting: 400 });
    expect(known.drawn).toEqual({ Coins: 400 });
  });

  it("from a new account, gains each brawler once, then falls back", () => {
    const run = simulate(REFERENCE, newAccount(), { container: "OnlyMythicBrawler" }, 5, 1);
    expect(run.gained.map((item) => item.id).sort()).toEqual([100, 101]);
    expect(run.fallbacks).toEqual([
      { type: "Brawler", rarity: 4, count: 3, fallback: { type: "Credits", amount: 1000 } },
    ]);
    expect(run.totals).toEqual({ Brawler: 2, Credits: 3000 });
  });

  it("from a full collection, every brawler and kit draw falls back", () => {
    const full = fullCollection(REFERENCE);
    const run = simulate(REFERENCE, full, STARR_DROP, 500, 1);
    expect(run.gained).toEqual([]);
    for (const type of ["Brawler", "Gadget"]) {
      expect(run.totals[type]).toBeUndefined();
      expect(countOf(run.fallbacks, type)).toBe(run.drawn[type]);
    }
    const buffies = simulate(REFERENCE, full, { container: "OnlyBuffie" }, 3, 1);
    expect(buffies.fallbacks).toEqual([
      { type: "Buddy", count: 3, fallback: { type: "PowerPoints", amount: 1000 } },
    ]);
  });

  it("gives each buffie of an owned brawler once, at any power and without the kit", () => {
    const run = simulate(REFERENCE, owning([[100, 1]]), { container: "OnlyBuffie" }, 3, 1);
    const gained = run.gained.map(({ id, kind }) => `${id} ${kind}`).sort();
    expect(gained).toEqual(["100 gadget", "100 hypercharge"]);
    expect(run.fallbacks).toEqual([
      { type: "Buddy", count: 1, fallback: { type: "PowerPoints", amount: 1000 } },
    ]);
    expect(run.unchecked).toEqual([]);
  });

  it("gives no buffie for a brawler not owned", () => {
    const run = simulate(REFERENCE, owning([101]), { container: "OnlyBuffie" }, 2, 1);
    expect(run.gained).toEqual([]);
    expect(countOf(run.fallbacks, "Buddy")).toBe(2);
  });

  it("from a new account, counts buffies as new without checking", () => {
    const run = simulate(REFERENCE, newAccount(), { container: "OnlyBuffie" }, 2, 1);
    expect(run.fallbacks).toEqual([]);
    expect(run.unchecked).toEqual([
      { type: "Buddy", count: 2, fallback: { type: "PowerPoints", amount: 1000 } },
    ]);
  });

  it("gives the fallback of an owned item", () => {
    const run = simulate(REFERENCE, owning([100, 101]), { container: "OnlyMythicBrawler" }, 3, 1);
    expect(run.totals).toEqual({ Credits: 3000 });
    expect(run.fallbacks).toEqual([
      { type: "Brawler", rarity: 4, count: 3, fallback: { type: "Credits", amount: 1000 } },
    ]);
  });

  it("notes each fallback apart when one reward type has several (brawler rarities)", () => {
    const owner = owning([100, 101, 200]);
    const run = simulate(REFERENCE, owner, { container: "TwoBrawlerRarities" }, 200, 1);
    const mythic = run.fallbacks.find((note) => note.rarity === 4);
    const legendary = run.fallbacks.find((note) => note.rarity === 5);
    expect(run.fallbacks).toHaveLength(2);
    expect(mythic?.fallback).toEqual({ type: "Credits", amount: 1000 });
    expect(legendary?.fallback).toEqual({ type: "Credits", amount: 1500 });
    expect(mythic!.count + legendary!.count).toBe(200);
    expect(run.totals.Credits).toBe(mythic!.count * 1000 + legendary!.count * 1500);
  });

  it("counts what it gives as owned for the next draws", () => {
    const run = simulate(REFERENCE, owning([100]), { container: "OnlyMythicBrawler" }, 3, 1);
    expect(run.gained).toEqual([{ type: "Brawler", id: 101 }]);
    expect(run.totals).toEqual({ Brawler: 1, Credits: 2000 });
  });

  it("gives kits of owned brawlers only", () => {
    const run = simulate(REFERENCE, owning([100], [1001]), { container: "OnlyGadget" }, 2, 1);
    expect(run.gained).toEqual([{ type: "Gadget", id: 1002 }]);
    expect(run.fallbacks).toEqual([{ type: "Gadget", count: 1, fallback: { type: "Coins", amount: 500 } }]);
  });

  it.each([
    ["Gadget", 7, "OnlyGadget"],
    ["StarPower", 9, "OnlyStarPower"],
  ] as const)("gives a %s only from power %i (%s)", (type, power, container) => {
    const low = simulate(REFERENCE, owning([[100, power - 1]]), { container }, 1, 1);
    expect(low.gained).toEqual([]);
    expect(countOf(low.fallbacks, type)).toBe(1);
    const ready = simulate(REFERENCE, owning([[100, power]]), { container }, 1, 1);
    expect(ready.gained).toHaveLength(1);
  });

  it("gives hypercharges at any power", () => {
    const run = simulate(REFERENCE, owning([[100, 1]]), { container: "OnlyHypercharge" }, 2, 1);
    expect(run.gained).toEqual([{ type: "Overcharge", id: 1003 }]);
    expect(countOf(run.fallbacks, "Overcharge")).toBe(1);
  });

  it("from a new account, gains brawlers at power 1: no gadget for them", () => {
    const run = simulate(REFERENCE, newAccount(), { container: "Mythic" }, 500, 1);
    expect(run.gained.every((item) => item.type === "Brawler")).toBe(true);
    expect(countOf(run.fallbacks, "Gadget")).toBe(run.drawn.Gadget);
  });

  it("never treats skins as owned, and says what owning them all would give", () => {
    const run = simulate(REFERENCE, owning([100, 101], [1001, 1002, 1011]), STARR_DROP, 400, 3);
    expect(countOf(run.fallbacks, "Skin")).toBe(0);
    expect(run.unchecked).toEqual([
      { type: "Skin", count: run.totals.Skin, fallback: { type: "Bling", amount: 500 } },
    ]);
  });

  it("does not change the collection it is given", () => {
    const collection = owning([100]);
    simulate(REFERENCE, collection, { container: "OnlyMythicBrawler" }, 3, 1);
    expect(collection.brawlers).toEqual(new Map([[100, 11]]));
  });
});

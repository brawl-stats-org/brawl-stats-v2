import { describe, expect, it } from "vitest";

import { collectionOf, type ApiPlayer } from "./collection.ts";

const brawler = (id: number, buffies: ApiPlayer["brawlers"][number]["buffies"]) => ({
  id,
  power: 11,
  gadgets: [],
  starPowers: [],
  hyperCharges: [],
  buffies,
});

describe("collectionOf", () => {
  it("reads the buffies of each brawler, by kind", () => {
    const collection = collectionOf({
      brawlers: [
        brawler(100, { gadget: true, starPower: false, hyperCharge: true }),
        brawler(101, { gadget: true, starPower: true, hyperCharge: false }),
      ],
    });
    expect(collection.buffies).toEqual({
      gadget: new Set([100, 101]),
      starPower: new Set([101]),
      hypercharge: new Set([100]),
    });
  });
});

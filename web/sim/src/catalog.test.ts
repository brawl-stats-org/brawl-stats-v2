import { describe, expect, it } from "vitest";

import { CATALOG, catalogEntry, containerName, sourceOf, type CatalogEntry } from "./catalog.ts";
import { REFERENCE } from "./fixture.ts";

const entry = (source: CatalogEntry["source"]): CatalogEntry => ({ id: "x", name: "X", source });

describe("sourceOf", () => {
  it("finds a container by name", () => {
    expect(sourceOf(REFERENCE, entry({ container: "Rare" }))).toEqual({ container: "Rare" });
  });

  it("tells pools of the same draw apart by group", () => {
    const starr = sourceOf(REFERENCE, entry({ pool: "winGames" }));
    const chaos = sourceOf(REFERENCE, entry({ pool: "winGames", group: "SPLITTING_STAR" }));
    expect(starr).toEqual({ pool: REFERENCE.rolls[0] });
    expect(chaos).toEqual({ pool: REFERENCE.rolls[1] });
  });

  it("refuses what the data does not have", () => {
    expect(() => sourceOf(REFERENCE, entry({ container: "Nope" }))).toThrow(/unknown container: Nope/);
    expect(() => sourceOf(REFERENCE, entry({ pool: "winGames", group: "NOPE" }))).toThrow(
      /unknown pool: winGames NOPE/,
    );
  });
});

describe("CATALOG", () => {
  it("gives the in-game name of a container, or its own name", () => {
    expect(containerName("UltraSplittingStar")).toBe("Ultra Chaos Drop");
    expect(containerName("PierceBox")).toBe("PierceBox");
  });

  it("finds an entry by id, for the command line and URLs", () => {
    expect(catalogEntry("mega-box")?.name).toBe("Mega Box");
    expect(catalogEntry("nope")).toBeUndefined();
  });

  it("has unique ids", () => {
    const ids = CATALOG.map((e) => e.id);
    expect(new Set(ids).size).toBe(ids.length);
  });
});

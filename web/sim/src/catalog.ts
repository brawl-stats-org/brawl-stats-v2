// What the simulator offers, by hand: the reference data has every container of the game
// files (event boxes, unused ones), under internal names. An entry is added once checked
// against the game; `npm run sim -- list` lists the entries and checks them against data/reference/.

import type { Source } from "./draws.ts";
import type { Reference } from "./types.ts";

export type CatalogEntry = {
  /** Stable id, for the command line and URLs. */
  id: string;
  /** In-game name (from the container's TID when it has one). */
  name: string;
  /**
   * A container of reward_containers.json by name, or a pool of reward_rolls.json by
   * `draw` and `group`: two pools share the draw "winGames" (Starr and Chaos Drops).
   */
  source: { container: string } | { pool: string; group?: string };
};

const container = (id: string, name: string, container: string): CatalogEntry => ({
  id,
  name,
  source: { container },
});

export const CATALOG: CatalogEntry[] = [
  { id: "random-starr-drop", name: "Random Starr Drop", source: { pool: "winGames" } },
  container("rare-starr-drop", "Rare Starr Drop", "RareStar"),
  container("super-rare-starr-drop", "Super Rare Starr Drop", "SuperRareStar"),
  container("epic-starr-drop", "Epic Starr Drop", "EpicStar"),
  container("mythic-starr-drop", "Mythic Starr Drop", "MythicStar"),
  container("legendary-starr-drop", "Legendary Starr Drop", "LegendaryStar"),
  {
    id: "random-chaos-drop",
    name: "Random Chaos Drop",
    source: { pool: "winGames", group: "SPLITTING_STAR" },
  },
  // RareSplittingStar is in the data but no Chaos Drop is Rare in game.
  container("super-rare-chaos-drop", "Super Rare Chaos Drop", "SuperRareSplittingStar"),
  container("epic-chaos-drop", "Epic Chaos Drop", "EpicSplittingStar"),
  container("mythic-chaos-drop", "Mythic Chaos Drop", "MythicSplittingStar"),
  container("legendary-chaos-drop", "Legendary Chaos Drop", "LegendarySplittingStar"),
  container("ultra-chaos-drop", "Ultra Chaos Drop", "UltraSplittingStar"),
  // MegaBox has no TID.
  container("mega-box", "Mega Box", "MegaBox"),
  container("small-trophy-box", "Small Trophy Box", "SeasonBoxLevel1"),
  container("big-trophy-box", "Big Trophy Box", "SeasonBoxLevel2"),
  container("mega-trophy-box", "Mega Trophy Box", "SeasonBoxLevel3"),
  container("omega-trophy-box", "Omega Trophy Box", "SeasonBoxLevel4"),
  container("ultra-trophy-box", "Ultra Trophy Box", "SeasonBoxLevel5"),
];

/** The entry of a stable id (from the command line, a URL), if the catalog has it. */
export function catalogEntry(id: string): CatalogEntry | undefined {
  return CATALOG.find((entry) => entry.id === id);
}

/** What the entry opens, checked against the reference: throws if the data lacks it. */
export function sourceOf(reference: Reference, entry: CatalogEntry): Source {
  const { source } = entry;
  if ("container" in source) {
    if (!reference.containers.some((c) => c.name === source.container)) {
      throw new Error(`unknown container: ${source.container}`);
    }
    return { container: source.container };
  }
  const pool = reference.rolls.find((p) => p.draw === source.pool && p.group === source.group);
  if (pool === undefined) throw new Error(`unknown pool: ${source.pool} ${source.group ?? ""}`);
  return { pool };
}

/** The in-game name of a container, when the catalog has it. */
export function containerName(name: string): string {
  const entry = CATALOG.find((e) => "container" in e.source && e.source.container === name);
  return entry?.name ?? name;
}

// What a player owns, as far as the official API tells: brawlers and their gadgets, star powers,
// hypercharges and buffies. Skins, pins, sprays and profile pics are not tracked (see simulate.ts).

import type { Brawler, Kit, Reference, Reward } from "./types.ts";

type KitKind = Kit["kind"];

export type Collection = {
  /** Brawler id to power level (1..11). */
  brawlers: Map<number, number>;
  gadgets: Set<number>;
  starPowers: Set<number>;
  hypercharges: Set<number>;
  /**
   * By kind, the ids of the brawlers that own that buffie. Absent when unknown (a new
   * account): buffies then count as new, unchecked, like skins.
   */
  buffies?: Record<KitKind, Set<number>>;
};

/** The fields of one player of the official API (and of data/raw/snapshots/) read here. */
export type ApiPlayer = {
  brawlers: {
    id: number;
    power: number;
    gadgets: { id: number }[];
    starPowers: { id: number }[];
    hyperCharges: { id: number }[];
    /** In snapshots from 2026-05-09 on only: collectionOf() fails on older ones (#174). */
    buffies: { gadget: boolean; starPower: boolean; hyperCharge: boolean };
  }[];
};

export function collectionOf(player: ApiPlayer): Collection {
  const ids = (pick: (b: ApiPlayer["brawlers"][number]) => { id: number }[]) =>
    new Set(player.brawlers.flatMap((brawler) => pick(brawler).map((item) => item.id)));
  const withBuffie = (kind: keyof ApiPlayer["brawlers"][number]["buffies"]) =>
    new Set(player.brawlers.filter((b) => b.buffies[kind]).map((b) => b.id));
  return {
    brawlers: new Map(player.brawlers.map((brawler) => [brawler.id, brawler.power])),
    buffies: {
      gadget: withBuffie("gadget"),
      starPower: withBuffie("starPower"),
      hypercharge: withBuffie("hyperCharge"),
    },
    gadgets: ids((b) => b.gadgets),
    starPowers: ids((b) => b.starPowers),
    hypercharges: ids((b) => b.hyperCharges),
  };
}

/** Shelly, the brawler every account starts with. */
const STARTER_BRAWLER = 16000000;

/** A brawler drawn from a reward is new, at power 1. */
export const NEW_BRAWLER_POWER = 1;

const MAX_POWER = 11;

/**
 * A brand-new account: Shelly at power 1 and nothing else. Buffies are left unchecked: a
 * new account opening many drops is not a case worth tracking them for.
 */
export function newAccount(): Collection {
  return {
    brawlers: new Map([[STARTER_BRAWLER, NEW_BRAWLER_POWER]]),
    gadgets: new Set(),
    starPowers: new Set(),
    hypercharges: new Set(),
  };
}

/**
 * An account that owns every brawler at power 11, every kit and every buffie: every such
 * draw falls back.
 */
export function fullCollection(reference: Reference): Collection {
  const { brawlers, kits } = reference;
  const ids = (kind: KitKind) => new Set(kits.filter((k) => k.kind === kind).map((k) => k.id));
  const withBuffie = (kind: KitKind) =>
    new Set(buffieSlots(reference).filter((s) => s.kind === kind).map((s) => s.brawlerId));
  return {
    brawlers: new Map(brawlers.map((b) => [b.id, MAX_POWER])),
    gadgets: ids("gadget"),
    starPowers: ids("starPower"),
    hypercharges: ids("hypercharge"),
    buffies: {
      gadget: withBuffie("gadget"),
      starPower: withBuffie("starPower"),
      hypercharge: withBuffie("hypercharge"),
    },
  };
}

export function copyCollection(collection: Collection): Collection {
  const { buffies } = collection;
  return {
    brawlers: new Map(collection.brawlers),
    gadgets: new Set(collection.gadgets),
    starPowers: new Set(collection.starPowers),
    hypercharges: new Set(collection.hypercharges),
    ...(buffies !== undefined && {
      buffies: {
        gadget: new Set(buffies.gadget),
        starPower: new Set(buffies.starPower),
        hypercharge: new Set(buffies.hypercharge),
      },
    }),
  };
}

/**
 * The buffies that exist, one per brawler and kind. buffies.json has one entry per kit
 * upgraded (two for a brawler's two gadgets), but the game and the API count one buffie.
 */
function buffieSlots(reference: Reference): { brawlerId: number; kind: KitKind }[] {
  const kits = new Map(reference.kits.map((k) => [k.id, k]));
  const slots = new Map<string, { brawlerId: number; kind: KitKind }>();
  for (const { cardId } of reference.buffies) {
    const kit = kits.get(cardId);
    if (kit !== undefined) slots.set(`${kit.brawlerId} ${kit.kind}`, { brawlerId: kit.brawlerId, kind: kit.kind });
  }
  return [...slots.values()];
}

/** Reward `rarity` (1 Rare .. 6 Ultra Legendary) to brawler_stats.json rarity. */
const BRAWLER_RARITIES: Record<number, string> = {
  1: "rare",
  2: "super_rare",
  3: "epic",
  4: "mega_epic",
  5: "legendary",
  6: "ultra_legendary",
};

/**
 * `power`: the brawler level a kit needs to be drawn. Gadgets unlock at 7 and star powers
 * at 9; hypercharges drop at any level (in the 2026-12 snapshot, 78 power-1 brawlers own one).
 */
const KIT_KINDS = {
  Gadget: { kind: "gadget", owned: "gadgets", power: 7 },
  StarPower: { kind: "starPower", owned: "starPowers", power: 9 },
  Overcharge: { kind: "hypercharge", owned: "hypercharges", power: 1 },
} as const;

/** A buffie, "Buddy" in the data. */
const BUFFIE = "Buddy";

/** Reward types whose fallback the collection decides. Buffies only when it knows them. */
export function isTracked(reward: Reward, collection: Collection): boolean {
  if (reward.type === BUFFIE) return collection.buffies !== undefined;
  return reward.type === "Brawler" || reward.type === "SpecificBrawler" || reward.type in KIT_KINDS;
}

/**
 * An item the draw can give: a brawler or kit by id, or the buffie of brawler `id` for
 * kits of that kind.
 */
export type Candidate =
  | { id: number; owned: "brawlers" | "gadgets" | "starPowers" | "hypercharges" }
  | { id: number; buffie: KitKind };

/**
 * The items a tracked reward can give, none owned yet (guess: picked uniformly among them).
 * A brawler of the reward's rarity, a kit of an owned brawler at the kit's power level, or
 * a buffie of an owned brawler (any level, kit or not: both seen in the snapshots).
 */
export function candidates(reward: Reward, collection: Collection, reference: Reference): Candidate[] {
  if (reward.type === "SpecificBrawler") {
    const id = reward.brawlerId;
    return id === undefined || collection.brawlers.has(id) ? [] : [{ id, owned: "brawlers" }];
  }
  if (reward.type === "Brawler") {
    const rarity = BRAWLER_RARITIES[reward.rarity ?? 0];
    return reference.brawlers
      .filter((b) => b.rarity === rarity && !collection.brawlers.has(b.id))
      .map((b) => ({ id: b.id, owned: "brawlers" }));
  }
  if (reward.type === BUFFIE) {
    return buffieSlots(reference)
      .filter((s) => collection.brawlers.has(s.brawlerId))
      .filter((s) => !collection.buffies?.[s.kind].has(s.brawlerId))
      .map((s) => ({ id: s.brawlerId, buffie: s.kind }));
  }
  const { kind, owned, power } = KIT_KINDS[reward.type as keyof typeof KIT_KINDS];
  return reference.kits
    .filter((k) => k.kind === kind && (collection.brawlers.get(k.brawlerId) ?? 0) >= power)
    .filter((k) => !collection[owned].has(k.id))
    .map((k) => ({ id: k.id, owned }));
}

/** Adds the item to the collection: a new brawler starts at power 1. */
export function own(collection: Collection, item: Candidate): void {
  if ("buffie" in item) collection.buffies?.[item.buffie].add(item.id);
  else if (item.owned === "brawlers") collection.brawlers.set(item.id, NEW_BRAWLER_POWER);
  else collection[item.owned].add(item.id);
}

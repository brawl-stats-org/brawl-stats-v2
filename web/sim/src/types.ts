// Shapes of data/reference/reward_containers.json and reward_rolls.json
// (pipelines/src/reference/derive/reward_odds.py). Optional keys are omitted, never null.

export type Amount = {
  min: number;
  max: number;
};

export type Fallback = {
  type: string;
  amount: number;
};

export type Reward = {
  id: number;
  name: string;
  type: string;
  tickets: number;
  amount: Amount;
  premium: boolean;
  /** Brawler rarity (1 Rare .. 6 Ultra Legendary) on Brawler rewards. */
  rarity?: number;
  /** Given instead when the item is already owned. */
  fallback?: Fallback;
  priceBand?: Amount;
  noEventFallback?: Fallback;
  /** SpecificBrawler rewards only. */
  brawlerId?: number;
};

export type DrawCount = {
  count: number;
  tickets: number;
};

export type Container = {
  id: number;
  name: string;
  tid?: string;
  group?: string;
  collabId?: number;
  rarity?: number;
  draws: number;
  /** How many of the draws pick from the premium rewards only (a guess, see draws.ts). */
  premiumDraws?: number;
  /** Rolls the number of draws instead of `draws` (Nano and Wind drops). */
  drawCountTickets?: DrawCount[];
  /** Splitting stars: meaning unknown, refused by the simulator. */
  splitTickets?: number[];
  totalTickets: number;
  rewards: Reward[];
};

/** The fields of brawler_stats.json the simulator reads. */
export type Brawler = {
  id: number;
  /** "rare", "super_rare", "epic", "mega_epic" (Mythic), "legendary", "ultra_legendary". */
  rarity: string;
};

/** The fields of brawler_kits.json the simulator reads. */
export type Kit = {
  brawlerId: number;
  kind: "gadget" | "starPower" | "hypercharge";
  id: number;
};

/**
 * The fields of buffies.json the simulator reads: one entry per kit a buffie upgrades
 * ("Buddy" in the data). `cardId` is a kit id of brawler_kits.json.
 */
export type Buffie = {
  id: number;
  cardId: number;
};

/** Everything the simulator reads from data/reference/. */
export type Reference = {
  containers: Container[];
  rolls: RollPool[];
  brawlers: Brawler[];
  kits: Kit[];
  buffies: Buffie[];
};

/** A rarity roll: picks which container opens (e.g. a Starr Drop of unknown rarity). */
export type RollPool = {
  draw: string;
  group?: string;
  collabId?: number;
  containers: { id: number; name: string; tickets: number }[];
  totalTickets: number;
};

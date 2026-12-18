// In-game English names for what the data keeps under internal names, like the catalog's.
// tid.en.json has no generic names for rewards or rarities, so they are written here.

const RARITIES: Record<number, string> = {
  1: "Rare",
  2: "Super Rare",
  3: "Epic",
  4: "Mythic",
  5: "Legendary",
  6: "Ultra Legendary",
};

/** Reward types whose name differs from the data's. The others are already in-game names (Coins, Gadget...). */
const REWARDS: Record<string, string> = {
  Buddy: "Buffie",
  Overcharge: "Hypercharge",
  StarPower: "Star Power",
  PowerPoints: "Power Points",
  TokenDoubler: "Token Doubler",
  ProfilePic: "Profile Icon",
  SpecificBrawler: "Brawler",
  CollabSkin: "Collab Skin",
  CollabPin: "Collab Pin",
  CollabSpray: "Collab Spray",
  CollabProfilePic: "Collab Profile Icon",
};

/** A rarity number of the reward data (a Brawler reward's or a container's): 1 Rare .. 6 Ultra Legendary. */
export function rarityName(rarity: number): string {
  return RARITIES[rarity] ?? `rarity ${rarity}`;
}

/** A reward type of the data (`Overcharge`), as the game calls it (`Hypercharge`). */
export function rewardName(type: string): string {
  return REWARDS[type] ?? type;
}

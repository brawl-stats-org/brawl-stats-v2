// The rarity numbers of the reward data (a Brawler reward's `rarity`, a container's
// `rarity`): 1 Rare .. 6 Ultra Legendary. English in-game names, like the catalog's.

const NAMES: Record<number, string> = {
  1: "Rare",
  2: "Super Rare",
  3: "Epic",
  4: "Mythic",
  5: "Legendary",
  6: "Ultra Legendary",
};

export function rarityName(rarity: number): string {
  return NAMES[rarity] ?? `rarity ${rarity}`;
}

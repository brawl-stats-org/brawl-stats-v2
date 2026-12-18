/** A seeded source of numbers in [0, 1): the same seed gives the same sequence. */
export type Random = () => number;

/** mulberry32: small, fast and good enough for a game simulation (not for cryptography). */
export function seeded(seed: number): Random {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 2 ** 32;
  };
}

/** A fresh seed for seeded(), in node and in the browser: show it so the run can be replayed. */
export function randomSeed(): number {
  return crypto.getRandomValues(new Uint32Array(1))[0]!;
}

/** One item, with probability its tickets over the total. */
export function pickWeighted<T extends { tickets: number }>(items: T[], random: Random): T {
  const total = items.reduce((sum, item) => sum + item.tickets, 0);
  let ticket = random() * total;
  for (const item of items) {
    ticket -= item.tickets;
    if (ticket < 0) return item;
  }
  throw new Error("pickWeighted needs at least one item with tickets");
}

/** One item, each equally likely. */
export function pickUniform<T>(items: T[], random: Random): T {
  const item = items[Math.floor(random() * items.length)];
  if (item === undefined) throw new Error("pickUniform needs at least one item");
  return item;
}

/** An integer in [min, max], each equally likely. */
export function rollInt(min: number, max: number, random: Random): number {
  return min + Math.floor(random() * (max - min + 1));
}

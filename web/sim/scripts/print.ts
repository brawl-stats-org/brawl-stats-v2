// What each command prints: the CLI's only formatting. The frontend formats the same data its own way.

import {
  CATALOG,
  containerName,
  expected,
  lootPool,
  rarityName,
  sourceOf,
  type CatalogEntry,
  type LootRow,
  type Note,
  type Reference,
  type Run,
  type Totals,
} from "../src/index.ts";

/** The game calls them buffies; the data, "Buddy". */
const label = (type: string) => (type === "Buddy" ? "Buffie" : type);

const relabel = (totals: Totals) =>
  Object.fromEntries(Object.entries(totals).map(([type, value]) => [label(type), value]));

const round = (totals: Totals) =>
  Object.fromEntries(Object.entries(totals).map(([type, value]) => [label(type), Math.round(value * 100) / 100]));

const percent = (chance: number) => `${Math.round(chance * 10000) / 100}%`;

/** "Epic Brawler", "Gadget": the reward, with its rarity when it has one. */
function rewardText(type: string, rarity: number | undefined): string {
  return rarity === undefined ? label(type) : `${rarityName(rarity)} ${label(type)}`;
}

const notes = (list: Note[], verb: string) =>
  list.map(({ type, rarity, count, fallback }) => {
    const what = rewardText(type, rarity);
    return fallback === undefined
      ? `${count} ${what}`
      : `${count} ${what} ${verb} ${fallback.amount} ${fallback.type} each`;
  });

export function printCatalog(reference: Reference): void {
  for (const entry of CATALOG) {
    let status = "ok";
    try {
      sourceOf(reference, entry);
    } catch (error) {
      status = `MISSING: ${(error as Error).message}`;
    }
    console.log(`${entry.id.padEnd(24)} ${entry.name.padEnd(24)} ${status}`);
  }
}

/** "50 ", "20-30 ", or nothing for an item (a brawler, a skin). */
function amountText({ min, max }: LootRow["amount"]): string {
  if (max === 0) return "";
  return min === max ? `${min} ` : `${min}-${max} `;
}

/** A loot row as text: its chance, what it gives, and what it gives instead if owned. */
function lootCells(row: LootRow): [string, string, string] {
  const what = amountText(row.amount) + rewardText(row.type, row.rarity);
  const owned = row.fallback === undefined ? "" : `if owned: ${row.fallback.amount} ${row.fallback.type}`;
  return [percent(row.chance), what, owned];
}

export function printLoot(reference: Reference, entry: CatalogEntry): void {
  console.log(`${entry.name}: chance of each reward at least once per opening\n`);
  const pool = lootPool(reference, sourceOf(reference, entry));
  // One width for every table of the pool, so the fallbacks line up across rarities.
  const width = Math.max(...pool.flatMap(({ rows }) => rows.map((row) => lootCells(row)[1].length)));
  for (const { container, chance, drops, rows } of pool) {
    console.log(chance === 1 ? containerName(container) : `${containerName(container)}: ${percent(chance)}`);
    if (drops !== undefined) {
      const splits = drops.map(({ count, chance }) => `${count} drop${count === 1 ? "" : "s"} ${percent(chance)}`);
      console.log(`  splits into: ${splits.join(", ")}`);
    }
    for (const row of rows) {
      const [odds, what, owned] = lootCells(row);
      console.log(`  ${odds.padStart(7)}  ${what.padEnd(width)}  ${owned}`.trimEnd());
    }
  }
}

export function printExpected(reference: Reference, entry: CatalogEntry, n: number): void {
  console.log(`${n} x ${entry.name}, on average, before fallbacks:`);
  console.log(round(expected(reference, sourceOf(reference, entry), n)));
}

/** `account`: who opened them, as the header says it ("a new account", a tag). */
export function printRun(reference: Reference, entry: CatalogEntry, run: Run, n: number, seed: number, account: string): void {
  console.log(`${n} x ${entry.name}, from ${account}, seed ${seed}\n`);
  const drops = Object.values(run.opened).reduce((sum, k) => sum + k, 0);
  const split = drops === n ? "" : `, ${drops} after Chaos Drop splits`;
  const rarityOf = (name: string) => reference.containers.find((c) => c.name === name)?.rarity ?? Infinity;
  const opened = Object.entries(run.opened).sort(([a], [b]) => rarityOf(a) - rarityOf(b));
  console.log(`opened (${n}${split}):`, Object.fromEntries(opened.map(([c, k]) => [containerName(c), k])));
  console.log("received:", relabel(run.totals));
  const gained: Totals = {};
  for (const { type } of run.gained) gained[label(type)] = (gained[label(type)] ?? 0) + 1;
  console.log("new to the account:", gained);
  console.log("fell back:", notes(run.fallbacks, "gave"));
  console.log("not checked (counted as new):", notes(run.unchecked, "would give, if owned,"));
}

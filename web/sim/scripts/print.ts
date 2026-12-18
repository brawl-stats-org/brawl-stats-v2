// What each command prints: the CLI's only formatting. The frontend formats the same data its own way.

import {
  CATALOG,
  containerName,
  expected,
  lootPool,
  rarityName,
  rewardName,
  sourceOf,
  type CatalogEntry,
  type Fallback,
  type LootRow,
  type Note,
  type Reference,
  type Run,
  type Totals,
} from "../src/index.ts";

/** A titled table: `rows` of cells, the first one a number, and `lines` of text above them. */
type Section = { title: string; lines?: string[]; rows: string[][] };

/**
 * Prints the sections with one set of column widths, so their columns line up: the first
 * column right-aligned (numbers), the others left-aligned.
 */
function printSections(sections: Section[]): void {
  const allRows = sections.flatMap((section) => section.rows);
  const columns = Math.max(0, ...allRows.map((row) => row.length));
  const widths = Array.from({ length: columns }, (_, i) => Math.max(...allRows.map((row) => row[i]?.length ?? 0)));
  for (const { title, lines = [], rows } of sections) {
    console.log(`\n${title}`);
    for (const line of lines) console.log(`  ${line}`);
    if (rows.length === 0) console.log("  none");
    for (const row of rows) {
      const cells = row.map((cell, i) => (i === 0 ? cell.padStart(widths[i]!) : cell.padEnd(widths[i]!)));
      console.log(`  ${cells.join("  ")}`.trimEnd());
    }
  }
}

/** 61,000 or 0.27: rounded to 2 decimals, with thousands separators. */
const amount = (value: number) => value.toLocaleString("en-US", { maximumFractionDigits: 2 });

const percent = (chance: number) => `${Math.round(chance * 10000) / 100}%`;

/** "Epic Brawler", "Gadget": the reward, with its rarity when it has one. */
function rewardText(type: string, rarity: number | undefined): string {
  return rarity === undefined ? rewardName(type) : `${rarityName(rarity)} ${rewardName(type)}`;
}

const fallbackText = (fallback: Fallback) => `${amount(fallback.amount)} ${rewardName(fallback.type)}`;

/** One row per reward type: the amount, then the name. */
const totalsRows = (totals: Totals) =>
  Object.entries(totals).map(([type, value]) => [amount(value), rewardName(type)]);

/** One row per note: the count, the reward, then `ifOwned` and the fallback. */
const noteRows = (notes: Note[], ifOwned: string) =>
  notes.map(({ type, rarity, count, fallback }) => [
    amount(count),
    rewardText(type, rarity),
    fallback === undefined ? "" : `${ifOwned} ${fallbackText(fallback)} each`,
  ]);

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
  return min === max ? `${amount(min)} ` : `${amount(min)}-${amount(max)} `;
}

export function printLoot(reference: Reference, entry: CatalogEntry): void {
  console.log(`${entry.name}: chance of each reward at least once per opening`);
  const sections = lootPool(reference, sourceOf(reference, entry)).map(({ container, chance, drops, rows }) => {
    const splits = drops?.map(({ count, chance }) => `${count} drop${count === 1 ? "" : "s"} ${percent(chance)}`);
    return {
      title: chance === 1 ? containerName(container) : `${containerName(container)}: ${percent(chance)}`,
      lines: splits === undefined ? [] : [`splits into: ${splits.join(", ")}`],
      rows: rows.map((row) => [
        percent(row.chance),
        amountText(row.amount) + rewardText(row.type, row.rarity),
        row.fallback === undefined ? "" : `if owned: ${fallbackText(row.fallback)}`,
      ]),
    };
  });
  printSections(sections);
}

export function printExpected(reference: Reference, entry: CatalogEntry, n: number): void {
  console.log(`${amount(n)} x ${entry.name}`);
  printSections([
    { title: "on average, before fallbacks", rows: totalsRows(expected(reference, sourceOf(reference, entry), n)) },
  ]);
}

/** `account`: who opened them, as the header says it ("a new account", a tag). */
export function printRun(reference: Reference, entry: CatalogEntry, run: Run, n: number, seed: number, account: string): void {
  console.log(`${amount(n)} x ${entry.name}, from ${account}, seed ${seed}`);

  const drops = Object.values(run.opened).reduce((sum, count) => sum + count, 0);
  const rarityOf = (name: string) => reference.containers.find((c) => c.name === name)?.rarity ?? Infinity;
  const opened = Object.entries(run.opened).sort(([a], [b]) => rarityOf(a) - rarityOf(b));

  const gained: Totals = {};
  for (const { type } of run.gained) gained[type] = (gained[type] ?? 0) + 1;

  printSections([
    {
      title: drops === n ? "opened" : `opened: ${amount(drops)} drops after Chaos Drop splits`,
      rows: opened.map(([container, count]) => [amount(count), containerName(container)]),
    },
    { title: "received", rows: totalsRows(run.totals) },
    { title: "new to the account", rows: totalsRows(gained) },
    { title: "fell back", rows: noteRows(run.fallbacks, "gave") },
    { title: "not checked, counted as new", rows: noteRows(run.unchecked, "if owned, would give") },
  ]);
}

// Runs the simulator on the local data/: data/reference/ and the latest raw snapshot.
// One subcommand per function, like `uv run reference <command>`: see USAGE below.
// Raw snapshots keep the official ids; player artifacts keep names only.

import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { parseArgs, type ParseArgsConfig } from "node:util";
import { gunzipSync } from "node:zlib";

import {
  CATALOG,
  collectionOf,
  containerName,
  expected,
  fullCollection,
  lootPool,
  newAccount,
  randomSeed,
  rarityName,
  simulate,
  sourceOf,
  type ApiPlayer,
  type CatalogEntry,
  type LootRow,
  type Note,
  type Reference,
  type Totals,
} from "../src/index.ts";

const DATA = join(import.meta.dirname, "..", "..", "..", "data");

function readJson<T>(...path: string[]): T {
  return JSON.parse(readFileSync(join(DATA, ...path), "utf-8")) as T;
}

function latestSnapshotPlayer(tag: string): ApiPlayer {
  const folder = join(DATA, "raw", "snapshots");
  const latest = readdirSync(folder).filter((f) => f.endsWith(".json.gz")).sort().at(-1);
  if (latest === undefined) throw new Error(`no snapshot in ${folder}`);
  const snapshot = JSON.parse(gunzipSync(readFileSync(join(folder, latest))).toString("utf-8")) as {
    players: (ApiPlayer & { tag: string })[];
  };
  const player = snapshot.players.find((p) => p.tag === tag);
  if (player === undefined) throw new Error(`${tag} is not in ${latest}`);
  console.log(`collection of ${tag} from ${latest}`);
  return player;
}

function listCatalog(): void {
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

/** The game calls them buffies; the data, "Buddy". */
const label = (type: string) => (type === "Buddy" ? "Buffie" : type);

const relabel = (totals: Totals) =>
  Object.fromEntries(Object.entries(totals).map(([type, value]) => [label(type), value]));

const round = (totals: Totals) =>
  Object.fromEntries(Object.entries(totals).map(([type, value]) => [label(type), Math.round(value * 100) / 100]));

const notes = (list: Note[], verb: string) =>
  list.map(({ type, rarity, count, fallback }) => {
    const what = rarity === undefined ? label(type) : `${rarityName(rarity)} ${label(type)}`;
    return fallback === undefined
      ? `${count} ${what}`
      : `${count} ${what} ${verb} ${fallback.amount} ${fallback.type} each`;
  });

const reference: Reference = {
  containers: readJson("reference", "reward_containers.json"),
  rolls: readJson("reference", "reward_rolls.json"),
  brawlers: readJson("reference", "brawler_stats.json"),
  kits: readJson("reference", "brawler_kits.json"),
  buffies: readJson("reference", "buffies.json"),
};
const USAGE = `usage: npm run sim -- <command>

  -h, --help                    this help, also after a command
  list                          the catalog, checked against data/reference/
  loot <id>                     each reward and its chance per opening
  expected <id> [--openings N]  the exact average of N openings (default 1), before fallbacks
  simulate <id> [--openings N] [--seed S] [--account TAG | full]
                                one seeded run (a random seed by default, printed: pass it back
                                with --seed to replay the run). Account: a player tag (latest
                                raw snapshot), full (owns everything), or a new account by default

  e.g. npm run sim -- simulate random-chaos-drop --openings 100 --seed 42 --account '#8URYQ02P9'`;

/** Like argparse: the usage on stderr, exit code 2. */
function fail(message: string): never {
  console.error(`${message}\n\n${USAGE}`);
  process.exit(2);
}

function catalogEntry(id: string): CatalogEntry {
  const entry = CATALOG.find((e) => e.id === id);
  if (entry === undefined) fail(`${id} is not in the catalog: run \`npm run sim -- list\` to list it`);
  return entry;
}

/** The arguments of a subcommand: `ids` positionals (catalog ids), then its flags. */
function args(ids: number, options: ParseArgsConfig["options"] = {}) {
  let parsed;
  try {
    parsed = parseArgs({ args: process.argv.slice(3), options, allowPositionals: true, strict: true });
  } catch (error) {
    fail((error as Error).message);
  }
  if (parsed.positionals.length !== ids) fail(`${command} takes ${ids === 0 ? "no" : ids} catalog id`);
  return { entry: ids === 0 ? undefined : catalogEntry(parsed.positionals[0]!), flags: parsed.values };
}

function wholeNumber(value: unknown, flag: string, min = 1): number {
  const n = Number(value);
  if (!Number.isInteger(n) || n < min) fail(`--${flag} must be a whole number from ${min}, not ${String(value)}`);
  return n;
}

const percent = (chance: number) => `${(Math.round(chance * 10000) / 100).toString()}%`;

/** A loot row as text: its chance, what it gives, and what it gives instead if owned. */
function lootCells({ type, amount, rarity, fallback, chance }: LootRow): [string, string, string] {
  const value = amount.max === 0 ? "" : amount.min === amount.max ? `${amount.min} ` : `${amount.min}-${amount.max} `;
  const what = rarity === undefined ? label(type) : `${rarityName(rarity)} ${label(type)}`;
  const owned = fallback === undefined ? "" : `if owned: ${fallback.amount} ${fallback.type}`;
  return [percent(chance), `${value}${what}`, owned];
}

function printLoot(entry: CatalogEntry): void {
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

function printExpected(entry: CatalogEntry, n: number): void {
  console.log(`${n} x ${entry.name}, on average, before fallbacks:`);
  console.log(round(expected(reference, sourceOf(reference, entry), n)));
}

function printSimulate(entry: CatalogEntry, n: number, seed: number, tag: string | undefined): void {
  const source = sourceOf(reference, entry);
  const collection =
    tag === undefined
      ? newAccount()
      : tag === "full"
        ? fullCollection(reference)
        : collectionOf(latestSnapshotPlayer(tag));
  const run = simulate(reference, collection, source, n, seed);
  const account = tag === undefined ? "a new account" : tag === "full" ? "a full account" : tag;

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

const command = process.argv[2];

if (process.argv.slice(2).some((arg) => arg === "-h" || arg === "--help")) {
  console.log(USAGE);
} else if (command === "list") {
  args(0);
  listCatalog();
} else if (command === "loot") {
  printLoot(args(1).entry!);
} else if (command === "expected") {
  const { entry, flags } = args(1, { openings: { type: "string", default: "1" } });
  printExpected(entry!, wholeNumber(flags.openings, "openings"));
} else if (command === "simulate") {
  const { entry, flags } = args(1, {
    openings: { type: "string", default: "1" },
    seed: { type: "string", default: String(randomSeed()) },
    account: { type: "string" },
  });
  const account = flags.account as string | undefined;
  const openings = wholeNumber(flags.openings, "openings");
  printSimulate(entry!, openings, wholeNumber(flags.seed, "seed", 0), account);
} else {
  fail(command === undefined ? "a command is required" : `unknown command: ${command}`);
}

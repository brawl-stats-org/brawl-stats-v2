// Runs the simulator on the local data/: data/reference/ and the latest raw snapshot.
//   npm run sim                             lists the catalog, checked against data/reference/
//   npm run sim -- <catalog id> [openings] [seed] [player tag | full]
//   npm run sim -- random-chaos-drop 100 42 '#8URYQ02P9'   from that account
//   npm run sim -- ultra-chaos-drop 10                      from a brand-new account
//   npm run sim -- random-starr-drop 10 1 full              from an account that owns everything
// Raw snapshots keep the official ids; player artifacts keep names only.

import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { gunzipSync } from "node:zlib";

import {
  CATALOG,
  collectionOf,
  containerName,
  expected,
  fullCollection,
  newAccount,
  rarityName,
  simulate,
  sourceOf,
  type ApiPlayer,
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
const [id, openings = "1", seed = "1", tag] = process.argv.slice(2);

if (id === undefined) {
  listCatalog();
} else {
  const entry = CATALOG.find((e) => e.id === id);
  if (entry === undefined) throw new Error(`${id} is not in the catalog: run \`npm run sim\` to list it`);
  const source = sourceOf(reference, entry);
  const n = Number(openings);
  const collection =
    tag === undefined
      ? newAccount()
      : tag === "full"
        ? fullCollection(reference)
        : collectionOf(latestSnapshotPlayer(tag));
  const run = simulate(reference, collection, source, n, Number(seed));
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
  console.log("\nexpected on average, before fallbacks:", round(expected(reference, source, n)));
}

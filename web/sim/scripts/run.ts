// The simulator's command line, on the local data/. One subcommand per function, like
// `uv run reference <command>`: see USAGE below.

import { parseArgs, type ParseArgsConfig } from "node:util";

import {
  CATALOG,
  collectionOf,
  fullCollection,
  newAccount,
  randomSeed,
  simulate,
  sourceOf,
  type CatalogEntry,
  type Collection,
  type Reference,
} from "../src/index.ts";
import { latestSnapshotPlayer, readReference } from "./data.ts";
import { printCatalog, printExpected, printLoot, printRun } from "./print.ts";

const USAGE = `usage: npm run sim -- <command>

  -h, --help                    this help, also after a command
  list                          the catalog, checked against data/reference/
  loot <id>                     each reward and its chance per opening
  expected <id> [--openings N]  the exact average of N openings (default 1), before fallbacks
  simulate <id> [--openings N] [--seed S] [--account TAG | full]
                                one seeded run (a random seed by default, printed: pass it back
                                with --seed to replay the run). Account: a player tag (latest
                                raw snapshot), full (owns everything), or a new account by default

  e.g. npm run sim -- simulate random-chaos-drop --openings 100 --seed 42 --account 8uryq02p9`;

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

/**
 * A player tag as the API writes it, typed in any case and without its # (no shell quoting).
 * Letter O is read as zero, like normalize_tag in pipelines/src/player/tracked.py.
 */
function normalizeTag(typed: string): string {
  const tag = typed.trim().toUpperCase().replaceAll("O", "0");
  return tag.startsWith("#") ? tag : `#${tag}`;
}

/** The account `--account` names, and how the output calls it. */
function account(reference: Reference, typed: string | undefined): { collection: Collection; name: string } {
  if (typed === undefined) return { collection: newAccount(), name: "a new account" };
  if (typed === "full") return { collection: fullCollection(reference), name: "a full account" };
  const tag = normalizeTag(typed);
  const { player, snapshot } = latestSnapshotPlayer(tag);
  console.log(`collection of ${tag} from ${snapshot}`);
  return { collection: collectionOf(player), name: tag };
}

const command = process.argv[2];

/** Runs the command. The reference is read after the arguments: -h and their errors need no data/. */
function main(): void {
  if (process.argv.slice(2).some((arg) => arg === "-h" || arg === "--help")) {
    console.log(USAGE);
    return;
  }
  switch (command) {
    case "list": {
      args(0);
      printCatalog(readReference());
      return;
    }
    case "loot": {
      const { entry } = args(1);
      printLoot(readReference(), entry!);
      return;
    }
    case "expected": {
      const { entry, flags } = args(1, { openings: { type: "string", default: "1" } });
      printExpected(readReference(), entry!, wholeNumber(flags.openings, "openings"));
      return;
    }
    case "simulate": {
      const { entry, flags } = args(1, {
        openings: { type: "string", default: "1" },
        seed: { type: "string", default: String(randomSeed()) },
        account: { type: "string" },
      });
      const openings = wholeNumber(flags.openings, "openings");
      const seed = wholeNumber(flags.seed, "seed", 0);
      const reference = readReference();
      const { collection, name } = account(reference, flags.account as string | undefined);
      const run = simulate(reference, collection, sourceOf(reference, entry!), openings, seed);
      printRun(reference, entry!, run, openings, seed, name);
      return;
    }
    default:
      fail(command === undefined ? "a command is required" : `unknown command: ${command}`);
  }
}

// Like the pipeline commands: functions throw, the entry point prints the error and exits with 1.
try {
  main();
} catch (error) {
  console.error(`error: ${(error as Error).message}`);
  process.exit(1);
}

// Reads the local data/: data/reference/ and the raw snapshots.
// Raw snapshots keep the official ids; player artifacts keep names only.

import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { gunzipSync } from "node:zlib";

import type { ApiPlayer, Reference } from "../src/index.ts";

const DATA = join(import.meta.dirname, "..", "..", "..", "data");

function readReferenceFile<T>(name: string): T {
  const path = join(DATA, "reference", name);
  if (!existsSync(path)) throw new Error(`${path} is missing: run \`uv run reference derive\``);
  return JSON.parse(readFileSync(path, "utf-8")) as T;
}

/** Everything the simulator reads from data/reference/. */
export function readReference(): Reference {
  return {
    containers: readReferenceFile("reward_containers.json"),
    rolls: readReferenceFile("reward_rolls.json"),
    brawlers: readReferenceFile("brawler_stats.json"),
    kits: readReferenceFile("brawler_kits.json"),
    buffies: readReferenceFile("buffies.json"),
  };
}

/** A player of the latest raw snapshot, and the snapshot's file name. */
export function latestSnapshotPlayer(tag: string): { player: ApiPlayer; snapshot: string } {
  const folder = join(DATA, "raw", "snapshots");
  const snapshot = readdirSync(folder)
    .filter((file) => file.endsWith(".json.gz"))
    .sort()
    .at(-1);
  if (snapshot === undefined) throw new Error(`no snapshot in ${folder}`);
  const content = gunzipSync(readFileSync(join(folder, snapshot))).toString("utf-8");
  const { players } = JSON.parse(content) as { players: (ApiPlayer & { tag: string })[] };
  const player = players.find((p) => p.tag === tag);
  if (player === undefined) throw new Error(`${tag} is not in ${snapshot}`);
  return { player, snapshot };
}

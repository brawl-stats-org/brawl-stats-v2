// Reads the local data/: data/reference/ and the raw snapshots.
// Raw snapshots keep the official ids; player artifacts keep names only.

import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { gunzipSync } from "node:zlib";

import type { ApiPlayer, Reference } from "../src/index.ts";

const DATA = join(import.meta.dirname, "..", "..", "..", "data");

function readJson<T>(...path: string[]): T {
  return JSON.parse(readFileSync(join(DATA, ...path), "utf-8")) as T;
}

/** Everything the simulator reads from data/reference/. */
export function readReference(): Reference {
  return {
    containers: readJson("reference", "reward_containers.json"),
    rolls: readJson("reference", "reward_rolls.json"),
    brawlers: readJson("reference", "brawler_stats.json"),
    kits: readJson("reference", "brawler_kits.json"),
    buffies: readJson("reference", "buffies.json"),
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

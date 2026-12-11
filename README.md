# Brawl Stats v2

[![CI](https://github.com/brawl-stats-org/brawl-stats-v2/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/brawl-stats-org/brawl-stats-v2/actions/workflows/ci.yml)

A stats site for a small group of Brawl Stars players: a club and a few friends, 17 players
today. Its core is **history**: how accounts, brawlers and results change over time, which
the game cannot show. The official API has no past, it only returns a player's current
profile and their last 25 battles, so the project collects them continuously and keeps
everything since March 2026.

It is the rewrite of [brawl-stats](https://github.com/louisbgl/brawl-stats) (v1), which
started as a way to explore the API and stored its data by committing it to the repository.
v2 is built to be maintained.

## Status

- **Collection** runs on a VM: every tracked player's battles every 30 minutes, their
  profiles once a day. Every response is kept raw, forever.
- **Artifacts**, the files the site will load, are rebuilt from the raw data after each
  collection and served from Cloudflare R2: every battle with every player in it and the
  end-of-game stats, each player's history, and the game's reference data (brawlers, items,
  maps, texts) from the Brawlify dump.
- **The site** is not started yet. The first page planned is the history viewer.

## How it works

```
official Brawl Stars API ──> player fetch ──> raw battlelogs, snapshots ──> player derive ───┐
                              (VM, cron)       (kept forever)                                ├──> R2 ──> site
Brawlify dump (game data) ──> reference fetch ─> raw dumps ───────────────> reference derive ┘
```

Two pipelines, one per source, each in three steps: **fetch** what the source has now, keep
it **raw**, **derive** the files the site reads from all the raw data. Derived files are
never patched: when they are wrong they are rebuilt, and a new kind of file covers every day
already collected. There is no server and no database: the site reads static files, and the
whole thing runs within the Oracle Cloud and R2 free tiers. Why it is built this way:
[decisions/0000-project-foundations.md](docs/decisions/0000-project-foundations.md).

## Repository

| | |
|---|---|
| `pipelines/src/player/` | collection from the official API, player artifacts |
| `pipelines/src/reference/` | the Brawlify dump, reference data |
| `pipelines/src/common/` | what both share: paths, storage, logging, the command contract |
| `pipelines/scripts/` | the VM's orchestrator and deploy, data checks, one-off migrations |
| `pipelines/tests/` | the tests, no network, no real player data |
| `docs/` | how each part works and why |
| `web/` | the site (not started) |

`data/` is git-ignored: R2 is its backup.

## Getting started

```bash
uv sync           # Python environment, through uv
uv run pytest     # the tests
```

Then [CONTRIBUTING.md](CONTRIBUTING.md) for how we work (issues, branches, commits, pull
requests), [docs/commands.md](docs/commands.md) for every command, and
[docs/README.md](docs/README.md) for the docs index.

## License

The code is under the [MIT license](LICENSE). It covers this repository only: the game's
content (names, data, images) belongs to Supercell, and the reference data comes from
[Brawlify](https://brawlify.com).

This material is unofficial and is not endorsed by Supercell. For more information see
Supercell's Fan Content Policy: [www.supercell.com/fan-content-policy](https://www.supercell.com/fan-content-policy).

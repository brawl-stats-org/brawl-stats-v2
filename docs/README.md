# Documentation

brawl-stats is a stats site for a small, fixed group of Brawl Stars players, built on the
history of their accounts and battles. What it is and why it is built this way:
[decisions/0000-project-foundations.md](decisions/0000-project-foundations.md).

## The two pipelines

Two pipelines feed the site, one per data source. Both follow the same layering: raw data
as the source returned it, kept forever; derived data built from it by one command,
deterministically; the front, which only loads derived files from R2.

```
                 player data                          reference data
                 (official Brawl Stars API)           (BrawlAPI dump, "Brawlify")

[1] RAW          data/raw/{battlelogs,snapshots}/     data/raw/brawlify/
  ↓              player derive                        reference derive
[2] DERIVED      data/artifacts/                      data/reference/
  ↓
[3] FRONTEND     loads both from R2 (artifacts/, reference/)
```

Each derived layer can be rebuilt from its raw layer alone, at any time. Derived data is
never patched: when it is wrong, it is rebuilt.

How the code is split between the two (packages, `common`, commands):
[decisions/0001-pipeline-code-layout.md](decisions/0001-pipeline-code-layout.md).

## Storage layout

`data/` is git-ignored. R2 is both what the front reads and the backup of `data/`: a
remote key is the path relative to `data/`.

### Local (`data/`)

```
data/
  ├── raw/
  │   ├── battlelogs/  # player fetch: one file per UTC day
  │   ├── snapshots/   # player fetch: one file per UTC day
  │   └── brawlify/    # BrawlAPI dump (reference fetch)
  │       ├── csv/ ... # Current dump
  │       ├── etags.json
  │       └── history/ # Archived dumps, irreplaceable
  ├── build/brawlify/  # Intermediates of reference derive, never served
  ├── artifacts/       # player derive, served (gzipped JSON)
  │   ├── accounts.json.gz
  │   ├── players/{TAG}.json.gz
  │   ├── battles/{YYYY-MM}.json.gz
  │   └── names.json.gz
  ├── reference/       # reference derive, served
  └── pipeline.log     # every pipeline command logs here
```

### R2

```
brawl-stats-v2/
  ├── raw/
  │   ├── battlelogs/         # today's file uploaded after each collection
  │   ├── snapshots/
  │   └── brawlify/history/   # Archived BrawlAPI dumps, add-only (exist nowhere else)
  │       ├── index.json
  │       └── <run>/...
  ├── artifacts/              # replaced whole after each derive, served to the front
  └── reference/              # Mirror of data/reference/ (reference derive), served to the front
```

`artifacts/` and `reference/` are mirrored in place (`common.storage.mirror_dir`): every
file is uploaded, then what is gone locally is deleted. Each upload replaces one file at
once, so a reader always finds a complete set; an upload that stops halfway leaves new and
old files side by side, never a broken one (a file new in that run, a new player or month,
is missing until it is uploaded), and the next run catches up.

## Joining player data to reference data

Reference data is keyed by **id**. Rule: the official API id equals the `id` Brawlify puts
on each csv row (`fileId × 1 000 000 + row index`, the prefix names the table). The mapping
per API field, and its traps (join modes on `event.modeId`, never on the `mode` string), are
in `reference/data/brawlapi.md`.

The player artifacts store **ids only** (brawlers, items, gears, skins, maps, modes:
decision record 0003), so the site can link them to the reference data directly. Names come
from the reference data, with `names.json.gz` as a fallback for ids it does not have yet
(`player/artifacts.md`). Nothing joins the two in code: by decision 0001, a join would live
in its own package, not in either pipeline.

## Index

| where | read it when |
|---|---|
| [commands.md](commands.md) | you want to run the tests, coverage, the checks CI runs, or a script |
| [decisions/](decisions/) | you want to know why something is the way it is |
| [player/](player/README.md) | you work on the player pipeline: collection, artifacts, the official API |
| [reference/](reference/README.md) | you work on the reference data |
| [VM_DEPLOYMENT.md](VM_DEPLOYMENT.md) | you deploy, read the logs, or recover the VM's data |
| [ORACLE_CLOUD_VM.md](ORACLE_CLOUD_VM.md) | you need the host: SSH, proxy, firewall, console |

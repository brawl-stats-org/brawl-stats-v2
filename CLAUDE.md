# Development Guidelines

## Repository Map

Two pipelines feed one site. Both follow the RAW -> DERIVED -> FRONTEND layering of
`docs/README.md`.

| | player data | reference data |
|---|---|---|
| source | official Brawl Stars API (`docs/player/official-api.md`) | BrawlAPI dump (Brawlify) |
| code | `pipelines/src/player/`, one CLI: `uv run player` | `pipelines/src/reference/`, one CLI: `uv run reference` |
| raw | `data/raw/{battlelogs,snapshots}/` | `data/raw/brawlify/` |
| derived | `data/artifacts/` (`player derive`) | `data/reference/` (`reference derive`) |
| R2 | `raw/`, `artifacts/` | `raw/brawlify/history/`, `reference/` |
| docs | `docs/player/` | `docs/reference/` (start with `overview.md`) |

- Shared: `pipelines/src/common/` (paths, storage, logging, the command contract), one
  installed package (`pyproject.toml`, `uv.lock`), CI (`.github/workflows/ci.yml`) gating
  the VM deploy. How the code is split: `docs/decisions/0001-pipeline-code-layout.md`.
- Commands (setup, the checks CI runs, tests, coverage, mutation testing, data scripts, which
  scripts are one-offs): `docs/commands.md`.
- Glue: `pipelines/scripts/vm.py` runs both pipelines through their CLIs (`fetch`,
  `derive`, `upload`); the packages never import each other, only `common`.
- The two do not join in code: both are keyed by the same ids, and the site links them.
  See "Joining player data to reference data" in `docs/README.md`.
- `data/` is git-ignored; R2 is its backup. `web/` is the frontend (not started).
- VM: `docs/VM_DEPLOYMENT.md` (deploy, cron, recovery), `docs/ORACLE_CLOUD_VM.md` (host).

## Conventions

Follow [CONTRIBUTING.md](CONTRIBUTING.md): branches, Conventional Commits, issues (type,
label, size and estimate, board status), pull requests, the checks to run before pushing,
code and docs conventions. Every command: [docs/commands.md](docs/commands.md).

On top of it, for an assistant:

- **Commits**: one line, no body or footer, never a co-author or AI attribution line (in
  commits, pull requests, issues or comments).
- **Staging**: always ask which files to stage before committing. Do not auto-stage.
- **Explain before acting**: for a non-trivial change to files or to git state, say what you
  will do first, unless given full control. A deliberate pace beats rushed decisions that
  need undoing.
- **Docs**: ask before creating or substantially changing documentation.
- **Issues**: set every field CONTRIBUTING.md lists when creating one; ask when one is
  unclear.

## GitHub recipes

Use the `gh` CLI for issues and pull requests. Repo: `brawl-stats-org/brawl-stats-v2`.

**Type**: `gh issue edit <n> --type Bug` (org-level types: `Task`, `Bug`, `Feature`, `Epic`).

**Epic**: the type alone does not link sub-issues. Link one with
`gh api -X POST repos/brawl-stats-org/brawl-stats-v2/issues/<epic>/sub_issues -F sub_issue_id=<id>`,
where `<id>` is the child's `id` (`gh api repos/brawl-stats-org/brawl-stats-v2/issues/<n> --jq .id`).

**Size and estimate** are org issue fields (the sidebar's "Fields"). `gh issue edit` cannot
set them; use GraphQL (no `project` scope needed):

```bash
id=$(gh api repos/brawl-stats-org/brawl-stats-v2/issues/<n> --jq .node_id)
gh api graphql -f query="mutation{setIssueFieldValue(input:{issueId:\"$id\",issueFields:[
  {fieldId:\"IFSS_kgDOAvQXmg\",singleSelectOptionId:\"<size option>\"},
  {fieldId:\"IFN_kgDOAvQXmw\",numberValue:<estimate>}]}){clientMutationId}}"
```

Size options: `S` `IFSSO_kgDOBSvDRA`, `M` `IFSSO_kgDOBSvDRQ`, `M++` `IFSSO_kgDOBSvDRg`,
`L` `IFSSO_kgDOBSvDRw`, `XL` `IFSSO_kgDOBSvDSA`, `Ongoing` `IFSSO_kgDOBSvDSQ`.
`Priority` (optional, rarely set) works the same way: field `IFSS_kgDOAvPuOQ`, options
`Urgent` `IFSSO_kgDOBSt6oQ`, `High` `IFSSO_kgDOBSt6og`, `Medium` `IFSSO_kgDOBSt6ow`, `Low`
`IFSSO_kgDOBSt6pA`. List the fields again with
`organization(login:"brawl-stats-org"){issueFields(first:20){...}}`.

**Board** "Brawl Stats" (project 1; `gh` needs the `project` scope: `gh auth refresh -s project`).
A new issue is not always on it right away: add it (`gh project item-add 1 --owner
brawl-stats-org --url <issue url>`, which prints the item id), then set its status. The
project's own `Size`, `Estimate (d)` and `Priority` fields are unused: ignore them.

```bash
gh project item-edit --project-id PVT_kwDOFQ7XNs4Bqfix --id <item id> \
  --field-id PVTSSF_lADOFQ7XNs4Bqfixzho2cco --single-select-option-id <status>
```

Status options: `Backlog` `026efafa`, `Ready` `5977e4e3`, `In progress` `7fdf173c`,
`In review` `01c34acd`, `Done` `ddea6525`.

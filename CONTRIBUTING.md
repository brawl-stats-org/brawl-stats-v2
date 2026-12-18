# Contributing

How we work on brawl-stats: setting up, branches and commits, issues and pull requests, and
the conventions the code and the docs follow. How the project fits together is in
[docs/README.md](docs/README.md); every command is in [docs/commands.md](docs/commands.md).

## Setup

```bash
uv sync                  # the virtual environment, from uv.lock
cp .env.template .env    # only for what talks to the API, R2 or ntfy
uv run pytest            # everything should pass
```

Python goes through [uv](https://docs.astral.sh/uv/) for everything: running, adding a
dependency (`uv add`), creating the environment. No `pip`, no `python -m venv`.

## Issues

Every piece of work is an issue in `brawl-stats-org/brawl-stats-v2`, on the "Brawl Stats"
project board. An issue has:

- a **type**: `Task`, `Bug`, `Feature`, or `Epic` for a group of issues (an epic lists its
  issues as sub-issues, and gets no size);
- a **label** for the area: `pipeline`, `reference-data`, `web`, `documentation`,
  `security`, ...;
- a **size** and its **estimate** in days, on a fixed scale: `S` 0.5, `M` 1, `M++` 1.5,
  `L` 2.5, `XL` 6 (`Ongoing` for a bucket of small recurring work, with no estimate);
- an **assignee**, and a **status** on the board: `Backlog` (known, not refined), `Ready`
  (refined, can start), `In progress`, `In review`, `Done`. Pushing a branch linked to the
  issue moves it to `In progress`, a pull request to `In review`, the merge to `Done`.

A **bug** says what was expected, what happened instead, and how to reproduce it. A
**feature** describes the feature, and the architectural changes when there are some.

## Branches and commits

Branches are named `type/description`: `feat/battle-artifacts`, `fix/artifact-upload`,
`docs/dev-commands`. Create them from the issue ("Create a branch" in its sidebar, or
`gh issue develop <n>`) so they are linked to it.

Commits follow [Conventional Commits](https://www.conventionalcommits.org/), on one line:

```
<type>(<optional scope>): <description>
```

| type | for |
|---|---|
| `feat` | a new feature |
| `fix` | a bug fix |
| `perf` | a performance improvement |
| `refactor` | a change of structure, no change of behavior |
| `test` | tests only |
| `docs` | documentation only |
| `chore` | maintenance: dependencies, configuration |

A scope helps when the type alone is vague: `feat(player):`, `fix(storage):`. Keep commits
small enough to review one by one: a pull request often reads best commit by commit.

## Pull requests

Everything reaches `main` through a pull request, squashed on merge, except a very small
urgent hotfix. A pull request:

- says what it changes and **why**, in a few short paragraphs;
- closes its issue (`Closes #n`), which almost every pull request has;
- is merged green: CI runs the lint, the formatting, the type check and the tests, and a
  merge to `main` deploys to the VM ([decisions/0002-auto-deploy.md](docs/decisions/0002-auto-deploy.md)).

The `main-protection` ruleset enforces this: no push to `main` without a pull request, and
no merge until the checks and the title check pass. Repository admins can bypass it, for the
hotfix. It is kept in [.github/rulesets/main.json](.github/rulesets/main.json); after a change
to that file is merged, apply it:

```bash
gh api -X PUT repos/brawl-stats-org/brawl-stats-v2/rulesets/27103238 --input .github/rulesets/main.json
```

Run the same checks before pushing:

```bash
uv run ruff check . && uv run ruff format --check . && uv run basedpyright --warnings && uv run pytest
```

Dependent pull requests are stacked: each one is based on the branch of the one before.

Reviewers are requested automatically from [.github/CODEOWNERS](.github/CODEOWNERS): the
player pipeline is @louisbgl's, the reference pipeline @lucaspujol's, everything else both.

## Code

- **Test by risk, not by percentage.** Tests come from what the code must do (decision
  records, docs, docstrings), not from what it does, and use no network and no real player
  data: [decisions/0004-testing-policy.md](docs/decisions/0004-testing-policy.md).
- **Comments** explain what the code cannot: an algorithm, a non-obvious rule, why a strange
  choice is right. Not what a line plainly does. Public modules, classes and functions get a
  docstring.
- **Smaller, focused files** over large ones, and no duplicated logic: look for an existing
  helper before writing one.
- **Pipeline commands** follow one contract ([decisions/0001-pipeline-code-layout.md](docs/decisions/0001-pipeline-code-layout.md)):
  functions raise on failure, and the command's entry point catches the error, logs it to
  `data/pipeline.log` and exits with 1. `--notify-errors` and `--notify-success` send ntfy
  notifications: an error says which command, doing what, and the error; a success gives
  the run's stats.
- **Reference data** has its own conventions on top of these (ids and text tokens, what
  goes in a derived file): [docs/reference/overview.md](docs/reference/overview.md).
- **Data** is never edited by hand: raw files are kept as the API returned them, everything
  else is rebuilt from them ([decisions/0000-project-foundations.md](docs/decisions/0000-project-foundations.md)).

## Docs

- `docs/` explains how each part works and why: [docs/README.md](docs/README.md) is the
  index. A change to how something works updates its doc in the same pull request; a new
  component gets one.
- A choice that shapes the project gets a **decision record** in `docs/decisions/`: the
  context, the decision, the alternatives considered and why they were rejected. The index,
  the rules and the template are in [docs/decisions/README.md](docs/decisions/README.md).
- Write for a reader who was not there: short paragraphs of plain prose, the reason next to
  the rule, numbers measured on real data with their date.

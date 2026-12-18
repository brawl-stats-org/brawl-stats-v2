# Decision records

One file per choice that shapes the project: what we picked, what else we looked at, and what
it costs us. A record is for a reader who was not there when the choice was made.

## Index

| # | Decision | Status | Date |
|---|---|---|---|
| [0000](0000-project-foundations.md) | Project foundations | Accepted | 2026-11-27 |
| [0001](0001-pipeline-code-layout.md) | Pipeline code layout | Accepted | 2026-11-26 |
| [0002](0002-auto-deploy.md) | Auto-deploy of main to the VM | Accepted | 2026-11-13 |
| [0003](0003-player-artifact-format.md) | Player artifact format | Accepted | 2026-12-04 |
| [0004](0004-testing-policy.md) | Testing policy | Proposed | 2026-12-03 |
| [0005](0005-reward-simulator.md) | Reward simulator | Proposed | 2026-12-18 |

A new record adds its row here in the same pull request, and a change of status updates it.

## Rules

- **Never delete a record.** When we change our mind, write a new one, set the old one to
  `Superseded by 00XX`, and link both ways.
- **Every record names at least one bad consequence.** A choice that costs nothing is not a
  decision.
- **Alternatives are rejected for this project**, not "bad in general": say what in our
  situation rules them out.
- **Proposed is temporary.** Code built on a proposed record is a reason to accept it, or to
  say in the record what is still open.

## Template

Copy this into `docs/decisions/00XX-<slug>.md`. Drop `Revisit when` if nothing would make us
reconsider; add a section when the decision needs one (measurements, limitations).

```md
# 00XX: <Decision in a few words>

- **Status**: Proposed | Accepted | Superseded by 00YY
- **Date**: YYYY-MM-DD
- **Deciders**: names
- **Implemented by**: #n

What this record says, and what it leaves to other docs or issues.

## Context

What we need and why it has to be decided now.

## Decision

What we picked, and the reasons that decided it.

## Alternatives considered

Each option, and why it does not fit this project.

## Consequences

The good, and the bad we accept: for each bad one, how we live with it.

## Revisit when

What would make us reconsider.
```

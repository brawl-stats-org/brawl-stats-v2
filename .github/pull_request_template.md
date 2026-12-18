<!--
The title becomes the commit on main (squash merge): Conventional Commits, on one line.
  e.g. feat(player): add the club history artifact
       fix(storage): retry a failed upload
Types: feat, fix, perf, refactor, test, docs, chore
-->

## Summary

<!-- What changed and why. -->

## How to test

<!-- Steps a reviewer can follow to see it work: commands, files to open, what to expect. -->

1.

## Checklist

- [ ] Ran the checks locally: `uv run ruff check . && uv run ruff format --check . && uv run basedpyright --warnings && uv run pytest`
- [ ] Docs updated if needed (`docs/`, a decision record, CONTRIBUTING.md)
- [ ] No secrets, tokens or real player data committed

## Related

Closes #

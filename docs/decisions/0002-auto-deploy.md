# 0002: Auto-deploy of main to the VM

- **Status**: Accepted
- **Date**: 2026-11-13
- **Deciders**: Lucas
- **Implemented by**: #92, #93

This record says how a merge to `main` reaches the VM, why it works this way, and what it
does not cover. It is written after the fact. The day-to-day operations (crontab, logs,
rollback commands) are in `docs/VM_DEPLOYMENT.md`.

## Context

The VM runs the pipelines from a git checkout, by cron. Before this, it was updated by
hand. Before the 2026-11-13 cutover, prod even ran a two-month-old copy of the files.

We wanted every merge to `main` to reach the VM without manual steps, but only once it
passes the checks.

## Decision

### How it works

```
merge to main
  -> CI (.github/workflows/ci.yml): ruff check, pytest
       green -> CI moves the `deploy` branch to that commit
       red   -> `deploy` does not move
  -> cron on the VM, at :15 and :45 (pipelines/scripts/vm_deploy.sh)
       vm.py running -> skip, try again in 30 min
       otherwise     -> git fetch origin deploy, git merge --ff-only
  -> the next :00 / :30 run uses the new code (`uv run` syncs uv.lock)
```

### Why each piece

- **The VM pulls, GitHub does not push.** The repo is public, so the VM fetches over HTTPS
  with no credentials. GitHub holds no SSH key to prod: a leaked CI secret cannot reach
  the VM.
- **A `deploy` branch, moved only by CI.** It points to the last commit that passed the
  checks. The VM never follows `main` directly, so a red commit never reaches it.
- **Cron at :15 and :45.** Collection runs at :00 and :30. These are the dead windows in
  between, so code never changes under a running pipeline. A deploy lands 15 minutes before
  the next run, which leaves time to edit the crontab when the new code needs it. It ran at
  :25 and :55 until 2026-12-03, which left only 5 minutes (#110).
- **Skip while `vm.py` runs.** A run can overrun its window. The deploy waits for the next
  window instead of swapping code mid-run.
- **Fast-forward only.** The VM never merges or resolves anything. A local commit on the VM
  blocks the deploy, and git's error lands in the log, instead of a silent merge.
- **The script body is a function.** Bash reads a script as it runs. `git merge` rewrites
  `vm_deploy.sh` itself, so the whole file must be parsed before git touches it.
- **Rollback is a revert on `main`.** It goes through the same path as any change: CI,
  then `deploy`, then the VM. No special procedure on the VM.

## Consequences and limitations

- **The gate is only as good as the tests.** CI runs `ruff check` and `pytest`. The
  reference golden tests skip in CI (the dump is not versioned). Collection and artifact
  generation have no test yet: the smoke test planned in #92 is not done.
- **Every green merge is a deploy.** There is no staging and no manual approval.
- **Up to 30 minutes of delay**, more if a `vm.py` run blocks a window. The only shortcut
  is running `vm_deploy.sh` by hand ("Deploy now" in `docs/VM_DEPLOYMENT.md`).
- **No alert.** A deploy, a skip or a failed fast-forward is only logged to
  `~/cron-v2.log`. Nothing is sent to ntfy.
- **No health check after a deploy.** A commit that passes CI but breaks on the VM shows
  up at the next pipeline run, through its own error notifications.
- **A rollback must pass CI too.** If the checks themselves are broken, the revert cannot
  reach the VM either.
- **History on `main` must not be rewritten.** CI moves `deploy` without force, and the VM
  only fast-forwards: a force-push on `main` would stop the deploy.
- **The VM's setup is not deployed.** The crontab, `.env` and the proxy are changed by hand
  on the VM ("What a deploy does not change" in `docs/VM_DEPLOYMENT.md`).

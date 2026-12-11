# VM Deployment Guide

How the pipelines run on the VM: cron, deployment, environment, logs, recovery. Why the
deployment works the way it does: [decisions/0002-auto-deploy.md](decisions/0002-auto-deploy.md). The host
itself (SSH, proxy, firewall, console) is in [ORACLE_CLOUD_VM.md](ORACLE_CLOUD_VM.md).

Every command below runs from the checkout, `/home/ubuntu/brawl-stats-v2-git`. Over a
non-interactive `ssh`, call uv by its full path, `/home/ubuntu/.local/bin/uv` (see
[PATH](#path-configuration-for-cron)).

---

## The Orchestrator

Cron runs `pipelines/scripts/vm.py`, which starts each step as a separate process (so a
crash or a memory peak in one step cannot take the others down) and reads its exit code:

```
vm.py
  ├─> player fetch --battlelogs [--remote-fallback]   then  player upload --battlelogs
  ├─> player fetch --snapshots                        then  player upload --snapshots
  ├─> player derive                                   then  player upload --artifacts
  └─> reference fetch/derive  # Reference data (--reference), runs even if collection failed
        └─> reference upload  # (--upload-r2)
```

The player steps, their order and what a failure does: `docs/player/commands.md`.
The reference steps: `docs/reference/commands.md`.

### R2 Preflight & Degraded Mode

Before collecting, `vm.py` checks that R2 answers (`common.storage.check_connection()`, a
one-key listing). It runs every time, even without `--upload-r2`, because battlelog
collection reads today's file from R2 when it is missing locally.

If R2 is unreachable (network, credentials, missing env), the run degrades to
**local-only** instead of aborting. The API only returns recent battles, so a skipped run
would lose data for good.

- Collection runs without `--remote-fallback`: if today's local file is missing, it starts
  empty.
- All uploads are skipped.
- One `R2 Unreachable` warning notification (with `--notify-errors`), otherwise logged.

The storage client fails fast (5 s connect, 30 s read timeout, 3 attempts), so an
unreachable R2 costs about 25 s once per run.

**Known gap**: if the local file is lost and R2 is down on the same run, the next upload
overwrites R2's file for the day with a partial one (#107).

---

## Cron Schedule

### Production Schedule (UTC)

The checkout is `/home/ubuntu/brawl-stats-v2-git` (a git clone of `main`; the crontab sets
`PATH` so `uv` resolves). Output goes to `/home/ubuntu/cron-v2.log`.

```bash
# Battlelogs every 30 minutes, except 21:00 (the daily run covers it)
*/30 * * * * [ "$(date +\%H\%M)" != "2100" ] && cd /home/ubuntu/brawl-stats-v2-git && uv run pipelines/scripts/vm.py --battlelogs --upload-r2 --notify-errors >> /home/ubuntu/cron-v2.log 2>&1

# Daily battlelogs + snapshots + reference data at 21:00 UTC
0 21 * * * cd /home/ubuntu/brawl-stats-v2-git && uv run pipelines/scripts/vm.py --battlelogs --snapshots --reference --upload-r2 --notify-errors >> /home/ubuntu/cron-v2.log 2>&1

# Deploy: fast-forward to origin/deploy between collection runs
15,45 * * * * /home/ubuntu/brawl-stats-v2-git/pipelines/scripts/vm_deploy.sh >> /home/ubuntu/cron-v2.log 2>&1
```

The check on the first line compares hour and minute: it skips 21:00 only. Checking the
hour alone would skip 21:30 too (#110).

The v1 collection (`collect-battlelogs.sh`, `collect-snapshots.sh`) runs from the same
crontab and is unrelated: never edit its lines. Everything else in `/home/ubuntu`:
`docs/ORACLE_CLOUD_VM.md`.

### Viewing Current Schedule

```bash
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 'crontab -l'
```

---

## Deployment

A merge to `main` reaches the VM on its own: CI moves the `deploy` branch once the checks
pass, and `vm_deploy.sh` fast-forwards the checkout to it at `:15` and `:45`. How it works,
why, and what it does not cover:
[decisions/0002-auto-deploy.md](decisions/0002-auto-deploy.md).

### Reading the deploy log

`vm_deploy.sh` writes to `cron-v2.log`, only when something happens:

| line | meaning |
|---|---|
| `deploy: <commit> (was <commit>)` | new code deployed, used from the next `:00`/`:30` run |
| `deploy: vm.py running, skipped` | a run was in progress, retried at the next window |
| a git error (`fatal: Not possible to fast-forward`) | the checkout has a local commit: see below |

No line means nothing new to deploy.

```bash
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 'grep "deploy:\|fatal" /home/ubuntu/cron-v2.log | tail -5'
```

### Which commit runs

```bash
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 \
  'git -C /home/ubuntu/brawl-stats-v2-git log --oneline -1'
```

Compare with the `deploy` branch on GitHub. The checkout stays on its local `main`, and only
`deploy` is fetched, so `git status` says "ahead of origin/main": that is expected.

### Deploy now

Runs the same script as cron. It still skips if `vm.py` is running.

```bash
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 \
  '/home/ubuntu/brawl-stats-v2-git/pipelines/scripts/vm_deploy.sh'
```

### Rollback

Revert the commit on `main`. CI moves `deploy` to the revert, the VM follows at the next
window. Nothing to do on the VM.

### When the fast-forward fails

Someone committed on the VM. Look at what the commit is before removing it:

```bash
cd /home/ubuntu/brawl-stats-v2-git
git log --oneline origin/deploy..HEAD   # the local commits
git diff origin/deploy                  # what they change
```

If it is worth keeping, recreate it as a PR from your machine. Then align the checkout:
`git reset --hard origin/deploy`. This drops the local commits for good.

### What a deploy does not change

A deploy only updates the code. These are changed by hand on the VM:
- the crontab (`crontab -e`): a new cron line or flag
- `.env`: a new variable
- the proxy (`brawl-proxy.service`)

When the new code needs a crontab change (a renamed `vm.py` flag, say), edit the crontab
after the `deploy:` line shows up in `cron-v2.log` and before the next `:00`/`:30` run: a
15-minute window. Before the deploy, the old code would reject the new crontab; after the
run, the new code has already rejected the old one.

Dependencies need nothing: `uv run` syncs them from `uv.lock` on the next run.

---

## Environment Setup

### Required Environment Variables

`/home/ubuntu/brawl-stats-v2-git/.env` (git-ignored: recreating the checkout means copying
it over). Template: `.env.template`. `vm.py` and every pipeline command (`player`, `reference`) read it from the
repository root, whatever the working directory.

```bash
# Brawl Stars API: one of the two
BRAWL_STARS_PROXY_URL=http://...      # production: the proxy on the VM (see below)
# BRAWL_STARS_API_TOKEN=your_token    # direct API access, used only without a proxy URL

# R2 Storage (Cloudflare)
R2_ENDPOINT=https://<account_id>.r2.cloudflarestorage.com
R2_ACCESS_KEY_ID=your_access_key
R2_SECRET_ACCESS_KEY=your_secret_key
R2_BUCKET_NAME=brawl-stats

# ntfy Notifications (optional)
NTFY_TOPIC=your_topic_name
```

**Obtaining credentials:**
- Brawl Stars API: https://developer.brawlstars.com (whitelist VM IP: `129.151.245.132`)
- R2: Cloudflare dashboard → R2 → Manage R2 API Tokens
- ntfy: https://ntfy.sh (create topic for notifications)

### Proxy Dependency

v2 does not call the Brawl Stars API directly: its `.env` has `BRAWL_STARS_PROXY_URL` and
no token. The proxy is the v1-era Flask app at the home root (`/home/ubuntu/main.py`,
systemd unit `brawl-proxy.service`, gunicorn on port 8080), which adds the whitelisted
token to each request. Its token comes from `/home/ubuntu/.env` (the unit's
`EnvironmentFile`). **It must keep running when v1 is removed.** Locking it down and the v1
cleanup are tracked in #68 and #98.

### PATH Configuration for Cron

Cron runs with a minimal PATH. The crontab sets it on its first line, so the entries call
plain `uv`:

```bash
PATH=/home/ubuntu/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
```

Over a non-interactive `ssh` the PATH is minimal too: the commands below use the full
`/home/ubuntu/.local/bin/uv`.

---

## VM Orchestrator Usage

### Command-Line Flags

```bash
uv run pipelines/scripts/vm.py [FLAGS]

At least one:
  --battlelogs         Collect battlelogs
  --snapshots          Collect snapshots
  --reference          Fetch and derive the reference data (BrawlAPI dump), even if collection failed

Optional:
  --upload-r2          Upload raw files and artifacts to R2 (off by default)
  --notify-errors      Send ntfy notifications on errors
  --notify-success     Send ntfy notifications on success
  -v, --verbose        Verbose output
```

Without `--upload-r2`, nothing is written to R2; the R2 check and the battlelog fallback
still read from it.

### Common Operations

**Local run, no upload:**
```bash
uv run pipelines/scripts/vm.py --battlelogs -v
```

**Production run with uploads:**
```bash
uv run pipelines/scripts/vm.py --battlelogs --upload-r2 --notify-errors
```

**Full pipeline (snapshots + battlelogs + reference), as the daily run:**
```bash
uv run pipelines/scripts/vm.py --battlelogs --snapshots --reference --upload-r2 --notify-errors
```

**Manual trigger from local machine:**
```bash
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 \
  "cd /home/ubuntu/brawl-stats-v2-git && /home/ubuntu/.local/bin/uv run pipelines/scripts/vm.py --battlelogs --upload-r2"
```

---

## Monitoring & Logs

### Log Locations

**`/home/ubuntu/cron-v2.log`**: everything the runs print (each step's terminal output,
start and end of `vm.py`, durations) and the deploy lines.

**`/home/ubuntu/brawl-stats-v2-git/data/pipeline.log`**: every pipeline command logs its
start, its steps and its result here, with timestamps. The first place to look when a
step failed.

```bash
# Cron log (last 50 lines)
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 'tail -50 /home/ubuntu/cron-v2.log'

# Pipeline log (last 100 lines)
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 'tail -100 /home/ubuntu/brawl-stats-v2-git/data/pipeline.log'
```

### ntfy Notifications

With `--notify-errors`, each command notifies its own failure:

- title `<command> failed` (for example `player fetch failed`), message
  `Script: <command>` and the error
- `VM Pipeline Failed` if `vm.py` itself fails outside a step

Warnings, also with `--notify-errors`: `R2 Unreachable` (degraded mode), `API Maintenance`
(collection skipped), `Artifact Stage Skipped` (a `derive` stage had no raw input).

With `--notify-success`, `vm.py` sends `Pipeline Completed` with what was collected and
the duration.

**Subscribe to notifications:** install the ntfy app (or open `https://ntfy.sh/<topic>`)
and subscribe to the topic of `NTFY_TOPIC`.

---

## Error Handling & Recovery

### Automatic Recovery

**Storage errors:** every call to R2 that fails with a conflict (409), throttling (429)
or a server error (5xx) is sent again after 1, 2 and 4 seconds (`common.storage._retry`),
on top of boto3's own retries. Only an error that lasts through them fails the step.

**Artifact upload failure:** the artifacts are uploaded in place, one file at a time, and
nothing is deleted before every upload succeeded (`common.storage.mirror_dir`). A failed
upload leaves R2 with files from this run and the previous one, each complete: safe, the
next run uploads again. Nothing to clean up by hand.

**Collection or derive failure:** the run stops there, so artifacts are never built from
an incomplete collection. The step notifies its own error.

**Raw upload failure:** a warning only, the file is safe locally. The next run uploads
today's battlelog file again, and each upload also sends yesterday's file when R2 does not
have its final version (`player.upload.catch_up_raw_file`): a failed snapshot upload is
caught up by the next daily run, a failed last battlelog upload of a day by the next run.

### Manual Recovery

**If collection missed (API maintenance, VM down):**
```bash
# Battlelogs: Limited to last 25 battles per player (1-2 hour window)
# Snapshots: Can be collected any time (represents current state)

ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132
cd /home/ubuntu/brawl-stats-v2-git
/home/ubuntu/.local/bin/uv run pipelines/scripts/vm.py --battlelogs --snapshots --upload-r2
```

**If artifacts corrupted:**
```bash
# Regenerate from local raw data
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132
cd /home/ubuntu/brawl-stats-v2-git
/home/ubuntu/.local/bin/uv run player derive
/home/ubuntu/.local/bin/uv run player upload --artifacts --execute
```

**If local data lost (VM crash):**

`sync_from_r2.py` restores every synced prefix to the same path under `data/`: `raw/battlelogs/`, `raw/snapshots/`, `artifacts/`, `raw/brawlify/history/`, `reference/`. Other keys (e.g. a leftover `artifacts-backup-*/`) are skipped and counted. R2 is the source of truth: `--execute` downloads files missing locally **and** files that differ.

The current Brawlify dump (`data/raw/brawlify/` outside `history/`) is not on R2. The next `reference fetch` downloads it again and, finding no local copy, archives the whole dump once more (~15 MB, a duplicate run in `history/index.json`). Harmless.

```bash
# Download from R2
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132
cd /home/ubuntu/brawl-stats-v2-git
/home/ubuntu/.local/bin/uv run pipelines/scripts/sync_from_r2.py --execute

# Regenerate artifacts
/home/ubuntu/.local/bin/uv run player derive
/home/ubuntu/.local/bin/uv run player upload --artifacts --execute
```

---

## Troubleshooting

### Collection failing with 403/401 errors

API token expired or IP not whitelisted. The token lives in the **proxy's** env file, not in the v2 checkout (see [Proxy Dependency](#proxy-dependency)):
1. Create new API key at https://developer.brawlstars.com with IP `129.151.245.132`
2. Update the proxy's env file and restart it:
   ```bash
   ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132
   nano /home/ubuntu/.env  # Update BRAWL_STARS_API_TOKEN (EnvironmentFile of brawl-proxy.service)
   sudo systemctl restart brawl-proxy
   ```

### R2 upload failing

Check that the R2 variables are set (prints the names only, not the secrets):
```bash
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132
cd /home/ubuntu/brawl-stats-v2-git
grep -o "^R2_[A-Z_]*=" .env
```

Verify credentials in Cloudflare dashboard.

### Cron not running

Check cron status:
```bash
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132
systemctl status cron
```

View recent cron executions:
```bash
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 'grep CRON /var/log/syslog | tail -20'
```

### "uv: command not found" in cron

The crontab's `PATH` line is missing or wrong: see [PATH](#path-configuration-for-cron).

---

## Safety Features

- **Dry run by default**: `player upload` and `reference upload` only print what they would
  send unless given `--execute`; `vm.py` only uploads with `--upload-r2`.
- **Backup restoration**: the artifact upload backs up the remote artifacts first and
  restores them on failure.
- **Safe to re-run**: collection merges into today's file and deduplicates battles;
  `derive` always rebuilds from scratch, deterministically.

---

## Quick Reference Commands

```bash
# View cron schedule
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 'crontab -l'

# View recent cron executions
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 'tail -50 /home/ubuntu/cron-v2.log'

# View pipeline logs
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 'tail -100 /home/ubuntu/brawl-stats-v2-git/data/pipeline.log'

# Deployed commit, and deploy now
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 'git -C /home/ubuntu/brawl-stats-v2-git log --oneline -1'
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 '/home/ubuntu/brawl-stats-v2-git/pipelines/scripts/vm_deploy.sh'

# Manual collection trigger
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 \
  "cd /home/ubuntu/brawl-stats-v2-git && /home/ubuntu/.local/bin/uv run pipelines/scripts/vm.py --battlelogs --upload-r2"

# Check R2 sync status (dry run)
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 \
  "cd /home/ubuntu/brawl-stats-v2-git && /home/ubuntu/.local/bin/uv run pipelines/scripts/sync_from_r2.py"

# Regenerate artifacts
ssh -i ~/Downloads/ssh-key-2026-03-14.key ubuntu@129.151.245.132 \
  "cd /home/ubuntu/brawl-stats-v2-git && /home/ubuntu/.local/bin/uv run player derive"
```

# Cron

Manages scheduled cron jobs through a unified cron tool.

## What it does

A single `cron` tool consolidating the cron lifecycle with an `action` parameter:

- **create** — schedule a prompt to run on a recurring cron schedule.
- **list** — enumerate all scheduled jobs with their IDs and next fire times.
- **delete** — cancel a scheduled job by its ID.

## How to use

Use it for reminders, periodic reports, polling, or any task that must fire unattended at fixed times. Use a standard 5-field cron expression in local time, e.g. `0 9 * * *` (daily 9am) or `*/5 * * * *` (every 5 minutes). Each `create` prompt must be self-contained — the agent has no prior context at fire time, so include all needed details in the prompt.

**Not for:** one-shot delayed tasks (if a deferred-task tool is available), sub-minute scheduling, or jobs requiring prior conversation context.

## Configuration

None required. Jobs are persisted by the scheduler to `<data_root>/runtime/jobs.json`.

## Requirements

Bundled with Encre Agent; no extra setup and no external CLI binary (the plugin declares no `requires_bins`/`bootstrap`).

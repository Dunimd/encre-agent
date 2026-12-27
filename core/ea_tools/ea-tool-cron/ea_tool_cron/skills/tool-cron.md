---
name: tool-cron
description: "Manage Encre Agent scheduled jobs: create a recurring cron job from a prompt, list jobs with next fire times, delete a job by id."
hidden: true
context: inline
---

# tool-cron

One `cron` tool for the Encre Agent scheduler. Every scheduled job runs a self-contained prompt at fixed times — the agent has no prior conversation context when the job fires.

## When to Use

- Recurring reminders, periodic reports, polling, or any task that must run unattended at fixed times.
- Inspecting what is currently scheduled (ids, cron expression, next fire time).
- Cancelling a job that is no longer wanted.

## When NOT to Use

- One-shot delayed tasks when a deferred-task / `todo` mechanism fits better.
- Sub-minute scheduling — the scheduler evaluates standard 5-field cron expressions.
- Jobs that depend on the current conversation: the prompt must carry all needed details.
- Something runnable by a script right now — use `bash` instead of scheduling it.

## Actions and Parameters

| Parameter | Type | Required | Description |
|---|---|---|---|
| `action` | string enum | yes | `create`, `list`, or `delete`. |
| `cron` | string | `create` | Standard 5-field cron expression in local time (minute hour day-of-month month day-of-week). Examples: `0 9 * * *` (daily 09:00), `*/5 * * * *` (every 5 minutes). Invalid expressions are rejected before scheduling. |
| `prompt` | string | `create` | Self-contained prompt executed at each fire time; include all context the run needs. |
| `name` | string | no | Human-readable label; defaults to `Unnamed job`. |
| `job_id` | string | `delete` | Job id obtained from `list`. |

## Return Values

- `create`: `{"status": "scheduled", "job_id": "...", "name": "...", "cron": "...", "prompt_preview": "..."}` — or an `Error: ...` string when `cron`/`prompt` is missing or the expression is invalid.
- `list`: `{"jobs": [...], "total": N}`. Each job carries `id`, `name`, `state`, `schedule_type`, `prompt_preview`, `created_at`, and — when applicable — `cron`, `next_fire`, `fire_at`, `last_fired`, `fail_count`. `next_fire` is only present while the job is `PENDING`. Timestamps follow the user's timezone, date format and 12/24-hour settings.
- `delete`: `{"status": "cancelled", "job_id": "..."}` or `{"status": "not_found", ...}` when the id is unknown or already cancelled.

## Notes

- The scheduler is created on demand and persists jobs to `<data_root>/runtime/jobs.json`, so jobs survive restarts.
- `list` is read-only and concurrency-safe; `create`/`delete` mutate scheduler state and are treated as destructive.
- Cron expressions and fire times use the configured local timezone — check it before scheduling time-sensitive jobs.

## Example

```json
{ "action": "create", "name": "Daily usage report", "cron": "0 9 * * *", "prompt": "Summarize the tool-usage counters for the last 24 hours and write a short report." }
```

```json
{ "action": "list" }
```

```json
{ "action": "delete", "job_id": "job_123" }
```

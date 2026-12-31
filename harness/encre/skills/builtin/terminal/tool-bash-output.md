---
name: tool-bash-output
description: Read new incremental output from a background shell started by bash with run_in_background=true.
hidden: true
context: inline
---

## When to Use
- Stream progress from a long-running build, test run, or dev server started with `bash(run_in_background=true)`
- Check whether a background shell produced new output or exited
- Use `wait: true` with `wait_seconds` to block for output instead of polling in a tight loop

## When NOT to Use
- Foreground commands: they return output directly
- One-shot commands: use `bash` without `run_in_background`
- Listing shells when you forgot the id: use `bash_list`

## Key Parameters
- `id` (required): shell id returned by `bash(run_in_background=true)`
- `wait` (optional, default false): wait for new output or shell exit
- `wait_seconds` (optional, default 5, max 60): maximum wait when `wait=true`

## Behavior
- Returns only output accumulated since the last read for that shell id; output is incremental and is not returned again
- Waits up to `wait_seconds` when `wait=true`; returns early on new output or exit
- Credentials in output are masked before returning

## Pitfalls
- Polling repeatedly with `wait=false` burns tokens; prefer `wait=true` for long tasks
- Do not use `process_kill` on background shells; use `bash_kill` so session bookkeeping is cleaned up

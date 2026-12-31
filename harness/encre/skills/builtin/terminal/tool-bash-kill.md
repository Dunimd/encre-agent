---
name: tool-bash-kill
description: Stop a background shell started by bash with run_in_background=true, by shell id.
hidden: true
context: inline
---

## When to Use
- Stop a dev server, watcher, or long-running build started with `bash(run_in_background=true)`
- Free a background shell id that is no longer needed

## When NOT to Use
- Foreground commands: they finish or timeout on their own
- Arbitrary system processes: use `process_kill` with a pid from `process_list`
- System services or containers: use their own management commands

## Key Parameters
- `id` (required): shell id to stop (from `bash_list` or the original `bash` result)
- `force` (optional, default false): escalate to hard kill if graceful termination does not stop the shell

## Behavior
- Stops the managed background shell and clears its session record/output
- Returns the kill result; errors for unknown shell ids

## Pitfalls
- Try `force=false` first for a clean shutdown; use `force=true` only if the shell ignores graceful termination
- On Windows, child processes may survive a non-forced kill

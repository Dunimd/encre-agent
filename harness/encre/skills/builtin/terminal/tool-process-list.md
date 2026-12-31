---
name: tool-process-list
description: List system processes with pid, ppid, name, status and memory usage; filter by name and sort by memory, name or pid.
hidden: true
context: inline
---

## When to Use
- Find a process id before calling `process_kill`
- Check whether an app or service is running, or investigate memory usage

## When NOT to Use
- Background shells started by `bash(run_in_background=true)`: use `bash_list` to get their shell ids

## Key Parameters
- `filter` (optional): case-insensitive substring matched against process name
- `limit` (optional, default 50, max 200): maximum entries returned
- `sort` (optional, default `memory`): `memory`, `name` or `pid`

## Behavior
- Returns `count` (filtered total before limit) and `processes` entries with `pid`, `ppid`, `name`, `status`, `memory_percent`
- Default sort is memory descending; ties break by pid
- Snapshot only; protected system entries may hide details

## Pitfalls
- Pass `filter` instead of scanning a long process list
- Process names may be truncated or inaccessible for protected processes

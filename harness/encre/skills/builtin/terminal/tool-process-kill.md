---
name: tool-process-kill
description: Terminate a system process by pid, including its child processes, with graceful termination first and optional force escalation.
hidden: true
context: inline
---

## When to Use
- Stop a stuck application, leaked daemon, or process found via `process_list`
- Stop a process tree when the parent and children must all exit

## When NOT to Use
- Background shells started by `bash(run_in_background=true)`: use `bash_kill` so session bookkeeping is cleaned up
- System services or containers: use their management commands
- The agent's own processes or protected pids: these are refused

## Key Parameters
- `pid` (required): process id to terminate
- `force` (optional, default false): escalate to hard kill after a short grace period for survivors

## Behavior
- Sends graceful termination to children and the process, waits up to 3 seconds, then force-kills survivors when `force=true`
- Returns pid, name, signalled pids, forced flag and survived pids
- Refuses pids 0, 1, 4 and the current process; errors for missing or access-denied processes

## Pitfalls
- Killing a parent takes down its children; confirm pid and name with `process_list` first
- Unsaved state in the target is lost; prefer graceful termination unless escalation is needed

---
name: tool-bash-list
description: List background shells tracked in the current session with their ids, commands, running state and exit codes.
hidden: true
context: inline
---

## When to Use
- Recover a shell id before calling `bash_output` or `bash_kill`
- Check which background shells are still running in this session

## When NOT to Use
- Foreground commands: they return directly
- System-wide process listing: use `process_list`

## Key Parameters
- None

## Behavior
- Returns all background shells tracked in this session, including exited shells until the session ends
- Each entry includes id, command, running flag and exit code when finished

## Pitfalls
- Shell ids are session-scoped and not portable across sessions
- Exited shells remain listed; remove them from your active set when done

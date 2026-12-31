---
name: tool-bash
description: Execute a shell command. Use for builds, installs, tests, dev servers and custom scripts; prefer dedicated file/search tools first.
hidden: true
context: inline
---

## When to Use
- Build, test, install dependencies, or run custom scripts (`npm run build`, `cargo build`, `pytest`, `make`)
- Start long-running dev servers or watchers with `run_in_background: true`
- Use a specific terminal when the task requires one (choose from the terminal names probed and reported at runtime)

## When NOT to Use
- Read a file -> `file_read`
- Write or replace a file -> `file_write`
- Edit a file -> `file_edit`
- Search file contents -> `grep`; find files -> `glob`
- Fetch a URL -> `web_fetch`
- Git operations -> `git` tool (use shell git only when the git tool cannot do it)

## Key Parameters
- `command` (required): shell command to run
- `terminal` (optional, default `"auto"`): `auto` uses the host-probed system default; explicit values are resolved against terminals actually discovered on this machine (no hardcoded list) and keep persistent sessions per `(terminal, cwd)` pair; if unavailable, the error reports the probed available terminals
- `cwd` (optional): working directory; defaults to the bound workspace, or the session files directory when no workspace is bound
- `timeout` (optional, default 120, max 600): seconds; on expiry the shell is terminated and `timed_out: true` is returned
- `run_in_background` (optional, default false): start in background and return `id`; use `bash_output`, `bash_kill`, `bash_list` to manage it
- `max_output_chars` (optional, default 30000): stdout/stderr truncation threshold

## Result Fields
- `exit_code`: real exit status; decide success from it rather than assuming 0
- `interrupted: true`: user stopped the command; `stdout` contains streamed output before stop
- `timed_out: true`: command outlived `timeout` and the shell was killed
- `stdout_truncated` / `stderr_truncated`: output was clipped; narrow the command instead of blindly raising the limit

## Permission Model
- Every command passes the permission gate before execution; dangerous commands may require user confirmation
- Outbound network policy and Git settings (branch prefix, force-push block) are enforced before spawn
- If a command is denied, do not rephrase it to bypass the gate; adjust the approach or explain to the user

## Best Practices
- Prefer dedicated tools; keep destructive commands explicit and narrow
- Probe with a small command before running a broad or expensive one
- Use `run_in_background` for servers and long builds; poll with `bash_output(wait=true)` instead of tight loops
- Use `bash_kill` for background shell ids, `process_kill` for arbitrary system PIDs

## Common Pitfalls
- Dev server in foreground blocks the turn: use `run_in_background: true`
- `&&`, `$?`, `export` semantics differ across terminal dialects; check the active terminal before relying on them
- Retrying after deny or repeated timeout without changing the approach

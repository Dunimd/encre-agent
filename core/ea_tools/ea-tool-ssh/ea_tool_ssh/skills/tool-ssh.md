---
name: tool-ssh
description: "Run commands or multi-line scripts, transfer files/directories over SFTP, manage remote paths, and scan/test SSH hosts."
hidden: true
context: inline
---

# tool-ssh

`ssh` uses Encre Agent's built-in asyncssh transport and SFTP for remote server work: execute a command (`exec`), run a script (`script`), push or pull files and directories (`upload`, `download`), manage remote paths (`ls`, `stat`, `mkdir`, `remove`, `rename`), verify reachability (`ping`), scan targets for SSH (`scan`), or list saved/local host aliases (`hosts`). Each call opens its own connection - this is not an interactive session.

## When to Use

- Inspect a remote host: uptime, disk, logs, service status - `action="exec"`.
- Deploy a built artifact or directory tree to a server - `action="upload"`.
- Retrieve logs or data files/directories - `action="download"`.
- Browse or manage remote filesystem paths - `action="ls"`, `stat`, `mkdir`, `remove`, `rename`.
- Test credentials and network reachability - `action="ping"`.
- Run a multi-step remote procedure - `action="script"` with a bash body.
- Discover SSH services on a host, CIDR, or IP range - `action="scan"`.
- See which saved Encre profiles or local `~/.ssh/config` aliases are available - `action="hosts"`.

## When NOT to Use

- Working in Docker on the same host - `docker` is simpler.
- Local shell commands - use `terminal`.
- Interactive shells, port forwarding, tunnels or long-running daemons - not supported.
- Copying between two remote hosts - stage locally.
- Huge network sweeps - `scan` is bounded to `max_hosts` (default 1024, max 4096).

## Key Parameters

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `action` | string | yes | `exec`, `script`, `ping`, `upload`, `download`, `ls`, `stat`, `mkdir`, `remove`, `rename`, `scan`, `hosts`. |
| `host` | string | except `hosts` | Hostname, FQDN, IP, saved Encre profile alias, or local `~/.ssh/config` `Host` alias. For `scan`: host, CIDR, IP range, or comma-separated targets. |
| `port` | integer | no | SSH port override; for `scan`, default probe port when `ports` is absent. |
| `ports` | string | no | Scan-only port list/ranges, e.g. `22`, `22,2222,8000-8010`. |
| `user` | string | no | Login user; overrides profile/config/default. |
| `key_file` | string | no | Private key path; overrides profile/config/default key. |
| `password` | string | no | Password auth; prefer keys when available. |
| `known_hosts_path` | string | no | Per-call known_hosts path override. |
| `command` | string | no | Remote command for `exec`. |
| `local_path` | string | no | Local file/directory for `upload` or download destination. |
| `remote_path` | string | no | Remote destination (upload/mkdir/rename source), source (download/stat), or path to list/remove. |
| `new_path` | string | no | New remote path for `rename`. |
| `content` | string | no | Bash script body for `script`. |
| `recursive` | boolean | no | Allow recursive directory removal for `remove`. |
| `concurrency` | integer | no | Scan parallel probes (1-256, default 64). |
| `max_hosts` | integer | no | Scan host expansion cap (1-4096, default 1024). |
| `timeout` | integer | no | Command/transfer timeout, or per-probe timeout seconds for `scan`. |

### Parameter Notes

- `exec` needs `command`; `script` needs `content`; `stat`/`ls`/`mkdir`/`remove` and `download` use `remote_path` (download defaults `local_path` to the remote basename); `rename` needs `remote_path` and `new_path`; transfers need `local_path` and `remote_path`.
- Settings -> SSH controls default user/port, timeouts, host-key policy, known_hosts path, default key path, and saved host profiles (`ssh_hosts`). Per-call values override them.
- Host resolution precedence: per-call arguments > saved Encre profile (`ssh_hosts`) > local `~/.ssh/config` (`Host`, `Include`, `HostName`, `User`, `Port`, `IdentityFile`, `UserKnownHostsFile`) > global Settings -> SSH defaults.
- `ssh_host_key_policy`: `accept-new` (trust and pin on first use; default), `strict` (reject unknown hosts), or `off` (skip verification).
- `upload`/`download` recurse automatically when the source path is a directory.
- Each action opens a fresh connection: no state or `cd` persistence between calls.

## Examples

```json
{
  "action": "exec",
  "host": "prod-web",
  "command": "systemctl is-active encre && tail -n 40 /var/log/encre/app.log",
  "timeout": 45
}
```

```json
{
  "action": "scan",
  "host": "192.168.1.0/24",
  "ports": "22,2222",
  "timeout": 2,
  "concurrency": 64
}
```

`prod-web` may be a saved Encre profile in `ssh_hosts` or a local `~/.ssh/config` `Host` alias.

## Best Practices

- Prefer `key_file` or a saved profile/local `~/.ssh/config` alias over `password`.
- Keep `exec` commands idempotent and quote arguments for the remote shell.
- Use `ping` as a cheap connectivity/auth check before a multi-step procedure.
- Use `hosts` first to discover available saved and local-config aliases.
- Use absolute remote paths. Use `recursive=true` deliberately with `remove`.

## Common Pitfalls

- `remove` on a directory requires `recursive=true`; otherwise it refuses.
- `script` runs `bash -s` with `set -e`; long-running processes may end when the connection closes - use `nohup`/`systemd-run` inside the script.
- Long transfers can hit the configured transfer timeout; raise `timeout` when needed.
- Unknown hosts fail under `strict` policy until added to known_hosts.
- `scan` only reports open TCP endpoints and SSH banners; it does not authenticate or run commands on discovered hosts.

## Anti-patterns

- Running interactive programs (`vim`, `top`, prompts) over `exec`.
- Passing root passwords in plaintext when keys exist.
- Assuming shell state persists across calls.
- Scanning networks you do not own or have authorization to probe.

## Pairing with Other Tools

- `terminal` - local commands before/after remote work.
- `docker` - container operations on the local host.
- `deploy` - higher-level artifact deployment.
- `file_read` / `file_write` - prepare scripts locally before `script` runs them.

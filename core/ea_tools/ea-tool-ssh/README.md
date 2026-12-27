# SSH

Runs commands, executes scripts, transfers files/directories, manages remote paths over SFTP, and discovers SSH hosts using Encre Agent's built-in asyncssh transport.

## What it does

A single `ssh` tool with 12 actions:

- **exec** - run a single command on the remote host.
- **script** - run a multi-line bash script remotely via `bash -s`.
- **ping** - verify connectivity, authentication, and remote command execution.
- **upload / download** - transfer files or recursive directory trees with SFTP.
- **ls / stat / mkdir / remove / rename** - inspect and manage remote paths over SFTP (`remove` supports `recursive=true`).
- **scan** - probe a host, CIDR, IP range, or comma-separated targets for open TCP ports and SSH banners (`ports`, `timeout`, `concurrency`, `max_hosts`).
- **hosts** - list saved Encre host profiles and literal `Host` aliases parsed from the local `~/.ssh/config`.

## How to use

Use it for remote server operations. `host` may be a hostname, IP, a saved Encre profile from Settings -> SSH, or a `Host` alias from the local `~/.ssh/config`. Resolution precedence is per-call arguments, then saved Encre profile, then local `~/.ssh/config`, then global SSH settings defaults. Per-call `user`, `port`, `key_file`, `password`, `known_hosts_path`, and `timeout` override saved values. Prefer key-based auth via `key_file` over `password`. It is not for interactive shells, port forwarding, or long-running daemons.

Local `~/.ssh/config` parsing supports `Host`, `Include`, `HostName`, `User`, `Port`, `IdentityFile`, and `UserKnownHostsFile` with literal aliases and wildcard defaults. It does not reuse existing interactive SSH sessions; every action opens a fresh connection.

## Configuration

All SSH defaults live in Encre Agent's canonical settings store and are edited in Settings -> SSH:

- default user and port;
- connect, command, and transfer timeouts;
- host-key policy (`accept-new`, `strict`, or `off`), known_hosts path, and default key path;
- saved host profiles (`ssh_hosts`), keyed by profile alias.

The tool reads the latest persisted settings on every call, so changes apply immediately without restarting the plugin.

## Requirements

Bundled with Encre Agent; the harness declares `asyncssh>=2.14`. No system `ssh`, `scp`, or `sshpass` binary is required.

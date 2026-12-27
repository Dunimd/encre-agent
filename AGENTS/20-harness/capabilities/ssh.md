# `harness/encre/capabilities/ssh.py`

**Purpose** - Native async SSH/SFTP service backed by `asyncssh`.

| Field | Value |
|---|---|
| Package | `encre.capabilities` |
| Source | [ssh.py](../../../harness/encre/capabilities/ssh.py) |
| Visibility | PUBLIC (plugins use the `encre.pluginapi.ssh` facade) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SSHError` | class | `class SSHError(RuntimeError)` | SSH operation failure before a result exists. | PUBLIC |
| `ssh_settings` | function | `def ssh_settings() -> dict[str, Any]` | Effective non-secret defaults from `config_store.load_config()`. | PUBLIC |
| `ssh_host_profiles` | function | `def ssh_host_profiles() -> dict[str, dict[str, Any]]` | Saved Encre host aliases without credential fields. | PUBLIC |
| `ssh_config_hosts` | function | `def ssh_config_hosts() -> dict[str, dict[str, Any]]` | Literal `Host` aliases parsed from local `~/.ssh/config`. | PUBLIC |
| `ssh_exec` | function | `async def ssh_exec(host, command, *, user="", port=0, key_file="", password="", known_hosts_path="", timeout=0, **_) -> dict[str, Any]` | Run a remote command; returns `exit_code`, `stdout`, `stderr`. | PUBLIC |
| `ssh_script` | function | `async def ssh_script(host, content, *, user="", port=0, key_file="", password="", known_hosts_path="", timeout=0, **_) -> dict[str, Any]` | Run a bash script with `bash -s`; returns `exit_code`, `output`. | PUBLIC |
| `ssh_ping` | function | `async def ssh_ping(host, *, user="", port=0, key_file="", password="", known_hosts_path="", timeout=0, **_) -> dict[str, Any]` | Verify connectivity/auth with `echo pong`. | PUBLIC |
| `ssh_upload` | function | `async def ssh_upload(host, local_path, remote_path, *, user="", port=0, key_file="", password="", known_hosts_path="", timeout=0, **_) -> dict[str, Any]` | SFTP upload of a file or recursive directory; returns byte count, resolved paths, `is_dir`. | PUBLIC |
| `ssh_download` | function | `async def ssh_download(host, remote_path, local_path="", *, user="", port=0, key_file="", password="", known_hosts_path="", timeout=0, **_) -> dict[str, Any]` | SFTP download of a file or recursive directory; defaults local path to remote basename. | PUBLIC |
| `ssh_ls` | function | `async def ssh_ls(host, remote_path=".", *, user="", port=0, key_file="", password="", known_hosts_path="", timeout=0, **_) -> dict[str, Any]` | List a remote directory over SFTP with entry metadata. | PUBLIC |
| `ssh_stat` | function | `async def ssh_stat(host, remote_path, *, user="", port=0, key_file="", password="", known_hosts_path="", timeout=0, **_) -> dict[str, Any]` | Stat a remote path over SFTP (`exists=False` when missing). | PUBLIC |
| `ssh_mkdir` | function | `async def ssh_mkdir(host, remote_path, *, user="", port=0, key_file="", password="", known_hosts_path="", timeout=0, **_) -> dict[str, Any]` | Create remote directory (including parents) over SFTP. | PUBLIC |
| `ssh_remove` | function | `async def ssh_remove(host, remote_path, *, recursive=False, user="", port=0, key_file="", password="", known_hosts_path="", timeout=0, **_) -> dict[str, Any]` | Remove a remote file, or directory tree with `recursive=True`. | PUBLIC |
| `ssh_rename` | function | `async def ssh_rename(host, remote_path, new_path, *, user="", port=0, key_file="", password="", known_hosts_path="", timeout=0, **_) -> dict[str, Any]` | Rename or move a remote path over SFTP. | PUBLIC |
| `ssh_scan` | function | `async def ssh_scan(host, *, port=22, ports="", timeout=0, concurrency=64, max_hosts=1024, **_) -> dict[str, Any]` | Probe hosts/CIDR/IP ranges/ports for open TCP endpoints and SSH banners. | PUBLIC |

## Behaviour

- Reads defaults every call from the canonical config store: `ssh_default_user`,
  `ssh_default_port`, `ssh_connect_timeout`, `ssh_command_timeout`,
  `ssh_transfer_timeout`, `ssh_host_key_policy`, `ssh_known_hosts_path`,
  `ssh_default_key_path`, and `ssh_hosts` profiles.
- `host` resolution precedence is per-call arguments > saved Encre profile
  (`ssh_hosts`) > local `~/.ssh/config` (supports `Host`, `Include`, `HostName`,
  `User`, `Port`, `IdentityFile`, `UserKnownHostsFile` with wildcard defaults) >
  global settings defaults. Explicit empty strings and `port <= 0` do not override.
- Host-key verification is performed in-service: `strict` rejects unknown hosts,
  `accept-new` pins the first seen key into `known_hosts`, `off` skips checks.
- Connection, command, and transfer timeouts wrap the asyncssh operation; all
  connections are closed on completion or failure.
- The config snapshot exposes `ssh_local_hosts` (top-level and inside `ui_settings`)
  by calling `ssh_config_hosts()`, so the desktop SSH panel can show local aliases
  without persisting them.
- `ssh_scan` expands comma-separated hosts/CIDRs/IP ranges with a `max_hosts`
  cap (1-4096), probes up to 64 ports with bounded concurrency, and reports open
  endpoints with SSH banner detection; it does not authenticate.

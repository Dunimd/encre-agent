# `harness/encre/capabilities/ssh_config.py`

**Purpose** - Local OpenSSH `~/.ssh/config` parsing and alias resolution helpers used by the SSH capability.

| Field | Value |
|---|---|
| Package | `encre.capabilities` |
| Source | [ssh_config.py](../../../harness/encre/capabilities/ssh_config.py) |
| Visibility | INTERNAL helpers; `ssh_config_hosts` is re-exported by `encre.capabilities.ssh` |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ssh_config_hosts` | function | `def ssh_config_hosts() -> dict[str, dict[str, Any]]` | Return literal `Host` aliases with resolved options from local OpenSSH config. | PUBLIC (re-exported) |
| `_local_ssh_config_path` | function | `def _local_ssh_config_path() -> Path` | Return `~/.ssh/config`. | INTERNAL |
| `_strip_ssh_comment` | function | `def _strip_ssh_comment(line: str) -> str` | Strip comments outside quotes and trim a config line. | INTERNAL |
| `_unquote_ssh_value` | function | `def _unquote_ssh_value(value: str) -> str` | Remove matching surrounding quotes from a directive value. | INTERNAL |
| `_parse_ssh_config_file` | function | `def _parse_ssh_config_file(path, blocks, seen, depth=0) -> None` | Parse `Host`, `Include` and supported options with include depth/cycle guards. | INTERNAL |
| `_local_ssh_config_blocks` | function | `def _local_ssh_config_blocks() -> list[dict[str, Any]]` | Parse the local config into `Host` blocks. | INTERNAL |
| `_match_host_pattern` | function | `def _match_host_pattern(alias: str, patterns: list[str]) -> bool` | Match a host alias against OpenSSH wildcard and negated patterns. | INTERNAL |
| `_resolve_local_alias` | function | `def _resolve_local_alias(alias, blocks=None) -> dict[str, Any]` | Resolve first-match `host`, `user`, `port`, `key_file`, and `known_hosts_path` for an alias. | INTERNAL |
| `_SSH_CONFIG_LINE_RE` | constant | `re.Pattern[str]` | Directive/options line pattern. | INTERNAL |

## Behaviour

- `Host` patterns are evaluated in file order with `fnmatchcase`; a matching negated pattern excludes the alias.
- `Include` expands user paths, sorts glob matches, ignores cycles via resolved-path tracking, and stops beyond depth 10.
- Supported directive keys per block are `hostname`, `user`, `port`, `identityfile`, `userknownhostsfile`; first occurrence wins within a block.
- `ssh_config_hosts` skips wildcard aliases and returns only aliases with a resolved concrete host.
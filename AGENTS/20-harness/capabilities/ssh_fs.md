# `harness/encre/capabilities/ssh_fs.py`

**Purpose** - Local filesystem helpers for the SSH capability.

| Field | Value |
|---|---|
| Package | `encre.capabilities` |
| Source | [ssh_fs.py](../../../harness/encre/capabilities/ssh_fs.py) |
| Visibility | INTERNAL (used by `encre.capabilities.ssh`) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `_local_tree_bytes` | function | `def _local_tree_bytes(path: Path) -> int` | Sum file sizes for a local file or directory tree, returning 0 for an unreadable file. | INTERNAL |

## Behaviour

- Directory walks skip unreadable entries and return the accumulated total on walk errors.
- Used by `ssh_upload` to report transferred byte counts.
# `harness/encre/pluginapi/fs.py`

**Purpose** — Sandbox-aware filesystem capability SDK facade.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 67 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 31 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [fs.py](../../../harness/encre/pluginapi/fs.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to the module that actually defines it (harness module `encre.*` or product
module `encre_agent.*`).

## Exports

| Name | Defined in |
|---|---|
| `FsDenied` | `encre.capabilities.fs` |
| `atomic_write` | `encre.capabilities.fs` |
| `compute_diff` | `encre.capabilities.fs` |
| `confine` | `encre.capabilities.fs` |
| `copy_file` | `encre.capabilities.fs` |
| `copy_tree` | `encre.capabilities.fs` |
| `ensure_private_dir` | `encre.capabilities.fs` |
| `exists` | `encre.capabilities.fs` |
| `file_lock` | `encre.capabilities.fs` |
| `file_size` | `encre.capabilities.fs` |
| `is_dir` | `encre.capabilities.fs` |
| `is_file` | `encre.capabilities.fs` |
| `is_writable` | `encre.capabilities.fs` |
| `iter_bytes` | `encre.capabilities.fs` |
| `list_dir` | `encre.capabilities.fs` |
| `makedirs` | `encre.capabilities.fs` |
| `move` | `encre.capabilities.fs` |
| `open_append` | `encre.capabilities.fs` |
| `read_bytes` | `encre.capabilities.fs` |
| `read_text` | `encre.capabilities.fs` |
| `remove` | `encre.capabilities.fs` |
| `remove_dir` | `encre.capabilities.fs` |
| `remove_tree` | `encre.capabilities.fs` |
| `rename` | `encre.capabilities.fs` |
| `temp_dir` | `encre.capabilities.fs` |
| `temp_file` | `encre.capabilities.fs` |
| `use_roots` | `encre.capabilities.fs` |
| `writable_roots` | `encre.capabilities.fs` |
| `write_bytes` | `encre.capabilities.fs` |
| `write_exclusive` | `encre.capabilities.fs` |
| `write_text` | `encre.capabilities.fs` |


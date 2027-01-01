# `harness/encre/memdir/_consolidation_common.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 81 lines |
| Tag | — |
| `__all__` | — |
| Source | [_consolidation_common.py](../../../harness/encre/memdir/_consolidation_common.py) |

## Exposed / public API

_None._

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.memdir.consolidation')` |
| `GRAY_ZONE_LO` | `0.45` |
| `GRAY_ZONE_HI` | `0.6` |
| `_EVOLUTION_DEFAULTS` | `{'env_app_scan': False, 'env_file_scan': False, 'env_file_exclude_paths': <platform system dirs>, ...}` |
| `_DEFAULT_ENV_FILE_EXCLUDES` | Platform system directories (Windows `%SystemRoot%`, Program Files, ProgramData; macOS `/System`, `/Library`, `/Applications`, `/private`, `/usr`, `/bin`, `/sbin`; Linux `/bin`, `/boot`, `/dev`, `/etc`, `/lib*`, `/proc`, `/run`, `/sbin`, `/sys`, `/usr`, `/var`) |
| `_default_env_file_excludes` | Builds the platform-specific default exclusion list; never excludes an entire drive |
| `_CONF_BANDS` | `(('fading', 0.0, 0.45), ('gray', 0.45, 0.6), ('established', 0.6, 0.8), ('solid…` |
| `_BELIEF_FLOW_DAYS` | `14` |
| `_EVOLUTION_TREE_MAX_NODES` | `200` |

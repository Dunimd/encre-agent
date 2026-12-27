# `harness/encre/paths.py`

**Purpose** — Single source of truth for the Encre on-disk data root.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 94 lines |
| Tag | — |
| `__all__` | — |
| Source | [paths.py](../../harness/encre/paths.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `set_data_root` | function | `def set_data_root(root: str \| Path \| None) -> None` | Set (or clear) the process-wide data root; an explicit value wins over `ENCRE_DATA_DIR`. | PUBLIC |
| `data_root` | function | `def data_root() -> Path` | Return the resolved data root without creating it. | PUBLIC |
| `get_data_dir` | function | `def get_data_dir(*parts: str, ensure: bool=True) -> Path` | Return a path inside the Encre data directory. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_DATA_DIR` | `Path('~/.dunimd/encre').expanduser()` |
| `_DATA_DIR_ENV_VAR` | `'ENCRE_DATA_DIR'` |
| `_INJECTED_ROOT` | `None` |

## Behaviour notes

- Root precedence: `set_data_root()` → `ENCRE_DATA_DIR` → built-in default.
- This module never writes on its own; `ensure=True` creates the directory only when the
  caller asks for it. The harness's own defaults never persist data — the product injects
  the data root and its encrypted persistence.

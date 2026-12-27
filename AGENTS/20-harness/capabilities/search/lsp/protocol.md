# `harness/encre/capabilities/search/lsp/protocol.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `capabilities.search.lsp` |
| Size | 78 lines |
| Tag | — |
| `__all__` | — |
| Source | [protocol.py](../../../../../harness/encre/capabilities/search/lsp/protocol.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `Position` | class | `class Position` | A zero-based (line, character) position in a text document. | PUBLIC |
| `Range` | class | `class Range` | A span between a start and end :class:`Position`. | PUBLIC |
| `Location` | class | `class Location` | A link to a symbol: a document URI plus a :class:`Range`. | PUBLIC |
| `Diagnostic` | class | `class Diagnostic` | A single diagnostic (error/warning/hint) reported for a range. | PUBLIC |
| `HoverResult` | class | `class HoverResult` | The result of a hover request, plus an optional source range. | PUBLIC |
| `LSPState` | class | `class LSPState` | Tracks whether LSP initialisation succeeded or failed. | PUBLIC |

## Classes

### `Position`

Visibility: **PUBLIC** · A zero-based (line, character) position in a text document.

| Field | Type | Default |
|---|---|---|
| `line` | `int` | `` |
| `character` | `int` | `` |

### `Range`

Visibility: **PUBLIC** · A span between a start and end :class:`Position`.

| Field | Type | Default |
|---|---|---|
| `start` | `Position` | `` |
| `end` | `Position` | `` |

### `Location`

Visibility: **PUBLIC** · A link to a symbol: a document URI plus a :class:`Range`.

| Field | Type | Default |
|---|---|---|
| `uri` | `str` | `` |
| `range` | `Range` | `` |

### `Diagnostic`

Visibility: **PUBLIC** · A single diagnostic (error/warning/hint) reported for a range.

| Field | Type | Default |
|---|---|---|
| `range` | `Range` | `` |
| `severity` | `int` | `` |
| `message` | `str` | `` |
| `source` | `str` | `''` |

### `HoverResult`

Visibility: **PUBLIC** · The result of a hover request, plus an optional source range.

| Field | Type | Default |
|---|---|---|
| `contents` | `str` | `` |
| `range` | `Range \| None` | `None` |

### `LSPState`

Visibility: **PUBLIC** · Tracks whether LSP initialisation succeeded or failed.

| Field | Type | Default |
|---|---|---|
| `status` | `str` | `` |
| `error` | `str \| None` | `None` |

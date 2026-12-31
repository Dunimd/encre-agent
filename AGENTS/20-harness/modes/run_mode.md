# `harness/encre/modes/run_mode.py`

**Purpose** — Canonical run-mode axis (orthogonal to permission approval mode).

| Field | Value |
|---|---|
| Package | `harness.encre.modes` |
| Size | 78 lines |
| Tag | — |
| `__all__` | RunMode |
| Source | [run_mode.py](../../../harness/encre/modes/run_mode.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `RunMode` | class | `class RunMode` | Turn-driving mode (goal / spec / normal / automation). | PUBLIC |

## Classes

### `RunMode` (str, Enum)

Visibility: **PUBLIC** · Turn-driving mode (goal / spec / normal / automation).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `wire` | `@property def wire() -> str` | Legacy ``slash_command_mode`` string (``""`` for normal). | PUBLIC |
| `parse` | `@classmethod def parse(value: RunMode \| str \| None) -> RunMode` | Normalize any incoming mode string to a valid ``RunMode``. | PUBLIC |

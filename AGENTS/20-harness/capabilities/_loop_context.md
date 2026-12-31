# `harness/encre/capabilities/_loop_context.py`

**Purpose** — Shared active/parent loop binding context (lower layer than ``tools``).

| Field | Value |
|---|---|
| Package | `harness.encre.capabilities` |
| Size | 80 lines |
| Tag | — |
| `__all__` | — |
| Source | [_loop_context.py](../../../harness/encre/capabilities/_loop_context.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `set_parent_loop` | function | `def set_parent_loop(loop: Any) -> None` | Set the fallback parent loop reference for tool resolution. | PUBLIC |
| `set_active_loop` | function | `def set_active_loop(loop: Any) -> contextvars.Token` | Bind *loop* as the active loop for this turn; returns a reset token. | PUBLIC |
| `reset_active_loop` | function | `def reset_active_loop(token: contextvars.Token) -> None` | Restore the active loop to its previous value using *token*. | PUBLIC |
| `resolve_loop` | function | `def resolve_loop() -> Any` | Public SDK alias for loop resolution used by plugin tool modules. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_resolve_loop`, `_clear_parent_loop`

## Module constants

| Name | Value |
|---|---|
| `_current_loop` | `contextvars.ContextVar('encre_current_loop', default=None)` |
| `_parent_loop` | `None` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `set_parent_loop` | `def set_parent_loop(loop: Any) -> None` | Set the fallback parent loop reference for tool resolution. | PUBLIC |
| `set_active_loop` | `def set_active_loop(loop: Any) -> contextvars.Token` | Bind *loop* as the active loop for this turn; returns a reset token. | PUBLIC |
| `reset_active_loop` | `def reset_active_loop(token: contextvars.Token) -> None` | Restore the active loop to its previous value using *token*. | PUBLIC |
| `_resolve_loop` | `def _resolve_loop() -> Any` | Resolve the loop, preferring the per-turn active loop over the parent. | INTERNAL |
| `_clear_parent_loop` | `def _clear_parent_loop(loop: Any) -> None` | Clear the fallback parent only when it still points at *loop*. | INTERNAL |
| `resolve_loop` | `def resolve_loop() -> Any` | Public SDK alias for loop resolution used by plugin tool modules. | PUBLIC |

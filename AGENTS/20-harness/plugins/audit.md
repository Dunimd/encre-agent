# `harness/encre/plugins/audit.py`

**Purpose** — Runtime audit logging for plugin tool calls.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 170 lines |
| Tag | — |
| `__all__` | — |
| Source | [audit.py](../../../harness/encre/plugins/audit.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `log_tool_call` | function | `def log_tool_call(plugin: str, tool: str, transport: str, ok: bool, error: str='', duration_ms: float=0.0, args: dict[str, Any] \| None=None) -> None` | Record a tool call in the audit log (best-effort, never raises). | PUBLIC |
| `log_builtin_call` | function | `def log_builtin_call(tool: str, ok: bool, error: str='', duration_ms: float=0.0, args: dict[str, Any] \| None=None, session_id: str='', turn: int=0) -> None` | Record a *builtin* tool call in the same audit stream. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_AUDIT_LOCK`, `_MAX_ARG_LEN`, `_audit_enabled`, `_audit_file`, `_summarise_args`

## Module constants

| Name | Value |
|---|---|
| `_AUDIT_LOCK` | `threading.Lock()` |
| `_MAX_ARG_LEN` | `200` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_audit_enabled` | `def _audit_enabled() -> bool` |  | INTERNAL |
| `_audit_file` | `def _audit_file() -> Path` |  | INTERNAL |
| `_summarise_args` | `def _summarise_args(args: dict[str, Any]) -> str` | Truncate argument values to prevent credential leakage in logs. | INTERNAL |
| `log_tool_call` | `def log_tool_call(plugin: str, tool: str, transport: str, ok: bool, error: str='', duration_ms: float=0.0, args: dict[str, Any] \| None=None) -> None` | Record a tool call in the audit log (best-effort, never raises). | PUBLIC |
| `log_builtin_call` | `def log_builtin_call(tool: str, ok: bool, error: str='', duration_ms: float=0.0, args: dict[str, Any] \| None=None, session_id: str='', turn: int=0) -> None` | Record a *builtin* tool call in the same audit stream. | PUBLIC |

## Behaviour notes

- The audit stream lives at `<data_root>/telemetry/audit/plugins/audit.jsonl`, resolved through
  the logical key `telemetry/audit/plugins/audit.jsonl` through `StorePort`; `ENCRE_AUDIT_DIR` overrides it and `ENCRE_AUDIT_ENABLED=0`
  disables writing.

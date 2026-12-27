# `harness/encre/improve/evolution/tool_host.py`

**Purpose** — The dream's hands: the existing tool registry, under a night gate.

| Field | Value |
|---|---|
| Package | `encre.improve.evolution` |
| Size | 338 lines |
| Tag | — |
| `__all__` | EvolutionToolHost, resolve_lnk_target |
| Source | [tool_host.py](../../../../harness/encre/improve/evolution/tool_host.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `resolve_lnk_target` | function | `def resolve_lnk_target(lnk_path: str) -> str` | Resolve a Windows ``.lnk`` shortcut to its target path ("" on failure). | EXPOSED |
| `EvolutionToolHost` | class | `class EvolutionToolHost` | The nightly tool gate over the loop's live tool registry. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_MAX_RESULT_CHARS`, `_CALL_TIMEOUT_SECONDS`, `_DEFAULT_BUDGET`, `_TOOL_MODES`, `_tool_audit_path`, `_evolution_config`

## Module constants

| Name | Value |
|---|---|
| `_MAX_RESULT_CHARS` | `4000` |
| `_CALL_TIMEOUT_SECONDS` | `60.0` |
| `_DEFAULT_BUDGET` | `12` |

## Classes

### `EvolutionToolHost`

Visibility: **EXPOSED** · The nightly tool gate over the loop's live tool registry.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(registry_getter: Any) -> None` |  | PUBLIC |
| `reset_pass` | `def reset_pass() -> None` | Reset the per-pass budget (the consolidator calls this per pass). | PUBLIC |
| `_budget` | `def _budget(cfg: dict[str, Any]) -> int` | Max calls this pass, from the shared config (hot-read). | INTERNAL |
| `remaining` | `def remaining() -> int` | Calls left in the current pass (config hot-read). | PUBLIC |
| `_admit` | `def _admit(tool: Any, args: dict[str, Any], allow_write: bool) -> str \| None` | The math gate. Returns a refusal reason, or ``None`` to admit. | INTERNAL |
| `invoke_async` | `async def invoke_async(tool_name: str, args: dict[str, Any]) -> dict[str, Any] \| None` | Run one gated tool call through the Capability Gateway (policy allow from the math gate, descriptor timeout/side-effect, canonical idempotency ledger); return a structured result or ``None``. | PUBLIC |
| `invoke` | `def invoke(tool_name: str, args: dict[str, Any]) -> dict[str, Any] \| None` | Sync wrapper for daemon threads (the consolidator's dream window). | PUBLIC |
| `_audit` | `def _audit(tool_name: str, args: dict[str, Any], outcome: str, ok: bool, *, chars: int=0) -> None` | Append one call record to the ledger (failure logged only). | INTERNAL |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `resolve_lnk_target` | `def resolve_lnk_target(lnk_path: str) -> str` | Resolve a Windows ``.lnk`` shortcut to its target path ("" on failure). | EXPOSED |

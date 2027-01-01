# `harness/encre/delegation/__init__.py`

**Purpose** — Delegation package: the single engine behind ``DelegationPort``.

| Field | Value |
|---|---|
| Package | `harness.encre.delegation` |
| Size | 51 lines |
| Tag | — |
| `__all__` | DelegationEngine, delegate |
| Source | [__init__.py](../../../harness/encre/delegation/__init__.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DelegationEngine` | class | `class DelegationEngine` | Spawn, track and collect delegated work through every delegation mechanism. | EXPOSED |
| `delegate` | function | `async def delegate(agent: Any, prompt: str, **options: Any) -> dict[str, Any]` | Delegate one unit of work from ``agent`` to a child agent (adapter over the loop's single ``submit_delegation`` entry). | EXPOSED |

# `harness/encre/contracts/spans.py`

**Purpose** — Event-driven domain span handle (SPEC I.1).

| Field | Value |
|---|---|
| Package | `harness.encre.contracts` |
| Size | 111 lines |
| Tag | — |
| `__all__` | DomainSpan |
| Source | [spans.py](../../../harness/encre/contracts/spans.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DomainSpan` | class | `class DomainSpan` | Loop-local span attribute recorder that emits ``trace_span`` on ``end``. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_scalar`

## Classes

### `DomainSpan`

Visibility: **PUBLIC** · Loop-local span attribute recorder that emits ``trace_span`` on ``end``.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(name: str, *, span_kind: str='INTERNAL', attributes: dict[str, Any] \| None=None, session_id: str='', turn: int=0, emitter: Callable[..., Any] \| None=None) -> None` |  | INTERNAL |
| `set_attribute` | `def set_attribute(key: str, value: Any) -> None` |  | PUBLIC |
| `set_attributes` | `def set_attributes(attrs: dict[str, Any]) -> None` |  | PUBLIC |
| `record_exception` | `def record_exception(exc: BaseException) -> None` |  | PUBLIC |
| `end` | `def end() -> None` |  | PUBLIC |


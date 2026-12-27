# `harness/encre/execution/scope.py`

**Purpose** — ContextVar-scoped execution lease for side-effect fencing.

| Field | Value |
|---|---|
| Package | `harness.encre.execution` |
| Size | 116 lines |
| Tag | — |
| `__all__` | FenceContext, assert_side_effect_fence, current_fence_context, execution_fence_scope |
| Source | [scope.py](../../../harness/encre/execution/scope.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `FenceContext` | class | `class FenceContext` | Mutable per-run lease holder shared by all tasks of one execution. | PUBLIC |
| `execution_fence_scope` | function | `@contextmanager def execution_fence_scope(kernel: ExecutionKernel, claim: ExecutionClaim) -> Iterator[FenceContext]` | Install ``(kernel, claim)`` as the active lease for the current context. | PUBLIC |
| `current_fence_context` | function | `def current_fence_context() -> FenceContext \| None` | Return the active :class:`FenceContext` if running inside a leased run. | PUBLIC |
| `assert_side_effect_fence` | function | `async def assert_side_effect_fence() -> None` | Verify the active execution lease before a non-readonly side effect. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_CURRENT_FENCE` | `ContextVar('encre_execution_fence', default=None)` |

## Classes

### `FenceContext`

Visibility: **PUBLIC** · Mutable per-run lease holder shared by all tasks of one execution.

| Field | Type | Default |
|---|---|---|
| `kernel` | `ExecutionKernel` | ```` |
| `claim` | `ExecutionClaim` | ```` |
| `lost` | `bool` | `False` |
| `lost_reason` | `str` | `''` |
| `extra` | `dict` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `update_claim` | `def update_claim(claim: ExecutionClaim) -> None` |  | PUBLIC |
| `mark_lost` | `def mark_lost(reason: str='execution lease lost') -> None` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `execution_fence_scope` | `@contextmanager def execution_fence_scope(kernel: ExecutionKernel, claim: ExecutionClaim) -> Iterator[FenceContext]` | Install ``(kernel, claim)`` as the active lease for the current context. | PUBLIC |
| `current_fence_context` | `def current_fence_context() -> FenceContext \| None` | Return the active :class:`FenceContext` if running inside a leased run. | PUBLIC |
| `assert_side_effect_fence` | `async def assert_side_effect_fence() -> None` | Verify the active execution lease before a non-readonly side effect. | PUBLIC |

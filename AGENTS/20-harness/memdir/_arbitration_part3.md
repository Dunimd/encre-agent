# `harness/encre/memdir/_arbitration_part3.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 312 lines |
| Tag | — |
| `__all__` | — |
| Source | [_arbitration_part3.py](../../../harness/encre/memdir/_arbitration_part3.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `make_arbitration_scorer` | function | `def make_arbitration_scorer(backend_getter: Callable[[], Any]) -> Callable[..., Any]` | Build the injected ``submit_fn`` from a backend getter. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_ArbitrationExecutor_Part3`

## Classes

### `_ArbitrationExecutor_Part3`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_subject_prompt` | `def _subject_prompt(task: ArbitrationTask) -> str` | Render one task's subject into the user turn of the model call. | INTERNAL |
| `_distill_prompt` | `def _distill_prompt(task: ArbitrationTask) -> str` | Render one mined hypothesis into the user turn of the model call. | INTERNAL |
| `_curate_prompt` | `def _curate_prompt(task: ArbitrationTask) -> str` | Render one curated cluster into the user turn of the model call. | INTERNAL |
| `drain_async` | `async def drain_async(limit: int \| None=None) -> dict[str, int]` | Process up to ``limit`` pending tasks (async context). | PUBLIC |
| `drain` | `def drain(limit: int \| None=None) -> dict[str, int]` | Sync wrapper around :meth:`drain_async` for daemon threads. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `make_arbitration_scorer` | `def make_arbitration_scorer(backend_getter: Callable[[], Any]) -> Callable[..., Any]` | Build the injected ``submit_fn`` from a backend getter. | PUBLIC |

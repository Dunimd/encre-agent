# `harness/encre/loop/runner_misc.py`

**Purpose** — Auxiliary run-loop methods split out of :mod:`encre.loop.runner`.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 354 lines |
| `__all__` | — |
| Source | [runner_misc.py](../../../harness/encre/loop/runner_misc.py) |

## Exposed / public API

Split out of `runner.py` to keep the loop modules under the
file-size budget; the host module composes/re-exports every name below, so
existing imports keep working.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `RunnerMiscMixin` | class | `class RunnerMiscMixin` | Auxiliary methods for the run loop. |
| `_MAIN_SESSION_HARD_TURN_CAP` | constant | — | Module constant. |

## `RunnerMiscMixin` members

| Member | Signature | Purpose |
|---|---|---|
| `delegate` | `async def delegate(self, prompt: str, system_prompt: str='', max_turns: int=0, max_tokens: int=0, model: str='', api_key: str='', base_url: str='', tool_policy: str='all', progress_callback: Any=None, event_callback: Any=None, session_id: str \| None=None, cache_context: Any=None, permission_mode: str='', model_index: int \| None=None, mode: Any=None, isolated: bool=False) -> dict[str, Any]` | Delegate one unit of work to a child agent (public entry). |

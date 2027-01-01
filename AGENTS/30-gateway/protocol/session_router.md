# `core/encre_agent/protocol/session_router.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.protocol` |
| Size | 1085 lines |
| Tag | — |
| `__all__` | — |
| Source | [session_router.py](../../../core/encre_agent/protocol/session_router.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SubmitBacklog` | class | `class SubmitBacklog` | Shared FIFO busy-backlog for one submit surface. | PUBLIC |
| `EventRouter` | class | `class EventRouter` | Multi-session event router backed by the :class:`SessionManager`. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_ROUTER_QUEUE_ADAPTER` | `'router'` |

## Classes

### `SubmitBacklog`

Visibility: **PUBLIC** · Shared FIFO busy-backlog for one submit surface.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(adapter_name: str, runner: Callable[[str, dict[str, Any]], Awaitable[None]] \| None=None, blocked: Callable[[str], bool] \| None=None) -> None` | Store the surface name and wire the drain callback. | PUBLIC |
| `set_runner` | `def set_runner(runner: Callable[[str, dict[str, Any]], Awaitable[None]]) -> None` | Install (or replace) the drained-entry executor. | PUBLIC |
| `set_blocked` | `def set_blocked(blocked: Callable[[str], bool] \| None) -> None` | Install (or replace) the predicate that holds a queue back. | PUBLIC |
| `cancel_drain` | `def cancel_drain(session_id: str) -> None` | Withdraw a pending drain whose grace window is still open. | PUBLIC |
| `set_store` | `def set_store(store: Any) -> None` | Wire an optional durable store for the backlog. | PUBLIC |
| `set_listener` | `def set_listener(listener: Callable[[SubmitBacklog, str], Awaitable[None]] \| None) -> None` | Install (or clear) the post-mutation notify callback. | PUBLIC |
| `adapter_name` | `@property def adapter_name() -> str` | Return the durable-table name this backlog owns. | PUBLIC |
| `entries` | `def entries(session_id: str) -> list[dict[str, Any]]` | Return a shallow copy of one conversation's ordered backlog. | PUBLIC |
| `count` | `def count(session_id: str) -> int` | Return how many entries wait behind the busy turn. | PUBLIC |
| `queue` | `def queue(session_id: str, entry: dict[str, Any], owner: Any=None) -> None` | Append one submit request to the conversation's FIFO backlog. | PUBLIC |
| `pop` | `def pop(session_id: str) -> dict[str, Any] \| None` | Take the head entry of one conversation's backlog. | PUBLIC |
| `remove_at` | `def remove_at(session_id: str, index: int) -> dict[str, Any] \| None` | Delete one backlog entry by position. | PUBLIC |
| `move` | `def move(session_id: str, from_index: int, to_index: int) -> bool` | Reorder one backlog entry (drag-and-drop support). | PUBLIC |
| `_track_task` | `def _track_task(task: asyncio.Task[None]) -> None` | Keep a strong reference and log unhandled task exceptions instead of `set.discard`. | INTERNAL |
| `schedule_drain` | `def schedule_drain(session_id: str, grace: float=0.0) -> None` | Pop the first backlog entry of *session_id* and run it. | PUBLIC |
| `run_now` | `def run_now(session_id: str, entry: dict[str, Any]) -> asyncio.Task[None]` | Execute one already-popped entry immediately through the runner. | PUBLIC |
| `replay` | `def replay() -> None` | Re-run submits that were still queued when the process ended. | PUBLIC |
| `_replay_one` | `async def _replay_one(session_id: str, entry: dict[str, Any]) -> None` | Execute one replayed entry through the owner's runner. | INTERNAL |
| `_durable_copy` | `def _durable_copy(entry: dict[str, Any]) -> dict[str, Any] \| None` | Return a JSON-safe copy of one entry, or ``None`` if unserializable. | INTERNAL |
| `_sync_store` | `def _sync_store(session_id: str) -> None` | Mirror the in-memory backlog into the durable store. | INTERNAL |
| `_notify` | `def _notify(session_id: str) -> None` | Fire the listener after a mutation (fire-and-forget, isolated). | INTERNAL |

### `EventRouter`

Visibility: **PUBLIC** · Multi-session event router backed by the :class:`SessionManager`.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(session_manager: SessionManager, default_config: EncreConfig \| None=None) -> None` | Attach the session manager and initialise the router's own state. | PUBLIC |
| `session_manager` | `@property def session_manager() -> SessionManager` | Return the underlying session manager. | PUBLIC |
| `_queue_drain_blocked` | `def _queue_drain_blocked(session_id: str) -> bool` | Whether queued prompts must be held back for *session_id*. | INTERNAL |
| `set_connected_adapters` | `def set_connected_adapters(names: list[str]) -> None` | Update the list of connected adapter names. | PUBLIC |
| `router_context` | `@asynccontextmanager async def router_context(timeout: float \| None=None) -> AsyncIterator[None]` | Context manager: acquire the router lock to serialize operations. | PUBLIC |
| `submit` | `async def submit(channel_name: str, prompt: str, *, session_id: str \| None=None, system_prompt: str \| None=None, target_model_ids: list[str] \| None=None, attachments: list[dict[str, Any]] \| None=None) -> str` | Submit a prompt and collect the full text response (non-streaming). | PUBLIC |
| `submit_stream` | `async def submit_stream(channel_name: str, prompt: str, *, session_id: str \| None=None, system_prompt: str \| None=None, target_model_ids: list[str] \| None=None, metadata: dict[str, Any] \| None=None, queue_if_busy: bool=True, attachments: list[dict[str, Any]] \| None=None) -> AsyncGenerator[AgentEvent, None]` | Submit a prompt and stream AgentEvent results. | PUBLIC |
| `set_pending_store` | `def set_pending_store(store: Any) -> None` | Wire an optional durable store for the submit backlog. | PUBLIC |
| `backlog` | `@property def backlog() -> SubmitBacklog` | Return the busy-submit backlog owned by this router. | PUBLIC |
| `_run_drained_entry` | `async def _run_drained_entry(session_id: str, entry: dict[str, Any]) -> None` | Execute one drained submit without a streaming consumer. | INTERNAL |
| `replay_queued_submits` | `async def replay_queued_submits() -> None` | Re-run submits that were still queued when the process ended. | PUBLIC |
| `cancel_session` | `def cancel_session(session_id: str) -> bool` | Cancel a running session by id through `SessionManager.force_kill_session(finalize=True)` (single thread-safe cancel/finalize chain, no hand-rolled loop/task cancel) and release its concurrency slot. | PUBLIC |
| `get_session_ids` | `def get_session_ids() -> list[str]` | Return all active session IDs. | PUBLIC |
| `shutdown` | `async def shutdown() -> None` | Cancel every in-flight stream and clear the tracking set. | PUBLIC |

## Notes

- `target_model_ids=[]` is an explicitly enabled empty pool: `submit_stream`
  yields `Finish(reason="error", error="empty_model_pool")` and returns before
  creating or loading a session. `None` remains unrestricted, and backlog
  entries preserve `[]` instead of collapsing it to `None`.
- `submit_stream` accepts optional `attachments` (staged attachment dicts) and
  routes them through `encre_agent.attachments.acompose_turn_input` — the same
  pipeline as desktop composer attachments. Busy backlog entries preserve the
  attachment list and `_run_drained_entry` replays them through the same path.
  Multimodal turns store the content array as the user message and run the
  loop with an empty prompt (caller-staged signal); text-only turns keep the
  user's original prompt and inject attachment notes as a synthetic context
  message.

# `harness/encre/contracts/ports.py`

**Purpose** — Kernel ports: the only seam the turn engine may depend on.

| Field | Value |
|---|---|
| Package | `harness.encre.contracts` |
| Size | 400 lines |
| Tag | — |
| `__all__` | DelegationPort, EventPort, EvolutionPort, EvolutionStrategy, MemoryPort, ModelPort, PolicyPort, StorePort, ToolPort |
| Source | [ports.py](../../../harness/encre/contracts/ports.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ModelPort` | class | `class ModelPort` | A streaming model backend. | EXPOSED |
| `ToolPort` | class | `class ToolPort` | A tool executor plus its catalogue. | EXPOSED |
| `DelegationPort` | class | `class DelegationPort` | The single delegation engine: spawn, wait, cancel, report. | EXPOSED |
| `MemoryPort` | class | `class MemoryPort` | Recall and persistence of long-term memory. | EXPOSED |
| `EventPort` | class | `class EventPort` | The append-only event sink. | EXPOSED |
| `PolicyPort` | class | `class PolicyPort` | The single policy decision point. | EXPOSED |
| `StorePort` | class | `class StorePort` | The only persistence seam the kernel and its features may use. | EXPOSED |
| `EvolutionStrategy` | class | `class EvolutionStrategy` | One owner of a slice of the self-evolution loop. | EXPOSED |
| `EvolutionPort` | class | `class EvolutionPort` | The single seam between the turn engine and self-evolution. | EXPOSED |

## Classes

### `ModelPort` (Protocol)

Visibility: **EXPOSED** · A streaming model backend (mirrors `BaseBackend.chat`).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `chat` | `def chat(messages, tools=None, tool_choice='auto', temperature=0.0, max_tokens=4096, stream=True, enable_caching=False, cache_edits_state=None) -> AsyncIterator[Any]` | Yield backend events (deltas, tool calls, usage, finish). | PUBLIC |
| `context_window_size` | `def context_window_size() -> int` | Return the model's context window in tokens. | PUBLIC |
| `supports_tool_calling` | `def supports_tool_calling() -> bool` | Return whether the model can emit tool calls. | PUBLIC |
| `complete` | `async def complete(messages: list[dict[str, Any]], *, max_tokens: int \| None=None, system: str \| None=None, output_schema: dict[str, Any] \| type \| None=None) -> str` | Collect the assistant text of one non-streaming call. | PUBLIC |
| `stream` | `def stream(messages: list[dict[str, Any]], tools: list[dict[str, Any]] \| None=None, tool_choice: str='auto', temperature: float=0.0, max_tokens: int=4096, stream: bool=True, enable_caching: bool=False, cache_edits_state: Any=None, output_schema: dict[str, Any] \| type \| None=None) -> AsyncIterator[Any]` | Yield canonical backend events (deltas, tool calls, usage, finish). | PUBLIC |

### `ToolPort` (Protocol)

Visibility: **EXPOSED** · A tool catalogue; tools own their `execute`.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `list_tools` | `def list_tools() -> dict[str, Any]` | Return every registered tool keyed by name. | PUBLIC |
| `get` | `def get(name: str) -> Any \| None` | Return one tool by name, or ``None`` when absent. | PUBLIC |

### `DelegationPort` (Protocol)

Visibility: **EXPOSED** · The single delegation engine: spawn, wait, cancel, report.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `delegate` | `async def delegate(request: DelegationRequest) -> DelegationResult` | Run ``request`` to completion and return its normalised result. | PUBLIC |
| `spawn` | `def spawn(request: DelegationRequest) -> DelegationHandle` | Start ``request`` in the background and return its handle. | PUBLIC |
| `wait` | `async def wait(handle: DelegationHandle) -> DelegationResult` | Await ``handle`` and return its normalised result. | PUBLIC |
| `cancel` | `def cancel(handle: DelegationHandle) -> None` | Request cancellation of ``handle`` (idempotent). | PUBLIC |
| `status` | `def status(handle: DelegationHandle) -> DelegationStatus` | Return the current lifecycle state of ``handle``. | PUBLIC |
| `active` | `def active() -> list[DelegationHandle]` | Return every handle that has not reached a terminal state. | PUBLIC |

### `MemoryPort` (Protocol)

Visibility: **EXPOSED** · Recall and persistence of the layered memory graph.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `search` | `def search(query: str, *, top_k: int=10, min_score: float=0.0, types: Any=None, exclude_session: str='', include_archived: bool=False) -> list[MemorySearchHit]` | Return the most relevant memory entries for ``query``. | PUBLIC |
| `store` | `def store(entry: MemoryEntry) -> MemoryEntry` | Persist one memory entry and return the stored node. | PUBLIC |

### `EventPort` (Protocol)

Visibility: **EXPOSED** · The append-only event sink.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `publish` | `def publish(envelope: EventEnvelope) -> None` | Append ``envelope`` to the backbone. | PUBLIC |

### `PolicyPort` (Protocol)

Visibility: **EXPOSED** · The single policy decision point (mirrors `EncreSafetyEngine`).

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `check_tool_permission` | `async def check_tool_permission(tool_name: str, tool_input: dict[str, Any]) -> PolicyDecision` | Decide whether one tool call may proceed. | PUBLIC |

### `StorePort` (Protocol)

Visibility: **EXPOSED** · The only persistence seam the kernel and its features may use.
Synchronous because session persistence is synchronous end to end; the base harness registers
`encre.storage.memory.MemoryStore` and writes nothing to disk, and a host injects a durable
implementation through `encre.kernel.services.set_store` (the product uses
`core/encre_agent/file_store.py`). Keys are opaque strings.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `read` | `def read(key: str) -> bytes \| None` | Return the stored document for ``key``, or ``None`` when absent. | PUBLIC |
| `write` | `def write(key: str, data: bytes) -> None` | Store ``data`` under ``key`` (UTF-8 document payload). | PUBLIC |
| `compare_and_swap` | `def compare_and_swap(key: str, expected: bytes \| None, new: bytes) -> bool` | Atomically replace the value only when it equals `expected`; `None` means the key must be absent. | PUBLIC |
| `delete` | `def delete(key: str) -> None` | Remove ``key``; missing keys are ignored. | PUBLIC |
| `exists` | `def exists(key: str) -> bool` | Return whether ``key`` names a stored document or directory. | PUBLIC |
| `is_dir` | `def is_dir(key: str) -> bool` | Return whether ``key`` is a directory (a prefix holding keys). | PUBLIC |
| `list` | `def list(key: str) -> list[StoreEntry]` | Return the immediate children of directory ``key`` (``[]`` if absent). | PUBLIC |
| `append` | `def append(key: str, record: bytes) -> None` | Append ``record`` as one line of the log stored at ``key``. | PUBLIC |
| `read_lines` | `def read_lines(key: str) -> builtins.list[bytes]` | Return every log line stored at ``key`` (``[]`` when absent). | PUBLIC |
| `put_object` | `def put_object(key: str, data: bytes, *, content_type: str = '') -> None` | Store opaque binary ``data`` under ``key``. | PUBLIC |
| `get_object` | `def get_object(key: str) -> bytes \| None` | Return the binary object stored at ``key``, or ``None``. | PUBLIC |
| `object_info` | `def object_info(key: str) -> StoreEntry \| None` | Return metadata for the object at ``key``, or ``None``. | PUBLIC |
| `local_root` | `def local_root(key: str) -> str \| None` | Filesystem directory backing ``key`` for a local store; ``None`` otherwise. Only the SQLite summary sidecar uses it. | PUBLIC |

### `EvolutionStrategy` (Protocol)

Visibility: **EXPOSED** · One owner of a slice of the self-evolution loop.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `name` | `str` | Registry key; registration is idempotent by it. | PUBLIC |
| `observe` | `def observe(signal: EvolutionSignal) -> None` | Apply one working-turn signal. | PUBLIC |
| `recall` | `def recall(query: str, *, limit: int=5) -> list[str]` | Query-relevant guidance owned by this strategy. | PUBLIC |
| `reflect` | `def reflect(budget: SleepBudget) -> EvolutionReport` | Consolidate offline under ``budget``. | PUBLIC |

### `EvolutionPort` (Protocol)

Visibility: **EXPOSED** · The single seam between the turn engine and self-evolution.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `register` | `def register(strategy: EvolutionStrategy) -> None` | Add a strategy (idempotent by name). | PUBLIC |
| `strategies` | `def strategies() -> list[EvolutionStrategy]` | Every registered strategy. | PUBLIC |
| `observe` | `def observe(signal: EvolutionSignal) -> None` | Fan one signal out to every strategy. | PUBLIC |
| `recall` | `def recall(query: str, *, limit: int=5, profile: bool=False) -> list[str]` | Merge guidance from every strategy; `profile=True` also prepends the user-profile summary. | PUBLIC |
| `digest_session` | `def digest_session(session_id: str, *, depth: str='shallow') -> dict[str, Any]` | Re-read a session transcript into memory; `depth='deep'` also re-derives style and preference signals. | PUBLIC |
| `groom` | `def groom(*, manual: bool=False) -> dict[str, int]` | Run an active memory-grooming pass (deduplicate, merge, re-score); `manual=True` bypasses governor throttling. | PUBLIC |
| `reflect` | `def reflect(budget: SleepBudget \| None=None) -> EvolutionReport` | One idle-time consolidation pass. | PUBLIC |
| `settle` | `def settle(task_class: str, outcome: str) -> None` | Settle probationary claims after a window. | PUBLIC |
| `snapshot_state` | `def snapshot_state(label: str='') -> str` | Capture the substrate; return the snapshot id. | PUBLIC |
| `restore_state` | `def restore_state(snapshot_id: str) -> bool` | Restore a captured snapshot. | PUBLIC |
| `status` | `def status() -> dict[str, Any]` | Liveness record for diagnostics. | PUBLIC |

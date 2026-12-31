# `harness/encre/session/persistence.py`

**Purpose** — Persistence collaborator for :class:`~encre.session.runtime.EncreSession`.

| Field | Value |
|---|---|
| Package | `harness.encre.session` |
| Size | 686 lines |
| Tag | — |
| `__all__` | — |
| Source | [persistence.py](../../../harness/encre/session/persistence.py) |

## Storage

Every read and write goes through `encre.kernel.services.get_store()` (`StorePort`); this
module imports neither `encre_agent.crypto` nor `encre_agent.secure_io`. Turn files, `meta.json`,
`archive.json`, `view.json`, `turn_resume.json` and `snapshots.json` are keys in that store.
The base in-memory store keeps them for the process lifetime only; the product registers the
encrypted `FileStore` (`core/encre_agent/file_store.py`). The per-session SQLite summary sidecar runs
only when `store.local_root()` returns a real directory, so a bare harness never touches disk.

## Image dehydration

`save_to_dir` calls `dehydrate_image_paths` on the copy headed
to disk (turn files, `archive.json`, `view.json`): inline base64 image bodies
are replaced by `file://<abs path>` references. The in-memory transcript keeps
its payload; `loop/phases/model.py` re-expands references before each request.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SessionCheckpoint` | class | `class SessionCheckpoint` |  | PUBLIC |
| `BranchMeta` | class | `class BranchMeta` |  | PUBLIC |
| `SessionPersistence` | class | `class SessionPersistence` | Mixin: persistence, serialisation, and turn-file I/O for a session. | PUBLIC |

## Classes

### `SessionCheckpoint`

Visibility: **PUBLIC**

| Field | Type | Default |
|---|---|---|
| `checkpoint_id` | `str` | `` |
| `label` | `str` | `''` |
| `messages` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `tool_call_count` | `int` | `0` |
| `turn_count` | `int` | `0` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |
| `plan_items` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `artifacts` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `references` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `file_snapshots` | `dict[str, str]` | `field(default_factory=dict)` |
| `created_at` | `float` | `0.0` |

### `BranchMeta`

Visibility: **PUBLIC**

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `` |
| `parent_branch_id` | `str \| None` | `None` |
| `fork_point_message_id` | `str \| None` | `None` |
| `created_at` | `float` | `0.0` |
| `messages_count` | `int` | `0` |
| `tokens` | `dict[str, int]` | `field(default_factory=lambda: {'input': 0, 'output': 0, 'total': 0})` |
| `artifacts` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `references` | `list[dict[str, Any]]` | `field(default_factory=list)` |
| `compactions` | `list[dict[str, Any]]` | `field(default_factory=list)` |

### `SessionPersistence`

Visibility: **PUBLIC** · Mixin: persistence, serialisation, and turn-file I/O for a session.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `to_meta_dict` | `def to_meta_dict() -> dict[str, Any]` | Session metadata only -- lightweight, no messages. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any], config: EncreConfig) -> EncreSession` |  | PUBLIC |
| `save_to_dir` | `def save_to_dir(dirpath: str) -> None` | Write the full session into '{dirpath}/turn_NNNN.json' files, skipping unchanged payload digests; normalizes turn keys, refuses a shorter non-empty transcript unless `allow_history_shrink()` armed the explicit rewrite, and preserves `view.json`/`archive.json` on ordinary saves. | PUBLIC |
| `allow_history_shrink` | `def allow_history_shrink() -> None` | Arm the next save for an explicit user-driven history rewrite (edit/delete/rollback/checkout/checkpoint); ordinary saves never delete persisted history. | PUBLIC |
| `load_from_dir` | `@classmethod def load_from_dir(dirpath: str, config: EncreConfig) -> EncreSession` | Load a session using the shared canonical transcript loader (merged turn files + active-branch `view.json` + missing-head event replay) and seed turn digests/persisted message floor for the save guard. | PUBLIC |
| `summarize_transcript` | `@staticmethod def summarize_transcript(dirpath: str) -> tuple[str, int]` | Return `(preview, real_user_message_count)` from the canonical merged transcript (turn files + `view.json` + missing-head event recovery). | PUBLIC |
| `has_transcript` | `@staticmethod def has_transcript(dirpath: str) -> bool` | True when a recoverable transcript exists in turn files, `view.json`, or recoverable trajectory events. | PUBLIC |
| `load_preview` | `@staticmethod def load_preview(dirpath: str) -> str \| None` | Read the first real user message from the canonical transcript for preview. | PUBLIC |
| `read_meta_last_active` | `@staticmethod def read_meta_last_active(dirpath: str, fallback: float=0.0) -> float` | Read the canonical last-message timestamp from a session's meta.json. | PUBLIC |
| `count_user_messages` | `@staticmethod def count_user_messages(dirpath: str) -> int` | Count real user-role messages in the canonical merged transcript (excluding synthetic user turns). | PUBLIC |
| `search_turns` | `@staticmethod def search_turns(dirpath: str, query_lower: str) -> list[dict[str, Any]]` | Search all turn files in a session directory for a query string. | PUBLIC |
| `export_to_markdown` | `@staticmethod def export_to_markdown(dirpath: str, session_name: str \| None = None) -> str` | Export a session directory as a clean Markdown transcript, one section per backend turn file. Only user prompts (as blockquotes) and the assistant's visible answer(s) are exported; system prompts, reasoning, tool calls and tool results are omitted. | PUBLIC |
| `read_meta` | `@staticmethod def read_meta(dirpath: str) -> dict[str, Any] \| None` | Read session meta from a turn directory. | PUBLIC |
| `_save_meta_file` | `def _save_meta_file(dirpath: pathlib.Path) -> None` |  | INTERNAL |
| `_save_summary_db` | `def _save_summary_db(dirpath: pathlib.PurePath, *, messages: list[dict[str, Any]] \| None=None) -> None` | Write summary-panel data and (when given) the flattened transcript snapshot into the per-session `session.db` encrypted recovery mirror; skipped on non-local stores. | INTERNAL |
| `_load_summary_db` | `def _load_summary_db(dirpath: pathlib.Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]` | Read summary-panel data from the SQLite sidecar; empty lists for non-local stores. | INTERNAL |
| `_partition_messages_into_turns` | `def _partition_messages_into_turns(messages: list[dict[str, Any]] \| None=None) -> list[list[dict[str, Any]]]` | Split messages into per‑turn chunks. | INTERNAL |
| `set_compact_archive` | `def set_compact_archive(messages: list[dict[str, Any]]) -> None` |  | PUBLIC |
| `get_compact_archive` | `def get_compact_archive() -> list[dict[str, Any]] \| None` |  | PUBLIC |
| `has_compact_archive` | `def has_compact_archive() -> bool` |  | PUBLIC |


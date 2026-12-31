# `harness/encre/session/persistence_helpers.py`

**Purpose** — Low-level persistence helpers for :mod:`encre.session.persistence`.

| Field | Value |
|---|---|
| Package | `harness.encre.session` |
| Size | 766 lines |
| `__all__` | — |
| Source | [persistence_helpers.py](../../../harness/encre/session/persistence_helpers.py) |

## Exposed / public API

Split out of the host module to keep files under the size budget; the host
module re-exports every name below, so import from there.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `is_turn_filename` | function | `def is_turn_filename(name: str) -> bool` | Numbered transcript turn file predicate (excludes `turn_resume.json`). |
| `load_turn_messages_with_digests` | function | `def load_turn_messages_with_digests(dirpath: str) -> tuple[list[dict[str, Any]], dict[str, bytes]]` | Load valid turn files with normalized `/` store keys, payload digests and per-file ordering; digests let a loaded session skip unchanged turns on save. |
| `load_transcript_with_digests` | function | `def load_transcript_with_digests(dirpath: str) -> tuple[list[dict[str, Any]], dict[str, bytes]]` | Canonical transcript plus turn digests: merges turn files and active-branch `view.json` by message id/seq (turn payload wins), fills missing head/interior messages from rewind-collapsed trajectory events (on-disk payloads win), then fills any still-missing messages from the encrypted `session.db` `messages` recovery mirror. |
| `load_transcript_messages` | function | `def load_transcript_messages(dirpath: str) -> list[dict[str, Any]]` | Canonical transcript loader shared by cold load, sidebar summaries, search and export; merges partial turns with the fuller `view.json`, fills missing head/interior messages from rewind-aware `events.jsonl` replay (v2 full payload or legacy preview), falls back to the `session.db` recovery mirror, and strips legacy persisted crash tombstones. |
| `search_transcript_messages` | function | `def search_transcript_messages(messages: list[dict[str, Any]], query: str, *, limit: int = 20) -> list[dict[str, Any]]` | In-memory term-frequency search over a decrypted canonical transcript; returns ranked `{ord, role, snippet, score}` hits. |
| `derive_compaction_lineage` | function | `def derive_compaction_lineage(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Derive compaction boundary rows (parent links, turn, summary SHA-256, message count, created_at) directly from canonical messages. |
| `_normalize_store_key` | function | `def _normalize_store_key(key: str) -> str` | Normalize store keys to `/` so Windows `FileStore.list` backslash keys compare with `PurePosixPath` write/keep keys; prevents every old turn file being deleted after rewrite. |
| `summarize_transcript` | function | `def summarize_transcript(dirpath: str) -> tuple[str, int]` | Return `(first_real_user_preview, real_user_message_count)` from the canonical merged transcript, excluding synthetic user turns. |


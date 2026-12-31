# `core/encre_agent/session_inventory.py`

**Purpose** — Which sessions are real conversations — one authority for every surface.

| Field | Value |
|---|---|
| Package | `core.encre_agent` |
| Size | 257 lines |
| Tag | — |
| `__all__` | — |
| Source | [session_inventory.py](../../core/encre_agent/session_inventory.py) |

## One authority, three surfaces

The data center's sessions module, the data center's workspaces module and the workspace
list in Settings / the sidebar (`session_count` on the workspace registry view) all report
a session figure, and they must never disagree. The rule set therefore lives only here:

- a session directory must carry a readable `meta.json` (no synthetic rows);
- `automation` / `sub_agent` / `firmiana` channels and diurnal-autonomy self-runs
  (`origin=autonomy`, `origin_run`) never count;
- `message_count <= 0` never counts — an opened-and-never-used shell is not a conversation.

`index.json` is only the fallback for fields the meta bag lacks.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `EXCLUDED_CHANNELS` | constant | `frozenset({'automation', 'sub_agent', 'firmiana'})` | Channels that are routing machinery rather than a user conversation. | PUBLIC |
| `is_autonomy_session_meta` | function | `def is_autonomy_session_meta(meta_metadata: Any) -> bool` | Whether a ``metadata`` bag marks a machine-initiated self-run. | PUBLIC |
| `iter_session_records` | function | `def iter_session_records(sessions_dir: Path \| str, skip_ids: Iterable[str] = ()) -> Iterator[dict[str, Any]]` | Yield one record per real conversation in one sessions store. | PUBLIC |
| `count_sessions` | function | `def count_sessions(sessions_dir: Path \| str, skip_ids: Iterable[str] = ()) -> int` | How many real conversations one sessions store holds. | PUBLIC |
| `search_sessions` | function | `def search_sessions(sessions_dir: Path \| str, query: str, *, limit: int = 20, per_session_limit: int = 3, skip_ids: Iterable[str] = ()) -> list[dict[str, Any]]` | Search each admissible conversation's canonical transcript (in-memory, decrypted) and return grouped hits ordered by best score then recency. | PUBLIC |
| `session_compaction_lineage` | function | `def session_compaction_lineage(sessions_dir: Path \| str, session_id: str) -> list[dict[str, Any]]` | Derive the conversation's compaction lineage rows on demand from the canonical transcript. | PUBLIC |

`iter_session_records` yields `id`, `name`, `channel`, `archived`, `messages`, `created`,
`updated` plus the raw `meta` metadata bag and the `index` entry, so a caller can project
display fields (source, workspace path) without re-reading the files.

## Consumers

- `core/encre_agent/server/datacenter.py` — `_rows_for_sessions()` projects these records into
  data-center rows (passing `skip_ids=(FIRMIANA_SESSION_ID,)`).
- `core/encre_agent/protocol/handlers/workspace_store.py` —
  `_workspaces_with_session_counts()` sets each workspace's `session_count` from
  `count_sessions()`.
- Admin `/sessions/search` — calls `search_sessions()` for cross-session transcript search.

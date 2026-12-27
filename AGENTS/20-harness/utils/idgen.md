# `harness/encre/utils/idgen.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.utils` |
| Size | 70 lines |
| Tag | — |
| `__all__` | — |
| Source | [idgen.py](../../../harness/encre/utils/idgen.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `BranchIDGenerator` | class | `class BranchIDGenerator` | Generate IDs in format {session_id}:{branch_id}:{entity_type}:{local_id} | PUBLIC |

## Classes

### `BranchIDGenerator`

Visibility: **PUBLIC** · Generate IDs in format {session_id}:{branch_id}:{entity_type}:{local_id}

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `branch_id` | `@staticmethod def branch_id(session_id: str, num: int) -> str` |  | PUBLIC |
| `message_id` | `@staticmethod def message_id(session_id: str, branch_id: str, seq: int) -> str` |  | PUBLIC |
| `toolcall_id` | `@staticmethod def toolcall_id(session_id: str, branch_id: str, uid: str) -> str` |  | PUBLIC |
| `artifact_id` | `@staticmethod def artifact_id(session_id: str, branch_id: str, path_hash: str) -> str` |  | PUBLIC |
| `compact_id` | `@staticmethod def compact_id(session_id: str, branch_id: str, seq: int) -> str` |  | PUBLIC |

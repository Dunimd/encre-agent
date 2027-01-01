# `core/encre_agent/firmiana/sessions.py`

**Purpose** — Dedicated Firmiana session storage namespace: the resident `firmiana-main` conversation, `autonomy-*` self-run records and `firmiana-task-*` scheduled-task run records live under `~/.dunimd/encre/firmiana/` while reusing the one canonical session manager and on-disk session format. Routing is published through the generic host hooks; non-session state files (`profile.json`, `goals.json`, `activity.jsonl`, `grants.json`, `audit.jsonl`) share the folder and are skipped by session scans.

| Field | Value |
|---|---|
| Package | `core.encre_agent.firmiana` |
| Size | 88 lines |
| `__all__` | firmiana_sessions_dir, is_firmiana_session, session_storage_root, session_storage_roots |
| Source | [sessions.py](../../../core/encre_agent/firmiana/sessions.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `is_firmiana_session` | function | `def is_firmiana_session(session_id: str) -> bool` | True for `firmiana-main`, `autonomy-*` and `firmiana-task-*` ids. | PUBLIC |
| `firmiana_sessions_dir` | function | `def firmiana_sessions_dir(*, ensure: bool = True) -> Path` | Returns `<data>/firmiana` (created unless `ensure=False`). | PUBLIC |
| `session_storage_root` | function | `def session_storage_root(session_id: str) -> str` | Hook `session.storage_root`: returns `"firmiana"` for Firmiana-owned sessions, `""` otherwise. | PUBLIC |
| `session_storage_roots` | function | `def session_storage_roots() -> list[str]` | Hook `session.storage_roots`: returns `["firmiana"]` so enumerators scan the extra namespace. | PUBLIC |

## Storage layout

```text
<data>/firmiana/
├── firmiana-main/      resident personal-agent conversation
├── autonomy-*/         self-run session records (not resumable as chat)
├── firmiana-task-*/    Firmiana scheduled-task runs (authority + storage scoped, not chat-resumable)
├── profile.json        Firmiana profile state
├── goals.json          active goals/responsibilities
├── activity.jsonl      unified activity trail
├── grants.json         capability grant ledger
└── audit.jsonl         capability decision audit trail
```

`SessionManager`, harness `session_storage_key`, `get_session_files_dir`, team/dialogue/plugin/context helpers, datacenter lookups and migration all use this namespace for Firmiana-owned ids; default sessions continue on `<data>/sessions/`.

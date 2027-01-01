# `core/encre_agent/firmiana/authority.py`

**Purpose** — Firmiana capability authority: revocable grants and audit trail persisted under `<data>/firmiana/grants.json` and `audit.jsonl`; owns `session_tool_policy` and extra path roots registered with the harness path guard at import.

Defaults (version 2, stored with `_defaults_version: 2`): `memory`, `evolution`, `proactive`, `files` and `system` are granted; `browser` and `computer` are off until explicitly granted. Older unversioned grant ledgers migrate to this default set on load; any later toggle persists the versioned snapshot.

## Path roots

`firmiana_extra_path_roots(session_id)` grants every Firmiana-owned session (`firmiana-main` and `autonomy-*` self-runs) access to the dedicated Firmiana namespace `<data>/firmiana/` always (covering its own session tree and state files); the user's home directory is added only when the `files` scope is granted. Other sessions receive no extra roots. `session_tool_policy` enforces the same grants for every Firmiana-owned session, including autonomous self-runs; browser scope gates web tools (`browser*`, `web_search`) and the `firmiana_watch` manage verb, while the raw `content_watch` tool is redirected to `firmiana_watch` for Firmiana sessions so external subscriptions have one product-layer interface.

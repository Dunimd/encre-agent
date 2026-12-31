# `harness/encre/pluginapi/storage.py`

**Purpose** — Host-store document SDK facade for logical-key persistence.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 134 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | sorted(`_EXPORTS`) |
| Source | [storage.py](../../../harness/encre/pluginapi/storage.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` exposes logical storage helpers to plugins
without leaking host-internal modules. Plugin code addresses persisted documents by
`storage_key(...)`, never by product filesystem paths; the active host `StorePort` owns the
physical location, encryption and atomic write behavior. Every facade operation validates its
key through the SDK `_logical_key` wrapper and rejects absolute paths, traversal segments,
empty keys and unsafe filename segments before calling the host store.

## Exports

| Name | Defined in |
|---|---|
| `append_jsonl` | `encre.pluginapi.storage` |
| `delete_stored` | `encre.pluginapi.storage` |
| `join_storage_path` | `encre.pluginapi.storage` |
| `key_exists` | `encre.pluginapi.storage` |
| `read_json` | `encre.pluginapi.storage` |
| `read_jsonl` | `encre.pluginapi.storage` |
| `read_text` | `encre.pluginapi.storage` |
| `storage_key` | `encre.pluginapi.storage` |
| `write_json` | `encre.pluginapi.storage` |
| `write_text` | `encre.pluginapi.storage` |

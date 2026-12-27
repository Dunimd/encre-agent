# `core/encre_agent/protocol/handlers/documents.py`

| Field | Value |
|---|---|
| Size | 254 lines |
| Source | [documents.py](../../../../core/encre_agent/protocol/handlers/documents.py) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `DocumentHandlers` | class | `class DocumentHandlers:` | PUBLIC |

## Members

| Member | Declaration | Visibility |
|---|---|---|

## Constants

`_EDIT_TOOLS = frozenset({"document", "spreadsheet", "presentation"})` (allow-list — the
frame cannot run arbitrary plugin tools), `_TOOL_PLUGINS` (tool → owning plugin:
`ea-tool-document` / `ea-tool-spreadsheet` / `ea-tool-presentation`).

## Notes

- Mixed into `EncreWSHandler` (`core/encre_agent/transport/ws.py`); dispatch row
  `ClientDocumentEdit: DocumentHandlers._h_document_edit` right after `ClientTerminalKill`.
- **Client frame** `document_edit` (`ClientDocumentEdit`,
  `core/encre_agent/server/protocol.py`): `request_id`, `tool`, `action`, `file_path`, `params`
  (dict), optional `prompt`/`session_id`.
- **Server frame** `document_edit_result`: `request_id`, `ok`, `tool`, `action`,
  `result` (the tool's own string) and `error` (`""` when `ok`).
- `_h_document_edit` validates the tool against `_EDIT_TOOLS` and requires `file_path`,
  looks the tool up in the current session agent's `tool_registry` (`_resolve_edit_tool`);
  when the bundled plugin has not been activated yet (`defer_plugins=True`) it calls
  `shared_plugin_registry_raw().activate(plugin_name)` and searches `get_all_tools()`.
  It then runs `await tool.execute(**{**params, "action": action, "file_path": path})` —
  the real write on disk — and marks `ok = not text.lstrip().startswith("Error")`.
- When `prompt` is set (the viewer's own ribbon edit), the call is fanned out to every
  connection as standard `tool_call_start` / `tool_call_end` / `tool_result` frames with id
  `docedit:<request_id>` (`_fan_out_edit` via `_BroadcastWs`), so the viewer's live feed and
  chat surface the edit with the same event shape as a model tool call.

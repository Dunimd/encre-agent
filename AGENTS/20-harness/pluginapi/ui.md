# `harness/encre/pluginapi/ui.py`

**Purpose** — Tool UI description SDK facade.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 64 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 31 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [ui.py](../../../harness/encre/pluginapi/ui.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to the module that actually defines it (harness module `encre.*` or product
module `encre_agent.*`).

## Exports

| Name | Defined in |
|---|---|
| `BODIES` | `encre.tools.tool_ui` |
| `BODY_DIFF` | `encre.tools.tool_ui` |
| `BODY_PRE` | `encre.tools.tool_ui` |
| `BODY_TERMINAL` | `encre.tools.tool_ui` |
| `BODY_WEB_FETCHED` | `encre.tools.tool_ui` |
| `BODY_WEB_RESULTS` | `encre.tools.tool_ui` |
| `BUILTIN_TOOL_UI` | `encre.tools.tool_ui` |
| `CARDS` | `encre.tools.tool_ui` |
| `CARD_AGENT` | `encre.tools.tool_ui` |
| `CARD_FILE` | `encre.tools.tool_ui` |
| `CARD_HIDDEN` | `encre.tools.tool_ui` |
| `CARD_INFO` | `encre.tools.tool_ui` |
| `CARD_PEER` | `encre.tools.tool_ui` |
| `CARD_ITEM` | `encre.tools.tool_ui` |
| `CARD_PLUGIN_ERROR` | `encre.tools.tool_ui` |
| `CARD_QUESTION` | `encre.tools.tool_ui` |
| `CARD_STRIP` | `encre.tools.tool_ui` |
| `RESULT_DISCOVER` | `encre.tools.tool_ui` |
| `RESULT_FILE` | `encre.tools.tool_ui` |
| `RESULT_FILE_COUNT` | `encre.tools.tool_ui` |
| `RESULT_JSON` | `encre.tools.tool_ui` |
| `RESULT_MATCH_COUNT` | `encre.tools.tool_ui` |
| `RESULT_PATH` | `encre.tools.tool_ui` |
| `RESULT_TEXT` | `encre.tools.tool_ui` |
| `RESULT_URL` | `encre.tools.tool_ui` |
| `TERMINAL_LABELS` | `encre.tools.tool_ui` |
| `ToolUi` | `encre.tools.tool_ui` |
| `all_ui_entries` | `encre.tools.tool_ui` |
| `get_builtin_ui` | `encre.tools.tool_ui` |
| `resolve_label` | `encre.tools.tool_ui` |
| `title_case_tool_name` | `encre.tools.tool_ui` |
| `ui_dict` | `encre.tools.tool_ui` |

## Notes

`TERMINAL_LABELS` is also re-exported so the built-in terminal tool no
longer imports `encre.tools.tool_ui` directly.

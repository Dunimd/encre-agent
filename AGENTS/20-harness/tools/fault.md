# `harness/encre/tools/fault.py`

**Purpose** — Plugin fault reporting for the model-facing side of a failed tool call.

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 177 lines |
| Tag | — |
| `__all__` | — |
| Source | [fault.py](../../../harness/encre/tools/fault.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `utc_timestamp` | function | `def utc_timestamp(moment: Any=None) -> str` | ISO-8601 UTC timestamp for a ``datetime``/epoch-seconds value. | PUBLIC |
| `app_version` | function | `def app_version() -> str` | Version of the running Encre agent (the ``encre`` distribution). | PUBLIC |
| `describe_fault` | function | `def describe_fault(tool_name: str, *, plugin: str='', plugin_version: str='', contact: dict[str, str] \| None=None, app: str='', plugin_system: str='', occurred_at: str='') -> str` | Build the model-facing fault report for a failed plugin tool call. | PUBLIC |
| `annotate_tool_fault` | function | `def annotate_tool_fault(result: str, *, tool_name: str, is_error: bool, registry: Any=None, occurred_at: str='') -> str` | Return ``result`` with a fault report appended when the call failed. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_plugin_registry`

## Module constants

| Name | Value |
|---|---|
| `FAULT_MARKER` | `'[plugin_fault]'` |
| `MODEL_FACING_CONTACT` | `'docs'` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `utc_timestamp` | `def utc_timestamp(moment: Any=None) -> str` | ISO-8601 UTC timestamp for a ``datetime``/epoch-seconds value. | PUBLIC |
| `_plugin_registry` | `def _plugin_registry() -> Any` | The live registry without triggering discovery, or ``None`` if unavailable. | INTERNAL |
| `app_version` | `def app_version() -> str` | Version of the running Encre agent (the ``encre`` distribution). | PUBLIC |
| `describe_fault` | `def describe_fault(tool_name: str, *, plugin: str='', plugin_version: str='', contact: dict[str, str] \| None=None, app: str='', plugin_system: str='', occurred_at: str='') -> str` | Build the model-facing fault report for a failed plugin tool call. | PUBLIC |
| `annotate_tool_fault` | `def annotate_tool_fault(result: str, *, tool_name: str, is_error: bool, registry: Any=None, occurred_at: str='') -> str` | Return ``result`` with a fault report appended when the call failed. | PUBLIC |

# `harness/encre/plugins/registry_support.py`

**Purpose** — Registry support types: version resolution, builtin check, hybrid plugin.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 179 lines |
| `__all__` | — |
| Source | [registry_support.py](../../../harness/encre/plugins/registry_support.py) |

## Exposed / public API

Split out of the host module to keep files under the size budget; the host
module re-exports every name below, so import from there.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `manifest_is_builtin` | function | `def manifest_is_builtin(manifest: Any) -> bool` | True when *manifest* belongs to a plugin shipped inside the harness.  Built-in plugins are distributed with ``encre-harness`` and marked |

## `_HybridPlugin` members

| Member | Signature | Purpose |
|---|---|---|
| `get_skills` | `def get_skills(self) -> list[Any]` | — |
| `get_commands` | `def get_commands(self) -> list[Any]` | — |
| `get_templates` | `def get_templates(self) -> list[Any]` | — |
| `get_tools` | `def get_tools(self) -> list[Any]` | — |
| `get_hooks` | `def get_hooks(self) -> list[Any]` | — |
| `get_backends` | `def get_backends(self) -> list[Any]` | — |
| `get_context_providers` | `def get_context_providers(self) -> list[Any]` | — |
| `get_ui_providers` | `def get_ui_providers(self) -> list[Any]` | — |
| `get_gateway_adapters` | `def get_gateway_adapters(self) -> list[Any]` | — |
| `get_memory_stores` | `def get_memory_stores(self) -> list[Any]` | — |
| `get_tool_meta` | `def get_tool_meta(self) -> list[dict[str, Any]]` | — |
| `on_activate` | `def on_activate(self, context: Any) -> None` | — |
| `on_deactivate` | `def on_deactivate(self) -> None` | — |

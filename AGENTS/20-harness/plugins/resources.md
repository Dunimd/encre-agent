# `harness/encre/plugins/resources.py`

**Purpose** — Tool / resource aggregation collaborator for :class:`PluginRegistry`.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 630 lines |
| Tag | — |
| `__all__` | — |
| Source | [resources.py](../../../harness/encre/plugins/resources.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PluginResources` | class | `class PluginResources` | Mixin: aggregate tools and resources from activated plugins. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_guard_local_items`, `_plugin_tool_defaults`, `_source_priority`, `_tool_trust_rank`, `_validate_plugin_tool`

`_plugin_tool_defaults(manifest, tool_name)` derives the lowest-precedence tool UI
defaults from a plugin manifest: `icon` (package-relative asset paths qualified as
`<plugin>/<relpath>`, lucide names kept as-is) and, for single-tool plugins,
`label` from `display_name`. `get_all_tool_meta()` attaches these as `defaults` to
every resolved plugin tool entry so no plugin tool reaches the renderer without an
icon or official name; explicit tool `ui`, `get_tool_meta` and the builtin catalog
still win field by field.

## Classes

### `PluginResources`

Visibility: **PUBLIC** · Mixin: aggregate tools and resources from activated plugins.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_active_contributor_names` | `def _active_contributor_names() -> list[str]` | Activated plugin names whose `enabled` preference is on (contribution exposure gate). | INTERNAL |
| `_permitted_contributor_names` | `def _permitted_contributor_names(surface: str) -> list[str]` | Enabled plugins permitted to contribute `surface` (fail-closed `surface_permitted` gate: declared token + engine capability policy). | INTERNAL |
| `_gather_tool_candidates` | `def _gather_tool_candidates() -> list[tuple[PluginManifest, str, Any]]` | Every active contributor's tools as ``(manifest, owner, tool)`` triples. | INTERNAL |
| `_resolve_tools` | `def _resolve_tools() -> list[tuple[PluginManifest, str, Any]]` | Collision-free ``(manifest, owner, tool)`` list in stable order. | INTERNAL |
| `_select_tools` | `def _select_tools(activation: str \| None) -> list[Any]` | Tools from activated plugins, optionally restricted to one tier. | INTERNAL |
| `get_core_tools` | `def get_core_tools() -> list[Any]` | Return tools from activated plugins declaring ``activation="core"``. | PUBLIC |
| `get_deferred_tools` | `def get_deferred_tools() -> list[Any]` | Return tools from activated plugins declaring ``activation="deferred"``. | PUBLIC |
| `get_all_tools` | `def get_all_tools() -> list[Any]` | Return every tool from activated plugins, collisions resolved. | PUBLIC |
| `get_all_skills` | `def get_all_skills() -> list[Any]` | Return deduplicated skills from every activated plugin. | PUBLIC |
| `get_all_hooks` | `def get_all_hooks() -> dict[str, list[dict[str, Any]]]` | Return event_type -> hook descriptors across activated plugins. | PUBLIC |
| `get_all_backends` | `def get_all_backends() -> dict[str, type[Any]]` | Return name -> backend class mappings from activated plugins. | PUBLIC |
| `get_all_connectors` | `def get_all_connectors(kind: ConnectorKind \| str) -> list[dict[str, Any]]` | Merge canonical connector descriptors of *kind* (`im` / `mcp`) from every activated plugin, deduplicated by name; descriptors keep their `kind` field. | PUBLIC |
| `get_all_sub_agent_defs` | `def get_all_sub_agent_defs() -> list[dict[str, Any]]` | Merge sub-agent definitions from every activated plugin (dedup by name). | PUBLIC |
| `get_all_context_providers` | `def get_all_context_providers() -> list[Any]` | Return context providers from every activated plugin (S6). | PUBLIC |
| `get_all_ui_providers` | `def get_all_ui_providers() -> list[Any]` | Return UI providers from every activated plugin (S7). | PUBLIC |
| `get_all_tool_meta` | `def get_all_tool_meta() -> list[Any]` | Return the merged tool UI metadata catalog (v0.6+). | PUBLIC |
| `get_all_gateway_adapters` | `def get_all_gateway_adapters() -> list[Any]` | Return IM connector gateway adapters (S8), gated by the unified `connectors:register` permission. | PUBLIC |
| `get_all_memory_stores` | `def get_all_memory_stores() -> list[Any]` | Return alternative memory storage backends (S9). | PUBLIC |
| `get_all_rules` | `def get_all_rules() -> list[dict[str, Any]]` | Return deduplicated rules from every activated plugin. | PUBLIC |

## Plugin-only contributions (sync)

- Enabled vs. activated: every aggregation loop (tools, skills, rules, hooks,
  backends, connectors, sub-agents, context/UI providers, tool meta, gateway
  adapters, memory stores) iterates `_permitted_contributor_names(surface)` — plugins
  that are ACTIVATED, not disabled and hold the surface token (tools→`tools:register`,
  skills→`skills:register`, connectors/gateway_adapters→`connectors:register`,
  rules→`rules:register`, sub-agents→`sub_agents:register`, providers→`context:register`/
  `ui:register`, hooks→`loop:intercept`, backends→`backends:register`, memory→`memory:register`);
  only `mandatory` plugins are exempt, and pure declarative plugins (`DeclarativePlugin`,
  `_declarative_static=True`) also pass their static manifest surfaces (skills/commands/
  templates/rules) without runtime tokens while the engine capability deny policy still
  applies. The old gate is ACTIVATED **and** not disabled (defense-in-depth: disabling also
  deactivates the plugin). `set_plugin_enabled(False)` deactivates and hides
  these contributions; re-enabling activates and restores them. Declarative
  `_decl_hooks` / `_decl_backends` apply the same filter.
- `get_all_rules()` aggregates deduplicated rule dicts from active contributors
  only (manifest `contributes.rules` / `provides_rules` or `get_rules()`
  override), cached in `_rule_cache`.
- `get_all_skills()` returns skills from active contributors' `get_skills()`
  (which reads manifest contributions by default).

# `core/encre_agent/protocol/handlers/profile.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 866 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [profile.py](../../../../core/encre_agent/protocol/handlers/profile.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ProfileHandlers` | class | `class ProfileHandlers` | Settings-panel data planes and their shared snapshot builders. | PUBLIC |

## Classes

### `ProfileHandlers`

Visibility: **PUBLIC** · Settings-panel data planes and their shared snapshot builders.

| Field | Type | Default |
|---|---|---|
| `_usage_stats_cache` | `dict[str, Any] \| None` | `None` |
| `_usage_stats_cache_key` | `tuple \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_build_global_rules_list` | `def _build_global_rules_list() -> list[dict[str, Any]]` | List every global rule as a settings-panel row. | INTERNAL |
| `_visible_memory_nodes` | `def _visible_memory_nodes(store: Any) -> list[Any]` | Return the memory nodes visible to the settings panel. | INTERNAL |
| `_build_memory_list` | `def _build_memory_list(store: Any=None, entries: list[Any] \| None=None) -> list[dict[str, Any]]` | List the memory graph nodes visible in the settings panel. | INTERNAL |
| `_build_memory_graph` | `def _build_memory_graph(store: Any=None, entries: list[Any] \| None=None) -> dict[str, Any]` | Build the semantic memory graph for the settings relationship view. | INTERNAL |
| `_build_library_tree` | `def _build_library_tree() -> list[dict[str, Any]]` | List the whole knowledge-library tree. | INTERNAL |
| `_library_manager` | `def _library_manager() -> Any` | Build a fresh :class:`EncreLibraryManager` for the data dir. | INTERNAL |
| `_telemetry_fingerprint` | `@staticmethod def _telemetry_fingerprint() -> tuple` | Fingerprint the telemetry inputs cheaply (dir mtimes only). | INTERNAL |
| `_build_usage_stats` | `def _build_usage_stats() -> dict[str, Any]` | Aggregate usage statistics, resolving raw model ids to display names in sessions, daily usage buckets, and model breakdown; removed models keep their raw id with `model_status="deleted"`, unknown ones use an empty model. | INTERNAL |
| `_h_get_memory_list` | `async def _h_get_memory_list(ws: Any, msg: ClientGetMemoryList) -> None` | Reply with every visible memory node. | INTERNAL |
| `_h_get_memory_graph` | `async def _h_get_memory_graph(ws: Any, _msg: ClientGetMemoryGraph) -> None` | Reply with the whole memory graph (nodes + typed edges). | INTERNAL |
| `_h_get_memory_detail` | `async def _h_get_memory_detail(ws: Any, msg: ClientGetMemoryDetail) -> None` | Return the decrypted content of one memory file. | INTERNAL |
| `_h_list_global_rules` | `async def _h_list_global_rules(ws: Any, msg: ClientListGlobalRules) -> None` | Reply with every global rule. | INTERNAL |
| `_build_profile_data` | `def _build_profile_data() -> dict[str, Any]` | Return the current user profile as a payload dict. | INTERNAL |
| `_h_get_profile` | `async def _h_get_profile(ws: Any, msg: ClientGetProfile) -> None` | Return the current user profile. | INTERNAL |
| `_h_library_list` | `async def _h_library_list(ws: Any, msg: ClientLibraryList) -> None` | Reply with the whole knowledge-library tree. | INTERNAL |
| `_library_apply` | `async def _library_apply(ws: Any, action: Callable[[Any], Any]) -> None` | Apply one library mutation and push the refreshed tree. | INTERNAL |
| `_h_library_create_node` | `async def _h_library_create_node(ws: Any, msg: ClientLibraryCreateNode) -> None` | Create a structural or self-contained node in the library tree. | INTERNAL |
| `_h_library_add_file` | `async def _h_library_add_file(ws: Any, msg: ClientLibraryAddFile) -> None` | Import a local file into the library as a markdown/attachment leaf. | INTERNAL |
| `_h_library_add_clip` | `async def _h_library_add_clip(ws: Any, msg: ClientLibraryAddClip) -> None` | Add a web clip (URL) to the library. | INTERNAL |
| `_h_library_move_node` | `async def _h_library_move_node(ws: Any, msg: ClientLibraryMoveNode) -> None` | Move a library node (with its subtree) under a new parent. | INTERNAL |
| `_h_library_rename_node` | `async def _h_library_rename_node(ws: Any, msg: ClientLibraryRenameNode) -> None` | Rename a library tree node. | INTERNAL |
| `_h_library_delete_node` | `async def _h_library_delete_node(ws: Any, msg: ClientLibraryDeleteNode) -> None` | Move a library node and its subtree into the recycle bin. | INTERNAL |
| `_h_library_restore_node` | `async def _h_library_restore_node(ws: Any, msg: ClientLibraryRestoreNode) -> None` | Restore a recycled library node and its subtree. | INTERNAL |
| `_h_library_purge_node` | `async def _h_library_purge_node(ws: Any, msg: ClientLibraryPurgeNode) -> None` | Permanently delete one recycled library node and its subtree. | INTERNAL |
| `_h_library_empty_trash` | `async def _h_library_empty_trash(ws: Any, msg: ClientLibraryEmptyTrash) -> None` | Permanently delete every recycled library node. | INTERNAL |
| `_h_library_set_favorite` | `async def _h_library_set_favorite(ws: Any, msg: ClientLibrarySetFavorite) -> None` | Mark or unmark a library node as a favorite. | INTERNAL |
| `_h_library_get_content` | `async def _h_library_get_content(ws: Any, msg: ClientLibraryGetContent) -> None` | Read a leaf node's stored body. | INTERNAL |
| `_h_library_save_content` | `async def _h_library_save_content(ws: Any, msg: ClientLibrarySaveContent) -> None` | Persist edited content back to a leaf node. | INTERNAL |
| `_crawl_clip` | `async def _crawl_clip(ws: Any, mgr: Any, node_id: str, name: str, url: str) -> None` | Background crawl of a URL into a pending web-clip leaf. | INTERNAL |

## Plugin-only rules (sync)

- `_build_global_rules_list()` lists rules from `PluginRegistry.get_all_rules()` only (rows carry `name`, `path`, `size`, `modified`, `plugin`, `description`).
- Removed: `_build_project_rules_list`, `_h_list_project_rules`, `_h_save_global_rule`, `_h_delete_global_rule`, `_h_get_global_rule_content`.

## Core hardening (2026-12-27)

- Imports `build_profile_system` from `encre_agent.profile.system` at module top instead of resolving through a product-importing facade implementation; this triggers `profile` source registration for `encre.pluginapi.memory`.

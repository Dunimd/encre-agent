# `core/encre_agent/gateway/channel_directory.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 284 lines |
| Tag | — |
| `__all__` | — |
| Source | [channel_directory.py](../../../core/encre_agent/gateway/channel_directory.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ChannelDirectory` | class | `class ChannelDirectory` | In-memory plus on-disk map of reachable channels per platform. | PUBLIC |
| `get_directory_path` | function | `def get_directory_path() -> Path` | Resolve the snapshot path against the current product data root. | PUBLIC |
| `get_channel_directory` | function | `def get_channel_directory() -> ChannelDirectory` | Return the process-wide directory instance (lazily loads the persisted snapshot) so readers and the gateway runner share one map. | PUBLIC |
| `lookup_channel_type` | function | `def lookup_channel_type(platform: str, chat_id: str) -> Optional[str]` | Return the adapter-reported type of one chat (`type` / legacy `channel_type`), or `None` when unknown. | PUBLIC |

## Module constants

| Name | Value |
|---|---|

## Classes

### `ChannelDirectory`

Visibility: **PUBLIC** · In-memory plus on-disk map of reachable channels per platform.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` | Start with an empty in-memory map and a "never refreshed" timestamp. | PUBLIC |
| `platforms` | `@property def platforms() -> Dict[str, List[Dict[str, Any]]]` | Per-platform channel entries. | PUBLIC |
| `build` | `def build(adapters: Dict[str, Any]) -> None` | Rebuild the directory from the currently connected adapters. | PUBLIC |
| `lookup` | `def lookup(platform: str, query: str) -> Optional[Dict[str, Any]]` | Resolve a channel by id or by name on one platform. | PUBLIC |
| `list_platform` | `def list_platform(platform: str) -> List[Dict[str, Any]]` | List all channels for one platform. | PUBLIC |
| `list_all` | `def list_all() -> Dict[str, List[Dict[str, Any]]]` | List all channels across all platforms. | PUBLIC |
| `_save` | `def _save() -> None` | Persist the directory to disk as encrypted JSON. | INTERNAL |
| `load` | `def load() -> bool` | Load a previously persisted directory snapshot. | PUBLIC |

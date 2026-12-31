# `harness/encre/tools/mcp_manager.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.tools` |
| Size | 621 lines |
| Tag | — |
| `__all__` | MCPManager, MCPServerSpec, bootstrap_mcp_servers, default_mcp_config_path |
| Source | [mcp_manager.py](../../../harness/encre/tools/mcp_manager.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `MCPServerSpec` | class | `class MCPServerSpec` | Declarative description of one MCP server. | EXPOSED |
| `MCPManager` | class | `class MCPManager` | Manages multiple MCP servers and bridges their tools into a registry. | EXPOSED |
| `default_mcp_config_path` | function | `def default_mcp_config_path() -> str` | Resolve the default mcp.json location. | EXPOSED |
| `bootstrap_mcp_servers` | async function | `async def bootstrap_mcp_servers(registry: ToolRegistry, config_path: str \| None=None, raise_on_error: bool=False) -> tuple[MCPManager, dict[str, str]]` | Start every MCP server declared in the config file and bridge their | EXPOSED |

## Internal-only symbols

Do not import these across components: `_ServerRecord`, `_MCPDiscoveredTool`, `_ManagedClientProxy`

## Classes

### `MCPServerSpec`

Visibility: **EXPOSED** · Declarative description of one MCP server.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `command` | `str` | `''` |
| `args` | `list[str]` | `field(default_factory=list)` |
| `url` | `str` | `''` |
| `env` | `dict[str, str]` | `field(default_factory=dict)` |
| `cwd` | `str \| None` | `None` |
| `headers` | `dict[str, str]` | `field(default_factory=dict)` |
| `timeout` | `float` | `60.0` |
| `enabled` | `bool` | `True` |
| `prefix` | `str \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `from_dict` | `@classmethod def from_dict(name: str, raw: dict[str, Any]) -> MCPServerSpec` | Create an MCPServerSpec from a config dict. | PUBLIC |
| `fingerprint` | `def fingerprint() -> tuple[Any, ...]` | Identity tuple used to decide whether a running server's config has | PUBLIC |
| `build_transport` | `def build_transport() -> MCPTransport` | Build transport. | PUBLIC |
| `resolved_prefix` | `@property def resolved_prefix() -> str` | Resolved prefix. | PUBLIC |

### `_ServerRecord`

Visibility: **INTERNAL** · ServerRecord.

| Field | Type | Default |
|---|---|---|
| `spec` | `MCPServerSpec` | `` |
| `client` | `MCPClient` | `` |
| `transport` | `MCPTransport` | `` |
| `registered_names` | `list[str]` | `field(default_factory=list)` |
| `last_error` | `str \| None` | `None` |

### `MCPManager`

Visibility: **EXPOSED** · Manages multiple MCP servers and bridges their tools into a registry.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(registry: ToolRegistry) -> None` | Init. | PUBLIC |
| `parse_config` | `@staticmethod def parse_config(raw: dict[str, Any]) -> list[MCPServerSpec]` | Parse the standard ``{"mcpServers": {...}}`` config shape. | PUBLIC |
| `load_config_file` | `@staticmethod def load_config_file(path: str) -> list[MCPServerSpec]` | Load MCP server specs from a JSON config file. | PUBLIC |
| `bind_config_file` | `def bind_config_file(path: str) -> None` | Remember a config file path so ``reload()`` can re-read it. | PUBLIC |
| `start_server` | `async def start_server(spec: MCPServerSpec) -> _ServerRecord` | Start a server from a spec and register its tools. | PUBLIC |
| `stop_server` | `async def stop_server(name: str) -> bool` | Stop an MCP server and unregister its tools. | PUBLIC |
| `restart_server` | `async def restart_server(name: str) -> _ServerRecord` | Restart an MCP server (stop then start with its current spec). | PUBLIC |
| `start_all` | `async def start_all(specs: list[MCPServerSpec]) -> dict[str, str]` | Start every enabled spec. Returns ``{name: 'ok' \| 'error: ...'}``. | PUBLIC |
| `stop_all` | `async def stop_all() -> None` | Stop all. | PUBLIC |
| `reconcile` | `async def reconcile(specs: list[MCPServerSpec]) -> dict[str, str]` | Bring the running set in line with ``specs``. | PUBLIC |
| `reload` | `async def reload() -> dict[str, str]` | Re-read the bound config file and reconcile. | PUBLIC |
| `status` | `def status() -> list[dict[str, Any]]` | Status. | PUBLIC |
| `list_tool_names` | `def list_tool_names(server: str \| None=None) -> list[str]` | List registered tool names, optionally filtered by server. | PUBLIC |

### `_ManagedClientProxy`

Visibility: **INTERNAL** · Looks enough like a ``EncreMCPTool`` for ``_MCPDiscoveredTool`` to call.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(client: MCPClient) -> None` | Initialize the proxy with a shared MCPClient instance. | PUBLIC |
| `call_tool` | `async def call_tool(name: str, arguments: dict[str, Any] \| None=None) -> str` | Call an MCP tool via the proxied client. | PUBLIC |
| `is_concurrency_safe` | `def is_concurrency_safe(input_data: dict[str, Any]) -> bool` | Whether this tool may run concurrently (HTTP transport only). | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `default_mcp_config_path` | `def default_mcp_config_path() -> str` | Resolve the default mcp.json location. | EXPOSED |
| `bootstrap_mcp_servers` | `async def bootstrap_mcp_servers(registry: ToolRegistry, config_path: str \| None=None, raise_on_error: bool=False) -> tuple[MCPManager, dict[str, str]]` | Start every MCP server declared in the config file and bridge their | EXPOSED |

## `_MCPDiscoveredTool` members

| Member | Signature | Purpose |
|---|---|---|
| `execute` | `async def execute(self, **kwargs: Any) -> str` | Proxy execution to the shared MCP client proxy. |

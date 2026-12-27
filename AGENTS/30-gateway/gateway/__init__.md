# `core/encre_agent/gateway/__init__.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 128 lines |
| Tag | — |
| `__all__` | BasePlatformAdapter, GatewayConfig, GatewayMessage, GatewayOp, GatewayRunner, MessageEvent, Platform, PlatformConfig, PlatformEntry, PlatformRegistry, SendResult, platform_registry |
| Source | [__init__.py](../../../core/encre_agent/gateway/__init__.py) |

## Exposed / public API

_No public top-level classes or functions._

## Flagship hardening (2026-12-27)

- `register_sources("gateway", ...)` now also registers `encre_agent.host_tools.slash_confirm`, `host_tools.approval`, `host_tools.microsoft_graph_auth`, `host_tools.microsoft_graph_client`, and `encre_agent.gateway.delivery` for pluginapi DI resolution (`deliver_to_connectors` / `list_connectors`).

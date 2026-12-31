# `core/encre_agent/gateway/__init__.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 142 lines |
| Tag | — |
| `__all__` | BasePlatformAdapter, GatewayConfig, GatewayMessage, GatewayOp, GatewayRunner, MessageEvent, Platform, PlatformConfig, PlatformEntry, PlatformRegistry, SendResult, platform_registry |
| Source | [__init__.py](../../../core/encre_agent/gateway/__init__.py) |

## Exposed / public API

_No public top-level classes or functions._

## Core hardening (2026-12-27)

- `register_host_sources("gateway", ...)` on `encre.contracts.host_extensions` registers the gateway backing modules (including `encre_agent.host_tools.slash_confirm`, `host_tools.approval`, `host_tools.microsoft_graph_auth`, `host_tools.microsoft_graph_client`, and `encre_agent.gateway.delivery`) for plugin SDK DI resolution (`deliver_to_connectors` / `list_connectors`).
- `register_host_sources("system", ...)` registers the product-owned system/config modules (`secure_io`, `crypto`, `secret_prompt`, `setup`, `provider_catalog`, `commands`, `slack_cli`), and `register_host_sources("runtime", ...)` registers `host_tools.lazy_deps` and `host_tools.env_passthrough`. These calls target the base contract, so the product layer never imports `encre.pluginapi` and harness facades contain no product module paths.
- The same product load calls `register_host_namespaces(("encre_agent",))` on the base contract so SDK type sealing recognizes product-owned classes, and `register_internal_packages(("encre_agent",))` on the base plugin guard so plugins cannot access product internals. The base carries neither namespace string.

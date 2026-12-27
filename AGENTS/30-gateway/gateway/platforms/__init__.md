# `core/encre_agent/gateway/platforms/__init__.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.gateway.platforms` |
| Size | 190 lines |
| Tag | — |
| `__all__` | BasePlatformAdapter, MessageEvent, MessageType, SendResult, classify_send_error, SEND_ERROR_KINDS, discover_platforms |
| Source | [__init__.py](../../../../core/encre_agent/gateway/platforms/__init__.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `discover_platforms` | function | `def discover_platforms() -> List[str]` | Register every built-in platform as a deferred (lazy) registry entry. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_discovered`, `_platform_module`

## Module constants

| Name | Value |
|---|---|
| `_BUILTIN_PLATFORMS` | `[]` |
| `_PLATFORM_LABELS` | `{}` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_platform_module` | `def _platform_module(name: str) -> str` | Resolve the importable module path for a platform name. | INTERNAL |
| `discover_platforms` | `def discover_platforms() -> List[str]` | Register every built-in platform as a deferred (lazy) registry entry. | EXPOSED |

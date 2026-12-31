# `core/encre_agent/gateway/config.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 258 lines |
| Tag | — |
| `__all__` | — |
| Source | [config.py](../../../core/encre_agent/gateway/config.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `Platform` | class | `class Platform` | Every messaging platform the gateway can bridge. | PUBLIC |
| `PlatformConfig` | class | `class PlatformConfig` | Configuration for one platform adapter. | PUBLIC |
| `HomeChannel` | class | `class HomeChannel` | Default delivery channel for cron and notification output on one platform. | PUBLIC |
| `GatewayConfig` | class | `class GatewayConfig` | Top-level gateway configuration container. | PUBLIC |
| `load_gateway_config` | function | `def load_gateway_config() -> GatewayConfig` | Load gateway configuration from settings plus environment overrides. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_coerce_bool`, `_apply_env_overrides`

## Module constants

| Name | Value |
|---|---|
| `DEFAULT_STREAMING_EDIT_INTERVAL` | `1.0` |
| `DEFAULT_STREAMING_BUFFER_THRESHOLD` | `50` |
| `DEFAULT_STREAMING_CURSOR` | `' ...'` |

## Classes

### `Platform` (enum.Enum)

Visibility: **PUBLIC** · Every messaging platform the gateway can bridge.

### `PlatformConfig`

Visibility: **PUBLIC** · Configuration for one platform adapter.

| Field | Type | Default |
|---|---|---|
| `enabled` | `bool` | `False` |
| `token` | `str` | `''` |
| `extra` | `dict[str, Any]` | `field(default_factory=dict)` |
| `home_channel` | `Optional['HomeChannel']` | `None` |

### `HomeChannel`

Visibility: **PUBLIC** · Default delivery channel for cron and notification output on one platform.

| Field | Type | Default |
|---|---|---|
| `chat_id` | `str` | `''` |
| `name` | `str` | `''` |
| `thread_id` | `str \| None` | `None` |

### `GatewayConfig`

Visibility: **PUBLIC** · Top-level gateway configuration container.

| Field | Type | Default |
|---|---|---|
| `platforms` | `dict[str, PlatformConfig]` | `field(default_factory=dict)` |
| `home_channels` | `dict[str, HomeChannel]` | `field(default_factory=dict)` |
| `allow_all_users` | `bool` | `False` |
| `require_mention` | `bool` | `False` |
| `multiplex_profiles` | `bool` | `False` |
| `streaming_edit_interval` | `float` | `1.0` |
| `streaming_buffer_threshold` | `int` | `50` |
| `streaming_cursor` | `str` | `' ...'` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `load_gateway_config` | `def load_gateway_config() -> GatewayConfig` | Load gateway configuration from settings plus environment overrides. | PUBLIC |

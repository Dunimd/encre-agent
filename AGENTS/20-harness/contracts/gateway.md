# `harness/encre/contracts/gateway.py`

**Purpose** — Connector contract shared by the harness and the product layer.

| Field | Value |
|---|---|
| Package | `encre.contracts` |
| Size | 190 lines |
| Tag | — |
| `__all__` | GatewayAdapterSpec, HomeChannel, Platform, PlatformConfig |
| Source | [gateway.py](../../../harness/encre/contracts/gateway.py) |

## Why it lives in the harness

`encre.pluginapi` is the only shared API a plugin may use. Before this module
existed the connector vocabulary lived in `core/encre_agent/gateway/config.py` and
`core/encre_agent/gateway/platform_registry.py`, so importing `encre.pluginapi` pulled
the whole product gateway into the harness — a dependency cycle pointing
upwards. The types now live here (plain dataclasses and one enum, no runtime
imports), and both layers import them from one place. The product layer keeps
the loader (`load_gateway_config`), the registry and the runner.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `Platform` | class | `class Platform(enum.Enum)` | Every messaging platform the gateway can bridge; the member value is the canonical platform id. | PUBLIC |
| `PlatformConfig` | class | `class PlatformConfig` | One adapter's configuration slice (`enabled`, `token`, `extra`, `home_channel`). | PUBLIC |
| `HomeChannel` | class | `class HomeChannel` | Default delivery destination for cron and notification output (`chat_id`, `name`, `thread_id`). | PUBLIC |
| `GatewayAdapterSpec` | class | `class GatewayAdapterSpec` | Plugin-side description of one connector adapter. | PUBLIC |

## Classes

### `Platform` (Enum)

Visibility: **PUBLIC** · The member value is the canonical platform id used for
`adapter_<value>_` settings keys, adapter names, persisted session sources and
registry keys, so changing a value is a breaking change across config, history
and pairing state.

Members: `TELEGRAM`, `DISCORD`, `QQ` (`"qqbot"`), `FEISHU`, `DINGTALK`,
`WEIXIN`, `WECOM`, `SLACK`, `SIGNAL`, `MATRIX`, `WHATSAPP`, `EMAIL`,
`HOMEASSISTANT`, `MSGRAPH`, `SMS`, `WEBHOOK`, `BLUEBUBBLES`,
`GOOGLE_CHAT`, `IRC`, `LINE`, `MATTERMOST`, `NTFY`, `PHOTON`, `RAFT`, `SIMPLEX`,
`TEAMS`, `RELAY`.

### `PlatformConfig`

Visibility: **PUBLIC**

| Field | Type | Default |
|---|---|---|
| `enabled` | `bool` | `False` |
| `token` | `str` | `''` |
| `extra` | `dict[str, Any]` | `field(default_factory=dict)` |
| `home_channel` | `HomeChannel \| None` | `None` |

### `HomeChannel`

Visibility: **PUBLIC**

| Field | Type | Default |
|---|---|---|
| `chat_id` | `str` | `''` |
| `name` | `str` | `''` |
| `thread_id` | `str \| None` | `None` |

### `GatewayAdapterSpec`

Visibility: **PUBLIC**

| Field | Type | Default |
|---|---|---|
| `name` | `str` | required |
| `label` | `str` | required |
| `adapter_factory` | `Callable[[PlatformConfig], Any]` | required |
| `check_fn` | `Callable[[], bool]` | required |
| `platform` | `Platform \| str \| None` | `None` |
| `validate_config` | `Callable[[PlatformConfig], bool] \| None` | `None` |
| `required_env` | `list[str]` | `field(default_factory=list)` |
| `install_hint` | `str` | `''` |
| `max_message_length` | `int` | `0` |
| `platform_hint` | `str` | `''` |
| `emoji` | `str` | `'🔌'` |
| `plugin_name` | `str` | `''` |
| `ui` | `dict[str, Any]` | `field(default_factory=dict)` |

`ui` stays JSON-safe: connector card definition plus an optional `auth` block
feeding the first-connect authorization preview.

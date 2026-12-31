# `core/encre_agent/gateway/relay/__init__.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.gateway.relay` |
| Size | 411 lines |
| Tag | — |
| `__all__` | — |
| Source | [__init__.py](../../../../core/encre_agent/gateway/relay/__init__.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `relay_url` | function | `def relay_url() -> str \| None` | Return the connector endpoint the gateway dials out to. | PUBLIC |
| `relay_gateway_id` | function | `def relay_gateway_id() -> str \| None` | Return this gateway's identifier for the relay auth payload. | PUBLIC |
| `relay_upgrade_secret` | function | `def relay_upgrade_secret() -> str \| None` | Return the per-gateway HMAC secret used to authenticate the WS upgrade. | PUBLIC |
| `relay_wake_url` | function | `def relay_wake_url() -> str \| None` | Return the out-of-band wake URL for scale-to-zero gateways. | PUBLIC |
| `relay_platform_identities` | function | `def relay_platform_identities() -> list[dict[str, Any]]` | Return the platform identities this gateway fronts through the connector. | PUBLIC |
| `relay_is_configured` | function | `def relay_is_configured() -> bool` | Return True when the relay platform should be registered. | PUBLIC |
| `register_relay_adapter` | async function | `async def register_relay_adapter(manager: Any) -> bool` | Build a :class:`RelayAdapter` from config and register it with *manager*. | PUBLIC |
| `relay_relevance_policy` | function | `def relay_relevance_policy() -> dict[str, Any] \| None` | Return the gateway's relevance settings as a platform-agnostic policy. | PUBLIC |
| `send_relay_policy` | async function | `async def send_relay_policy() -> bool` | Send the relevance policy to the connector at boot (fail-soft). | PUBLIC |
| `self_provision_relay` | function | `def self_provision_relay() -> bool` | Attempt self-provisioning with the connector via ``/relay/provision``. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_settings`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_settings` | `def _settings() -> dict[str, Any]` | Return the loaded settings mapping, or an empty dict on any failure. | INTERNAL |
| `relay_url` | `def relay_url() -> str \| None` | Return the connector endpoint the gateway dials out to. | PUBLIC |
| `relay_gateway_id` | `def relay_gateway_id() -> str \| None` | Return this gateway's identifier for the relay auth payload. | PUBLIC |
| `relay_upgrade_secret` | `def relay_upgrade_secret() -> str \| None` | Return the per-gateway HMAC secret used to authenticate the WS upgrade. | PUBLIC |
| `relay_wake_url` | `def relay_wake_url() -> str \| None` | Return the out-of-band wake URL for scale-to-zero gateways. | PUBLIC |
| `relay_platform_identities` | `def relay_platform_identities() -> list[dict[str, Any]]` | Return the platform identities this gateway fronts through the connector. | PUBLIC |
| `relay_is_configured` | `def relay_is_configured() -> bool` | Return True when the relay platform should be registered. | PUBLIC |
| `register_relay_adapter` | `async def register_relay_adapter(manager: Any) -> bool` | Build a :class:`RelayAdapter` from config and register it with *manager*. | PUBLIC |
| `relay_relevance_policy` | `def relay_relevance_policy() -> dict[str, Any] \| None` | Return the gateway's relevance settings as a platform-agnostic policy. | PUBLIC |
| `send_relay_policy` | `async def send_relay_policy() -> bool` | Send the relevance policy to the connector at boot (fail-soft). | PUBLIC |
| `self_provision_relay` | `def self_provision_relay() -> bool` | Attempt self-provisioning with the connector via ``/relay/provision``. | PUBLIC |

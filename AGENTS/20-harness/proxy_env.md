# `harness/encre/proxy_env.py`

**Purpose** — Process-wide network proxy resolution.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 250 lines |
| Tag | — |
| `__all__` | — |
| Source | [proxy_env.py](../../harness/encre/proxy_env.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `build_manual_proxy_url` | function | `def build_manual_proxy_url(settings: Mapping[str, Any]) -> str \| None` | Assemble the proxy URL from the manual settings fields. | PUBLIC |
| `apply_network_proxy` | function | `def apply_network_proxy(settings: Mapping[str, Any] \| None) -> None` | Apply the configured proxy mode to the process environment. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_SNAPSHOT_DONE`, `_snapshot_launch_env`, `_clear_managed`, `_redact`

## Module constants

| Name | Value |
|---|---|
| `_SNAPSHOT_DONE` | `False` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_snapshot_launch_env` | `def _snapshot_launch_env() -> None` | Record the proxy variables the process inherited at startup. | INTERNAL |
| `_clear_managed` | `def _clear_managed() -> None` | Unset every proxy variable this module owns. | INTERNAL |
| `_redact` | `def _redact(url: str) -> str` | Mask the password in a proxy URL for logging. | INTERNAL |
| `build_manual_proxy_url` | `def build_manual_proxy_url(settings: Mapping[str, Any]) -> str \| None` | Assemble the proxy URL from the manual settings fields. | PUBLIC |
| `apply_network_proxy` | `def apply_network_proxy(settings: Mapping[str, Any] \| None) -> None` | Apply the configured proxy mode to the process environment. | PUBLIC |

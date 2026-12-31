# `core/encre_agent/gateway/status.py`

**Purpose** — Process and runtime-status helpers for the gateway.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 206 lines |
| Tag | — |
| `__all__` | — |
| Source | [status.py](../../../core/encre_agent/gateway/status.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `acquire_scoped_lock` | function | `def acquire_scoped_lock(platform: str, lock_key: str, timeout: float=10) -> bool` | Try to acquire an exclusive identity lock. | PUBLIC |
| `release_scoped_lock` | function | `def release_scoped_lock(platform: str, lock_key: str) -> None` | Release a previously acquired identity lock. | PUBLIC |
| `read_runtime_status` | function | `def read_runtime_status(runtime_path: str \| Path \| None=None) -> dict[str, Any] \| None` | Read the gateway runtime status from the JSON file on disk. | PUBLIC |
| `parse_active_agents` | function | `def parse_active_agents(value: Any) -> int` | Coerce a runtime ``active_agents`` value to a non-negative int. | PUBLIC |
| `derive_gateway_busy` | function | `def derive_gateway_busy(gateway_running: bool, gateway_state: str \| None, active_agents: int) -> bool` | Return ``True`` if the gateway is actively processing work. | PUBLIC |
| `derive_gateway_drainable` | function | `def derive_gateway_drainable(gateway_running: bool, gateway_state: str \| None) -> bool` | Return ``True`` if the gateway can accept new connections (not draining). | PUBLIC |

## Internal-only symbols

Do not import these across components: `_table_lock`, `_get_lock` (private delegation wrappers kept for local callers only)

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_get_lock` | `def _get_lock(platform: str, lock_key: str) -> threading.Event` | Get or create a per-identity lock for the given platform. | INTERNAL |
| `acquire_scoped_lock` | `def acquire_scoped_lock(platform: str, lock_key: str, timeout: float=10) -> bool` | Try to acquire an exclusive identity lock. | PUBLIC |
| `release_scoped_lock` | `def release_scoped_lock(platform: str, lock_key: str) -> None` | Release a previously acquired identity lock. | PUBLIC |
| `read_runtime_status` | `def read_runtime_status(runtime_path: str \| Path \| None=None) -> dict[str, Any] \| None` | Read the gateway runtime status from the JSON file on disk. | PUBLIC |
| `parse_active_agents` | `def parse_active_agents(value: Any) -> int` | Coerce a runtime ``active_agents`` value to a non-negative int. | PUBLIC |
| `derive_gateway_busy` | `def derive_gateway_busy(gateway_running: bool, gateway_state: str \| None, active_agents: int) -> bool` | Return ``True`` if the gateway is actively processing work. | PUBLIC |
| `derive_gateway_drainable` | `def derive_gateway_drainable(gateway_running: bool, gateway_state: str \| None) -> bool` | Return ``True`` if the gateway can accept new connections (not draining). | PUBLIC |

## Core hardening (2026-12-27)

- `_pid_exists` and `_read_process_cmdline` are thin delegations to harness `encre.capabilities.process.pid_exists` / `read_process_cmdline`; the product no longer carries a second psutil implementation.

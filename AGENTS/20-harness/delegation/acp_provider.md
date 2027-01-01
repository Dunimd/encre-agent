# `harness/encre/delegation/acp_provider.py`

**Purpose** — ACP (Agent Client Protocol) subagent provider for the delegation engine: launches an external ACP agent over stdio JSON-RPC, runs one `initialize -> session/new -> session/prompt` turn, collects streamed text chunks and maps `stopReason` onto `DelegationResult`.

| Field | Value |
|---|---|
| Package | `harness.encre.delegation` |
| Size | 430 lines |
| Tag | — |
| `__all__` | AcpProvider |
| Source | [acp_provider.py](../../../harness/encre/delegation/acp_provider.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `AcpProvider` | class | `class AcpProvider` | Run one prompt against an external ACP agent over stdio JSON-RPC. | EXPOSED |

## Classes

### `AcpProvider`

Visibility: **EXPOSED** · Implements `SubagentProvider`. `provider_options` accepts `command` (required argv `list[str]`, or `request.command`), `cwd`, `env`, `env_allowlist`, `permission_policy` (`deny` default, `allow`), `permission_handler` (sync/async callable receiving permission params; bool / optionId / canonical kind / `None` to defer to policy), `timeout` / `timeout_s`. Child environment is the shared minimal bundle environment; agent-initiated non-permission requests get JSON-RPC `-32601`; permission defaults to `deny` unless the parent request's `permission_mode` is `bypass`; a failing handler denies. Integration test `backend/tests/test_acp_provider_integration.py` round-trips a real `AcpServer` subprocess.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(process_factory: Any=None, permission_handler: Any=None) -> None` | Optional async process factory receives `(argv, cwd, env)`; optional permission handler bridges agent permission requests to the host (default fail-closed policy). | PUBLIC |
| `_spawn` | `async def _spawn(argv: list[str], cwd: str, env: dict[str, str]) -> Any` | Spawn the external ACP process with platform process-group flags. | INTERNAL |
| `run` | `async def run(request: DelegationRequest) -> DelegationResult` | Validate options, launch the agent, enforce timeout/cancel cleanup and normalise errors. | PUBLIC |
| `_converse` | `async def _converse(conn: _AcpConnection, request: DelegationRequest, cwd: str) -> DelegationResult` | ACP handshake, session creation, prompt turn and stop-reason mapping. | INTERNAL |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_resolve_cwd` | `def _resolve_cwd(options: Mapping[str, Any], request: DelegationRequest) -> str` | Resolve the ACP child working directory outside async bodies (avoids blocking `os.getcwd`/`abspath` calls in `run`). | INTERNAL |

## Internal-only symbols

Do not import these across components: `_AcpConnection`, `_AcpRpcError`, `_resolve_cwd`.

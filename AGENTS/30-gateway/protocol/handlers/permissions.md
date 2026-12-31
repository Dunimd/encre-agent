# `core/encre_agent/protocol/handlers/permissions.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 495 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [permissions.py](../../../../core/encre_agent/protocol/handlers/permissions.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PermissionHandlers` | class | `class PermissionHandlers` | Consent and mode approval handlers for the agent loop. | PUBLIC |

## Classes

### `PermissionHandlers`

Visibility: **PUBLIC** · Consent and mode approval handlers for the agent loop.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_h_respond_permission` | `async def _h_respond_permission(ws: Any, msg: ClientRespondPermission) -> None` | Deliver the user's permission decision and release the consent gate. | INTERNAL |
| `_h_plugin_confirm` | `async def _h_plugin_confirm(ws: Any, msg: ClientPluginConfirm) -> None` | Apply the user's decision for a pending third-party plugin; approved activation runs via the bounded `run_plugin_operation` runner. | INTERNAL |
| `_h_set_mode` | `async def _h_set_mode(ws: Any, msg: ClientSetMode) -> None` | Change the session's slash-command mode. | INTERNAL |
| `_h_set_mode_run_state` | `async def _h_set_mode_run_state(ws: Any, msg: ClientSetModeRunState) -> None` | Pause or resume the goal/spec drive state machine for one session. | INTERNAL |
| `_h_set_cdp_url` | `async def _h_set_cdp_url(ws: Any, msg: ClientSetCdpUrl) -> None` | Point the browser tool at a remote CDP endpoint. | INTERNAL |
| `_h_set_command` | `async def _h_set_command(ws: Any, msg: ClientSetCommand) -> None` | Set or clear the sticky slash command for a session. | INTERNAL |
| `_h_engine_install_response` | `async def _h_engine_install_response(ws: Any, msg: ClientEngineInstallResponse) -> None` | Answer a pending native engine install prompt. | INTERNAL |
| `_h_spec_approve` | `async def _h_spec_approve(ws: Any, msg: ClientSpecApprove) -> None` | Approve the current spec and tell the client it may proceed. | INTERNAL |
| `_h_spec_reject` | `async def _h_spec_reject(ws: Any, msg: ClientSpecReject) -> None` | Reject the current spec and hand the feedback back to the loop. | INTERNAL |
| `_review_record` | `@staticmethod def _review_record(loop: Any, review_id: str) -> dict[str, Any] \| None` | Latest stored review record matching *review_id* (None if absent). | INTERNAL |

# `core/encre_agent/protocol/handlers/datacenter.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.protocol.handlers` |
| Size | 169 lines |
| Tag | PROTOCOL HANDLER |
| `__all__` | — |
| Source | [datacenter.py](../../../../core/encre_agent/protocol/handlers/datacenter.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DataCenterHandlers` | class | `class DataCenterHandlers` | Data-center read-only inspection handlers. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_MAX_TURN_INDEX` | `10000` |

## Classes

### `DataCenterHandlers`

Visibility: **PUBLIC** · Data-center read-only inspection handlers.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_h_data_center_survey` | `async def _h_data_center_survey(ws: Any, _msg: ClientDataCenterSurvey) -> None` | Reply with the data-root survey (files/bytes per category+module). | INTERNAL |
| `_h_data_center_module` | `async def _h_data_center_module(ws: Any, msg: ClientDataCenterModule) -> None` | Reply with one module's records for its inspection table. | INTERNAL |
| `_h_data_center_session` | `async def _h_data_center_session(ws: Any, msg: ClientDataCenterSession) -> None` | Reply with one session's read-only conversation trace. | INTERNAL |

# `harness/encre/telemetry/otlp.py`

**Purpose** — OTLP/HTTP (JSON) exporter for session telemetry — zero external deps.

| Field | Value |
|---|---|
| Package | `harness.encre.telemetry` |
| Size | 330 lines |
| Tag | — |
| `__all__` | — |
| Source | [otlp.py](../../../harness/encre/telemetry/otlp.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `export_session_summary` | function | `def export_session_summary(summary: dict[str, Any], session_id: str, *, endpoint: str='', service_name: str='') -> bool` | Fire-and-forget export of a session summary to the OTLP endpoint. | PUBLIC |
| `OTLPExporter` | class | `class OTLPExporter` | Buffered OTLP/HTTP (JSON) logs exporter with a background flusher. | PUBLIC |
| `build_otlp_exporter` | function | `def build_otlp_exporter(config: Any, session_id: str='') -> OTLPExporter \| None` | Create an :class:`OTLPExporter` from config, or ``None`` when disabled. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_OTLP_TIMEOUT_S`, `_MAX_QUEUE`, `_PAYLOAD_BODY_LIMIT`, `_otlp_sdk_available`, `_endpoint`, `_derive_endpoint`, `_severity_for`, `_attributes_for`, `_export_summary_with_official_sdk`

## Module constants

| Name | Value |
|---|---|
| `_OTLP_TIMEOUT_S` | `5.0` |
| `_PAYLOAD_BODY_LIMIT` | `8000` |

## Classes

### `OTLPExporter`

Visibility: **PUBLIC** · Buffered OTLP/HTTP (JSON) logs exporter with a background flusher.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(endpoint: str, service_name: str='encre-harness', interval_seconds: int=30, session_id: str='') -> None` | Create a buffered exporter and start the background flush thread. | PUBLIC |
| `append` | `def append(record: dict[str, Any]) -> None` | Buffer one telemetry record (never raises). | PUBLIC |
| `flush` | `def flush() -> bool` | Post the buffered records; returns True when a batch was sent. | PUBLIC |
| `close` | `def close() -> None` | Stop the flusher thread and do a best-effort final flush. | PUBLIC |
| `export_summary` | `def export_summary(summary: dict[str, Any], session_id: str='') -> bool` | Export session-summary metrics through the configured exporter. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `export_session_summary` | `def export_session_summary(summary: dict[str, Any], session_id: str, *, endpoint: str='', service_name: str='') -> bool` | Fire-and-forget export of a session summary to the OTLP endpoint. | PUBLIC |
| `build_otlp_exporter` | `def build_otlp_exporter(config: Any, session_id: str='') -> OTLPExporter \| None` | Create an :class:`OTLPExporter` from config, or ``None`` when disabled. | PUBLIC |

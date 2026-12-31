#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

from __future__ import annotations

__doc__ = """Official OpenTelemetry OTLP bridge for session telemetry (SPEC I.1).

All serialization and wire transport are delegated to the official
``opentelemetry.exporter.otlp.proto.http`` exporters and the official OTel SDK
(``LoggerProvider`` / ``BatchLogRecordProcessor`` / ``MeterProvider``).  There is
no hand-written OTLP JSON serializer and no custom flush thread in this module.

Opt-in via ``telemetry_otlp_*`` config or ``ENCRE_OTEL_ENDPOINT``.  The
opentelemetry packages are declared harness dependencies; without an endpoint
configured every function degrades to a safe local no-op (telemetry summaries
are still recorded locally in JSONL by ``EncreTelemetry``).
"""


import atexit
import os
from typing import Any

from encre.contracts.version import HARNESS_VERSION
from encre.logging_config import get_logger

logger = get_logger(__name__)

_OTLP_TIMEOUT_S = 5.0
_MAX_QUEUE = 2048
_PAYLOAD_BODY_LIMIT = 8000


def _otlp_sdk_available() -> bool:
    """Whether official opentelemetry SDK + OTLP HTTP exporter packages import."""
    try:
        from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter  # noqa: F401
        from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter  # noqa: F401
        from opentelemetry.sdk.logs import LoggerProvider  # noqa: F401
        from opentelemetry.sdk.metrics import MeterProvider  # noqa: F401

        return True
    except Exception:
        return False


def _endpoint() -> str:
    return os.environ.get("ENCRE_OTEL_ENDPOINT", "").strip()


def _derive_endpoint(endpoint: str, signal: str) -> str:
    """Normalize a configured OTLP base/logs/metrics URL for a signal."""
    base = (endpoint or "").strip().rstrip("/")
    if not base:
        return ""
    for suffix in ("/v1/logs", "/v1/metrics", "/v1/traces"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    return f"{base}/v1/{signal}"


def _severity_for(record: dict[str, Any]) -> tuple[Any, str]:
    from opentelemetry.logs import SeverityNumber

    event = str(record.get("event") or record.get("type") or "unknown")
    if event == "tool_call" and not record.get("success", True):
        return SeverityNumber.ERROR, "ERROR"
    if event == "retry":
        return SeverityNumber.WARN, "WARN"
    return SeverityNumber.INFO, "INFO"


def _attributes_for(record: dict[str, Any]) -> dict[str, Any]:
    attrs: dict[str, Any] = {}
    for key, value in record.items():
        if value is None or isinstance(value, bool):
            attrs[str(key)] = value if value is not None else False
        elif isinstance(value, int | float | str):
            attrs[str(key)] = value if not isinstance(value, str) else value[:2000]
        else:
            attrs[str(key)] = str(value)[:2000]
    return attrs


class OTLPExporter:
    """Buffered official OTLP/HTTP logs bridge backed by the OTel SDK.

    Public signature is preserved for compatibility with ``EncreTelemetry``;
    batching, queue bounds and background flushing are handled by the official
    ``BatchLogRecordProcessor`` rather than bespoke serialization/thread code.
    """

    def __init__(
        self,
        endpoint: str,
        service_name: str = "encre-harness",
        interval_seconds: int = 30,
        session_id: str = "",
    ) -> None:
        self._endpoint = endpoint
        self._service_name = service_name or "encre-harness"
        self._session_id = session_id
        self._interval = max(1, int(interval_seconds))
        self._closed = False
        self._logger: Any = None
        self._provider: Any = None

        if not endpoint or not _otlp_sdk_available():
            if endpoint and not _otlp_sdk_available():
                logger.info(
                    "official opentelemetry-exporter-otlp package not installed; "
                    "OTLP export disabled (telemetry continues locally in JSONL)"
                )
            return

        try:
            from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
            from opentelemetry.sdk.logs import LoggerProvider
            from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
            from opentelemetry.sdk.resources import Resource

            res = Resource.create({
                "service.name": self._service_name,
                "session.id": self._session_id,
            })
            self._provider = LoggerProvider(resource=res)
            logs_url = _derive_endpoint(endpoint, "logs") or endpoint
            exporter = OTLPLogExporter(endpoint=logs_url, timeout=_OTLP_TIMEOUT_S)
            self._provider.add_log_record_processor(BatchLogRecordProcessor(
                exporter,
                schedule_delay_millis=self._interval * 1000,
                max_queue_size=_MAX_QUEUE,
                max_export_batch_size=512,
            ))
            self._logger = self._provider.get_logger("encre.telemetry", HARNESS_VERSION)
        except Exception as exc:
            logger.warning("failed to initialize official OTLP log provider: %s", exc)
            self._provider = None
            self._logger = None

    def append(self, record: dict[str, Any]) -> None:
        """Emit one telemetry record as an official OTel log record (never raises)."""
        if self._closed or self._logger is None or not isinstance(record, dict):
            return
        try:
            import time

            sev_num, sev_text = _severity_for(record)
            attrs = _attributes_for(record)
            attrs["session.id"] = self._session_id
            body = str(record)[:_PAYLOAD_BODY_LIMIT]
            self._logger.emit(
                timestamp=time.time_ns(),
                body=body,
                attributes=attrs,
                severity_number=sev_num,
                severity_text=sev_text,
            )
        except Exception as exc:
            logger.debug("append failed: %s", exc)

    def flush(self) -> bool:
        """Flush the official batch processor; returns True on success."""
        if self._closed or self._provider is None:
            return False
        try:
            self._provider.force_flush(timeout_millis=10000)
            return True
        except Exception as exc:
            logger.debug("flush failed: %s", exc)
            return False

    def close(self) -> None:
        """Shut down the official provider (flushes queued logs, best effort)."""
        if self._closed:
            return
        self._closed = True
        try:
            atexit.unregister(self.close)
        except Exception as exc:
            logger.debug("unregister atexit hook failed: %s", exc)
        try:
            if self._provider is not None:
                self._provider.shutdown()
        except Exception as exc:
            logger.debug("shutdown failed: %s", exc)

    def export_summary(self, summary: dict[str, Any], session_id: str = "") -> bool:
        """Export session-summary metrics via official OTLP metric exporter."""
        try:
            return export_session_summary(
                summary,
                session_id or self._session_id,
                endpoint=self._endpoint,
                service_name=self._service_name,
            )
        except Exception as exc:
            logger.debug("summary export failed: %s", exc)
            return False


#: Summary keys mapped to official OTel Gauge instruments (metric names unchanged).
_SUMMARY_GAUGES: tuple[tuple[str, str], ...] = (
    ("encre.session.duration_s", "session_duration_s"),
    ("encre.session.turns", "total_turns"),
    ("encre.session.tool_calls", "total_tool_calls"),
    ("encre.session.failed_tool_calls", "failed_tool_calls"),
    ("encre.session.avg_tool_latency_ms", "avg_tool_latency_ms"),
    ("encre.session.avg_turn_latency_ms", "avg_turn_latency_ms"),
    ("encre.session.compactions", "compactions"),
    ("encre.session.retries", "total_retries"),
    ("encre.session.cost_usd", "session_cost_usd"),
    ("encre.session.input_tokens", "session_input_tokens"),
    ("encre.session.cache_hit_tokens", "session_cache_hit_tokens"),
    ("encre.session.cache_hit_rate", "session_cache_hit_rate"),
)


def _export_summary_with_official_sdk(
    summary: dict[str, Any],
    metrics_url: str,
    service_name: str,
    session_id: str,
) -> bool:
    from opentelemetry.exporter.otlp.proto.http.metric_exporter import (
        OTLPMetricExporter,
        MetricExportResult,
    )
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import InMemoryMetricReader
    from opentelemetry.sdk.resources import Resource

    reader = InMemoryMetricReader()
    res = Resource.create({"service.name": service_name or "encre", "session.id": session_id})
    provider = MeterProvider(resource=res, metric_readers=[reader])
    try:
        meter = provider.get_meter("encre.telemetry", HARNESS_VERSION)
        attrs = {"session.id": session_id, "service.name": service_name or "encre"}
        for instrument_name, key in _SUMMARY_GAUGES:
            try:
                val = float(summary.get(key, 0) or 0.0)
            except (TypeError, ValueError):
                val = 0.0
            gauge = meter.create_gauge(instrument_name)
            gauge.set(val, attrs)
        md = reader.get_metrics_data()
        exporter = OTLPMetricExporter(endpoint=metrics_url, timeout=_OTLP_TIMEOUT_S)
        result = exporter.export(md)
        try:
            exporter.shutdown()
        except Exception as exc:
            logger.debug("metric exporter shutdown failed: %s", exc)
        return result == MetricExportResult.SUCCESS
    finally:
        try:
            provider.shutdown()
        except Exception as exc:
            logger.debug("meter provider shutdown failed: %s", exc)


def export_session_summary(
    summary: dict[str, Any],
    session_id: str,
    *,
    endpoint: str = "",
    service_name: str = "",
) -> bool:
    """Export session-summary gauges to OTLP via the official exporter.

    Never raises.  Returns ``False`` when disabled, empty or the ``otlp`` extra
    is not installed (session summary is still persisted locally by recorder).
    """
    if not summary:
        return False
    target = endpoint or _endpoint()
    metrics_url = _derive_endpoint(target, "metrics")
    if not metrics_url:
        return False
    if not _otlp_sdk_available():
        logger.info("official OTLP exporter not installed; summary kept locally")
        return False
    try:
        return bool(_export_summary_with_official_sdk(
            summary, metrics_url, service_name or "encre", session_id,
        ))
    except Exception as exc:
        logger.debug("session summary export failed: %s", exc)
        return False


def build_otlp_exporter(config: Any, session_id: str = "") -> OTLPExporter | None:
    """Create an :class:`OTLPExporter` from config, or ``None`` when disabled."""
    try:
        if config is None:
            return None
        if isinstance(config, dict):
            enabled = bool(config.get("enabled", False))
            endpoint = str(config.get("endpoint", "") or "").strip()
            service = str(config.get("service_name", "") or "encre-harness")
            interval = int(config.get("export_interval_seconds", 30) or 30)
        else:
            enabled = bool(getattr(config, "telemetry_otlp_enabled", False))
            endpoint = str(getattr(config, "telemetry_otlp_endpoint", "") or "").strip()
            service = str(getattr(config, "telemetry_otlp_service_name", "") or "encre-harness")
            interval = int(getattr(config, "telemetry_otlp_export_interval_seconds", 30) or 30)
        if not enabled or not endpoint:
            return None
        exporter = OTLPExporter(
            endpoint,
            service_name=service,
            interval_seconds=interval,
            session_id=session_id,
        )
        atexit.register(exporter.close)
        return exporter
    except Exception as exc:
        logger.debug("exporter build failed: %s", exc)
        return None

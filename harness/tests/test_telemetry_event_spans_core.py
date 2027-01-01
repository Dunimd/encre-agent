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
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

"""SPEC I.1 core verification: event-driven OTel spans + official OTLP exporters.

Proves:
1. loop source has zero direct trace_llm_call / trace_tool_call calls;
2. telemetry/otlp.py has no hand-written OTLP JSON serialization, and official
   OTLP HTTP exporters actually POST application/x-protobuf payloads to a local
   collector (decoded here with official opentelemetry.proto messages);
3. graceful no-op when official otlp package is simulated as missing;
4. setup_tracing works with real OTel SDK (fixing historical _Resource bug);
5. a real agent loop turn produces OTel spans (agent.turn -> llm.* / tool.*)
   purely via domain events consumed by TelemetrySpanSubscriber.
"""


import ast
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, ClassVar

import pytest

ENCRE_DIR = Path(__file__).resolve().parents[1] / "encre"


def test_noop_span_and_end_span_fallback_support_optional_end_time() -> None:
    """The no-op span matches the OTel end(end_time=...) signature and the
    telemetry bridge falls back once for spans that only implement end()."""
    from encre.telemetry.spans import _end_span
    from encre.tracing import _NoOpSpan

    noop = _NoOpSpan()
    noop.end()
    noop.end(end_time=123)

    class _LegacySpan:
        def __init__(self) -> None:
            self.ended = 0

        def end(self) -> None:
            self.ended += 1

    legacy = _LegacySpan()
    _end_span(legacy, 456)
    assert legacy.ended == 1


def test_loop_has_zero_direct_tracing_span_calls() -> None:
    for py in (ENCRE_DIR / "loop").rglob("*.py"):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                name = func.id if isinstance(func, ast.Name) else (func.attr if isinstance(func, ast.Attribute) else "")
                assert name not in ("trace_llm_call", "trace_tool_call"), f"{py} still calls {name} directly"
            elif isinstance(node, ast.ImportFrom):
                assert not (
                    node.module == "encre.tracing"
                    and any(a.name in ("trace_llm_call", "trace_tool_call") for a in node.names)
                ), f"{py} imports trace_llm_call/trace_tool_call from encre.tracing"


def test_otlp_module_has_no_handwritten_json_or_thread() -> None:
    src = (ENCRE_DIR / "telemetry" / "otlp.py").read_text(encoding="utf-8")
    assert "resourceLogs" not in src and "resourceMetrics" not in src
    assert "threading.Thread" not in src
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "post_bytes_sync":
            pytest.fail("otlp.py must not hand-post via capabilities.net.post_bytes_sync")


@pytest.fixture
def otlp_collector():
    pytest.importorskip(
        "opentelemetry.proto.collector.logs.v1.logs_service_pb2",
        reason="OTLP exporter tests require opentelemetry-proto",
    )
    pytest.importorskip(
        "opentelemetry.exporter.otlp.proto.http.trace_exporter",
        reason="OTLP exporter tests require opentelemetry-exporter-otlp-proto-http",
    )
    from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import ExportLogsServiceRequest
    from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import ExportMetricsServiceRequest
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

    posts: list[tuple[str, str, bytes]] = []

    class _Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            posts.append((self.path, str(self.headers.get("Content-Type") or ""), body))
            self.send_response(200)
            self.send_header("Content-Type", "application/x-protobuf")
            self.end_headers()
            self.wfile.write(b"")

        def log_message(self, *args: Any) -> None:
            return None

    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = int(server.server_address[1])

    class _Collector:
        url = f"http://127.0.0.1:{port}"
        requests = posts

        def parsed_logs(self):
            out = []
            for path, ctype, body in posts:
                if path.endswith("/v1/logs"):
                    assert ctype == "application/x-protobuf"
                    req = ExportLogsServiceRequest()
                    req.ParseFromString(body)
                    out.extend(req.resource_logs)
            return out

        def parsed_metrics(self):
            out = []
            for path, ctype, body in posts:
                if path.endswith("/v1/metrics"):
                    assert ctype == "application/x-protobuf"
                    req = ExportMetricsServiceRequest()
                    req.ParseFromString(body)
                    out.extend(req.resource_metrics)
            return out

        def parsed_spans(self):
            out = []
            for path, ctype, body in posts:
                if path.endswith("/v1/traces"):
                    assert ctype == "application/x-protobuf"
                    req = ExportTraceServiceRequest()
                    req.ParseFromString(body)
                    out.extend(req.resource_spans)
            return out

    try:
        yield _Collector()
    finally:
        server.shutdown()
        server.server_close()


def _run_coro(coro):
    import asyncio

    return asyncio.run(coro)


@pytest.mark.asyncio
async def test_official_otlp_logs_and_metrics_export_protobuf(otlp_collector) -> None:
    from encre.telemetry.otlp import (
        OTLPExporter,
        build_otlp_exporter,
        export_session_summary,
    )

    assert build_otlp_exporter(None) is None
    assert build_otlp_exporter({"enabled": False, "endpoint": otlp_collector.url}) is None

    exporter = build_otlp_exporter(
        {
            "enabled": True,
            "endpoint": otlp_collector.url,
            "service_name": "encre-test",
            "export_interval_seconds": 60,
        },
        session_id="sess-official",
    )
    assert isinstance(exporter, OTLPExporter)
    exporter.append({"event": "tool_call", "tool": "read_file", "success": True})
    exporter.append({"event": "tool_call", "tool": "bash", "success": False})
    assert exporter.flush() is True
    exporter.close()
    exporter.close()  # idempotent

    resource_logs = otlp_collector.parsed_logs()
    assert resource_logs, "no official OTLP log requests reached collector"
    bodies_and_sev = []
    for rl in resource_logs:
        for s in rl.scope_logs:
            for lr in s.log_records:
                attrs = {kv.key: (kv.value.string_value or str(kv.value)) for kv in lr.attributes}
                bodies_and_sev.append((lr.severity_text, lr.body.string_value, attrs))
    all_text = json.dumps(bodies_and_sev, ensure_ascii=False)
    assert "sess-official" in all_text, f"session.id attribute missing in OTLP logs: {all_text[:400]}"
    assert any(sev == "ERROR" for sev, _, _ in bodies_and_sev), f"failed tool record severity != ERROR: {bodies_and_sev}"

    ok = export_session_summary(
        {
            "session_duration_s": 12.5,
            "total_turns": 3,
            "total_tool_calls": 5,
            "failed_tool_calls": 1,
            "avg_tool_latency_ms": 120.0,
            "avg_turn_latency_ms": 300.0,
            "compactions": 0,
            "total_retries": 1,
            "session_cost_usd": 0.01,
            "session_input_tokens": 1000,
            "session_cache_hit_tokens": 200,
            "session_cache_hit_rate": 0.2,
        },
        "sess-metrics",
        endpoint=otlp_collector.url,
        service_name="encre-test",
    )
    assert ok is True, "export_session_summary should succeed against live mock collector"
    metric_names: set[str] = set()
    for rm in otlp_collector.parsed_metrics():
        for sm in rm.scope_metrics:
            for m in sm.metrics:
                metric_names.add(m.name)
    assert "encre.session.turns" in metric_names and "encre.session.cost_usd" in metric_names, metric_names


def test_otlp_unavailable_extra_graceful_noop(monkeypatch: pytest.MonkeyPatch) -> None:
    from encre.telemetry import otlp as otlp_mod

    monkeypatch.setattr(otlp_mod, "_otlp_sdk_available", lambda: False)
    # Summary export degrades safely without raising or posting.
    assert otlp_mod.export_session_summary({"total_turns": 1}, "s", endpoint="http://127.0.0.1:9") is False
    exp = otlp_mod.OTLPExporter("http://127.0.0.1:9", session_id="s")
    exp.append({"event": "retry"})
    assert exp.flush() is False
    exp.close()


def test_setup_tracing_real_sdk_spans_export(otlp_collector) -> None:
    from encre import tracing

    try:
        tracing.setup_tracing(enabled=True, service_name="encre-trace-test", endpoint=otlp_collector.url)
        tracer = tracing._tracer
        assert tracer is not None
        # Real OTel span creation through official SDK must work (Resource fix).
        span = tracer.start_span("manual.test.span", attributes={"k": "v"})
        span.end()
        assert tracer._mem_exporter is not None
        finished = list(tracer._mem_exporter.get_finished_spans())
        assert any(s.name == "manual.test.span" for s in finished), "InMemorySpanExporter got no spans"

        # Flush provider processors so BatchSpanProcessor ships OTLP protobuf.
        if tracer._provider is not None:
            tracer._provider.force_flush(timeout_millis=10000)
        spans = otlp_collector.parsed_spans()
        span_names = [s.name for rs in spans for ss in rs.scope_spans for s in ss.spans]
        assert "manual.test.span" in span_names, f"official OTLP trace exporter did not deliver span: {span_names}"
    finally:
        tracer_obj = getattr(tracing, "_tracer", None)
        prov = getattr(tracer_obj, "_provider", None)
        if prov is not None:
            try:
                prov.shutdown()
            except Exception:
                pass
        tracing.setup_tracing(enabled=False)


@pytest.mark.asyncio
async def test_real_loop_emits_domain_events_subscriber_builds_otel_span_tree(tmp_path: Path) -> None:
    pytest.importorskip(
        "opentelemetry.sdk.trace",
        reason="OTel span tree test requires opentelemetry-sdk",
    )
    from encre import tracing
    from encre.backends.base import BaseBackend
    from encre.config import EncreConfig
    from encre.sdk import EncreSDK
    from encre.tools.base import EncreTool
    from encre.utils.types import create_backend_finish, create_backend_text, create_backend_tool_call

    tracing.setup_tracing(enabled=True, service_name="encre-e2e-span-test", endpoint="")
    tracer = tracing._tracer
    assert tracer is not None and tracer._mem_exporter is not None

    class _CalcTool(EncreTool):
        name = "span_calc"
        description = "Add two integers."
        input_schema: ClassVar[dict[str, Any]] = {
            "type": "object",
            "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
            "required": ["a", "b"],
        }

        async def execute(self, a: int = 0, b: int = 0, **_: Any) -> str:
            return str(a + b)

    class _ScriptBackend(BaseBackend):
        def __init__(self) -> None:
            self.step = 0

        async def chat(self, messages=None, tools=None, **kwargs):
            self.step += 1
            if self.step == 1:
                yield create_backend_tool_call("call_span_1", "span_calc", json.dumps({"a": 20, "b": 22}))
                yield create_backend_finish("tool_calls")
            else:
                yield create_backend_text("The sum is 42.")
                yield create_backend_finish("stop", {"input_tokens": 11, "output_tokens": 7})

        def supports_tool_calling(self) -> bool:
            return True

        def context_window_size(self) -> int:
            return 200_000

    cfg = EncreConfig(
        model="span-model",
        backend_type="openai",
        permission_mode="bypass",
        tracing_enabled=True,
        tracing_service_name="encre-e2e-span-test",
        tracing_endpoint="",
    )
    sdk = EncreSDK.from_config(cfg, tools=[_CalcTool()], register_builtins=False, storage_root=tmp_path)
    tracer = tracing._tracer
    assert tracer is not None and getattr(tracer, "_mem_exporter", None) is not None
    sdk.loop.backend = _ScriptBackend()
    try:
        events = [ev async for ev in sdk.run("compute 20+22")]
        assert any(getattr(e, "reason", "") == "stop" for e in events)

        # Give bus subscription dispatch (sync) — spans already emitted synchronously.
        finished = list(tracer._mem_exporter.get_finished_spans())
        names = [s.name for s in finished]
        by_name = {s.name: s for s in finished}
        assert "agent.turn" in names, f"missing agent.turn span; spans={names}"
        assert "tool.span_calc" in names, f"missing tool.span_calc span; spans={names}"
        assert any(n.startswith("llm.") for n in names), f"missing llm.* span; spans={names}"

        turn_span_ids = {s.context.span_id for s in finished if s.name == "agent.turn"}
        tool_span = by_name["tool.span_calc"]
        llm_span = next(s for s in finished if s.name.startswith("llm."))
        assert tool_span.parent is not None and tool_span.parent.span_id in turn_span_ids
        assert llm_span.parent is not None and llm_span.parent.span_id in turn_span_ids
        assert tool_span.attributes.get("tool.name") == "span_calc"
        assert tool_span.attributes.get("tool.success") is True
        assert llm_span.attributes.get("llm.model") == "span-model"
        # OTel GenAI semantic conventions are published alongside the
        # OpenInference attributes so standard consumers see both.
        assert tool_span.attributes.get("gen_ai.operation.name") == "execute_tool"
        assert tool_span.attributes.get("gen_ai.tool.name") == "span_calc"
        assert tool_span.attributes.get("gen_ai.tool.type") == "function"
        llm_spans = [s for s in finished if s.name.startswith("llm.")]
        stop_span = next(
            s
            for s in llm_spans
            if "stop"
            in (s.attributes.get("gen_ai.response.finish_reasons") or ())
        )
        assert llm_span.attributes.get("gen_ai.operation.name") == "chat"
        assert llm_span.attributes.get("gen_ai.request.model") == "span-model"
        assert stop_span.attributes.get("gen_ai.usage.input_tokens") is not None
        assert stop_span.attributes.get("gen_ai.usage.output_tokens") is not None
        assert list(stop_span.attributes.get("gen_ai.response.finish_reasons")) == ["stop"]
        assert stop_span.attributes.get("attempt") == 1
        turn_span = by_name["agent.turn"]
        assert turn_span.attributes.get("gen_ai.operation.name") == "invoke_agent"
        assert turn_span.attributes.get("gen_ai.conversation.id")
        assert tool_span.end_time >= tool_span.start_time
    finally:
        tracing.setup_tracing(enabled=False)
        await sdk.aclose()

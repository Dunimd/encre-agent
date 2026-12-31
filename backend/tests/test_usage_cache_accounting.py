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

"""Tests for canonical prompt-cache accounting.

Covers:

* ``normalize_usage`` producing ``input_tokens_total`` as the full prompt
  count and de-duplicating cache aliases for every documented provider wire
  shape (OpenAI Chat/Responses, Anthropic Messages, Google Gemini, AWS
  Bedrock Converse, DeepSeek, Kimi, Qwen/DashScope, Tencent TokenHub,
  OpenRouter/DeepInfra, llama.cpp), staying idempotent when re-normalized;
* ``_usage_cache_stats`` keeping every cache-hit rate inside ``[0, 1]``
  for canonical and legacy turn records;
* ``EncreTelemetry.get_all_sessions_usage`` exposing the aggregate cache
  hit rate plus session summaries.
"""

from pathlib import Path
import asyncio

import httpx

from encre.backends.base import normalize_usage
from encre.backends.openai_compatible import OpenAICompatibleBackend
from encre.backends.provider_profile import ProfileBackend
from encre.telemetry import EncreTelemetry
from encre.telemetry.recorder import _usage_cache_stats
from encre.utils.types import BackendFinish
from encre_agent.provider_catalog import PROFILES

_ANTHROPIC_RAW = {
    "input_tokens": 1000,
    "output_tokens": 200,
    "cache_read_input_tokens": 50000,
    "cache_creation_input_tokens": 2000,
}
_OPENAI_RAW = {
    "prompt_tokens": 10000,
    "completion_tokens": 500,
    "total_tokens": 10500,
    "prompt_tokens_details": {"cached_tokens": 8000},
}


class TestNormalizeUsageCacheAccounting:
    """``normalize_usage`` must make the cache-hit denominator canonical."""

    def test_anthropic_uncached_input_is_completed_to_prompt_total(self):
        out = normalize_usage(_ANTHROPIC_RAW, input_excludes_cache=True)
        assert out["input_tokens"] == 1000
        assert out["input_tokens_total"] == 1000 + 50000 + 2000
        assert out["cache_read_input_tokens"] == 50000
        assert out["cache_creation_input_tokens"] == 2000
        assert out["total_tokens"] == 1000 + 50000 + 2000 + 200
        assert out["cache_read_input_tokens"] <= out["input_tokens_total"]

    def test_normalizing_twice_is_idempotent(self):
        first = normalize_usage(_ANTHROPIC_RAW, input_excludes_cache=True)
        second = normalize_usage(first)
        assert second["input_tokens_total"] == first["input_tokens_total"]
        assert second["cache_read_input_tokens"] == first["cache_read_input_tokens"]
        assert second["total_tokens"] == first["total_tokens"]

    def test_openai_prompt_tokens_is_already_the_prompt_total(self):
        out = normalize_usage(_OPENAI_RAW)
        assert out["input_tokens_total"] == 10000
        assert out["cache_read_input_tokens"] == 8000
        stats = _usage_cache_stats(out)
        assert stats["cache_hit_rate"] == 0.8

    def test_openai_responses_cached_details_are_collected(self):
        out = normalize_usage({
            "input_tokens": 9000,
            "output_tokens": 100,
            "total_tokens": 9100,
            "input_tokens_details": {"cached_tokens": 6000},
        })
        assert out["input_tokens_total"] == 9000
        assert out["cache_read_input_tokens"] == 6000
        assert _usage_cache_stats(out)["cache_hit_rate"] == 0.6667

    def test_google_cached_content_is_a_subset_of_prompt_tokens(self):
        out = normalize_usage({
            "input_tokens": 4000,
            "output_tokens": 50,
            "cachedContentTokenCount": 3000,
        })
        assert out["input_tokens_total"] == 4000
        assert out["cache_read_input_tokens"] == 3000
        assert _usage_cache_stats(out)["cache_hit_rate"] == 0.75

    def test_duplicate_cache_aliases_are_not_summed(self):
        # DeepSeek reports the same hit count under both
        # ``prompt_tokens_details.cached_tokens`` and
        # ``prompt_cache_hit_tokens``; summing them doubled the recorded hits
        # and dragged a ~98% real hit rate down to ~66%.
        out = normalize_usage({
            "prompt_tokens": 10000,
            "completion_tokens": 500,
            "total_tokens": 10500,
            "prompt_tokens_details": {"cached_tokens": 9400},
            "prompt_cache_hit_tokens": 9400,
            "prompt_cache_miss_tokens": 600,
        })
        assert out["cache_read_input_tokens"] == 9400
        assert out["input_tokens_total"] == 10000
        assert _usage_cache_stats(out)["cache_hit_rate"] == 0.94

    def test_openai_and_azure_cache_write_tokens_are_mapped(self):
        # GPT-5.6+, Azure OpenAI, Kimi, DeepInfra and OpenRouter report cache
        # writes alongside reads inside the details object.  The write count
        # is not a hit, and prompt_tokens already includes it.
        out = normalize_usage({
            "prompt_tokens": 1566,
            "completion_tokens": 1518,
            "total_tokens": 3084,
            "prompt_tokens_details": {
                "cached_tokens": 1408,
                "cache_write_tokens": 0,
            },
        })
        assert out["cache_read_input_tokens"] == 1408
        assert out.get("cache_creation_input_tokens", 0) == 0
        assert out["input_tokens_total"] == 1566
        stats = _usage_cache_stats(out)
        assert stats["cache_hit_rate"] == 0.8991

        written = normalize_usage({
            "prompt_tokens": 2000,
            "completion_tokens": 100,
            "prompt_tokens_details": {
                "cached_tokens": 1200,
                "cache_write_tokens": 300,
            },
        })
        assert written["cache_read_input_tokens"] == 1200
        assert written["cache_creation_input_tokens"] == 300
        assert written["input_tokens_total"] == 2000

    def test_openai_responses_cache_write_tokens_are_mapped(self):
        out = normalize_usage({
            "input_tokens": 5000,
            "output_tokens": 120,
            "input_tokens_details": {
                "cached_tokens": 4000,
                "cache_write_tokens": 600,
            },
        })
        assert out["input_tokens_total"] == 5000
        assert out["cache_read_input_tokens"] == 4000
        assert out["cache_creation_input_tokens"] == 600
        assert _usage_cache_stats(out)["cache_hit_rate"] == 0.8

    def test_qwen_explicit_cache_aliases_are_not_summed(self):
        # Qwen/DashScope reports the same write count as cache_write_tokens,
        # cache_creation_input_tokens and a TTL breakdown inside cache_creation.
        out = normalize_usage({
            "prompt_tokens": 4096,
            "completion_tokens": 80,
            "prompt_tokens_details": {
                "cached_tokens": 1024,
                "cache_write_tokens": 2048,
                "cache_creation_input_tokens": 2048,
                "cache_creation": {
                    "ephemeral_5m_input_tokens": 2048,
                    "cache_creation_input_tokens": 2048,
                },
            },
        })
        assert out["cache_read_input_tokens"] == 1024
        assert out["cache_creation_input_tokens"] == 2048
        assert out["input_tokens_total"] == 4096
        assert _usage_cache_stats(out)["cache_hit_rate"] == 0.25

    def test_qwen_ttl_breakdown_is_used_when_scalar_is_absent(self):
        out = normalize_usage({
            "prompt_tokens": 6000,
            "prompt_tokens_details": {
                "cached_tokens": 1000,
                "cache_creation": {
                    "ephemeral_5m_input_tokens": 1000,
                    "ephemeral_1h_input_tokens": 2000,
                },
            },
        })
        assert out["cache_creation_input_tokens"] == 3000
        assert out["input_tokens_total"] == 6000

    def test_tencent_flat_cache_read_and_write_tokens_are_mapped(self):
        out = normalize_usage({
            "prompt_tokens": 8000,
            "completion_tokens": 200,
            "cache_read_tokens": 5000,
            "cache_write_tokens": 700,
            "prompt_tokens_details": {"cached_tokens": 5000},
        })
        assert out["cache_read_input_tokens"] == 5000
        assert out["cache_creation_input_tokens"] == 700
        assert out["input_tokens_total"] == 8000
        assert _usage_cache_stats(out)["cache_hit_rate"] == 0.625

    def test_anthropic_raw_payload_is_detected_without_flag(self):
        out = normalize_usage({
            "input_tokens": 1000,
            "output_tokens": 200,
            "cache_read_input_tokens": 50000,
            "cache_creation_input_tokens": 2000,
        })
        assert out["input_tokens_total"] == 53000
        assert _usage_cache_stats(out)["cache_hit_rate"] == 0.9434

    def test_bedrock_converse_cache_fields_are_added_to_prompt_total(self):
        # AWS docs: inputTokens excludes cacheReadInputTokens and
        # cacheWriteInputTokens; total input = inputTokens + read + write.
        out = normalize_usage({
            "inputTokens": 2000,
            "outputTokens": 300,
            "totalTokens": 5300,
            "cacheReadInputTokens": 2500,
            "cacheWriteInputTokens": 500,
            "cacheDetails": [
                {"ttl": "5m", "inputTokens": 500},
            ],
        })
        assert out["input_tokens"] == 2000
        assert out["input_tokens_total"] == 5000
        assert out["cache_read_input_tokens"] == 2500
        assert out["cache_creation_input_tokens"] == 500
        assert out["total_tokens"] == 5300
        assert _usage_cache_stats(out)["cache_hit_rate"] == 0.5

    def test_llamacpp_timings_cache_n_is_used(self):
        out = normalize_usage({
            "prompt_tokens": 4000,
            "completion_tokens": 100,
            "timings": {"cache_n": 3500},
        })
        assert out["cache_read_input_tokens"] == 3500
        assert out["input_tokens_total"] == 4000
        assert _usage_cache_stats(out)["cache_hit_rate"] == 0.875

    def test_kimi_anthropic_messages_ttl_breakdown_is_not_double_counted(self):
        out = normalize_usage({
            "input_tokens": 500,
            "output_tokens": 100,
            "cache_read_input_tokens": 3000,
            "cache_creation_input_tokens": 1500,
            "cache_creation": {
                "ephemeral_5m_input_tokens": 1000,
                "ephemeral_1h_input_tokens": 500,
            },
        }, input_excludes_cache=True)
        assert out["cache_creation_input_tokens"] == 1500
        assert out["input_tokens_total"] == 5000
        assert _usage_cache_stats(out)["cache_hit_rate"] == 0.6


class TestStreamingUsageRequest:
    """Every OpenAI-chat provider must request streaming usage by default."""

    def test_profile_and_generic_backends_request_stream_usage(self):
        tencent = next(p for p in PROFILES if p.name == "tencent")
        profile_be = ProfileBackend(tencent, api_key="k", model="m")
        data = profile_be._build_request_data(
            messages=[{"role": "user", "content": "hi"}], stream=True,
        )
        assert data["stream_options"] == {"include_usage": True}
        assert "stream_options" not in profile_be._build_request_data(
            messages=[{"role": "user", "content": "hi"}], stream=False,
        )

        generic = OpenAICompatibleBackend(
            api_key="k", base_url="http://localhost:8000/v1",
            model="m", protocol="openai-chat",
        )
        generic_data = generic._build_request_data(
            messages=[{"role": "user", "content": "hi"}], stream=True,
        )
        assert generic_data["stream_options"] == {"include_usage": True}

    def test_strict_provider_rejecting_stream_options_falls_back(self, monkeypatch):
        be = OpenAICompatibleBackend(
            api_key="k", base_url="http://localhost:8000/v1",
            model="m", protocol="openai-chat",
        )
        monkeypatch.setattr(be, "_get_client", lambda: object())
        monkeypatch.setattr(be, "_build_headers", lambda: {})
        monkeypatch.setattr(be, "_prepare_request_kwargs", lambda: {})
        seen_bodies: list[dict] = []

        async def fake_stream(client, headers, data, extra_kwargs):
            seen_bodies.append(dict(data))
            if "stream_options" in data:
                request = httpx.Request("POST", "http://localhost:8000/v1/chat/completions")
                response = httpx.Response(
                    400, request=request,
                    content=b'{"error":"unknown field stream_options"}',
                )
                raise httpx.HTTPStatusError(
                    "HTTP 400: unknown field stream_options",
                    request=request, response=response,
                )
            yield BackendFinish(reason="stop", usage=None)

        monkeypatch.setattr(be, "_stream_response", fake_stream)

        async def collect():
            return [
                event
                async for event in be.chat(
                    messages=[{"role": "user", "content": "hi"}], stream=True,
                )
            ]

        events = asyncio.run(collect())
        assert len(seen_bodies) == 2
        assert "stream_options" in seen_bodies[0]
        assert "stream_options" not in seen_bodies[1]
        assert be._include_stream_usage is False
        assert isinstance(events[-1], BackendFinish)


class TestUsageCacheStats:
    """The derived cache figures must never leave ``[0, 1]``."""

    def test_legacy_anthropic_record_is_reconciled(self):
        # Pre-fix record: input_tokens excluded cache tokens.
        stats = _usage_cache_stats({
            "input_tokens": 1000,
            "output_tokens": 200,
            "cache_read_input_tokens": 50000,
            "cache_creation_input_tokens": 2000,
        })
        assert stats["input_tokens"] == 53000
        assert stats["cache_hit_tokens"] == 50000
        assert stats["cache_hit_rate"] == 0.9434

    def test_legacy_double_counted_openai_record_is_halved(self):
        # Old DeepSeek record: ``input_tokens`` is the full prompt and
        # ``total_tokens == input + output``; cache_read was the alias sum
        # (2 x real hits) so it exceeded the prompt token count.
        stats = _usage_cache_stats({
            "input_tokens": 10000,
            "output_tokens": 500,
            "total_tokens": 10500,
            "cache_read_input_tokens": 18800,
        })
        assert stats["input_tokens"] == 10000
        assert stats["cache_hit_tokens"] == 9400
        assert stats["cache_hit_rate"] == 0.94

    def test_legacy_impossible_rate_is_clamped(self):
        stats = _usage_cache_stats({
            "input_tokens": 1000,
            "output_tokens": 10,
            "cache_read_input_tokens": 5000,
        })
        assert stats["input_tokens"] == 6000
        assert stats["cache_hit_rate"] <= 1.0

    def test_missing_usage_yields_zeroes(self):
        stats = _usage_cache_stats(None)
        assert stats == {
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "cache_hit_tokens": 0,
            "cache_hit_rate": 0.0,
        }


class TestTelemetryCacheAggregation:
    """Aggregate cache statistics from the recorder."""

    def test_record_turns_roll_up_into_global_cache_rate(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
        tel = EncreTelemetry(session_id="sess-cache")
        tel.record_turn(
            1, 1, 100.0,
            token_usage=normalize_usage(_ANTHROPIC_RAW, input_excludes_cache=True),
            model="claude-x",
        )
        tel.record_turn(
            2, 1, 100.0,
            token_usage=normalize_usage(_OPENAI_RAW),
            model="gpt-x",
        )

        stats = EncreTelemetry.get_all_sessions_usage()
        assert 0.0 <= stats["cache_hit_rate"] <= 1.0
        assert stats["cache_hit_rate"] == round(58000 / 63000, 4)
        sessions = stats["sessions"]
        assert len(sessions) == 1
        session = sessions[0]
        assert session["input_tokens"] == 53000 + 10000
        assert session["output_tokens"] == 200 + 500
        assert "turn_stats" not in session
        assert "cache_hit_rate" not in session
        assert "cache_hit_tokens" not in session

    def test_turns_inherit_model_and_emit_real_daily_usage(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
        tel = EncreTelemetry(session_id="sess-daily")
        tel.record_turn(
            1, 1, 100.0,
            token_usage=normalize_usage(_OPENAI_RAW),
            model="model-a",
            channel="normal",
        )
        # A follow-up turn without a model id must inherit the running model
        # instead of turning the whole session into an unknown-model bucket.
        tel.record_turn(
            2, 1, 100.0,
            token_usage=normalize_usage(_OPENAI_RAW),
            model="",
            channel="normal",
        )
        # A small secondary model must not steal the session's dominant model.
        tel.record_turn(
            3, 1, 100.0,
            token_usage=normalize_usage({
                "prompt_tokens": 100,
                "completion_tokens": 10,
                "total_tokens": 110,
            }),
            model="model-b",
            channel="normal",
        )

        stats = EncreTelemetry.get_all_sessions_usage()
        session = stats["sessions"][0]
        assert session["model"] == "model-a"
        daily = stats["daily_usage"]
        assert daily
        assert all(d["model"] in {"model-a", "model-b"} for d in daily)
        by_model = {d["model"]: d for d in daily}
        assert by_model["model-a"]["total_tokens"] == 2 * (10000 + 500)
        assert by_model["model-b"]["total_tokens"] == 110
        assert sum(d["total_tokens"] for d in daily) == session["total_tokens"]
        assert all(len(d["date"]) == 10 and d["date"][4] == "-" for d in daily)

    def test_legacy_cumulative_cannot_report_more_than_100_percent(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path))
        from encre.storage.io import write_json

        cumulative_path = Path(tmp_path) / "telemetry" / "cumulative.json"
        cumulative_path.parent.mkdir(parents=True, exist_ok=True)
        # Simulate an old cumulative.json written by the buggy formula:
        # total_cache_hit_tokens (1163) > total_input_tokens (1000).
        write_json(str(cumulative_path), {
            "total_input_tokens": 1000,
            "total_output_tokens": 10,
            "total_cache_hit_tokens": 1163,
            "total_tool_calls": 0,
        })
        stats = EncreTelemetry.get_all_sessions_usage()
        assert stats["cache_hit_rate"] == 1.0
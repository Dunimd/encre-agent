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

"""Core C.3 tests: single model attempt budget across transport + recovery.

Verifies that:
1. Transport retries and RecoveryEngine retries draw from ONE shared counter
   (never ``5x8x3`` multiplication).
2. GoogleBackend uses the shared ``retry_with_backoff`` helper and its shared
   budget (no private 5/8 loop), preserving 429 classification and
   ``Retry-After``.
3. A common deadline bounds both transport retries and recovery retries.
"""


import asyncio
from typing import Any

import httpx
import pytest

from encre.backends.google import GoogleBackend
from encre.backends.retry import (
    CURRENT_ATTEMPT_BUDGET,
    RETRY_BUDGET_SINK,
    RetryConfig,
    RequestAttemptBudget,
    retry_with_backoff,
)
from encre.model_gateway import ModelGateway
from encre.recovery.engine import RecoveryEngine, RetryBudget
from encre.utils.types import BackendError


def _http_error(status: int, *, retry_after: str | None = None) -> httpx.HTTPStatusError:
    headers = {"retry-after": retry_after} if retry_after is not None else {}
    req = httpx.Request("POST", "https://example.invalid/v1/models/m:streamGenerateContent")
    resp = httpx.Response(status, headers=headers, content=b'{"error": {"message": "unavailable"}}', request=req)
    return httpx.HTTPStatusError(f"HTTP {status}", request=req, response=resp)


@pytest.mark.asyncio
async def test_transport_and_recovery_spend_one_shared_counter() -> None:
    budget = RetryBudget()  # TURN_SCOPE_LIMITS["model"] == 6
    http_calls = 0

    class Always503Backend:
        model = "mock-model"

        async def chat(self, **kwargs: Any):
            nonlocal http_calls
            http_calls += 1
            raise _http_error(503)
            yield  # pragma: no cover

    gw = ModelGateway(Always503Backend())
    eng = RecoveryEngine(budget)
    tok_b = RETRY_BUDGET_SINK.set(budget)
    tok_c = CURRENT_ATTEMPT_BUDGET.set(RequestAttemptBudget(budget))
    try:
        attempts = 0
        while True:
            attempts += 1
            try:
                async for _ev in gw.stream(messages=[{"role": "user", "content": "hi"}]):
                    pass
                break
            except Exception as exc:
                d = eng.decide_model(exc)
                if d.action.value not in ("retry", "retry_with_backoff", "continue", "fallback_continue"):
                    break
                await asyncio.sleep(0)  # no real backoff wait in unit test
        # Total HTTP calls bounded by 1 initial + turn limit (6) -- NOT 5*6 or 8*6.
        assert http_calls <= 1 + RetryBudget.TURN_SCOPE_LIMITS["model"]
        assert http_calls <= 7
        assert budget.turn_spent.get("model", 0) <= RetryBudget.TURN_SCOPE_LIMITS["model"]
    finally:
        CURRENT_ATTEMPT_BUDGET.reset(tok_c)
        RETRY_BUDGET_SINK.reset(tok_b)


@pytest.mark.asyncio
async def test_request_attempt_budget_deadline_blocks_both_layers() -> None:
    cab = RequestAttemptBudget(timeout_seconds=0.05)
    assert cab.deadline_expired is False
    cab2 = RequestAttemptBudget(timeout_seconds=0.01)
    await asyncio.sleep(0.03)
    assert cab2.deadline_expired is True
    assert cab2.spend() is False

    # RecoveryEngine also refuses retry when shared deadline expired.
    eng = RecoveryEngine()
    tok = CURRENT_ATTEMPT_BUDGET.set(cab2)
    try:
        d = eng.decide_model(ConnectionError("reset"))
        assert d.action.value not in ("retry", "retry_with_backoff")
    finally:
        CURRENT_ATTEMPT_BUDGET.reset(tok)


@pytest.mark.asyncio
async def test_google_uses_shared_helper_and_preserves_429_retry_after(monkeypatch) -> None:
    b = GoogleBackend(api_key="fake", model="gemini-test", base_url="https://gen.invalid")
    try:
        calls: list[int] = []

        async def fake_do_stream(url: str, body: dict[str, Any]):
            calls.append(1)
            raise _http_error(429, retry_after="0.02")
            yield  # pragma: no cover

        # Rebuild decorated wrapper over the fake inner stream (simulating 429 server).
        monkeypatch.setattr(b, "_do_stream", fake_do_stream)
        b._decorated_stream = retry_with_backoff(config=b.retry_config)(fake_do_stream)

        cab = RequestAttemptBudget(max_retries=2)  # allow only 2 transport retries
        tok = CURRENT_ATTEMPT_BUDGET.set(cab)
        try:
            events = [ev async for ev in b.chat([{"role": "user", "content": "hi"}])]
        finally:
            CURRENT_ATTEMPT_BUDGET.reset(tok)

        # 1 initial + 2 budgeted retries = 3 HTTP attempts total (never 8x5).
        assert len(calls) == 3
        assert cab.spent == 2
        errs = [e for e in events if isinstance(e, BackendError)]
        assert len(errs) == 1
        assert "429" in errs[0].error
        assert errs[0].retry_after == pytest.approx(0.02)
        assert errs[0].category in ("rate_limit", "network", "server") or errs[0].code
    finally:
        await b._client.aclose()


@pytest.mark.asyncio
async def test_google_success_after_transient_503_and_nonstream_path(monkeypatch) -> None:
    b = GoogleBackend(api_key="fake", model="gemini-test", base_url="https://gen.invalid")
    try:
        calls = 0
        from encre.utils.types import create_backend_text, create_backend_finish

        async def flaky_nonstream(url: str, body: dict[str, Any]):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise _http_error(503, retry_after="0.01")
            yield create_backend_text("ok from gemini")
            yield create_backend_finish("stop", {})

        monkeypatch.setattr(b, "_do_non_stream", flaky_nonstream)
        b._decorated_non_stream = retry_with_backoff(
            config=RetryConfig(max_retries=3, base_delay=0.01, rate_limit_retries=3)
        )(flaky_nonstream)
        texts = []
        async for ev in b.chat([{"role": "user", "content": "ping"}], stream=False):
            if hasattr(ev, "text"):
                texts.append(ev.text)
        assert calls == 2
        assert "ok from gemini" in "".join(texts)
    finally:
        await b._client.aclose()

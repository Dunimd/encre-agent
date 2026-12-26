#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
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

"""Tests for the gateway session routing layer.

This module covers the session-key derivation (:func:`build_session_key`), the
wire serialization of :class:`SessionSource`, the :class:`SessionStore`
persistence contract, the :class:`SendResult` retry metadata and
:func:`classify_send_error`, the :class:`MessageEvent.source` enrichment with
the :meth:`BaseAdapter.get_chat_info` default, and the ``source`` propagation
on :class:`GatewayMessage` submit frames.

Key invariants under test:

- ``build_session_key`` produces a stable, collision-free canonical key that
  isolates sessions per platform/chat/user/thread and supports an optional
  per-user thread isolation mode and a profile namespace.
- ``SessionSource`` round-trips losslessly through ``to_dict``/``from_dict``,
  tolerates unknown keys, omits unset optional fields, and never leaks the
  gateway-local ``is_bot`` flag onto the wire.
- ``SessionStore`` persists source-to-session-id bindings across reopen and
  behaves as an upsert, with ``get`` returning ``None`` on a miss and ``reset``
  expiring a binding.
- ``SendResult`` defaults its optional retry metadata to ``None`` and stores
  rate-limit details when provided; ``classify_send_error`` maps error text and
  exceptions onto the documented :data:`SEND_ERROR_KINDS` taxonomy, defaulting
  unknown or empty input to ``"unknown"``.
- ``MessageEvent`` keeps ``source`` optional, and the ``submit``/``submit_stream``
  frame builders attach the source dict so the server can resolve the target
  session before running the agent.
"""

import asyncio

import pytest

from encre_agent.gateway.platforms.base import (
    SEND_ERROR_KINDS,
    BasePlatformAdapter,
    MessageEvent,
    MessageType,
    SendResult,
    classify_send_error,
)
from encre_agent.gateway.ws_bridge.protocol import GatewayMessage, GatewayOp
from encre_agent.gateway.session import (
    SessionSource,
    SessionStore,
    build_session_key,
)


# ---- build_session_key conformance: canonical key derivation ----


@pytest.mark.parametrize(
    "source, expected",
    [
        # Direct message with a chat_id: the canonical Telegram private chat key.
        (
            SessionSource(platform="telegram", chat_id="123456789", chat_type="dm", user_id="42"),
            "agent:main:telegram:dm:123456789",
        ),
        # Threaded direct message: the thread_id is appended to isolate per thread.
        (
            SessionSource(platform="telegram", chat_id="123", chat_type="dm", thread_id="55"),
            "agent:main:telegram:dm:123:55",
        ),
        # Direct message without a chat_id falls back to the sender id for per-user isolation.
        (
            SessionSource(platform="telegram", chat_id="", chat_type="dm", user_id="42"),
            "agent:main:telegram:dm:42",
        ),
        # The alternate user id wins over user_id when no chat_id is present.
        (
            SessionSource(platform="signal", chat_id="", chat_type="dm", user_id="9", user_id_alt="uuid-1"),
            "agent:main:signal:dm:uuid-1",
        ),
        # Direct message with no identifiers: bare per-platform DM sink.
        (
            SessionSource(platform="telegram", chat_id="", chat_type="dm"),
            "agent:main:telegram:dm",
        ),
        # Group chat: chat_id plus user_id, isolated per user by default.
        (
            SessionSource(platform="discord", chat_id="100", chat_type="group", user_id="7"),
            "agent:main:discord:group:100:7",
        ),
        # Forum thread: shared across participants, so no user_id is appended.
        (
            SessionSource(platform="telegram", chat_id="9", chat_type="forum", thread_id="55", user_id="7"),
            "agent:main:telegram:forum:9:55",
        ),
        # Thread with per-user isolation enabled: the user_id is appended.
        (
            build_session_key(
                SessionSource(platform="slack", chat_id="C1", chat_type="thread", thread_id="T1", user_id="U1"),
                thread_sessions_per_user=True,
            ),
            "agent:main:slack:thread:C1:T1:U1",
        ),
        # Group chat without a user_id: one shared session per chat.
        (
            SessionSource(platform="discord", chat_id="100", chat_type="group"),
            "agent:main:discord:group:100",
        ),
    ],
)
def test_verify_build_session_key_conformance(source, expected):
    """Validate that build_session_key produces the expected canonical key.

    Args:
        source: A SessionSource, or a prebuilt key string for the cases that
            pass the expected key directly.
        expected: The exact canonical session key the source must map to.

    Asserts exact equality against a precomputed key for many
    platform/chat_type/thread combinations, since the session key indexes
    SessionStore and any drift causes cross-session leakage or lost messages.
    """
    # Some parameterized cases pass a pre-built key string as ``source``; handle both.
    if isinstance(source, str):
        assert source == expected
    else:
        assert build_session_key(source) == expected


def test_verify_build_session_key_profile_namespace():
    """Validate that a non-default profile namespaces the session key.

    Asserts the key contains "acme" when profile="acme" is supplied, so
    multi-tenant deployments stay isolated even when platform and chat ids
    collide.
    """
    s = SessionSource(platform="telegram", chat_id="1", chat_type="dm")
    assert build_session_key(s, profile="acme") == "agent:acme:telegram:dm:1"


def test_verify_build_session_key_deterministic():
    """Validate that identical sources always produce the same key.

    Calls build_session_key twice on the same source and asserts equality,
    since determinism is needed for cache hits and for resolving the same
    logical session across runtime invocations.
    """
    s = SessionSource(platform="telegram", chat_id="1", chat_type="dm", user_id="2")
    assert build_session_key(s) == build_session_key(s)


# ---- SessionSource wire round-trip: to_dict/from_dict ----


def test_verify_session_source_round_trip():
    """Validate that SessionSource round-trips through to_dict/from_dict.

    Serializes a fully populated source, asserts the discriminator fields are
    present, asserts optional fields appear when set, and asserts is_bot is
    absent from the wire payload because it is a gateway-local flag that must
    not leak into persisted or cross-process data.
    """
    s = SessionSource(
        platform="discord",
        chat_id="100",
        chat_type="group",
        chat_name="general",
        user_id="7",
        user_name="alice",
        thread_id="55",
        chat_topic="dev",
        scope_id="guild-1",
        user_id_alt="alt-7",
        chat_id_alt="alt-100",
    )
    d = s.to_dict()
    # Discriminators are always serialized; they must all be present.
    for k in ("platform", "chat_id", "chat_type", "chat_name", "user_id", "user_name", "thread_id", "chat_topic"):
        assert k in d
    # Optional fields appear in the dict only when explicitly set.
    assert d["scope_id"] == "guild-1"
    assert d["user_id_alt"] == "alt-7"
    # The gateway-local is_bot flag must never leak onto the wire.
    assert "is_bot" not in d

    s2 = SessionSource.from_dict(d)
    assert s2.platform == "discord"
    assert s2.chat_id == "100"
    assert s2.chat_type == "group"
    assert s2.user_id == "7"
    assert s2.thread_id == "55"
    assert s2.scope_id == "guild-1"
    assert s2.is_bot is False  # gateway-side only; defaults to False


def test_verify_session_source_from_dict_ignores_unknown_keys():
    """Validate that from_dict tolerates unknown fields gracefully.

    Passes a dict containing a synthetic future_field and asserts the source
    is built without raising, since forward compatibility requires skipping
    unrecognized keys.
    """
    s = SessionSource.from_dict({"platform": "telegram", "chat_id": "1", "future_field": "x"})
    assert s.platform == "telegram"
    assert s.chat_id == "1"


def test_verify_session_source_optional_fields_omitted_when_unset():
    """Validate that unset optional fields are omitted from the dict.

    Builds a minimal source and asserts scope_id, user_id_alt, and chat_id_alt
    are absent, so unset optionals stay out of the payload and None is not
    confused with a missing key.
    """
    s = SessionSource(platform="telegram", chat_id="1", chat_type="dm")
    d = s.to_dict()
    assert "scope_id" not in d
    assert "user_id_alt" not in d
    assert "chat_id_alt" not in d


# ---- SessionStore persistence: put/get/reset across reopen ----


@pytest.fixture
def store(tmp_path):
    """Provide a SessionStore backed by a per-test SQLite database.

    Args:
        tmp_path: pytest fixture supplying an isolated per-test directory.

    Yields:
        The configured SessionStore ready for use.

    The store is closed after each test so the SQLite handle is not leaked.
    """
    db = tmp_path / "routing.db"
    s = SessionStore(db_path=db)
    yield s
    s.close()


def test_verify_session_store_get_miss(store):
    """Validate that get returns None for an unregistered source.

    Args:
        store: The SessionStore fixture bound to a fresh database.

    Asserts None rather than a bogus key or an exception, because callers
    branch on None to decide whether to create a new session.
    """
    s = SessionSource(platform="telegram", chat_id="1", chat_type="dm")
    assert store.get(s) is None


def test_verify_session_store_put_and_get(store):
    """Validate that put followed by get returns the stored session ID.

    Args:
        store: The SessionStore fixture bound to a fresh database.

    Writes a mapping and reads it back, asserting equality, since lossless
    K-V persistence is the store's core contract.
    """
    s = SessionSource(platform="telegram", chat_id="1", chat_type="dm", user_id="42")
    store.put(s, "sess-abc")
    assert store.get(s) == "sess-abc"


def test_verify_session_store_get_or_create_creates_on_miss(store):
    """Validate that get_or_create invokes the factory exactly once on a miss.

    Args:
        store: The SessionStore fixture bound to a fresh database.

    Asserts the returned ID comes from make and that make ran only once, then
    repeats the lookup and asserts no further call, so cached hits bypass the
    factory.
    """
    s = SessionSource(platform="discord", chat_id="100", chat_type="group", user_id="7")
    calls = []

    def make():
        """Count factory invocations and mint a fresh session id."""
        calls.append(1)
        return "new-sess"

    sid = store.get_or_create(s, make)
    assert sid == "new-sess"
    assert len(calls) == 1
    # The second call reuses the cached value, so the factory is not called again.
    sid2 = store.get_or_create(s, make)
    assert sid2 == "new-sess"
    assert len(calls) == 1


def test_verify_session_store_reset_clears_entry(store):
    """Validate that reset removes a previously stored mapping.

    Args:
        store: The SessionStore fixture bound to a fresh database.

    Writes a session, confirms it is retrievable, resets, and asserts a
    subsequent get returns None, since reset is the only way to expire a
    binding without closing the store.
    """
    s = SessionSource(platform="telegram", chat_id="1", chat_type="dm")
    store.put(s, "sess-1")
    assert store.get(s) == "sess-1"
    store.reset(s)
    assert store.get(s) is None


def test_verify_session_store_persists_across_reopen(tmp_path):
    """Validate that mappings survive store close and reopen.

    Args:
        tmp_path: pytest fixture supplying an isolated per-test directory.

    Writes a mapping, closes the store, opens a second instance on the same
    database, and asserts the value is still there, because persistence across
    restarts is required for gateway resilience.
    """
    db = tmp_path / "routing.db"
    s = SessionSource(platform="telegram", chat_id="9", chat_type="dm")
    store1 = SessionStore(db_path=db)
    store1.put(s, "persisted-sess")
    store1.close()
    store2 = SessionStore(db_path=db)
    assert store2.get(s) == "persisted-sess"
    store2.close()


def test_verify_session_store_replaces_on_put(store):
    """Validate that a second put for the same source overwrites the value.

    Args:
        store: The SessionStore fixture bound to a fresh database.

    Asserts the final get returns "new" after two sequential puts, because the
    store is an upsert, not an append-only log.
    """
    s = SessionSource(platform="telegram", chat_id="1", chat_type="dm")
    store.put(s, "old")
    store.put(s, "new")
    assert store.get(s) == "new"


# ---- SendResult metadata and classify_send_error ----


def test_verify_send_result_new_fields_default_none():
    """Validate that SendResult's optional fields default to None.

    Builds a minimal successful result and asserts retry_after and error_kind
    are None, so a clean success never carries stale error metadata.
    """
    r = SendResult(success=True)
    assert r.retry_after is None
    assert r.error_kind is None


def test_verify_send_result_accepts_new_fields():
    """Validate that SendResult stores retry_after and error_kind when given.

    Builds a failed result with rate-limit metadata and asserts both fields
    survive, since adapters need them to schedule retries with the right
    back-off window.
    """
    r = SendResult(success=False, error="flood", retryable=True, retry_after=30.0, error_kind="rate_limited")
    assert r.retry_after == 30.0
    assert r.error_kind == "rate_limited"


def test_verify_send_error_kinds_complete():
    """Validate that SEND_ERROR_KINDS lists the documented error taxonomy.

    Asserts the frozenset matches the seven canonical kinds, because
    classify_send_error branches on these strings and drift would silently push
    unmapped errors onto "unknown".
    """
    assert SEND_ERROR_KINDS == frozenset(
        {"too_long", "bad_format", "forbidden", "not_found", "rate_limited", "transient", "unknown"}
    )


@pytest.mark.parametrize(
    "text, expected",
    [
        ("message is too long", "too_long"),
        ("message_too_long error", "too_long"),
        ("can't parse entities: unmatched tag", "bad_format"),
        ("Forbidden: bot was blocked by the user", "forbidden"),
        ("chat not found", "not_found"),
        ("message to edit not found", "not_found"),
        ("Too Many Requests: retry after 30", "rate_limited"),
        ("flood control exceeded", "rate_limited"),
        ("Connection timed out", "transient"),
        ("network unreachable", "transient"),
        ("some weird unmapped error", "unknown"),
    ],
)
def test_verify_classify_send_error_maps_text_to_kind(text, expected):
    """Validate that classify_send_error maps error text to the right kind.

    Args:
        text: The raw adapter error message to classify.
        expected: The SEND_ERROR_KINDS member the text must resolve to.

    Checks exact kind equality across a spectrum of real-world error messages,
    because this function is the single source of truth for retry-versus-fail
    decisions on the send path.
    """
    assert classify_send_error(error_text=text) == expected


def test_verify_classify_send_error_from_exception():
    """Validate that classify_send_error accepts an Exception instance.

    Passes an exception whose message contains "Forbidden" and asserts the
    result is "forbidden", since adapters often surface wrapped exceptions
    rather than plain strings.
    """
    assert classify_send_error(Exception("Forbidden: blocked")) == "forbidden"


def test_verify_classify_send_error_empty_defaults_to_unknown():
    """Validate that classify_send_error returns "unknown" for empty input.

    Asserts the fallback kind, so a caller handed an empty error still gets a
    deterministic classification instead of a crash or None.
    """
    assert classify_send_error() == "unknown"


# ---- MessageEvent.source enrichment and get_chat_info default ----


def test_verify_message_event_source_defaults_none():
    """Validate that MessageEvent.source is None when not supplied.

    Builds a minimal event and asserts source is None, because source is an
    optional enrichment field that downstream code must handle when absent.
    """
    e = MessageEvent(text="hi")
    assert e.source is None


def test_verify_message_event_accepts_source():
    """Validate that MessageEvent stores the provided SessionSource.

    Builds an event with an explicit source and asserts the object survives
    with its platform readable, since the gateway routes on source.platform.
    """
    src = SessionSource(platform="telegram", chat_id="1", chat_type="dm")
    e = MessageEvent(text="hi", message_type=MessageType.TEXT, source=src)
    assert e.source is not None
    assert e.source.platform == "telegram"


class _StubAdapter(BasePlatformAdapter):
    """Minimal adapter used to exercise base-class default behavior."""

    name = "stub"

    async def connect(self, *, is_reconnect=False) -> bool:
        """Report a successful connection.

        Args:
            is_reconnect: Whether this connect is a reconnect attempt (ignored
                by the stub, which always succeeds).

        Returns:
            True to indicate the stub is connected.
        """
        return True

    async def disconnect(self) -> None:
        """No-op disconnect for the stub adapter."""
        pass

    async def send(self, chat_id, content, *, reply_to=None, metadata=None):
        """Report a successful send without contacting any platform.

        Args:
            chat_id: The target chat id (ignored by the stub).
            content: The message payload (ignored by the stub).
            reply_to: Optional message id to reply to (ignored by the stub).
            metadata: Optional extra send metadata (ignored by the stub).

        Returns:
            A successful SendResult with no error metadata.
        """
        return SendResult(success=True)


def test_verify_get_chat_info_default_impl():
    """Validate that the base get_chat_info returns sensible defaults.

    Calls get_chat_info on a stub adapter and asserts the dict contains "name"
    and "type" with reasonable values, so platforms that do not override chat
    info resolution still get a usable fallback.
    """
    from encre_agent.gateway.config import Platform, PlatformConfig
    a = _StubAdapter(config=PlatformConfig(enabled=True), platform=Platform.TELEGRAM)
    info = asyncio.run(a.get_chat_info("123"))
    assert info == {"name": "123", "type": "dm"}


# ---- GatewayMessage submit/submit_stream source propagation ----


def test_verify_submit_stream_frame_carries_source():
    """Validate that submit_stream attaches the source dict to the frame.

    Asserts the frame op is SUBMIT_STREAM, the prompt is preserved, and the
    source dict is attached, because the server resolves or creates the target
    session from source before running the agent.
    """
    src = SessionSource(platform="telegram", chat_id="1", chat_type="dm").to_dict()
    msg = GatewayMessage.submit_stream("hello", source=src)
    assert msg.op == GatewayOp.SUBMIT_STREAM
    assert msg.data["prompt"] == "hello"
    assert msg.data["source"] == src


def test_verify_submit_stream_frame_omits_source_when_none():
    """Validate that submit_stream omits source when none is supplied.

    Asserts "source" is absent from data, so clients without a SessionSource
    can still submit streams without a missing-key validation error server-side.
    """
    msg = GatewayMessage.submit_stream("hello")
    assert "source" not in msg.data


def test_verify_submit_frame_carries_source():
    """Validate that submit attaches the source dict to the frame.

    Asserts the frame op is SUBMIT and the source platform survives, so the
    non-streaming path carries the same routing metadata as submit_stream for
    consistent session lookup.
    """
    src = SessionSource(platform="discord", chat_id="100", chat_type="group").to_dict()
    msg = GatewayMessage.submit("hi", source=src)
    assert msg.op == GatewayOp.SUBMIT
    assert msg.data["source"]["platform"] == "discord"

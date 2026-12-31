# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# Licensed under the Apache License, Version 2.0.

from __future__ import annotations

"""Tests for shared connector mixin/helpers and converged adapters."""


import asyncio
import importlib
import sys
from enum import Enum
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from encre_agent.gateway.platforms.connector_common import (
    SMART_DENY_NOTICE,
    BasePlatformConnector,
    apply_yaml_env_fields,
    approval_choices,
    build_section_context_blocks,
    exponential_backoff,
    fit_text_budget,
    is_csv_entry_allowed,
    map_approval_action,
    map_slash_confirm_action,
    markdown_code_block,
    pack_markdown_blocks,
    table_backoff,
    truncate_text_preview,
)

from encre.pluginapi.gateway import MessageEvent, SendResult

EA_TOOLS_ROOT = Path(__file__).resolve().parents[2] / "core" / "ea_tools"
CONNECTOR_ROOTS = {
    name: str(EA_TOOLS_ROOT / f"ea-connector-{name}")
    for name in (
        "whatsapp",
        "weixin",
        "telegram",
        "teams",
        "slack",
        "simplex",
        "qqbot",
        "matrix",
        "discord",
        "wecom",
    )
}

ADAPTER_CLASS_NAMES = {
    "whatsapp": "WhatsAppAdapter",
    "weixin": "WeixinAdapter",
    "telegram": "TelegramAdapter",
    "teams": "TeamsAdapter",
    "slack": "SlackAdapter",
    "simplex": "SimplexAdapter",
    "qqbot": "QQAdapter",
    "matrix": "MatrixAdapter",
    "discord": "DiscordAdapter",
    "wecom": "WeComAdapter",
}

BATCH_PLATFORMS = ("whatsapp", "weixin", "telegram", "simplex", "matrix", "discord", "wecom")
APPROVAL_PLATFORMS = ("telegram", "teams", "slack", "qqbot", "matrix", "discord")


def _try_load_adapter_cls(monkeypatch: pytest.MonkeyPatch, name: str) -> type | None:
    """Load a connector adapter class, or return None when its optional IM SDK is absent.

    Platform SDKs (teams/slack/qqbot/matrix/discord, etc.) are optional extras per
    SPEC J.2 and are intentionally NOT installed in CI's minimal ``pip install -e ./core``
    step.  Missing *third-party* modules skip; missing project modules
    (``ea_connector_*`` / ``encre*``) always re-raise so real packaging bugs fail.
    """
    if not Path(CONNECTOR_ROOTS[name]).is_dir():
        pytest.skip(f"connector source directory not present for {name}")
    monkeypatch.syspath_prepend(CONNECTOR_ROOTS[name])
    importlib.invalidate_caches()
    pkg = f"ea_connector_{name}"
    sub = "whatsapp" if name == "whatsapp" else ("weixin" if name == "weixin" else "adapter")
    try:
        mod = importlib.import_module(f"{pkg}.{sub}")
    except ModuleNotFoundError as exc:
        missing = exc.name or ""
        if not missing or missing.startswith(("ea_connector", "encre")):
            raise
        return None
    return getattr(mod, ADAPTER_CLASS_NAMES[name])


def _adapter_sdk_missing(cls: type) -> bool:
    """True when the adapter module caught a missing optional SDK.

    Adapters keep a real, importable class when their optional SDK is absent
    (so inheritance checks still work) but expose ``*_AVAILABLE = False``;
    behavior tests that exercise SDK-backed UI helpers must skip those.
    """
    mod = importlib.import_module(cls.__module__)
    pkg = sys.modules.get(cls.__module__.split(".")[0])
    for candidate in (mod, pkg):
        if candidate is None:
            continue
        for attr, value in vars(candidate).items():
            if attr.endswith("_AVAILABLE") and isinstance(value, bool) and not value:
                return True
    return False


def _load_adapter_cls(monkeypatch: pytest.MonkeyPatch, name: str) -> type:
    cls = _try_load_adapter_cls(monkeypatch, name)
    if cls is None:
        pytest.skip(f"optional platform SDK for connector '{name}' is not installed")
    return cls


class _TestPlatform(str, Enum):
    TESTPLAT = "testplat"


def _make_source(chat_type: str = "group"):
    return SimpleNamespace(
        platform=_TestPlatform.TESTPLAT,
        chat_id="room-1",
        user_id="user-1",
        user_name="Alice",
        chat_type=chat_type,
        thread_id="t-9",
        profile="default",
        user_id_alt=None,
        chat_id_alt=None,
        parent_chat_id=None,
        chat_name="Room",
    )


def _make_event(text: str, chat_type: str = "group") -> MessageEvent:
    return MessageEvent(text=text, source=_make_source(chat_type), message_id="m-1")


def test_all_connectors_inherit_common_mixin_and_batch_converged(monkeypatch: pytest.MonkeyPatch):
    loaded = {name: cls for name in CONNECTOR_ROOTS if (cls := _try_load_adapter_cls(monkeypatch, name)) is not None}
    # Non-vacuous in minimal CI too: base-only connectors must always be importable.
    for base_only in ("whatsapp", "weixin", "simplex", "wecom"):
        assert base_only in loaded, f"base connector {base_only} failed to import in minimal env"
    for name, cls in loaded.items():
        assert issubclass(cls, BasePlatformConnector), name

    batch_loaded = [name for name in BATCH_PLATFORMS if name in loaded]
    for name in batch_loaded:
        cls = loaded[name]
        assert "_enqueue_text_event" not in cls.__dict__, name
        assert "_text_batch_key" not in cls.__dict__, name
        assert cls._enqueue_text_event is BasePlatformConnector._enqueue_text_event
        assert cls._text_batch_key is BasePlatformConnector._text_batch_key


@pytest.mark.parametrize("name", BATCH_PLATFORMS)
def test_converged_batch_enqueue_behavior(monkeypatch: pytest.MonkeyPatch, name: str):
    cls = _load_adapter_cls(monkeypatch, name)
    inst = cls.__new__(cls)
    inst._pending_text_batches = {}
    inst._pending_text_batch_tasks = {}
    inst.config = SimpleNamespace(extra={})
    inst._should_drop_delayed_delivery = lambda: False
    inst._apply_topic_recovery = lambda ev: None

    async def _fake_flush(key):
        return None

    inst._flush_text_batch = _fake_flush

    async def run():
        ev1 = _make_event("first")
        ev2 = _make_event("second")
        ev2.media_urls = ["https://x/img.png"]
        ev2.media_types = ["image/png"]
        key = inst._text_batch_key(ev1)
        if name == "simplex":
            assert key == "testplat:room-1"
        elif name == "weixin":
            assert key.startswith("agent:main:")
        else:
            assert key.startswith("agent:default:")

        inst._enqueue_text_event(ev1)
        assert len(inst._pending_text_batches) == 1
        assert len(inst._pending_text_batch_tasks) == 1
        if name == "simplex":
            assert "_last_chunk_len" not in ev1.__dict__
        else:
            assert ev1._last_chunk_len == len("first")

        inst._enqueue_text_event(ev2)
        assert len(inst._pending_text_batches) == 1
        assert ev1.text == "first\nsecond"
        if name != "simplex":
            assert ev1._last_chunk_len == len("second")
        assert ev1.media_urls == ["https://x/img.png"]

        for task in inst._pending_text_batch_tasks.values():
            task.cancel()

    asyncio.run(run())

    if name == "telegram":
        inst2 = cls.__new__(cls)
        inst2._pending_text_batches = {}
        inst2._pending_text_batch_tasks = {}
        inst2.config = SimpleNamespace(extra={})
        inst2._should_drop_delayed_delivery = lambda: True
        inst2._enqueue_text_event(_make_event("drop me"))
        assert inst2._pending_text_batches == {}
        assert inst2._pending_text_batch_tasks == {}


@pytest.mark.parametrize(
    "allow_permanent,smart_denied,expected",
    [
        (True, False, ["once", "session", "always", "deny"]),
        (False, False, ["once", "session", "deny"]),
        (True, True, ["once", "deny"]),
        (False, True, ["once", "deny"]),
    ],
)
def test_approval_choices_and_ui_counts(monkeypatch: pytest.MonkeyPatch, allow_permanent: bool, smart_denied: bool, expected: list[str]):
    assert approval_choices(allow_permanent, smart_denied) == expected

    tested = 0
    for name in ("telegram", "teams", "slack"):
        cls = _try_load_adapter_cls(monkeypatch, name)
        if cls is None or _adapter_sdk_missing(cls):
            continue
        tested += 1
        inst = cls.__new__(cls)
        captured: dict[str, Any] = {}

        async def _fake_send_card(cid, card):
            captured["card"] = card
            return SendResult(success=True, message_id="m1")

        async def _fake_send_msg(**kwargs):
            captured["msg_kwargs"] = kwargs
            return SimpleNamespace(message_id=11)

        class _SlackClient:
            async def chat_postMessage(self, **kwargs):
                captured["slack_kwargs"] = kwargs
                return {"ts": "1.23"}

        inst.config = SimpleNamespace(extra={})
        if name == "telegram":
            inst._bot = object()
            inst._approval_state = {}
            inst._reply_to_mode = None
            inst._send_message_with_thread_fallback = _fake_send_msg
            inst._metadata_thread_id = lambda m: None
            inst._link_preview_kwargs = lambda: {}
            inst._reply_to_message_id_for_send = lambda *a, **k: None
            inst._thread_kwargs_for_send = lambda *a, **k: {}
        elif name == "teams":
            inst._app = object()
            inst._send_card = _fake_send_card
        elif name == "slack":
            inst._app = object()
            inst._approval_resolved = {}
            inst._metadata_team_id = lambda m: None
            inst._get_client = lambda cid, team_id=None: _SlackClient()

        result = asyncio.run(cls.send_exec_approval(inst, "chat-1", "ls -la", "sk-1", "test", None, allow_permanent, smart_denied))
        assert result.success is True, (name, result.error)

        if name == "telegram":
            buttons = captured["msg_kwargs"]["reply_markup"].inline_keyboard[0]
            assert len(buttons) == len(expected)
            assert [b.callback_data.split(":")[1] for b in buttons] == expected
        elif name == "teams":
            card_actions = captured["card"].actions
            assert len(card_actions) == len(expected)
            assert [
                a.data.get("encre_action") if isinstance(a.data, dict) else getattr(a.data, "encre_action", None)
                for a in card_actions
            ] == [
                "approve_once" if e == "once" else ("deny" if e == "deny" else f"approve_{e}")
                for e in expected
            ]
        elif name == "slack":
            action_block = next(b for b in captured["slack_kwargs"]["blocks"] if b["type"] == "actions")
            buttons = action_block["elements"]
            assert len(buttons) == len(expected)
            assert ("style" in buttons[0]) is (expected[0] == "once")
    if tested == 0:
        pytest.skip("none of the approval card connectors' optional SDKs are installed")


def test_approval_truncation_and_code_fence_helpers():
    assert SMART_DENY_NOTICE.startswith("Smart DENY")
    assert truncate_text_preview("abcdef", 3) == "abc..."
    assert truncate_text_preview("ab", 3) == "ab"
    assert truncate_text_preview("abcdef", 5, threshold=6) == "abcdef"  # len 6 not > threshold 6 -> unchanged
    assert truncate_text_preview("abcdefg", 5, threshold=6) == "abcde..."

    assert fit_text_budget("abcdefgh", 6, "...", reserve=2) == "abcd..."
    assert markdown_code_block("echo hi") == "```\necho hi\n```"
    assert markdown_code_block("ls", "bash") == "```bash\nls\n```"


def test_markdown_pack_and_interaction_helpers():
    packed = pack_markdown_blocks(["ab", "cd", "abcdefghij"], 6, split_oversized=lambda b: [b[:6], b[6:]])
    assert packed == ["ab\n\ncd", "abcdef", "ghij"]

    assert map_approval_action("encre_approve_once") == "once"
    assert map_approval_action("approve_session") == "session"
    assert map_approval_action("encre_deny") == "deny"
    assert map_approval_action("unknown", default="deny") == "deny"
    assert map_approval_action("unknown") is None

    assert map_slash_confirm_action("encre_confirm_once") == "once"
    assert map_slash_confirm_action("encre_confirm_always") == "always"
    assert map_slash_confirm_action("bogus") == "cancel"

    assert is_csv_entry_allowed("", "anyone") is True
    assert is_csv_entry_allowed("a, b", "b") is True
    assert is_csv_entry_allowed("a, b", "c") is False
    assert is_csv_entry_allowed("*", "anyone") is True

    msg = {"blocks": [{"type": "section", "text": {"type": "mrkdwn", "text": "Original body"}}]}
    blocks = build_section_context_blocks(msg, "Approved", "Fallback")
    assert blocks[0]["text"]["text"] == "Original body"
    assert blocks[1]["elements"][0]["text"] == "Approved"
    empty_blocks = build_section_context_blocks({"blocks": []}, "Denied", "Fallback")
    assert empty_blocks[0]["text"]["text"] == "Fallback"


def test_allowlist_and_dm_policy_on_connectors(monkeypatch: pytest.MonkeyPatch):
    for name in ("weixin", "qqbot", "wecom"):
        cls = _try_load_adapter_cls(monkeypatch, name)
        if cls is None:
            continue
        assert "enforces_own_access_policy" not in cls.__dict__
        assert cls.enforces_own_access_policy.fget is BasePlatformConnector.enforces_own_access_policy.fget

        for policy in ("disabled", "allowlist", "pairing", "open"):
            inst = cls.__new__(cls)
            inst._dm_policy = policy
            inst._allow_from = ["u1", "*"] if policy == "allowlist" else ["u1"]
            inst._open_dm_opted_in = lambda: True

            assert inst._is_dm_allowed("u1") is (policy in ("allowlist", "open"))
            expected_intake = policy in ("allowlist", "pairing", "open")
            assert inst._is_dm_intake_allowed("u1") is expected_intake
            if policy == "pairing":
                # Weixin intake does not strip/reject blank ids; QQBot/WeCom do.
                assert inst._is_dm_intake_allowed("   ") is (name == "weixin")


def test_apply_yaml_env_fields_modes_and_precedence(monkeypatch: pytest.MonkeyPatch):
    env: dict[str, str] = {"MYBOOL": "preset"}
    specs = (
        ("b", "MYBOOL", "bool"),
        ("b", "MYBOOL2", "bool"),
        ("arr", "MYARR", "csv"),
        ("proxy", "MYPROXY", "strip"),
        ("raw", "MYRAW", "str"),
        ("num", "MYNUM", "value"),
    )
    cfg = {"b": True, "arr": ["x", 1], "proxy": " http://p ", "raw": "keepCase", "num": 50}
    apply_yaml_env_fields(cfg, specs, environ=env, getenv=env.get)
    assert env["MYBOOL"] == "preset"  # pre-existing env wins
    assert env["MYBOOL2"] == "true"
    assert env["MYARR"] == "x,1"
    assert env["MYPROXY"] == "http://p"
    assert env["MYRAW"] == "keepCase"
    assert env["MYNUM"] == "50"

    # Real adapter _apply_yaml_config delegates to shared helper (whichever connectors
    # have their optional SDKs installed; path setup uses CONNECTOR_ROOTS, never sys.modules luck).
    tested = 0
    for name in ("whatsapp", "slack", "matrix", "telegram", "discord"):
        monkeypatch.syspath_prepend(CONNECTOR_ROOTS[name])
        cls = _try_load_adapter_cls(monkeypatch, name)
        if cls is None:
            continue
        mod = importlib.import_module(cls.__module__)
        # All 5 adapters still expose _apply_yaml_config(yaml_cfg, platform_cfg).
        assert callable(mod._apply_yaml_config)
        tested += 1
    if tested == 0:
        pytest.skip("none of the yaml connectors are importable")


def test_backoff_and_reconnect_helpers(monkeypatch: pytest.MonkeyPatch):
    schedule = [2, 5, 10, 30]
    assert table_backoff(schedule, 0) == 2
    assert table_backoff(schedule, 2) == 10
    assert table_backoff(schedule, 99) == 30
    assert exponential_backoff(0, cap=15) == 1
    assert exponential_backoff(4, cap=15) == 15
    assert exponential_backoff(2, base=1.0) == 4.0

    class _Fake(BasePlatformConnector):
        def __init__(self):
            self.polls = 0

        @property
        def is_connected(self):
            self.polls += 1
            return self.polls >= 3

    fake = _Fake()

    async def _no_sleep(_secs):
        return None

    monkeypatch.setattr(asyncio, "sleep", _no_sleep)
    seen = []
    ok = asyncio.run(fake.wait_for_reconnection(10.0, 0.5, on_reconnected=seen.append))
    assert ok is True
    assert seen == [pytest.approx(1.5)]

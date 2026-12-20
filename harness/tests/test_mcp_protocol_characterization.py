"""Characterization tests for the MCP JSON-RPC protocol helpers.

Locks the CURRENT behavior of the module-level JSON-RPC 2.0 helpers in
`tools/mcp.py` before any refactor, so a transport-layer split is guarded
by a green suite.
"""
from __future__ import annotations

from encre.tools.mcp import (
    INTERNAL_ERROR,
    JSONRPC_VERSION,
    _extract_error,
    _is_error_response,
    _is_success_response,
    _is_valid_message,
    _make_notification,
    _make_request,
    _strip_surrounding_quotes,
)

# ── _make_request / _make_notification ────────────────────────────────

def test_make_request_shape():
    req = _make_request("tools/list", {"cursor": "abc"}, request_id=7)
    assert req["jsonrpc"] == JSONRPC_VERSION == "2.0"
    assert req["id"] == 7
    assert req["method"] == "tools/list"
    assert req["params"] == {"cursor": "abc"}


def test_make_request_omits_params_when_none():
    req = _make_request("ping")
    assert "params" not in req
    assert req["id"] == 0


def test_make_notification_has_no_id():
    note = _make_notification("notifications/initialized", {"x": 1})
    assert "id" not in note
    assert note["jsonrpc"] == "2.0"
    assert note["method"] == "notifications/initialized"
    assert note["params"] == {"x": 1}


# ── validity / response classification ────────────────────────────────

def test_is_valid_message_accepts_request_and_notification():
    assert _is_valid_message(_make_request("m", request_id=1)) is True
    assert _is_valid_message(_make_notification("m")) is True


def test_is_valid_message_rejects_wrong_version_or_missing_method():
    assert _is_valid_message({"jsonrpc": "1.0", "method": "m"}) is False
    assert _is_valid_message({"jsonrpc": "2.0"}) is False
    assert _is_valid_message("not a dict") is False


def test_error_and_success_response_classification():
    err = {"jsonrpc": "2.0", "id": 1, "error": {"code": -32603, "message": "boom"}}
    ok = {"jsonrpc": "2.0", "id": 1, "result": {"tools": []}}
    assert _is_error_response(err) is True
    assert _is_success_response(err) is False
    assert _is_success_response(ok) is True
    assert _is_error_response(ok) is False


# ── _extract_error ────────────────────────────────────────────────────

def test_extract_error_returns_code_and_message():
    msg = {"error": {"code": -32601, "message": "Method not found"}}
    code, text = _extract_error(msg)
    assert code == -32601
    assert text == "Method not found"


def test_extract_error_defaults_to_internal_error():
    code, text = _extract_error({})
    assert code == INTERNAL_ERROR == -32603
    assert isinstance(text, str) and text


# ── _strip_surrounding_quotes ─────────────────────────────────────────

def test_strip_surrounding_quotes_removes_matching_pair():
    assert _strip_surrounding_quotes('"hello"') == "hello"
    assert _strip_surrounding_quotes("'hi'") == "hi"


def test_strip_surrounding_quotes_leaves_mismatched_or_single():
    assert _strip_surrounding_quotes('"hello') == '"hello'
    assert _strip_surrounding_quotes('"') == '"'
    assert _strip_surrounding_quotes("plain") == "plain"

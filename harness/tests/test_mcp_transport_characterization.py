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

"""Characterization tests for MCP transport pure helpers.

Locks the CURRENT behavior of `_strip_surrounding_quotes` and the MCP
exception hierarchy in `tools/_mcp_transport.py`.
"""

from encre.tools._mcp_transport import (
    MCPError,
    MCPProtocolError,
    MCPTransportError,
    _strip_surrounding_quotes,
)


def test_strip_matching_double_quotes():
    assert _strip_surrounding_quotes('"hello"') == "hello"


def test_strip_matching_single_quotes():
    assert _strip_surrounding_quotes("'hello'") == "hello"


def test_strip_no_quotes_returns_unchanged():
    assert _strip_surrounding_quotes("hello") == "hello"


def test_strip_unmatched_quote_returns_unchanged():
    assert _strip_surrounding_quotes('"hello') == '"hello'


def test_strip_empty_quoted_returns_empty():
    assert _strip_surrounding_quotes('""') == ""


def test_strip_only_strips_one_pair():
    assert _strip_surrounding_quotes('""hello""') == '"hello"'


def test_mcp_transport_error_is_mcp_error():
    assert issubclass(MCPTransportError, MCPError)


def test_mcp_protocol_error_is_mcp_error():
    assert issubclass(MCPProtocolError, MCPError)


def test_mcp_protocol_error_fields():
    err = MCPProtocolError(-32601, "Method not found", {"detail": "x"})
    assert err.code == -32601
    assert err.message == "Method not found"
    assert err.data == {"detail": "x"}
    assert str(err) == "[-32601] Method not found"


def test_mcp_protocol_error_data_defaults_none():
    err = MCPProtocolError(1, "boom")
    assert err.data is None

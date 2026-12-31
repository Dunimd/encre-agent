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

"""Characterization tests for search-manager pure helpers.

Locks the CURRENT behavior of `_pick_search_tool`, `_truncate_content`
and `_normalize_result_entry` in `search/manager.py`.
"""

from encre.search.manager import (
    _describe_search_error,
    _is_rate_limit_error,
    _map_search_args,
    _normalize_result_entry,
    _pick_search_tool,
    _truncate_content,
)


def test_map_required_objective_and_query():
    schema = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search query."},
            "objective": {
                "type": "string",
                "description": "Goal for this search turn; say which documents should rank first.",
            },
            "numResults": {"type": "number", "description": "Number of results."},
        },
        "required": ["query", "objective"],
    }
    args = _map_search_args("exa mcp docs", num=5, schema=schema, content=False)
    assert args["query"] == "exa mcp docs"
    assert args["objective"] == "exa mcp docs"
    assert args["numResults"] == 5


def test_rate_limit_and_auth_errors_are_actionable():
    exc = RuntimeError("MCP tool 'web_search_exa' returned an error: You've hit Exa's free MCP rate limit.")
    assert _is_rate_limit_error(str(exc))
    msg = _describe_search_error(exc)
    assert "ENCRE_EXA_API_KEY" in msg
    auth = _describe_search_error(RuntimeError("HTTP 401 invalid api key"))
    assert "rejected the configured API key" in auth


def test_load_search_config_reads_only_encre_exa_api_key(monkeypatch):
    from encre.search.config import load_search_config

    monkeypatch.delenv("ENCRE_EXA_API_KEY", raising=False)
    monkeypatch.setenv("EXA_API_KEY", "ignored-fallback")
    assert load_search_config().api_key == ""
    monkeypatch.setenv("ENCRE_EXA_API_KEY", " real-key ")
    assert load_search_config().api_key == "real-key"


def test_builtin_web_search_manifest_grants_network_egress():
    from encre.builtin_plugins.web_search.plugin import create_plugin
    from encre.plugins._transport_part import guard_policy_kwargs_for

    plugin = create_plugin()
    kwargs = guard_policy_kwargs_for(plugin.manifest, plugin.manifest.name)
    assert kwargs["network_patterns"] == {"*": "allow"}
    assert kwargs["network_default"] == "allow"


def test_pick_prefers_search_named_tool():
    tools = [{"name": "fetch"}, {"name": "web_search"}, {"name": "other"}]
    assert _pick_search_tool(tools) == "web_search"


def test_pick_falls_back_to_first_tool():
    tools = [{"name": "fetch"}, {"name": "browse"}]
    assert _pick_search_tool(tools) == "fetch"


def test_pick_web_keyword_counts():
    tools = [{"name": "web_lookup"}]
    assert _pick_search_tool(tools) == "web_lookup"


def test_truncate_within_limit_unchanged():
    assert _truncate_content("short", 100) == "short"


def test_truncate_exactly_at_limit_unchanged():
    assert _truncate_content("x" * 10, 10) == "x" * 10


def test_truncate_over_limit_adds_marker():
    out = _truncate_content("x" * 50, 10)
    assert out.startswith("x" * 10)
    assert "truncated" in out


def test_normalize_maps_canonical_keys():
    entry = {"title": "T", "url": "http://x", "content": "C"}
    assert _normalize_result_entry(entry) == {
        "title": "T", "url": "http://x", "content": "C",
    }


def test_normalize_maps_alternate_keys():
    entry = {"name": "N", "link": "http://y", "snippet": "S"}
    assert _normalize_result_entry(entry) == {
        "title": "N", "url": "http://y", "content": "S",
    }


def test_normalize_empty_entry_defaults():
    assert _normalize_result_entry({}) == {
        "title": "", "url": "", "content": "",
    }

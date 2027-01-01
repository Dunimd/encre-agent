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

"""Tests for the built-in memory tool package and its profile integration."""

import encre.pluginapi.memory as pluginapi_memory
import pytest

from encre.builtin_plugins.memory import _tool_exec_read_search as exec_a
from encre.builtin_plugins.memory import _tool_exec_manage as exec_b
from encre.builtin_plugins.memory import tool as memory_tool
from encre.builtin_plugins.memory._tool_helpers import (
    _link_relations,
    _memory_types,
    _normalise_keywords,
)
from encre.builtin_plugins.memory.tool import (
    memory_create_tool,
    memory_link_tool,
    memory_profile_tool,
)
from encre.kernel.services import get_store, set_store
from encre.memdir.layers import MemoryLayerStore
from encre.memdir.recall import RecallEngine
from encre.storage.memory import MemoryStore
from encre_agent.profile.system import EncreProfileSystem


@pytest.fixture
def store(tmp_path, monkeypatch):
    """Isolate memory-tool storage against a temporary graph store."""
    previous_store = get_store()
    set_store(MemoryStore())
    try:
        monkeypatch.setenv("ENCRE_DATA_DIR", str(tmp_path / "data"))
        layer_store = MemoryLayerStore(root=tmp_path / "memory")
        recall_engine = RecallEngine(layer_store, record_access=True)
        memory_dir = str(tmp_path / "memory")

        for module in (memory_tool, exec_a, exec_b):
            if hasattr(module, "_get_memory_dir"):
                monkeypatch.setattr(module, "_get_memory_dir", lambda: memory_dir)
            if hasattr(module, "_layer_store"):
                monkeypatch.setattr(module, "_layer_store", lambda _mem_dir: layer_store)
            if hasattr(module, "_recall_engine"):
                monkeypatch.setattr(module, "_recall_engine", lambda _mem_dir: recall_engine)
        monkeypatch.setattr(memory_tool, "_resolve_session", lambda: None)
        yield layer_store
    finally:
        set_store(previous_store)


def test_memory_schemas_use_canonical_enums():
    """Tool schemas derive enums from the memory enums instead of copying them."""
    assert memory_create_tool.input_schema["properties"]["type"]["enum"] == _memory_types()
    assert memory_link_tool.input_schema["properties"]["relation"]["enum"] == _link_relations()
    assert "enum" not in memory_profile_tool.input_schema["properties"]["field"]
    assert "fixed enumeration" not in memory_profile_tool.description


def test_normalise_keywords_deduplicates_and_caps():
    """Keyword input is trimmed, case-insensitively deduplicated, and capped."""
    raw = [" Alpha ", "alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta", "Iota"]
    result = _normalise_keywords(raw)
    assert result == ["Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta"]
    assert _normalise_keywords("one, ONE, two") == ["one", "two"]
    assert _normalise_keywords(None) == []


@pytest.mark.asyncio
async def test_create_commitment_and_update_status(store):
    """Commitment nodes require a deadline and can be closed in place."""
    missing = await memory_tool._memory_create_execute(
        content="Submit the report",
        type="commitment",
    )
    assert missing.startswith("Error: type 'commitment' requires a deadline")

    created = await memory_tool._memory_create_execute(
        content="Submit the report",
        type="commitment",
        deadline="2026-12-31T18:00:00+08:00",
        keywords=["report", "report", "deadline"],
    )
    assert "committed to long-term memory" in created
    entry = store.long_term()[0]
    assert entry.type == "commitment"
    assert entry.metadata["deadline_ts"] > 0
    assert entry.metadata["commitment_status"] == "active"
    assert entry.metadata["notify_stage"] == 0

    closed = await exec_a._memory_update_execute(
        ref=entry.id,
        commitment_status="done",
    )
    assert closed == f"Commitment '{entry.id}' marked done."
    assert store.get(entry.id).metadata["commitment_status"] == "done"

    plain = await memory_tool._memory_create_execute(content="Plain fact", type="fact")
    plain_id = plain.split("'")[1]
    rejected = await exec_a._memory_update_execute(ref=plain_id, commitment_status="done")
    assert rejected == "Error: commitment_status applies only to commitment nodes."


@pytest.mark.asyncio
async def test_update_in_place_and_search_validation(store):
    """Updates keep the node id and search validates query/top_k/type."""
    created = await memory_tool._memory_create_execute(
        content="Initial statement",
        type="fact",
    )
    node_id = created.split("'")[1]

    bad_sig = await exec_a._memory_update_execute(ref=node_id, significance="high")
    assert bad_sig == "Error: significance must be a number between 0.0 and 1.0."

    updated = await exec_a._memory_update_execute(
        ref=node_id,
        content="Corrected statement",
        keywords="one, TWO, two",
    )
    assert f"Node '{node_id}' updated in place" in updated
    assert store.get(node_id).content == "Corrected statement"

    empty_query = await exec_a._memory_search_execute(query="   ")
    assert empty_query == "Error: query is required."
    bad_top_k = await exec_a._memory_search_execute(query="statement", top_k="many")
    assert bad_top_k == "Error: top_k must be a positive integer."
    bad_type = await exec_a._memory_search_execute(query="statement", type="unknown")
    assert "Valid types: fact, preference, decision, lesson, entity, episode, commitment." in bad_type


@pytest.mark.asyncio
async def test_profile_reads_dynamic_fields_and_coerces_values(tmp_path, monkeypatch):
    """Profile tool uses the canonical field list and coerces list/dict values."""
    previous_store = get_store()
    set_store(MemoryStore())
    try:
        profile_dir = str(tmp_path / "profile-memory")
        monkeypatch.setattr(
            pluginapi_memory,
            "build_profile_system",
            lambda _memory_dir: EncreProfileSystem(profile_dir),
        )

        assert "typical_session_length" in EncreProfileSystem(profile_dir).available_fields()

        updated = await exec_b._memory_profile_execute(
            field="preferred_languages",
            value="Python, Rust",
        )
        assert "updated to 'Python, Rust'" in updated
        updated_skills = await exec_b._memory_profile_execute(
            field="skill_levels",
            value="python=expert, rust=good",
        )
        assert "updated to 'python=expert, rust=good'" in updated_skills
        updated_length = await exec_b._memory_profile_execute(
            field="typical_session_length",
            value="long",
        )
        assert updated_length.startswith("Profile field 'typical_session_length' updated")

        query = await exec_b._memory_profile_execute(field="preferred_languages")
        assert query.startswith("preferred_languages: Python, Rust")
        dump = await exec_b._memory_profile_execute()
        assert "typical_session_length: long" in dump
        assert "skill_levels: python: expert, rust: good" in dump

        unknown = await exec_b._memory_profile_execute(field="not_a_field", value="x")
        assert unknown.startswith("Unknown field 'not_a_field'.")
        assert "typical_session_length" in unknown
        bad_conf = await exec_b._memory_profile_execute(
            field="os",
            value="Linux",
            confidence=2,
        )
        assert bad_conf == "Error: confidence must be a number between 0.0 and 1.0."

        loaded = EncreProfileSystem(profile_dir)
        loaded.load()
        data = loaded.get_data()
        assert data["preferred_languages"] == ["Python", "Rust"]
        assert data["skill_levels"] == {"python": "expert", "rust": "good"}
        assert data["typical_session_length"] == "long"
    finally:
        set_store(previous_store)

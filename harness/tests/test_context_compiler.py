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

"""Context compiler provenance, trust and snapshot coverage."""


from encre.context_compiler import (
    ContextCompiler,
    ContextInputs,
    ContextProvenance,
    ContextSnapshot,
    ContextTrust,
    RetrievedFragment,
    adjust_context_usage_for_messages,
    compile_context,
    compute_context_usage,
)
from encre.utils.tokens import count_conversation_tokens


def _inputs() -> ContextInputs:
    return ContextInputs(
        soul_files={"soul": "You are Encre."},
        safety_rules="Follow the rules.",
        background_blocks=[("Skills", "skill catalogue")],
        retrieved_fragments=[
            RetrievedFragment(
                doc_id="sess-1",
                score=0.9,
                snippet="past session excerpt",
                source="memory.session_recall",
                timestamp=123.0,
                freshness="recent",
            )
        ],
        session_messages=[
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "hi"},
        ],
        model="test-model",
    )


def test_compile_is_deterministic_and_hashes_snapshot() -> None:
    first = compile_context(_inputs())
    second = compile_context(_inputs())
    assert first.block_hashes == second.block_hashes
    assert first.snapshot_hash == second.snapshot_hash
    assert first.messages == second.messages
    assert first.snapshot_hash


def test_provenance_labels_and_untrusted_blocks() -> None:
    compiled = compile_context(_inputs())
    assert compiled.block_provenance["Soul"].trust is ContextTrust.USER
    recall = compiled.block_provenance["Memory Recall"]
    assert recall.trust is ContextTrust.RETRIEVED
    assert recall.source == "memory.session_recall"
    assert recall.timestamp == 123.0
    assert recall.freshness == "recent"
    system_names = [name for name, _ in compiled.system_blocks()]
    context_names = [name for name, _ in compiled.context_blocks()]
    assert "Soul" in context_names
    assert "Soul" not in system_names
    assert "Memory Recall" in context_names
    assert "Memory Recall" not in system_names


def test_system_trust_blocks_are_the_only_ones_baked() -> None:
    inputs = _inputs()
    inputs.block_provenance["Skills"] = ContextProvenance(
        source="context.system",
        trust=ContextTrust.SYSTEM,
        scope="session",
        provenance="skills",
    )
    compiled = compile_context(inputs)
    assert [name for name, _ in compiled.system_blocks()] == ["Skills"]
    assert {name for name, _ in compiled.context_blocks()} == {"Soul", "User Rules", "Memory Recall"}


def test_custom_provenance_survives_compile() -> None:
    inputs = _inputs()
    inputs.block_provenance["Skills"] = ContextProvenance(
        source="plugin.skills",
        trust=ContextTrust.USER,
        scope="session",
        provenance="manifest",
        freshness="fresh",
    )
    compiled = compile_context(inputs)
    meta = compiled.block_provenance["Skills"]
    assert meta.source == "plugin.skills"
    assert meta.trust is ContextTrust.USER
    assert meta.freshness == "fresh"
    assert meta.section is not None


def test_compiler_snapshot_restore_suppresses_reemit() -> None:
    compiler = ContextCompiler()
    first = compiler.compile(_inputs())
    snapshot = compiler.snapshot()
    assert snapshot.snapshot_hash == first.snapshot_hash
    payload = snapshot.to_dict()
    assert ContextSnapshot.from_dict(payload).to_dict() == payload

    assert snapshot.token_estimate == first.token_estimate > 0
    assert snapshot.budget == first.budget > 0
    assert snapshot.block_provenance["Soul"]["trust"] == "user"
    assert snapshot.block_provenance["Memory Recall"]["source"] == "memory.session_recall"

    restored = ContextCompiler()
    restored.restore(payload)
    assert restored.snapshot().to_dict() == payload
    second = restored.compile(_inputs())
    assert second.changed_blocks == []
    assert second.snapshot_hash == first.snapshot_hash


def test_compaction_boundary_participates_in_snapshot() -> None:
    boundary = {
        "boundary_id": "cmp_br1_4_2",
        "branch_id": "br1",
        "upto": 4,
        "reason": "pre_model",
        "view_count": 2,
        "source_count": 8,
    }
    inputs = _inputs()
    inputs.compaction_boundary = boundary
    compiled = compile_context(inputs)
    assert compiled.compaction_boundary == boundary
    assert compiled.snapshot_hash != compile_context(_inputs()).snapshot_hash

    compiler = ContextCompiler()
    compiler.compile(inputs)
    snapshot = compiler.snapshot()
    assert snapshot.compaction_boundary == boundary
    assert ContextSnapshot.from_dict(snapshot.to_dict()).compaction_boundary == boundary


def test_usage_counts_system_prompt_once() -> None:
    """The frozen system message inside the context list is not counted twice."""
    system_prompt = "SYSTEM PROMPT " * 50
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "hello"},
    ]
    usage = compute_context_usage(
        system_prompt, messages, None, model="test-model", context_window=1000,
    )
    assert usage["messages_tokens"] == count_conversation_tokens(messages)
    assert usage["system_prompt_tokens"] > 0
    assert usage["messages_tokens"] < usage["system_prompt_tokens"]

    updated = adjust_context_usage_for_messages(
        usage,
        messages + [{"role": "assistant", "content": "hi"}],
        "test-model",
    )
    assert updated is not None
    new_conversation = count_conversation_tokens(
        messages + [{"role": "assistant", "content": "hi"}],
    )
    assert updated["messages_tokens"] == new_conversation
    assert updated["total_tokens"] == usage["total_tokens"] + (
        new_conversation - usage["messages_tokens"]
    )

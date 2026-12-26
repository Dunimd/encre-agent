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
# ── OpenAI wire protocols ─────────────────────────────────────────────
# The base supports exactly two OpenAI wire protocols.  ``openai-responses``
# is the default for OpenAI-family backends that speak the Responses API;
# ``openai-chat`` is the Chat Completions compatibility protocol and must
# be selected explicitly.  There is NO implicit fallback: a failed Responses
# request is surfaced as an error instead of silently retrying Chat, so the
# same configuration cannot behave differently across environments.
OPENAI_PROTOCOL_RESPONSES = "openai-responses"


OPENAI_PROTOCOL_CHAT = "openai-chat"


_OPENAI_PROTOCOLS = frozenset({OPENAI_PROTOCOL_RESPONSES, OPENAI_PROTOCOL_CHAT})


# Field names that different providers use for chain-of-thought / reasoning
# tokens in OpenAI-compatible SSE deltas and non-stream messages.
# Order matters: earlier entries are tried first.  ``reasoning_content`` is
# the de-facto standard.  Other providers use ``reasoning``, ``thinking`` /
# ``thought`` / ``thoughts``, and ``chain_of_thought`` /
# ``internal_thought``.
_REASONING_FIELD_NAMES: tuple[str, ...] = (
    "reasoning_content",
    "reasoning",
    "reasoning_text",
    "reasoning_output",
    "thinking",
    "thought",
    "thoughts",
    "chain_of_thought",
    "internal_thought",
    "cot",
)


# Protocol fields each OpenAI-format role accepts.  Encre-internal fields
# (``id``, ``branch_id``, ``seq_in_branch``, ``parent_id``, ``usage``,
# ``segments``, ``created_at``, ``_client_id``, ``is_error``,
# ``sub_agent_messages``, ``errorMessage`` ...) must never reach the wire:
# strict providers reject unknown message fields with HTTP 400.
# ``reasoning_content`` is kept on assistant messages when thinking is
# enabled: some providers require assistant messages that carry tool_calls to
# pass ``reasoning_content`` back in all subsequent requests (HTTP 400
# otherwise), and providers that emit it tolerate or ignore it elsewhere.
_OPENAI_MSG_FIELDS: dict[str, frozenset[str]] = {
    "system": frozenset({"role", "content", "name"}),
    "user": frozenset({"role", "content", "name"}),
    "assistant": frozenset({"role", "content", "name", "tool_calls", "reasoning_content"}),
    "tool": frozenset({"role", "content", "tool_call_id"}),
}


# Fields allowed inside an OpenAI ``tool_calls`` item.
_OPENAI_TOOL_CALL_FIELDS: frozenset[str] = frozenset({"id", "type", "function"})

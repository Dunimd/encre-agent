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

__doc__ = """Message-shape predicates over the model-visible conversation.

A pure leaf: this module imports nothing from :mod:`encre`, so both
:mod:`encre.compact._compaction` and :mod:`encre.session.runtime` can consult
it without the circular import that previously forced two hand-synced copies
of the same predicate.
"""


from typing import Any
import json

__all__ = [
    "is_synthetic_user_message",
    "normalize_tool_call_arguments",
    "sanitize_tool_calls_for_model",
    "sanitize_messages_for_model",
]


def is_synthetic_user_message(msg: dict[str, Any]) -> bool:
    """Return ``True`` for compaction-generated user messages.

    Synthetic entries (summary blocks, active archives, archive hints and
    workspace-context blocks) are ``role: user`` but are NOT user input.

    Two callers care, for different reasons:

    * compaction anchor/key-constraint logic must skip them, otherwise a
      re-compaction of an already-compacted session anchors on an OLD summary
      instead of the real original task -- losing the original instruction and
      leaving two contradictory summaries in context (the model then repeats
      old work);
    * session user-index arithmetic (retry/rollback) must skip them to stay
      aligned with the renderer projection the frontend counts against.
    """
    return bool(
        msg.get("is_synthetic")
        or msg.get("is_compact_summary")
        or msg.get("is_compact_active_archive")
        or msg.get("is_compact_attachments")
        or msg.get("is_compact_archive_hint")
        or msg.get("is_compact_context")
        or msg.get("is_compact_boundary")
    )


def normalize_tool_call_arguments(arguments: Any) -> str:
    """Return an OpenAI-compatible JSON-object *arguments* string.

    Interrupted streams, truncated tool calls and legacy tombstones can leave
    empty or half-written JSON in a persisted assistant tool call.  Replaying
    such a message makes providers reject the entire turn with HTTP 400
    (``function_call.arguments must contain valid JSON``) on every retry.
    Valid JSON object strings are returned unchanged; dicts are serialized;
    anything else (blank, truncated, scalar JSON) becomes ``{}`` so history
    remains replayable and the paired tool result explains the interruption.
    """
    if isinstance(arguments, str):
        stripped = arguments.strip()
        if not stripped:
            return "{}"
        try:
            parsed = json.loads(stripped)
        except (TypeError, ValueError):
            return "{}"
        if isinstance(parsed, dict):
            return arguments
        return "{}"
    if isinstance(arguments, dict):
        try:
            return json.dumps(arguments, ensure_ascii=False)
        except (TypeError, ValueError):
            return "{}"
    return "{}"


def sanitize_tool_calls_for_model(tool_calls: Any) -> list[dict[str, Any]]:
    """Strip renderer-only keys and repair arguments on assistant tool calls.

    The single model-boundary normalizer: callers pass persisted tool_calls
    and receive fresh dicts safe for any OpenAI/Anthropic-compatible request.
    The original persisted objects are never mutated, so stored history and
    UI rendering keep the raw evidence while the next model request is valid.
    """
    if not isinstance(tool_calls, list):
        return []
    out: list[dict[str, Any]] = []
    for item in tool_calls:
        if not isinstance(item, dict):
            continue
        clean = {k: v for k, v in item.items() if k != "_client_id"}
        function = clean.get("function")
        if isinstance(function, dict):
            normalized = normalize_tool_call_arguments(function.get("arguments"))
            raw_args = function.get("arguments")
            if normalized != raw_args or not isinstance(raw_args, str):
                new_function = dict(function)
                new_function["arguments"] = normalized
                clean["function"] = new_function
        out.append(clean)
    return out


def sanitize_messages_for_model(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Project messages to provider-safe copies at the model boundary.

    Copies only messages that carry renderer correlation keys or tool_calls;
    all other message dicts pass through untouched.  Tool-call arguments are
    normalized by :func:`sanitize_tool_calls_for_model` so an interrupted or
    legacy malformed call can never poison every subsequent request.
    """
    out: list[dict[str, Any]] = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        has_client_id = msg.get("_client_id") is not None
        tool_calls = msg.get("tool_calls")
        if not tool_calls and not has_client_id:
            out.append(msg)
            continue
        clean = dict(msg)
        if tool_calls:
            clean["tool_calls"] = sanitize_tool_calls_for_model(tool_calls)
        if has_client_id:
            clean.pop("_client_id", None)
        out.append(clean)
    return out

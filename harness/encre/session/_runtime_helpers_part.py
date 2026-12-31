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

import re
import time
from typing import Any

_DIFF_BLOCK_RE = re.compile(r"```diff\n(.+?)\n```", re.DOTALL)


def compact_notice_anchor(context_msgs: list[dict[str, Any]]) -> tuple[str, str]:
    """Return ``(notice_id, anchor_id)`` for a compaction over *context_msgs*.

    The anchor is the id of the LAST message the compaction consumes: the
    persisted notice is spliced into the renderer stream right after it, so
    the live "compressing" indicator and the completed "compacted" notice
    occupy the same line instead of jumping to a different position.
    """
    seq = -1
    anchor_id = ""
    fallback_id = ""
    for m in context_msgs or []:
        mid = str(m.get("id") or "")
        if mid:
            fallback_id = mid
        s = m.get("seq_in_branch")
        if isinstance(s, int) and s > seq:
            seq = s
            if mid:
                anchor_id = mid
    if not anchor_id:
        anchor_id = fallback_id
    return f"cp-{int(time.time() * 1000)}-{seq}", anchor_id


def _canonical_assistant_segments(message: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the assistant segment list after the renderer's coalescing rule.

    The desktop restorer merges adjacent ``thinking``/``thinking`` and
    ``text``/``text`` segments while keeping tool segments in between.  A
    compaction boundary is stored as a count over that canonical list so the
    renderer can splice the notice at the exact segment regardless of later
    content merged into the same assistant message.
    """
    raw = message.get("segments")
    if isinstance(raw, list) and raw:
        merged: list[dict[str, Any]] = []
        for seg in raw:
            if not isinstance(seg, dict):
                continue
            kind = str(seg.get("kind") or "")
            prev = merged[-1] if merged else None
            if prev is not None and kind in ("thinking", "text") and prev.get("kind") == kind:
                continue
            merged.append(seg)
        return merged
    fallback: list[dict[str, Any]] = []
    if message.get("reasoning_content"):
        fallback.append({"kind": "thinking"})
    content = message.get("content")
    has_text = bool(content.strip()) if isinstance(content, str) else bool(content)
    if has_text:
        fallback.append({"kind": "text"})
    for _ in message.get("tool_calls") or []:
        fallback.append({"kind": "tool"})
    return fallback


def compact_notice_position(
    messages: list[dict[str, Any]],
    anchor_id: str,
) -> tuple[str, int]:
    """Resolve a compaction notice to an intra-message segment boundary.

    Args:
        messages: Persisted branch messages (raw history, not context view).
        anchor_id: Server id of the message the compaction consumed.

    Returns:
        ``(anchor_message_id, anchor_segment_index)``.  ``("", -1)`` means the
        anchor is a standalone message (for example a user bubble) that the
        renderer can place after directly.

    When the compaction fires after a tool result, the owning assistant
    message stays in place and later continuation text is merged into the
    same message (with its segments appended after the tool segment).  The
    boundary is therefore the assistant's current canonical segment count at
    compaction time -- not ``len(segments)`` at read time -- so the notice
    renders between the pre-compact tool/output and the post-compact
    continuation instead of at the bottom of the turn.
    """
    if not anchor_id:
        return "", -1
    anchor = next((m for m in messages or [] if str(m.get("id") or "") == anchor_id), None)
    if anchor is None:
        return "", -1
    role = anchor.get("role")
    if role == "assistant":
        return str(anchor.get("id") or ""), len(_canonical_assistant_segments(anchor))
    if role == "tool":
        ids = {
            str(anchor.get("tool_call_id") or ""),
            str(anchor.get("_client_id") or ""),
        }
        ids.discard("")
        if not ids:
            return "", -1
        for message in reversed(messages or []):
            if message.get("role") != "assistant":
                continue
            for tc in message.get("tool_calls") or []:
                if not isinstance(tc, dict):
                    continue
                tc_ids = {
                    str(tc.get("id") or ""),
                    str(tc.get("_client_id") or ""),
                }
                tc_ids.discard("")
                if ids & tc_ids:
                    return (
                        str(message.get("id") or ""),
                        len(_canonical_assistant_segments(message)),
                    )
    return "", -1


_MEMORY_FILE_REF_PREFIXES = (
    "memory: ",
    "read memory: ",
    "deleted memory: ",
    "searched memory: ",
)


def _memory_ref_key(tool: str, summary: str) -> str:
    """Normalization key for memory-file reference dedup.

    Returns "" for non memory-file references (search/profile/web/MCP).
    Memory create/read/update/delete on the same file all map to one key so
    repeated operations on the same memory collapse into a single entry.
    """
    t = (tool or "").lower()
    if not t.startswith("memory_") or t in ("memory_search", "memory_profile"):
        return ""
    fn = (summary or "").strip()
    lowered = fn.lower()
    for prefix in _MEMORY_FILE_REF_PREFIXES:
        if lowered.startswith(prefix):
            fn = fn[len(prefix):]
            break
    fn = fn.strip()
    if not fn:
        return ""
    if not fn.lower().endswith(".md"):
        fn += ".md"
    return "memory:" + fn.lower()


def _tool_to_icon(tool_name: str) -> str:
    """Map a tool name to a Lucide icon for the references panel."""
    if tool_name.startswith("mcp__"):
        return "cable"
    name = tool_name.lower()
    if "memory" in name or "profile" in name:
        return "brain"
    if "web_search" in name:
        return "globe"
    if "web_fetch" in name:
        return "external-link"
    if "agent" in name or "sub-agent" in name or "sub_agent" in name:
        return "bot"
    if "question" in name or "ask" in name:
        return "help-circle"
    if "bash" in name or "shell" in name or "execute" in name:
        return "terminal"
    if "git" in name:
        return "git-branch"
    if "database" in name or "sql" in name or "db" in name:
        return "database"
    if "search" in name or "grep" in name or "glob" in name or "find" in name:
        return "search"
    if "cron" in name or "schedule" in name:
        return "clock"
    if "notebook" in name or "jupyter" in name:
        return "notebook"
    if "browser" in name:
        return "monitor"
    if "workflow" in name or "dag" in name:
        return "git-merge"
    if "email" in name:
        return "mail"
    if "docker" in name:
        return "container"
    if "http" in name or "curl" in name or "api" in name:
        return "cloud"
    if "deploy" in name or "publish" in name:
        return "rocket"
    return "zap"

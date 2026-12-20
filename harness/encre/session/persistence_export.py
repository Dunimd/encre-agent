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


"""Search and Markdown export mixin for :class:`SessionPersistence`.

Split out of :mod:`encre.session.persistence` so the persistence mixin stays
under the file-size ceiling.  ``SessionPersistence`` inherits this mixin, so
``EncreSession`` keeps the same methods unchanged.
"""

from __future__ import annotations

import json
import pathlib
from typing import Any

from encre.session.persistence_helpers import _read_text, _turn_keys
from encre.storage.io import get_store


class SessionExportMixin:
    """Turn search and human-readable transcript export."""

    @staticmethod
    def search_turns(dirpath: str, query_lower: str) -> list[dict[str, Any]]:
        """Search all turn files in a session directory for a query string."""
        results: list[dict[str, Any]] = []
        for key in _turn_keys(dirpath):
            raw = _read_text(key)
            if not raw:
                continue
            try:
                msgs = json.loads(raw)
                if isinstance(msgs, list):
                    for m in msgs:
                        role = m.get("role", "")
                        if role not in ("user", "assistant"):
                            continue
                        content = m.get("content", "")
                        text = ""
                        if isinstance(content, str):
                            text = content
                        elif isinstance(content, list):
                            text = " ".join(
                                b.get("text", "") for b in content
                                if isinstance(b, dict) and b.get("type") == "text"
                            )
                        if query_lower in text.lower():
                            idx = text.lower().index(query_lower)
                            start = max(0, idx - 40)
                            end = min(len(text), idx + len(query_lower) + 80)
                            results.append({
                                "role": role,
                                "snippet": text[start:end].strip()[:120],
                            })
                            break
            except json.JSONDecodeError:
                continue
        return results

    @staticmethod
    def export_to_markdown(dirpath: str, session_name: str | None = None) -> str:
        """Export a session directory as a clean Markdown conversation transcript.

        Only the human-visible dialogue is exported, grouped into conversation
        rounds: one user message plus everything the assistant says and does until
        the user speaks again. The backend persists each assistant work-step as its
        own ``turn_NNNN.json`` file (usually with no user message at all), so those
        files are flattened back into message order and re-grouped on the user's
        turns rather than treated as one round each. System prompts, reasoning/
        thinking content, tool calls and tool results are intentionally omitted so
        the file reads as a natural conversation.

        *session_name* (when provided by the caller, which resolves it from the
        session index) becomes the document title with the session id shown as a
        small subtitle; otherwise the session id is used as the title.
        """
        d = pathlib.Path(dirpath)
        if not get_store().is_dir(dirpath):
            raise ValueError(f"Session directory not found: {dirpath}")

        title = (session_name or "").strip() or d.name
        lines: list[str] = []
        lines.append(f"# {title}\n")
        if title != d.name:
            lines.append(f"\n<sub>Session ID: `{d.name}`</sub>\n")

        # Flatten every turn file's messages in their original order, then regroup
        # them into human "rounds": one user message plus everything the assistant
        # says/does until the user speaks again. The backend's persisted turn files
        # are work units (one assistant step + its tool results) and usually carry
        # no user message at all, so they must not be treated as one round each.
        flat_msgs: list[dict[str, Any]] = []
        for key in _turn_keys(dirpath):
            raw = _read_text(key)
            if not raw:
                continue
            try:
                turn_msgs = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if isinstance(turn_msgs, list):
                flat_msgs.extend(turn_msgs)

        def _visible_text(m: dict[str, Any]) -> str:
            """Visible text of one message; empty for blank/placeholder content."""
            text = SessionExportMixin._extract_text(m.get("content", "")).strip()
            return "" if text in ("", "None") else text

        pending_user: str | None = None   # most recent user text, emitted with the round
        answer_parts: list[str] = []      # assistant fragments accumulated this round
        wrote_round = False

        def _flush_round() -> None:
            nonlocal pending_user, answer_parts, wrote_round
            if pending_user is None and not answer_parts:
                return
            if wrote_round:
                # `***` is an unambiguous thematic break (a bare `---` directly
                # under text can be read as a setext heading).
                lines.append("\n***\n")
            wrote_round = True
            if pending_user is not None:
                quoted = "\n".join(f"> {ln}" if ln else ">" for ln in pending_user.splitlines())
                lines.append(f"\n{quoted}\n")
            if answer_parts:
                lines.append("\n" + "\n\n".join(answer_parts) + "\n")
            pending_user = None
            answer_parts = []

        for m in flat_msgs:
            role = m.get("role", "")
            if role == "user":
                text = _visible_text(m)
                if not text:
                    continue
                # A new user message closes the previous round, but only open a new
                # one once the assistant actually answers (a user turn with no reply
                # produces no output).
                if answer_parts:
                    _flush_round()
                pending_user = text
            elif role == "assistant":
                # Only the visible ``content`` is exported; ``reasoning_content``
                # (thinking) and ``tool_calls`` are hidden on purpose.
                text = _visible_text(m)
                if not text:
                    continue
                if pending_user is None and not answer_parts:
                    pending_user = ""   # assistant-first round (no user prompt)
                answer_parts.append(text)
            # ``system`` / ``tool`` roles are omitted entirely.

        _flush_round()

        return "".join(lines)

    @staticmethod
    def _extract_text(content: str | list[dict[str, Any]]) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts: list[str] = []
            for b in content:
                if isinstance(b, dict):
                    if b.get("type") == "text":
                        parts.append(b.get("text", ""))
                    elif b.get("type") == "image_url":
                        parts.append("[Image]")
            return "".join(parts)
        return str(content)

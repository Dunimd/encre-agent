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

"""WeChat markdown normalisation and delivery chunking."""




import re


import textwrap


from typing import List


from encre_agent.gateway.platforms.connector_common import pack_markdown_blocks

from encre.pluginapi.gateway import (
    BasePlatformAdapter,
)


from encre.pluginapi.system import get_logger
from .common import (
    WEIXIN_COPY_LINE_WIDTH,
    _HEADER_RE,
    _TABLE_RULE_RE,
    _FENCE_RE,
)

logger = get_logger(__name__)


def _split_table_row(line: str) -> List[str]:
    """Split a pipe-delimited table row into stripped cells.

    Leading and trailing pipes are optional in Markdown tables, so both are
    removed when present before splitting.

    Args:
        line: One table row.

    Returns:
        The list of cell contents.
    """
    row = line.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|"):
        row = row[:-1]
    return [cell.strip() for cell in row.split("|")]


def _normalize_markdown_blocks(content: str) -> str:
    """Collapse blank-line runs so WeChat bubbles render compactly.

    WeChat renders a blank line as a full bubble gap, so a document with
    several consecutive blanks arrives looking ragged. Runs are reduced to at
    most one blank line while fenced code blocks are passed through untouched,
    since blank lines inside a fence are meaningful to the syntax highlighter.

    Args:
        content: Assistant output to normalise.

    Returns:
        The normalised text, trailing whitespace removed.
    """
    lines = content.splitlines()
    result: List[str] = []
    in_code_block = False
    blank_run = 0

    for raw_line in lines:
        line = raw_line.rstrip()
        if _FENCE_RE.match(line.strip()):
            in_code_block = not in_code_block
            result.append(line)
            blank_run = 0
            continue

        if in_code_block:
            result.append(line)
            continue

        if not line.strip():
            blank_run += 1
            if blank_run <= 1:
                result.append("")
            continue

        blank_run = 0
        result.append(line)

    return "\n".join(result).strip()


def _wrap_copy_friendly_lines_for_weixin(content: str) -> str:
    """Wrap long display lines that are hard to copy in WeChat clients.

    WeChat does not hard-wrap long tokens, so a stack trace or a long URL
    becomes a single unbreakable line that the recipient must scroll sideways
    to copy. Lines are wrapped at `WEIXIN_COPY_LINE_WIDTH` while fenced
    code, table rows, table alignment rules, and already-short lines are left
    alone, since wrapping those would corrupt their structure.

    Args:
        content: Assistant output to wrap.

    Returns:
        Wrapped text preserving structural lines verbatim.
    """
    if not content:
        return content

    wrapped: List[str] = []
    in_code_block = False

    for raw_line in content.splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()

        if _FENCE_RE.match(stripped):
            in_code_block = not in_code_block
            wrapped.append(line)
            continue

        if (
            in_code_block
            or len(line) <= WEIXIN_COPY_LINE_WIDTH
            or not stripped
            or stripped.startswith("|")
            or _TABLE_RULE_RE.match(stripped)
        ):
            wrapped.append(line)
            continue

        wrapped_lines = textwrap.wrap(
            line,
            width=WEIXIN_COPY_LINE_WIDTH,
            break_long_words=False,
            break_on_hyphens=False,
            replace_whitespace=False,
            drop_whitespace=True,
        )
        wrapped.extend(wrapped_lines or [line])

    return "\n".join(wrapped).strip()


def _split_markdown_blocks(content: str) -> List[str]:
    """Split formatted content into blocks separated by blank lines.

    Fence boundaries force a block boundary even without a blank line, so a
    code block can never be merged with the prose around it. This is the
    lowest-level splitter and is reused by both the delivery splitter and the
    length packer.

    Args:
        content: Formatted assistant output.

    Returns:
        The list of non-empty blocks.
    """
    if not content:
        return []

    blocks: List[str] = []
    lines = content.splitlines()
    current: List[str] = []
    in_code_block = False

    for raw_line in lines:
        line = raw_line.rstrip()
        if _FENCE_RE.match(line.strip()):
            if not in_code_block and current:
                blocks.append("\n".join(current).strip())
                current = []
            current.append(line)
            in_code_block = not in_code_block
            if not in_code_block:
                blocks.append("\n".join(current).strip())
                current = []
            continue

        if in_code_block:
            current.append(line)
            continue

        if not line.strip():
            if current:
                blocks.append("\n".join(current).strip())
                current = []
            continue
        current.append(line)

    if current:
        blocks.append("\n".join(current).strip())
    return [block for block in blocks if block]


def _split_delivery_units_for_weixin(content: str) -> List[str]:
    """Split formatted content into chat-friendly delivery units.

    Weixin can render Markdown, but chat readability is better when top-level
    line breaks become separate messages. Keep fenced code blocks intact and
    attach indented continuation lines to the previous top-level line so nested
    list items do not get torn apart.

    Args:
        content: Formatted assistant output.

    Returns:
        The list of delivery units, each a self-contained bubble.
    """
    units: List[str] = []

    for block in _split_markdown_blocks(content):
        if _FENCE_RE.match(block.splitlines()[0].strip()):
            units.append(block)
            continue

        current: List[str] = []
        for raw_line in block.splitlines():
            line = raw_line.rstrip()
            if not line.strip():
                if current:
                    units.append("\n".join(current).strip())
                    current = []
                continue

            is_continuation = bool(current) and raw_line.startswith((" ", "\t"))
            if is_continuation:
                current.append(line)
                continue

            if current:
                units.append("\n".join(current).strip())
            current = [line]

        if current:
            units.append("\n".join(current).strip())

    return [unit for unit in units if unit]


def _looks_like_chatty_line_for_weixin(line: str) -> bool:
    """Return True when a line looks like a standalone chat utterance.

    This heuristic decides whether splitting a short block into separate
    bubbles improves readability or destroys it. Structural markers, numbered
    and bulleted list entries, bold-only lines, tables, and anything over 48
    characters are all treated as document content rather than chat.

    Args:
        line: One candidate line.

    Returns:
        ``True`` when the line reads as a plain conversational sentence.
    """
    stripped = line.strip()
    if not stripped:
        return False
    if len(stripped) > 48:
        return False
    if line.startswith((" ", "\t")):
        return False
    if stripped.startswith((">", "-", "*", "【", "#", "|")):
        return False
    if _TABLE_RULE_RE.match(stripped):
        return False
    if re.match(r"^\*\*[^*]+\*\*$", stripped):
        return False
    if re.match(r"^\d+\.\s", stripped):
        return False
    return True


def _looks_like_heading_line_for_weixin(line: str) -> bool:
    """Return True when a short line behaves like a heading.

    A heading followed by its body should stay in one bubble, otherwise the
    recipient sees a title bubble with no content beneath it.

    Args:
        line: One candidate line.

    Returns:
        ``True`` for ATX headings and short colon-terminated labels.
    """
    stripped = line.strip()
    if not stripped:
        return False
    if _HEADER_RE.match(stripped):
        return True
    return len(stripped) <= 24 and stripped.endswith((":", "："))


def _should_split_short_chat_block_for_weixin(block: str) -> bool:
    """Split only chat-like multiline blocks into separate bubbles.

    Restricts bubble splitting to short blocks of 2-6 lines where every line
    looks conversational and the first line is not a heading. This prevents
    prose from being shredded into a stream of single-line bubbles.

    Args:
        block: One Markdown block to evaluate.

    Returns:
        ``True`` when splitting improves chat readability.
    """
    lines = [line for line in block.splitlines() if line.strip()]
    if not 2 <= len(lines) <= 6:
        return False
    if _looks_like_heading_line_for_weixin(lines[0]):
        return False
    return all(_looks_like_chatty_line_for_weixin(line) for line in lines)


def _pack_markdown_blocks_for_weixin(content: str, max_length: int) -> List[str]:
    """Pack blocks greedily into messages that fit the platform limit.

    Blocks are joined with a blank line, which keeps the Markdown boundary
    meaningful inside a single bubble. A single block longer than the limit is
    truncated via the base adapter rather than dropped, so the recipient still
    gets the beginning of it.

    Args:
        content: Full assistant output.
        max_length: Per-message character budget.

    Returns:
        The packed messages, each within the budget.
    """
    if len(content) <= max_length:
        return [content]

    return pack_markdown_blocks(
        _split_markdown_blocks(content),
        max_length,
        split_oversized=lambda block: BasePlatformAdapter.truncate_message(block, max_length),
    )


def _split_text_for_weixin_delivery(
    content: str,
    max_length: int,
    split_per_line: bool = False,
) -> List[str]:
    """Split content into sequential Weixin messages.

    *compact* (default): Keep everything in a single message whenever it fits
    within the platform limit, even when the author used explicit line breaks.
    Only fall back to block-aware packing when the payload exceeds
    ``max_length``.

    *per_line* (``split_per_line=True``): top-level line breaks become
    separate chat messages; oversized units still use block-aware packing.

    The active mode is controlled via ``config.yaml`` ->
    ``platforms.weixin.extra.split_multiline_messages`` (``true`` / ``false``)
    or the env var ``WEIXIN_SPLIT_MULTILINE_MESSAGES``.

    Args:
        content: Assistant output to deliver.
        max_length: Per-message character budget.
        split_per_line: Select the line-granular splitting mode.

    Returns:
        The ordered messages to send, or an empty list for empty content.
    """
    if not content:
        return []
    if split_per_line:
        # One message per top-level delivery unit.
        if len(content) <= max_length and "\n" not in content:
            return [content]
        chunks: List[str] = []
        for unit in _split_delivery_units_for_weixin(content):
            if len(unit) <= max_length:
                chunks.append(unit)
                continue
            chunks.extend(_pack_markdown_blocks_for_weixin(unit, max_length))
        return [c for c in chunks if c] or [content]

    # Compact (default): single message when under the limit, unless the
    # content looks like a short chatty exchange, in which case split into
    # separate bubbles for a more natural chat feel.
    if len(content) <= max_length:
        return (
            [u for u in _split_delivery_units_for_weixin(content) if u] if _should_split_short_chat_block_for_weixin(content) else [content]
        )
    return _pack_markdown_blocks_for_weixin(content, max_length) or [content]

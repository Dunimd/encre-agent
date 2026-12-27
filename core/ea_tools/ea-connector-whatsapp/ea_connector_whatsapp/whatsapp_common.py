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

"""Behavior layer of the WhatsApp Cloud API connector.

The mixin owns WhatsApp-specific formatting and the phone-number alias
matching used by the shared DM policy. Transport concerns (webhook routing,
Graph API calls, media upload protocols) stay in the adapter.
"""

import os
import re

from encre.pluginapi.gateway import (
    expand_whatsapp_aliases,
    normalize_whatsapp_identifier,
)


class WhatsAppBehaviorMixin:
    """Formatting and allow-list behavior for the WhatsApp Cloud API adapter."""

    #: Opt into ``dm_policy: open`` through the WhatsApp-scoped switch.
    _dm_allow_all_env: str = "WHATSAPP_ALLOW_ALL_USERS"

    # Practical readability cap rather than the protocol maximum: WhatsApp
    # accepts roughly 65K characters, but a message that long is unusable on a
    # phone screen.
    MAX_MESSAGE_LENGTH: int = 4096
    supports_code_blocks = True  # WhatsApp renders triple-backtick blocks as monospace

    DEFAULT_REPLY_PREFIX: str = "⚠️*Encre Agent*\n────────────\n"

    _OUTBOUND_INVISIBLE_CHARS_RE = re.compile(r"[\u200b\u2060\u2063\ufeff]")
    _OUTBOUND_ODD_SPACE_RE = re.compile(r"[\u00a0\u1680\u180e\u2000-\u200a\u202f\u205f\u3000]")

    @classmethod
    def _sanitize_outbound_text(cls, content: str) -> str:
        """Strip zero-width formatting characters before a message leaves.

        Some provider and gateway formatting paths emit invisible Unicode such
        as WORD JOINER (U+2060) or NARROW NO-BREAK SPACE (U+202F). WhatsApp can
        render those as mojibake-looking garbage glued to the front of the
        text instead of as invisible spacing, so they are deleted outright.
        Ordinary text and emoji presentational keywords are left untouched, and
        the non-ASCII space variants are folded into plain ASCII spaces so the
        intended word separation survives.

        Args:
            content: Outgoing message text; falsy input is returned unchanged.

        Returns:
            The sanitized text, with invisible format characters removed and
            odd Unicode spaces normalized to single spaces.
        """
        if not content:
            return content
        content = cls._OUTBOUND_INVISIBLE_CHARS_RE.sub("", content)
        return cls._OUTBOUND_ODD_SPACE_RE.sub(" ", content)

    def _entry_matches(self, entries, target: str) -> bool:
        """Match a phone number against allow-list entries across ID forms.

        Operators usually configure phone numbers while Cloud API may report a
        sender with a country-code or ``@c.us`` suffix, so both sides are
        expanded through the shared WhatsApp identity helper before comparing.

        Args:
            entries: Configured allow-list entries; ``"*"`` allows anyone.
            target: Inbound sender identifier.

        Returns:
            True when an entry matches the sender or one of its aliases.
        """
        if not entries:
            return False
        candidate = str(target or "").strip()
        for entry in entries:
            raw = str(entry or "").strip()
            if raw == "*" or raw == candidate:
                return True
        candidate_aliases = expand_whatsapp_aliases(candidate)
        if not candidate_aliases:
            return False
        for entry in entries:
            raw = str(entry or "").strip()
            if normalize_whatsapp_identifier(raw) in candidate_aliases:
                return True
            if expand_whatsapp_aliases(raw) & candidate_aliases:
                return True
        return False

    # ------------------------------------------------------------------ config
    def _effective_reply_prefix(self) -> str:
        """Resolve the prefix prepended to outgoing replies.

        Returns:
            The prefix text with literal ``\\n`` sequences expanded, or ``""``
            when no prefix is configured.
        """
        if self._reply_prefix is not None:
            return self._reply_prefix.replace("\\n", "\n")
        env_prefix = os.getenv("WHATSAPP_REPLY_PREFIX")
        if env_prefix is not None:
            return env_prefix.replace("\\n", "\n")
        return self.DEFAULT_REPLY_PREFIX

    def _outgoing_chunk_limit(self) -> int:
        """Outgoing character budget that already accounts for the prefix.

        The prefix is prepended to every reply, so it is subtracted from
        ``MAX_MESSAGE_LENGTH``; a floor of 1024 keeps room for
        ``truncate_message``'s pagination indicator and code-fence repair even
        when the configured prefix is very long.

        Returns:
            Maximum characters for the body of an outgoing chunk.
        """
        prefix_len = len(self._effective_reply_prefix())
        # Leave headroom for truncate_message's pagination indicator and
        # code-fence repair even when an operator configures a long prefix.
        return max(1024, self.MAX_MESSAGE_LENGTH - prefix_len)

    # ------------------------------------------------------------------ formatting
    def format_message(self, content: str) -> str:
        """Convert standard markdown to WhatsApp-compatible formatting.

        WhatsApp supports *bold*, _italic_, ~strikethrough~, ```code```, and
        monospaced `inline` spans, each spelled differently from standard
        markdown, so the delimiters are translated here.

        Fenced code blocks and inline code spans are shielded from the
        translation with placeholder substitution so their literal contents
        survive verbatim.

        Args:
            content: Markdown text produced by the agent.

        Returns:
            The same content with WhatsApp delimiters, or the input unchanged
            when it is falsy.
        """
        if not content:
            return content

        content = self._sanitize_outbound_text(content)

        # --- Step 1: hide fenced code blocks from the delimiter conversion ---
        _FENCE_PH = "\x00FENCE"
        fences: list[str] = []

        def _save_fence(m: re.Match) -> str:
            """Stash a fenced code block so formatting conversion skips it.

            Fenced block contents are literal: a ``*emphasis*`` inside one must
            reach WhatsApp as backticks, not as italic. Each match is appended
            to ``fences`` and replaced by a NUL-delimited placeholder that no
            plausible message text can collide with, then restored verbatim in
            the final step of ``format_message``.

            Args:
                m: Match for the fenced block region.

            Returns:
                Placeholder for this match: ``_FENCE_PH``, the zero-based index
                of the block in ``fences``, and a trailing NUL byte.
            """
            fences.append(m.group(0))
            return f"{_FENCE_PH}{len(fences) - 1}\x00"

        result = re.sub(r"```[\s\S]*?```", _save_fence, content)

        # --- Step 2: hide inline code spans from the delimiter conversion ---
        _CODE_PH = "\x00CODE"
        codes: list[str] = []

        def _save_code(m: re.Match) -> str:
            """Stash an inline code span so formatting conversion skips it.

            Inline code uses the same placeholder scheme as fenced blocks but
            with its own prefix and index list, so the two can be restored in
            either order. The ``[^`\n]+`` match stops at the next backtick or
            line break by design: a multi-line span belongs to a fenced block
            and is already handled by `_save_fence`.

            Args:
                m: Match for the inline code span.

            Returns:
                Placeholder for this match: ``_CODE_PH``, the zero-based index
                of the span in ``codes``, and a trailing NUL byte.
            """
            codes.append(m.group(0))
            return f"{_CODE_PH}{len(codes) - 1}\x00"

        result = re.sub(r"`[^`\n]+`", _save_code, result)

        # --- Step 3: translate markdown emphasis delimiters to WhatsApp ---
        # Italic: Markdown *text* becomes WhatsApp _text_. Run this before the
        # bold pass so **bold** is not misread as italic. The lookarounds keep
        # list bullets and the bold delimiter out of the match.
        result = re.sub(
            r"(?<!\*)\*(?!\s|\*)([^*\n]*?\S[^*\n]*?)\*(?!\*)",
            r"_\1_",
            result,
        )
        # Bold: **text** or __text__ becomes *text*
        result = re.sub(r"\*\*(.+?)\*\*", r"*\1*", result)
        result = re.sub(r"__(.+?)__", r"*\1*", result)
        # Strikethrough: ~~text~~ becomes ~text~
        result = re.sub(r"~~(.+?)~~", r"~\1~", result)
        # _text_ is already WhatsApp italic, so it passes through unchanged

        # --- Step 4: turn markdown headings into WhatsApp bold spans ---
        # # Header becomes *Header*. Any *...* wrapping left by step 3 is
        # unwrapped first (e.g. "# **Title**" -> "*Title*", not "**Title**",
        # which WhatsApp shows with the asterisks still visible).
        def _header_to_bold(m: re.Match) -> str:
            """Turn a markdown header into WhatsApp bold, unwrapping stray stars.

            Header conversion runs after the italic step, so ``# **Title**``
            arrives here already rewritten as ``# *Title*``. Without the unwrap
            loop the result would be ``**Title**``, which WhatsApp renders with
            the asterisks still visible. The loop peels every symmetric pair of
            surrounding stars, so deeply nested input collapses to one bold
            span.

            Args:
                m: Match for the header line, group 1 being the header text.

            Returns:
                The header text wrapped in exactly one pair of ``*`` delimiters.
            """
            inner = m.group(1).strip()
            while len(inner) > 1 and inner.startswith("*") and inner.endswith("*"):
                inner = inner[1:-1].strip()
            return f"*{inner}*"

        result = re.sub(r"^#{1,6}\s+(.+)$", _header_to_bold, result, flags=re.MULTILINE)

        # --- Step 5: reflow markdown links into "text (url)" form ---
        result = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", result)

        # --- Step 6: put the stashed fenced blocks and code spans back ---
        for i, fence in enumerate(fences):
            result = result.replace(f"{_FENCE_PH}{i}\x00", fence)
        for i, code in enumerate(codes):
            result = result.replace(f"{_CODE_PH}{i}\x00", code)

        return result

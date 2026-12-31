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

"""
Matrix message rendering: HTML sanitizing, Markdown conversion and mentions.

"""

import re
from html import escape as _html_escape
from html.parser import HTMLParser
from typing import Any, Dict, Optional, Set

import markdown


from encre.pluginapi.system import get_logger

logger = get_logger(__name__)

from .common import _OUTBOUND_MENTION_RE

_MATRIX_BANG_COMMAND_RE = re.compile(
    r"^!([A-Za-z][A-Za-z0-9_-]*)(?=$|\s)(.*)$",
    re.DOTALL,
)


def _resolve_matrix_bang_command(name: str) -> str | None:
    """Resolve a ``!command`` token to a dispatchable Encre command token.

    Matrix clients reserve a leading ``/`` for client-local commands, so users
    cannot type gateway commands directly. ``!command`` is therefore accepted as
    an alias, but only for tokens the gateway can actually dispatch: an ordinary
    exclamation stays ordinary chat text.

    Returns:
        The candidate that resolves, which differs from *name* only by
        underscore-to-hyphen normalisation (``reload_skills`` ->
        ``reload-skills``) so the emitted ``/command`` always resolves
        downstream. ``None`` when *name* is not a known command. Aliases are
        passed through untouched because the gateway dispatcher canonicalises
        them itself.
    """

    if not name:
        return None

    # Try the raw lowercased token first, then its hyphenated variant, so a form
    # like ``!reload_skills`` still resolves against ``reload-skills``.

    candidates = [name.lower()]

    hyphenated = name.lower().replace("_", "-")

    if hyphenated != candidates[0]:
        candidates.append(hyphenated)

    try:
        from encre.pluginapi.system import is_gateway_known_command

        for candidate in candidates:
            if is_gateway_known_command(candidate):
                return candidate

    except Exception:
        logger.debug("Matrix: is_gateway_known_command failed for %r", name, exc_info=True)

    return None


def _normalize_matrix_bang_command(text: str) -> str:
    """Rewrite a leading Matrix ``!command`` alias into Encre ``/command`` text.

    Text that does not start with ``!``, that does not match the bang-command
    pattern, or whose token is not a known gateway/skill command is returned
    unchanged so ordinary exclamations survive intact.
    """

    if not text or not text.startswith("!"):
        return text

    match = _MATRIX_BANG_COMMAND_RE.match(text)

    if not match:
        return text

    resolved = _resolve_matrix_bang_command(match.group(1))

    if resolved is None:
        return text

    return f"/{resolved}{match.group(2) or ''}"


class _MatrixHtmlSanitizer(HTMLParser):
    """Rebuild untrusted HTML onto the small allowlist Matrix clients render."""

    _ALLOWED_TAGS = {
        "a",
        "b",
        "blockquote",
        "br",
        "code",
        "del",
        "em",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
        "i",
        "li",
        "ol",
        "p",
        "pre",
        "s",
        "strike",
        "strong",
        "table",
        "tbody",
        "td",
        "th",
        "thead",
        "tr",
        "ul",
    }

    _VOID_TAGS = {"br", "hr"}

    def __init__(self) -> None:
        """Configure the parser to keep character references verbatim.

        ``convert_charrefs=False`` makes :meth:`handle_entityref` and
        :meth:`handle_charref` fire instead of the parser silently folding
        ``&amp;`` into ``&``. The sanitizer re-emits references itself, so
        collapsing them here would let ``&lt;script&gt;`` reach the output as a
        literal ``<script>`` tag.

        Attributes:
            _parts: Fragments accumulated by the callbacks; :meth:`get_html` is
                the only reader.
            _skip_depth: Depth inside a dropped ``script``/``style`` subtree.

        Both start empty/zero so the first callback always appends.
        """

        super().__init__(convert_charrefs=False)

        self._parts: list[str] = []

        self._skip_depth = 0

    @staticmethod
    def _safe_url(value: str) -> str:
        """Validate an ``href`` value before it is emitted into Matrix HTML.

        Matrix clients fetch links on the user's behalf, so an unsanitized
        attribute is a client-side open redirect and a potential SSRF vector.
        Control characters are stripped first because they can terminate a
        scheme scan early (``java\\x00script:``); only the schemes the Matrix
        HTML spec renders as real links are admitted.

        Args:
            value: Raw attribute text as parsed from the inbound event.

        Returns:
            The cleaned URL, or an empty string when no link should be kept.
        """

        stripped = re.sub(r"[\x00-\x1f\x7f]+", "", value or "").strip()

        match = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*):", stripped)

        scheme = match.group(1).lower() if match else ""

        if scheme and scheme not in {"http", "https", "matrix", "mailto"}:
            return ""

        return stripped

    def _safe_attrs(self, tag: str, attrs: list[tuple[str, str | None]]) -> str:
        """Render the attribute subset that is legal for one allowlisted tag.

        Only two attributes survive, each gated on its tag: ``href`` on ``<a>``
        (re-validated by :meth:`_safe_url`) and ``class`` on ``<code>``
        (restricted to a ``language-*`` token so syntax highlighting works
        without enabling arbitrary CSS hooks). Every ``on*`` handler is dropped
        unconditionally, which is what blocks event-handler attributes such as
        ``onclick`` from reaching a client.

        Args:
            tag: Lowercased tag name being emitted.
            attrs: Parsed ``(name, value)`` pairs; a ``None`` value means the
                attribute was bare, e.g. ``<a href>``.

        Returns:
            A concatenated `` key="escaped"`` fragment, safe to append directly
            to the opening tag.
        """

        safe: list[str] = []

        for key, value in attrs:
            attr = str(key or "").lower()

            raw_value = "" if value is None else str(value)

            if attr.startswith("on"):
                continue

            if tag == "a" and attr == "href":
                href = self._safe_url(raw_value)

                if href:
                    safe.append(f' href="{_html_escape(href, quote=True)}"')

            elif tag == "code" and attr == "class":
                if re.fullmatch(r"language-[A-Za-z0-9_+.-]{1,64}", raw_value):
                    safe.append(f' class="{_html_escape(raw_value, quote=True)}"')

        return "".join(safe)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Emit an opening tag when allowlisted and not inside a skipped region.

        ``script`` and ``style`` are more than dropped: they increment
        :attr:`_skip_depth` so their whole subtree (matching end tag included) is
        swallowed. Without that counter a payload such as
        ``<script><b>x</b></script>`` would leak the inner ``<b>`` through.

        Void tags (``br``, ``hr``) are emitted with no attributes and never get a
        closing tag, matching how Matrix clients parse them.

        Args:
            tag: Tag name as parsed (not necessarily lowercase yet).
            attrs: Parsed ``(name, value)`` pairs, filtered by
                :meth:`_safe_attrs` before emission.
        """

        tag = tag.lower()

        if tag in {"script", "style"}:
            self._skip_depth += 1

            return

        if self._skip_depth:
            return

        if tag not in self._ALLOWED_TAGS:
            return

        if tag in self._VOID_TAGS:
            self._parts.append(f"<{tag}>")

            return

        self._parts.append(f"<{tag}{self._safe_attrs(tag, attrs)}>")

    def handle_endtag(self, tag: str) -> None:
        """Emit a closing tag, or close a skipped region by decrementing it.

        A ``</script>`` or ``</style>`` that ends a region opened in
        :meth:`handle_starttag` must only decrement :attr:`_skip_depth`; emitting
        it would inject a stray tag the client cannot parse. Anything inside a
        skip region, or a tag that was never emitted, is dropped silently so the
        output stays well-formed even for unbalanced input.

        Args:
            tag: Closing tag name as parsed.
        """

        tag = tag.lower()

        if tag in {"script", "style"} and self._skip_depth:
            self._skip_depth -= 1

            return

        if self._skip_depth or tag not in self._ALLOWED_TAGS or tag in self._VOID_TAGS:
            return

        self._parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        """Escape and accumulate a text node that sits outside any skipped region.

        Text is the one payload an allowlist cannot filter structurally, so it is
        HTML-escaped wholesale. A data node inside a ``script``/``style`` subtree
        is dropped rather than escaped, because escaping would still leak visible
        text between tags the client was never meant to see.

        Args:
            data: Raw text between tags, exactly as the parser split it.
        """

        if not self._skip_depth:
            self._parts.append(_html_escape(data))

    def handle_entityref(self, name: str) -> None:
        """Re-emit a named entity reference such as ``&amp;`` or ``&nbsp;``.

        :meth:`__init__` sets ``convert_charrefs=False``, so entity refs arrive
        here instead of being folded into literal characters. Re-emitting the
        ``&name;`` form preserves the original meaning: folding ``&lt;`` into ``<``
        and then escaping would double-encode it to ``&amp;lt;``.

        Args:
            name: Entity name without the surrounding ``&`` and ``;``.
        """

        if not self._skip_depth:
            self._parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        """Re-emit a numeric character reference such as ``&#60;`` or ``&#x3C;``.

        Counterpart of :meth:`handle_entityref` for the numeric form. ``name`` is
        either decimal or ``x``-prefixed hex; both round-trip correctly when
        re-emitted verbatim, so no base detection is needed here.

        Args:
            name: Numeric reference without the surrounding ``&`` and ``;``.
        """

        if not self._skip_depth:
            self._parts.append(f"&#{name};")

    def get_html(self) -> str:
        """Return the sanitized HTML accumulated by the parser callbacks.

        Every callback appends through ``_parts``, so the result is the
        concatenation of the tags, text nodes, and entity references that survived
        the allowlist. The input must have been handed to :meth:`feed` and
        :meth:`close` before calling this; :func:`_sanitize_matrix_html` always
        does so.

        Returns:
            The joined fragment string, possibly empty for a fully stripped input.
        """

        return "".join(self._parts)


def _sanitize_matrix_html(html: str) -> str:
    """Sanitize untrusted HTML down to the subset Matrix clients render.

    Runs *html* through :class:`_MatrixHtmlSanitizer` and returns the rebuilt
    document. If the sanitizer itself raises -- which happens on markup that
    :class:`html.parser.HTMLParser` refuses to walk -- the input is HTML-
    escaped wholesale, so a broken payload degrades to visible literal text
    rather than reaching the room as executable markup.

    Args:
        html: Raw HTML, typically the ``formatted_body`` of an inbound
            ``m.room.message`` produced by a third-party client.

    Returns:
        Allowlisted HTML, or an escaped plain-text string when sanitizing
        fails outright.
    """
    sanitizer = _MatrixHtmlSanitizer()
    try:
        sanitizer.feed(html or "")
        sanitizer.close()
        return sanitizer.get_html()
    except Exception:
        return _html_escape(html or "")


def _pre_sanitize_matrix_markdown(text: str) -> str:
    """Strip dangerous raw HTML before Markdown conversion can escape it.

    Three sweeps run in order: whole ``<script>``/``<style>`` elements are
    deleted, inline ``on*`` event-handler attributes are removed, and
    ``href``/``src`` attributes carrying ``javascript:``, ``data:``, or
    ``vbscript:`` schemes are removed. Falsy input is returned unchanged.

    Args:
        text: Markdown that may embed raw HTML.

    Returns:
        The input with the unsafe constructs removed.
    """

    result = re.sub(
        r"(?is)<\s*(script|style)\b[^>]*>.*?<\s*/\s*\1\s*>",
        "",
        text or "",
    )

    result = re.sub(
        r"""(?is)\s+on[a-z0-9_-]+\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)""",
        "",
        result,
    )

    result = re.sub(
        r"""(?is)\s+(href|src)\s*=\s*("[^"]*(?:javascript|data|vbscript):[^"]*"|'[^']*(?:javascript|data|vbscript):[^']*'|[^\s>]*(?:javascript|data|vbscript):[^\s>]*)""",
        "",
        result,
    )

    return result


class _MatrixRenderingMixin:
    """Markdown/HTML conversion, message content building and mention helpers."""

    def format_message(self, content: str) -> str:
        """Pass content through unchanged; Matrix renders Markdown natively.

        Image Markdown is stripped because media is uploaded as a separate event
        rather than embedded in the message body.

        Args:
            content: Outbound message text.

        Returns:
            The text with image links reduced to their bare URLs.
        """

        # Image Markdown is dropped: the media itself travels as its own event.

        content = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r"\2", content)

        return content

    def _build_text_message_content(self, text: str, msgtype: str = "m.text") -> Dict[str, Any]:
        """Build Matrix text content with HTML and outbound mention metadata."""

        msg_content: Dict[str, Any] = {"msgtype": msgtype, "body": text}

        mention_user_ids = self._extract_outbound_mentions(text)

        room_mentioned = self._allow_room_mentions and self._has_outbound_room_mention(text)

        if mention_user_ids:
            msg_content["m.mentions"] = {"user_ids": mention_user_ids}

        if room_mentioned:
            msg_content.setdefault("m.mentions", {})["room"] = True

        html_source = self._inject_outbound_mention_links(text)

        html = self._markdown_to_html(html_source)

        if html and html != text:
            msg_content["format"] = "org.matrix.custom.html"

            msg_content["formatted_body"] = html

        return msg_content

    def _apply_relation_metadata(
        self,
        msg_content: Dict[str, Any],
        *,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Apply Matrix reply and thread relation metadata to an outbound payload.

        Args:
            msg_content: Content dict to mutate in place.
            reply_to: Optional event id to reply to.
            metadata: Optional metadata; a ``thread_id`` entry makes the
                message part of a thread.
        """

        thread_id = str((metadata or {}).get("thread_id") or "")

        if reply_to:
            msg_content["m.relates_to"] = {"m.in_reply_to": {"event_id": reply_to}}

        if thread_id:
            relates_to = msg_content.get("m.relates_to", {})

            relates_to["rel_type"] = "m.thread"

            relates_to["event_id"] = thread_id

            relates_to["is_falling_back"] = True

            # Matrix clients that do not render threads still use the reply
            # fallback, so when no explicit reply target is available the
            # thread root is used instead.

            relates_to.setdefault(
                "m.in_reply_to",
                {"event_id": reply_to or thread_id},
            )

            msg_content["m.relates_to"] = relates_to

    def _extract_outbound_mentions(self, text: str) -> list[str]:
        """Return unique Matrix user IDs mentioned in outbound text.

        Args:
            text: Outbound message text.

        Returns:
            The mentioned user ids in order of first appearance.
        """

        protected, _ = self._protect_outbound_mention_regions(text)

        seen: Set[str] = set()

        mentions: list[str] = []

        for match in _OUTBOUND_MENTION_RE.finditer(protected):
            user_id = match.group(1)

            if user_id not in seen:
                seen.add(user_id)

                mentions.append(user_id)

        return mentions

    def _has_outbound_room_mention(self, text: str) -> bool:
        """Return True when outbound text mentions the room itself.

        Args:
            text: Outbound message text.

        Returns:
            True when ``@room`` appears outside protected code or link spans.
        """

        protected, _ = self._protect_outbound_mention_regions(text)

        return bool(re.search(r"(?<![\w/])@room(?![\w:.-])", protected))

    def _inject_outbound_mention_links(self, text: str) -> str:
        """Wrap outbound Matrix mentions in markdown links outside code spans.

        Args:
            text: Outbound message text.

        Returns:
            The text with mentions rewritten as ``matrix.to`` links.
        """

        if not text:
            return text

        protected, placeholders = self._protect_outbound_mention_regions(text)

        linked = _OUTBOUND_MENTION_RE.sub(
            lambda match: f"[{match.group(1)}](https://matrix.to/#/{match.group(1)})",
            protected,
        )

        for idx, original in enumerate(placeholders):
            linked = linked.replace(f"\x00MENTION_PROTECTED{idx}\x00", original)

        return linked

    def _protect_outbound_mention_regions(self, text: str) -> tuple[str, list[str]]:
        """Hide markdown regions where outbound mentions must stay literal.

        Fenced code blocks, inline code spans, and links would be corrupted by
        mention rewriting, so they are replaced with numbered placeholders that
        survive every later regex pass and are restored verbatim on the way out.

        Args:
            text: Outbound message text.

        Returns:
            ``(protected_text, placeholders)`` where *placeholders* restores
            each hidden fragment by index.
        """

        placeholders: list[str] = []

        def _protect(fragment: str) -> str:
            """Swap one literal markdown fragment for a numbered placeholder.

            The caller rewrites user mentions to clickable ``@user`` mentions, but
            doing so inside a fenced block, inline code span, or link would corrupt
            that markup.  Each fragment is stashed in the enclosing ``placeholders``
            list and returned as a NUL-delimited token that survives every later
            regex pass untouched, then restored verbatim on the way out.

            Args:
                fragment: The matched markdown region to hide.

            Returns:
                The placeholder token standing in for ``fragment``.

            """

            idx = len(placeholders)

            placeholders.append(fragment)

            return f"\x00MENTION_PROTECTED{idx}\x00"

        protected = re.sub(
            r"```[\s\S]*?```",
            lambda match: _protect(match.group(0)),
            text or "",
        )

        protected = re.sub(
            r"`[^`\n]+`",
            lambda match: _protect(match.group(0)),
            protected,
        )

        protected = re.sub(
            r"\[[^\]]+\]\([^)]+\)",
            lambda match: _protect(match.group(0)),
            protected,
        )

        return protected, placeholders

    def _is_bot_mentioned(
        self,
        body: str,
        formatted_body: Optional[str] = None,
        mention_user_ids: Optional[list] = None,
    ) -> bool:
        """Return True if the bot is mentioned in the message.

        Per MSC3952, ``m.mentions.user_ids`` is the authoritative mention
        signal in the Matrix spec. When the sender's client populates that
        field with the bot's user-id, it is trusted even when the visible
        body text does not contain an explicit ``@bot`` string (some clients
        only render mention "pills" in ``formatted_body`` or use display
        names).

        Args:
            body: Plain-text message body.
            formatted_body: Optional HTML body, checked for a ``matrix.to`` link.
            mention_user_ids: Optional ``m.mentions.user_ids`` list.

        Returns:
            True when the bot's user id or localpart is mentioned.
        """

        # m.mentions.user_ids is authoritative per MSC3952 / Matrix v1.7.

        if mention_user_ids and self._user_id and self._user_id in mention_user_ids:
            return True

        if not body and not formatted_body:
            return False

        if self._user_id and self._user_id in body:
            return True

        if self._user_id and ":" in self._user_id:
            localpart = self._user_id.split(":")[0].lstrip("@")

            if localpart and re.search(r"\b" + re.escape(localpart) + r"\b", body, re.IGNORECASE):
                return True

        if formatted_body and self._user_id:
            if f"matrix.to/#/{self._user_id}" in formatted_body:
                return True

        return False

    def _strip_mention(self, body: str) -> str:
        """Remove explicit bot mentions from the message body.

        Only explicit mention tokens (``@user:server`` or ``@localpart``) are
        stripped. Bare words matching the bot localpart are left alone,
        otherwise normal phrases like "Encre Agent" would become "Agent".

        Args:
            body: Message body to clean.

        Returns:
            The body with mention tokens removed and spacing normalised.
        """

        if not body:
            return ""

        # Replace the full MXID mention.

        if self._user_id:
            body = body.replace(self._user_id, "")

        # Replace ``@localpart`` mentions, but not bare localpart words.

        if self._user_id and ":" in self._user_id:
            localpart = self._user_id.split(":")[0].lstrip("@")

            if localpart:
                body = re.sub(
                    r"(?<![\w])@" + re.escape(localpart) + r"\b",
                    "",
                    body,
                    flags=re.IGNORECASE,
                )

        # Tighten the whitespace left behind by mention removal.

        body = re.sub(r"[ \t]{2,}", " ", body)

        body = re.sub(r"\s+([,.;:!?])", r"\1", body)

        return body.strip()

    def _markdown_to_html(self, text: str) -> str:
        """Convert Markdown to Matrix-compatible HTML (org.matrix.custom.html).

        Uses the ``markdown`` library with the ``html_block`` preprocessor
        deregistered so raw HTML in the source cannot survive conversion.

        Args:
            text: Markdown source.

        Returns:
            Sanitised HTML suitable for ``formatted_body``.
        """

        text = _pre_sanitize_matrix_markdown(text)

        md = markdown.Markdown(
            extensions=["fenced_code", "tables", "nl2br", "sane_lists"],
        )

        if "html_block" in md.preprocessors:
            md.preprocessors.deregister("html_block")

        html = md.convert(text)

        md.reset()

        if html.count("<p>") == 1:
            html = html.replace("<p>", "").replace("</p>", "")

        return _sanitize_matrix_html(html)

    @staticmethod
    def _sanitize_link_url(url: str) -> str:
        """Sanitize a URL for use in an href attribute.

        Args:
            url: URL to sanitize.

        Returns:
            The safe URL with quotes escaped, or an empty string for a
            dangerous scheme.
        """

        stripped = url.strip()

        scheme = stripped.split(":", 1)[0].lower().strip() if ":" in stripped else ""

        if scheme in {"javascript", "data", "vbscript"}:
            return ""

        return stripped.replace('"', "&quot;")

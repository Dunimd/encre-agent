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

__doc__ = """Builtin watch providers: webpage diff and RSS/Atom feeds.

Both implement the generic :class:`encre.pluginapi.watch.WatchProvider`
contract and register in the shared watch registry with ``builtin=True``.
"""

import hashlib
import re
import xml.etree.ElementTree as ET
from typing import Any

from encre.pluginapi.watch import (
    WatchObservation,
    WatchProvider,
    WatchTemplate,
    get_watch_provider_registry,
)
from encre.pluginapi.web import request

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_ATOM_NS = "{http://www.w3.org/2005/Atom}"


def _normalise(html: str) -> str:
    """Strip tags/whitespace so cosmetic markup churn is not a 'change'."""
    text = _TAG_RE.sub(" ", html)
    return _WS_RE.sub(" ", text).strip()


async def _fetch_text(url: str) -> str:
    resp = await request(
        "GET",
        url,
        timeout=20.0,
        headers={"User-Agent": "EncreAgent-ContentWatch/0.5"},
    )
    if resp.status >= 400:
        raise RuntimeError(f"HTTP {resp.status}")
    return str(resp.text or "")


class UrlDiffProvider(WatchProvider):
    """Fire when the normalised text of a webpage changes."""

    kind = "url_diff"
    label = "Webpage diff"
    description = "Poll a URL and report when its normalised text content changes."
    target_label = "url"
    templates = (
        WatchTemplate(
            id="webpage-watch",
            label="Webpage change monitor",
            description=(
                "Watch any public webpage and notify when its visible text "
                "changes. Add with target=<page URL>."
            ),
            category="web",
            target_label="url",
            interval=600.0,
            tags=("web", "monitor"),
        ),
    )

    async def poll(
        self,
        *,
        target: str,
        params: dict[str, Any],
        state: dict[str, Any],
    ) -> WatchObservation:
        body = await _fetch_text(target)
        digest = hashlib.sha256(_normalise(body).encode("utf-8")).hexdigest()
        return WatchObservation(fingerprint=digest, summary="page content changed", state={})


class RssProvider(WatchProvider):
    """Fire when an RSS/Atom feed publishes new items."""

    kind = "rss"
    label = "RSS/Atom feed"
    description = "Poll an RSS 2.0 or Atom feed and report unseen feed items."
    target_label = "feed_url"
    templates = (
        WatchTemplate(
            id="rss-huggingface-blog",
            label="Hugging Face Blog",
            description="New posts from the Hugging Face Blog feed.",
            category="ai",
            target="https://huggingface.co/blog/feed.xml",
            interval=1800.0,
            tags=("ai", "open-source"),
        ),
        WatchTemplate(
            id="rss-openai-news",
            label="OpenAI News",
            description="OpenAI news and announcements feed.",
            category="ai",
            target="https://openai.com/news/rss.xml",
            interval=1800.0,
            tags=("ai", "news"),
        ),
        WatchTemplate(
            id="rss-arxiv-cs-ai",
            label="arXiv cs.AI",
            description="New arXiv preprints in Artificial Intelligence.",
            category="research",
            target="https://export.arxiv.org/rss/cs.AI",
            interval=3600.0,
            tags=("research", "papers", "ai"),
        ),
        WatchTemplate(
            id="rss-techcrunch",
            label="TechCrunch",
            description="Technology and startup news from TechCrunch.",
            category="tech",
            target="https://techcrunch.com/feed/",
            interval=1800.0,
            tags=("tech", "startups"),
        ),
        WatchTemplate(
            id="rss-smashing-magazine",
            label="Smashing Magazine",
            description="Web design and front-end development articles.",
            category="design",
            target="https://www.smashingmagazine.com/feed/",
            interval=3600.0,
            tags=("design", "web", "frontend"),
        ),
        WatchTemplate(
            id="rss-dezeen",
            label="Dezeen",
            description="Architecture and design magazine feed.",
            category="design",
            target="https://www.dezeen.com/feed/",
            interval=3600.0,
            tags=("design", "architecture"),
        ),
        WatchTemplate(
            id="rss-designboom",
            label="designboom",
            description="Industrial design, art and architecture feed.",
            category="design",
            target="https://www.designboom.com/feed/",
            interval=3600.0,
            tags=("design", "art"),
        ),
        WatchTemplate(
            id="rss-home-assistant",
            label="Home Assistant Blog",
            description="Home Assistant releases and automation articles.",
            category="automation",
            target="https://www.home-assistant.io/atom.xml",
            interval=3600.0,
            tags=("automation", "smart-home"),
        ),
        WatchTemplate(
            id="rss-highsnobiety",
            label="Highsnobiety",
            description="Fashion, style and contemporary culture feed.",
            category="fashion",
            target="https://www.highsnobiety.com/feed/",
            interval=3600.0,
            tags=("fashion", "culture"),
        ),
        WatchTemplate(
            id="rss-hypebeast",
            label="Hypebeast",
            description="Streetwear, fashion and sneaker news feed.",
            category="fashion",
            target="https://hypebeast.com/feed",
            interval=3600.0,
            tags=("fashion", "streetwear"),
        ),
        WatchTemplate(
            id="rss-gq",
            label="GQ",
            description="Style, grooming and culture stories from GQ.",
            category="fashion",
            target="https://www.gq.com/feed/rss",
            interval=3600.0,
            tags=("fashion", "style"),
        ),
        WatchTemplate(
            id="rss-elle",
            label="Elle",
            description="Fashion, beauty and culture feed from Elle.",
            category="fashion",
            target="https://www.elle.com/rss/all.xml/",
            interval=3600.0,
            tags=("fashion", "style"),
        ),
    )

    async def poll(
        self,
        *,
        target: str,
        params: dict[str, Any],
        state: dict[str, Any],
    ) -> WatchObservation:
        body = await _fetch_text(target)
        try:
            root = ET.fromstring(body)
        except ET.ParseError as exc:
            raise RuntimeError(f"invalid RSS/Atom XML: {exc}") from exc
        items = root.findall(".//item") or root.findall(f".//{_ATOM_NS}entry")
        ids: list[str] = []
        titles: dict[str, str] = {}
        for item in items:
            guid_el = item.find("guid")
            if guid_el is None:
                guid_el = item.find(f"{_ATOM_NS}id")
            title_el = item.find("title")
            if title_el is None:
                title_el = item.find(f"{_ATOM_NS}title")
            item_id = (guid_el.text or "").strip() if guid_el is not None else ""
            title = (title_el.text or "").strip() if title_el is not None else ""
            if not item_id and title:
                item_id = title
            if item_id:
                ids.append(item_id)
                titles[item_id] = title
        previous = [str(x) for x in state.get("seen_ids") or []]
        fingerprint = str(state.get("fingerprint") or "")
        fresh = [item_id for item_id in ids if item_id not in previous]
        summary = ""
        if previous and fresh:
            listed = [titles.get(item_id, item_id) for item_id in fresh[:3]]
            summary = f"{len(fresh)} new item(s): " + "; ".join(listed)
            fingerprint = hashlib.sha256(",".join(fresh).encode("utf-8")).hexdigest()
        elif not fingerprint:
            fingerprint = hashlib.sha256(",".join(ids[:20]).encode("utf-8")).hexdigest()
        return WatchObservation(
            fingerprint=fingerprint,
            summary=summary,
            state={"seen_ids": ids[:20]},
        )


_BUILTIN_PROVIDERS: tuple[WatchProvider, ...] = (UrlDiffProvider(), RssProvider())


def ensure_builtin_watch_providers() -> None:
    """Register the builtin providers (idempotent; ownership ``builtin``)."""
    registry = get_watch_provider_registry()
    for provider in _BUILTIN_PROVIDERS:
        existing = registry.get(provider.kind)
        if existing is not provider:
            registry.register(provider, source="builtin", builtin=True)

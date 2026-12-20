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

"""Tool discovery, visibility and activation for the model-facing tool surface.

Architecture
============

The model sees a small **default surface** plus whatever has been activated
for the session:

- ``BASE_TOOLS`` -- every tool shipped by the eight built-in plugin groups
  (file I/O, shell, web search, ``manage``, Plugin API, memory).  Always
  visible.
- Everything else -- optional ``ea-tool-*`` plugins, connectors, the skill
  activation tool, and connected MCP servers -- stays registered but hidden.
  The model searches the installed inventory with ``manage(action="discover")``
  and exposes the chosen tool or plugin for the session with
  ``manage(action="activate")``.

The BM25 index powers keyword search.  Visibility state lives here because
this class is the single owner of the model-facing payload; registration is
never model activation.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Iterable

from encre.tools.registry import tool_to_anthropic_format, tool_to_openai_format

if TYPE_CHECKING:
    from encre.tools.registry import ToolRegistry



from encre.tools.discovery_catalog import (  # noqa: F401  (re-exported API)
    BASE_TOOLS,
    _TOOL_HINTS,
)


# -- Search index --------------------------------------------------------------

_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]*")


def _bm25_tokenize(text: str) -> list[str]:
    """Split text into lowercase alphanumeric tokens for BM25 indexing."""
    return [t.lower() for t in _TOKEN_RE.findall(text)]


@dataclass
class _IndexEntry:
    """Internal index entry for one tool in the BM25 search index."""

    name: str
    category: str
    description: str
    triggers: list[str]
    tokens: Counter[str]
    length: int


def _bm25_scores(query_tokens: list[str], docs: list[frozenset[str]]) -> list[float]:
    """Score free-form documents against a tokenized query with BM25."""
    if not query_tokens or not docs:
        return [0.0] * len(docs)
    n = len(docs)
    df: Counter[str] = Counter()
    for doc in docs:
        for term in doc:
            df[term] += 1
    avgdl = sum(len(doc) for doc in docs) / max(n, 1)
    k1, b = 1.2, 0.75
    scores: list[float] = []
    for doc in docs:
        length = max(len(doc), 1)
        norm = (1.0 - b) + b * (length / max(avgdl, 1.0))
        score = 0.0
        for term in query_tokens:
            if term not in doc:
                continue
            df_t = df.get(term, 0)
            idf = math.log(1.0 + (n - df_t + 0.5) / (df_t + 0.5))
            score += idf * ((k1 + 1.0) / (1.0 + k1 * norm))
        scores.append(score)
    return scores


class ToolDiscovery:
    """Model-facing tool surface: search, per-session visibility, activation.

    ``BASE_TOOLS`` is always visible.  Optional plugins, connectors, skills and
    MCP tools stay hidden until the session activates them through ``manage``.
    Visibility is enforced by both the payload builder and the tool execution
    gate; a hidden tool cannot be invoked by guessing its name.  Visible tools
    keep their normal permission path.
    """

    def __init__(self, registry: ToolRegistry) -> None:
        """Initialize the discovery index backed by a ToolRegistry.

        Args:
            registry: The global tool registry to index.
        """
        self.registry = registry
        self._entries: list[_IndexEntry] = []
        self._avgdl: float = 1.0
        self._df: Counter[str] = Counter()
        self._signature: int = -1  # changes when registry changes; triggers rebuild
        self._payload_cache: dict[tuple[int, str, str, int], list[dict[str, Any]]] = {}
        #: session_id -> tool names unlocked on top of ``BASE_TOOLS``.
        self._session_tools: dict[str, set[str]] = {}
        #: Host-injected tools, visible in every session.
        #
        #: An embedder that hands :class:`~encre.sdk.EncreSDK` an explicit
        #: ``tools=[...]`` list has already decided what the model may call;
        #: hiding those behind ``manage(activate)`` made them unreachable
        #: ("Tool 'x' is not active in this session") even though the host
        #: registered them on purpose.  Optional plugins, connectors, skills
        #: and MCP tools are NOT pinned -- they keep the discover-then-activate
        #: flow that bounds the model-facing context.
        self._pinned: set[str] = set()

    # -- Index lifecycle -------------------------------------------------------

    def _registry_signature(self) -> int:
        """Compute a hash of the current registry contents for cache invalidation."""
        tools = self.registry.list_tools()
        return hash(tuple(sorted(tools.keys())))

    def _ensure_built(self) -> None:
        """Rebuild the search index if the registry has changed."""
        sig = self._registry_signature()
        if sig == self._signature and self._entries:
            return
        self._build()
        self._signature = sig
        self._payload_cache.clear()

    def _build(self) -> None:
        """Build the BM25 index from all tools in the registry."""
        entries: list[_IndexEntry] = []
        df: Counter[str] = Counter()
        for name, tool in self.registry.list_tools().items():
            hint = _TOOL_HINTS.get(name, {})
            tool_category = getattr(tool, "category", "general") or "general"
            # Centralised hints take precedence over the class default so we don't
            # have to annotate every tool file; an explicit non-default class value
            # still wins.
            category = hint.get("category") if tool_category == "general" else tool_category
            if not category:
                category = "general"
            triggers = list(getattr(tool, "triggers", []) or []) + list(hint.get("triggers", []))
            desc = (getattr(tool, "description", "") or "").strip()
            corpus = " ".join([name, name.replace("_", " "), category, desc, " ".join(triggers)])
            toks = _bm25_tokenize(corpus)
            tok_counter = Counter(toks)
            entries.append(
                _IndexEntry(
                    name=name,
                    category=category,
                    description=desc,
                    triggers=triggers,
                    tokens=tok_counter,
                    length=max(len(toks), 1),
                )
            )
            for term in tok_counter:
                df[term] += 1
        self._entries = entries
        self._df = df
        if entries:
            self._avgdl = sum(e.length for e in entries) / len(entries)

    # -- BM25 scoring ----------------------------------------------------------

    def _score(
        self, query_tokens: list[str], entry: _IndexEntry, k1: float = 1.5, b: float = 0.75
    ) -> float:
        """Compute BM25 relevance score for an entry against query tokens.

        Args:
            query_tokens: Tokenized query terms.
            entry: The index entry to score.
            k1: BM25 k1 parameter (term saturation).
            b: BM25 b parameter (length normalization).

        Returns:
            A float relevance score (higher = more relevant).
        """
        if not query_tokens or not self._entries:
            return 0.0
        n = len(self._entries)
        score = 0.0
        for term in query_tokens:
            tf = entry.tokens.get(term, 0)
            if tf == 0:
                continue
            df_t = self._df.get(term, 0)
            idf = math.log(1.0 + (n - df_t + 0.5) / (df_t + 0.5))
            norm = (1.0 - b) + b * (entry.length / max(self._avgdl, 1.0))
            score += idf * ((tf * (k1 + 1.0)) / (tf + k1 * norm))
        return score

    # -- Public search API -----------------------------------------------------

    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        category: str | None = None,
        exclude: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Search indexed tools by BM25 relevance to a natural-language query.

        Args:
            query: Natural-language description of the desired capability.
            top_k: Maximum results to return (default 5).
            category: Optional category filter.
            exclude: Optional set of tool names to exclude.

        Returns:
            A list of discovery cards, each with name, category, description,
            parameters, and score.
        """
        self._ensure_built()
        qtokens = _bm25_tokenize(query)
        if not qtokens:
            return []
        exclude = set(exclude or set())
        # Search spans every registered tool, hidden or visible: discovery is
        # how the model finds what it cannot see yet.
        scored: list[tuple[float, _IndexEntry]] = []
        for entry in self._entries:
            if entry.name in exclude:
                continue
            if category and entry.category != category:
                continue
            s = self._score(qtokens, entry)
            if s > 0:
                scored.append((s, entry))
        scored.sort(key=lambda x: x[0], reverse=True)
        results: list[dict[str, Any]] = []
        for score, entry in scored[:top_k]:
            tool = self.registry.get(entry.name)
            if tool is None:
                continue
            card = {
                "name": entry.name,
                "category": entry.category,
                "description": entry.description,
                "parameters": getattr(tool, "input_schema", {}),
                "score": round(score, 3),
            }
            results.append(card)
        return results

    def list_by_category(self) -> dict[str, list[str]]:
        """List all indexed tools grouped by category."""
        self._ensure_built()
        out: dict[str, list[str]] = {}
        for entry in self._entries:
            out.setdefault(entry.category, []).append(entry.name)
        for cat in out:
            out[cat].sort()
        return out

    def get_active_tool_names(self, session_id: str) -> list[str]:
        """Tool names the model may see this turn.

        The default surface (``BASE_TOOLS``) plus every tool this session has
        activated through ``manage`` or per-turn plugin pre-activation.

        Args:
            session_id: Session whose activation state applies.
        """
        self._ensure_built()
        known = set(self.registry.list_tools())
        visible = set(BASE_TOOLS) | self._pinned | self._session_tools.get(session_id, set())
        return sorted(visible & known)

    # -- Host-pinned tools -----------------------------------------------------

    def pin_tools(self, names: Iterable[str]) -> list[str]:
        """Make host-injected tools visible in every session.

        Used by the SDK for the tools an embedder passes explicitly: they are
        part of the deployment's intended surface, not an optional capability
        the model has to discover.  Unknown names are ignored.

        Args:
            names: Tool names to pin.

        Returns:
            The names that were newly pinned, sorted.
        """
        self._ensure_built()
        known = self.registry.list_tools()
        added = sorted(
            name
            for name in dict.fromkeys(names)
            if name in known and name not in BASE_TOOLS and name not in self._pinned
        )
        if added:
            self._pinned.update(added)
            self._payload_cache.clear()
        return added

    # -- Per-session activation ------------------------------------------------

    def activate_tools(self, session_id: str, names: Iterable[str]) -> list[str]:
        """Make registered tools visible to one session.

        Visibility only: nothing is registered or executed.  Names outside
        ``BASE_TOOLS`` that exist in the registry are added; unknown and
        already-visible names are ignored.

        Args:
            session_id: Session to unlock the tools for.
            names: Tool names to expose.

        Returns:
            The names that were newly unlocked, sorted.
        """
        self._ensure_built()
        known = self.registry.list_tools()
        extra = self._session_tools.setdefault(session_id, set())
        added = sorted(
            name
            for name in dict.fromkeys(names)
            if name in known
            and name not in BASE_TOOLS
            and name not in self._pinned
            and name not in extra
        )
        if added:
            extra.update(added)
            self._payload_cache.clear()
        return added

    def reset_session(self, session_id: str) -> None:
        """Drop a session's activation state (session reset / rollback)."""
        if self._session_tools.pop(session_id, None) is not None:
            self._payload_cache.clear()

    def is_tool_visible(self, session_id: str, name: str) -> bool:
        """Return whether *name* is exposed to *session_id*.

        Execution uses this predicate, not merely registry membership, so a
        hidden tool cannot be invoked by guessing its name.
        """
        if name in BASE_TOOLS or name in self._pinned:
            return name in self.registry.list_tools()
        return (
            name in self._session_tools.get(session_id, set())
            and name in self.registry.list_tools()
        )

    def inherit_activation(self, source_session_id: str, target_session_id: str) -> list[str]:
        """Copy one session's activated optional tools to a child session.

        Sub-agents receive the parent's discovered capabilities without
        sharing mutable visibility state.  Returns newly visible names.
        """
        inherited = set(self._session_tools.get(source_session_id, set()))
        if not inherited:
            return []
        return self.activate_tools(target_session_id, inherited)

    def search_plugins(self, query: str, *, top_k: int = 5) -> list[dict[str, Any]]:
        """Search installed plugins (activated or dormant) by manifest text.

        Args:
            query: Natural-language description of the capability.
            top_k: Maximum results.

        Returns:
            Cards with name, display_name, description, tools, ``installed``
            (always ``True`` -- every listed plugin is already installed),
            active and score.  Nothing here installs anything; a dormant
            plugin only needs activation to expose its tools.
        """
        try:
            from encre.pluginapi.plugin_manage import get_shared_plugin_registry

            registry = get_shared_plugin_registry()
        except Exception:
            return []
        if registry is None:
            return []
        qtokens = _bm25_tokenize(query)
        if not qtokens:
            return []
        manifests = registry.list_all()
        active = set(registry.list_activated())
        docs: list[frozenset[str]] = []
        for manifest in manifests:
            tools = [str(t) for t in (getattr(manifest, "provides_tools", None) or [])]
            corpus = " ".join(
                (
                    manifest.name,
                    manifest.name.replace("-", " "),
                    str(getattr(manifest, "display_name", "") or ""),
                    str(getattr(manifest, "description", "") or ""),
                    " ".join(str(t) for t in (getattr(manifest, "tags", None) or [])),
                    " ".join(tools),
                )
            )
            docs.append(frozenset(_bm25_tokenize(corpus)))
        scores = _bm25_scores(qtokens, docs)
        ranked = sorted(
            (
                (score, manifest)
                for score, manifest in zip(scores, manifests, strict=True)
                if score > 0
            ),
            key=lambda item: item[0],
            reverse=True,
        )[:top_k]
        return [
            {
                "name": manifest.name,
                "display_name": str(getattr(manifest, "display_name", "") or ""),
                "description": str(getattr(manifest, "description", "") or ""),
                "tools": [str(t) for t in (getattr(manifest, "provides_tools", None) or [])],
                "installed": True,
                "active": manifest.name in active,
                "score": round(score, 3),
            }
            for score, manifest in ranked
        ]

    def get_active_tools_payload(
        self,
        session_id: str,
        fmt: str = "openai",
        profile: Any = None,
    ) -> list[dict[str, Any]]:
        """Materialize the visible tool list as backend-format dicts.

        ``profile`` (a resolved :class:`~encre.backends.model_profiles.ModelProfile`)
        can further restrict visibility for weak models.  Filtering never
        affects execution: a tool simply is not offered to this model.
        """
        self._ensure_built()
        profile_key = profile.cache_key if profile is not None else None
        visible_key = hash(frozenset(self._session_tools.get(session_id, set())))
        cache_key = (self._signature, session_id, fmt, profile_key, visible_key)
        cached = self._payload_cache.get(cache_key)
        if cached is not None:
            return cached

        names = self.get_active_tool_names(session_id)
        if profile is not None:
            names = profile.filter_tool_names(names)
        out: list[dict[str, Any]] = []
        for name in names:
            tool = self.registry.get(name)
            if tool is None:
                continue
            if fmt == "anthropic":
                out.append(tool_to_anthropic_format(tool))
            else:
                out.append(tool_to_openai_format(tool))
        self._payload_cache[cache_key] = out
        return out


__all__ = ["BASE_TOOLS", "ToolDiscovery"]

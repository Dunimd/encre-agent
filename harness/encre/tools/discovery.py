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

__doc__ = """Tool discovery, default tool surface and callability for the model.

Architecture
============

Two distinct layers, never conflated:

* **Callable surface (execution).**  Every registered tool is active and
  callable.  Plugin loading and activation decide what exists in the
  registry; a disabled or deactivated plugin contributes no tools, while every
  enabled/activated plugin's tools stay callable from the moment they are
  registered.  ``is_tool_callable(name)`` is the execution gate and checks
  registry membership only.
* **Default payload (model-facing).**  The request's ``tools`` payload carries
  only the host built-in tools (:data:`BASE_TOOLS`) in bare form -- name plus
  argument structure, no usage prose.  Everything else (plugin tools, MCP
  tools, bundled tools such as ``agent``/``skill``) is explored on demand via
  ``manage(action="discover")``, which searches the BM25 index over the whole
  registered inventory.  Discovery is read-only lookup: it never installs,
  enables or activates anything.

Weak-model profiles narrow the default payload names only; they never change
what is callable.
"""

import math
import re
from collections import Counter, OrderedDict
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from encre.tools.base import strip_schema_text
from encre.tools.registry import tool_to_anthropic_format, tool_to_openai_format

if TYPE_CHECKING:
    from encre.tools.registry import ToolRegistry


from encre.tools.discovery_catalog import (  # noqa: F401  (re-exported API)
    BASE_TOOLS,
    CONTROL_TOOLS,
    _TOOL_HINTS,
)


# -- Search index --------------------------------------------------------------

_TOKEN_RE = re.compile(r"[A-Za-z0-9]+|[\u4e00-\u9fff]+")
_CAMEL_WORD_RE = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")
_PHRASE_SPLIT_RE = re.compile(r"[^a-z0-9\u4e00-\u9fff]+")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?;])\s+|\n+")

# Descriptions often tell the model what a tool is *not* for, for example
# "Do NOT use this for GitHub issues -- use the github tool instead".  Those
# negated clauses must never become positive search signals for the tool that
# disclaims them.
_NEGATIVE_CLAUSE_RE = re.compile(
    r"\b(?:do\s+not\s+use|don't\s+use|never\s+use|not\s+(?:intended\s+)?for|"
    r"avoid\s+(?:using\s+)?(?:it\s+|this\s+)?for)\b",
    re.IGNORECASE,
)
_FILLER_CLAUSES = frozenset({"and", "or", "but", "also", "then"})

_STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "this",
        "to",
        "use",
        "using",
        "with",
    }
)

_NAME_TOKEN_BOOST = 5.0
_TRIGGER_TOKEN_BOOST = 1.5
_EXACT_NAME_BOOST = 20.0
_SEARCH_CACHE_LIMIT = 64


def _positive_text(text: str) -> str:
    """Strip negated usage clauses from a tool description for indexing.

    A sentence is truncated at its first negated clause ("do not use ...",
    "not for ...", "avoid it for ..."), keeping any positive lead-in intact.
    This prevents a tool that explicitly disclaims a capability from being
    returned as a match for that capability.
    """
    clean = " ".join(str(text or "").split())
    if not clean:
        return ""
    kept: list[str] = []
    for sentence in _SENTENCE_SPLIT_RE.split(clean):
        match = _NEGATIVE_CLAUSE_RE.search(sentence)
        if match is not None:
            sentence = sentence[: match.start()]
        sentence = sentence.strip(" \t-–—,:;.")
        if sentence and sentence.lower() not in _FILLER_CLAUSES:
            kept.append(sentence)
    return " ".join(kept)


def _phrase_key(text: str) -> str:
    """Normalize a tool name or query into a separator-insensitive key."""
    return " ".join(_PHRASE_SPLIT_RE.split(str(text or "").lower())).strip()


def _normalise_ascii_token(token: str) -> str:
    """Fold common English plural suffixes for lexical matching."""
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 4 and token.endswith(("sses", "ches", "shes", "xes", "zes")):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _bm25_tokenize(text: str) -> list[str]:
    """Tokenize identifiers and mixed English/CJK text for BM25 search.

    ``snake_case`` and ``kebab-case`` identifiers split on separators; camelCase
    identifiers keep their lowercase surface form and also contribute their
    component words.  Stop words are dropped, English plurals are folded, and
    CJK runs contribute overlapping bigrams (or the single character) so short
    Chinese queries match longer phrases.
    """
    if not text:
        return []
    tokens: list[str] = []
    for raw in _TOKEN_RE.findall(str(text)):
        if not raw.isascii():
            if len(raw) == 1:
                tokens.append(raw)
            else:
                tokens.extend(raw[index : index + 2] for index in range(len(raw) - 1))
            continue
        lower = raw.lower()
        if lower not in _STOP_WORDS:
            tokens.append(_normalise_ascii_token(lower))
        parts = _CAMEL_WORD_RE.findall(raw)
        if len(parts) > 1:
            for part in parts:
                part_lower = part.lower()
                if part_lower != lower and part_lower not in _STOP_WORDS:
                    tokens.append(_normalise_ascii_token(part_lower))
    return tokens


@dataclass
class _IndexEntry:
    """Internal index entry for one tool in the BM25 search index."""

    name: str
    name_key: str
    category: str
    description: str
    triggers: list[str]
    tokens: Counter[str]
    length: int
    name_tokens: frozenset[str]
    trigger_tokens: frozenset[str]


def _bm25_stats(docs: list[frozenset[str]]) -> tuple[Counter[str], float]:
    """Return document frequencies and average length for a corpus."""
    n = len(docs)
    df: Counter[str] = Counter()
    for doc in docs:
        for term in doc:
            df[term] += 1
    avgdl = sum(len(doc) for doc in docs) / max(n, 1)
    return df, avgdl


def _bm25_scores(
    query_tokens: list[str],
    docs: list[frozenset[str]],
    *,
    df: Counter[str] | None = None,
    avgdl: float | None = None,
) -> list[float]:
    """Score free-form documents against a tokenized query with BM25."""
    if not query_tokens or not docs:
        return [0.0] * len(docs)
    n = len(docs)
    if df is None or avgdl is None:
        df, avgdl = _bm25_stats(docs)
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
            score += idf * (k1 + 1.0) / (1.0 + k1 * norm)
        scores.append(score)
    return scores


def _bare_spec(spec: dict[str, Any]) -> dict[str, Any]:
    """Reduce a backend-format tool spec to name + bare argument structure.

    The default payload tells the model only *which* built-in tools exist.
    The long usage description is replaced by the tool name itself and every
    schema text key (``description``, ``title``, ``examples``) is stripped;
    the structural keywords needed to form a valid call (``type``,
    ``properties``, ``required``, ``enum``, ``items``, ...) are kept.
    """
    if "function" in spec:
        fn = dict(spec["function"])
        name = str(fn.get("name") or "")
        fn["description"] = name
        params = fn.get("parameters") or {"type": "object", "properties": {}}
        fn["parameters"] = strip_schema_text(params)
        return {"type": spec.get("type", "function"), "function": fn}
    name = str(spec.get("name") or "")
    schema = spec.get("input_schema") or {"type": "object", "properties": {}}
    out = dict(spec)
    out["description"] = name
    out["input_schema"] = strip_schema_text(schema)
    return out


class ToolDiscovery:
    """Default model-facing tool payload plus search over the live inventory.

    Every tool present in the registry is callable.  The default payload sent
    with a request lists only the host built-in tools (:data:`BASE_TOOLS`) as
    bare definitions (name + argument structure, no description text); all
    other registered tools are found through ``manage(action="discover")``,
    which searches this class's BM25 index.  Plugin enable/disable and
    lifecycle activation own callability; discovery only indexes, searches,
    and materializes the payload (with weak-model profile filtering applied
    at payload-build time only).
    """

    def __init__(self, registry: ToolRegistry) -> None:
        """Initialize the discovery index backed by a ToolRegistry.

        Args:
            registry: The global tool registry to index.
        """
        self.registry = registry
        self._entries: list[_IndexEntry] = []
        self._by_name: dict[str, _IndexEntry] = {}
        self._avgdl: float = 1.0
        self._df: Counter[str] = Counter()
        self._signature: int = -1  # changes when registry changes; triggers rebuild
        self._exposed: set[str] = set()
        self._payload_cache: dict[
            tuple[int, str, str | int | None, tuple[str, ...]],
            list[dict[str, Any]],
        ] = {}
        self._search_cache: OrderedDict[tuple[Any, ...], list[tuple[str, float]]] = OrderedDict()
        self._plugin_cache: tuple[tuple[int, ...], list[Any], list[frozenset[str]], Counter[str], float] | None = None

    # -- Index lifecycle -------------------------------------------------------

    def _registry_signature(self) -> int:
        """Return a cheap change token for the current registry contents."""
        revision = getattr(self.registry, "revision", None)
        if isinstance(revision, int):
            return revision
        tools = self.registry.list_tools()
        return hash(tuple(sorted(tools.keys())))

    def _ensure_built(self) -> None:
        """Rebuild the search index if the registry has changed."""
        sig = self._registry_signature()
        if sig == self._signature:
            return
        self._build()
        self._signature = sig
        self._payload_cache.clear()
        self._search_cache.clear()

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
            positive_desc = _positive_text(desc)
            name_tokens = frozenset(_bm25_tokenize(name))
            trigger_tokens = frozenset(_bm25_tokenize(" ".join(triggers)))
            corpus = " ".join([name, category, positive_desc, " ".join(triggers)])
            toks = _bm25_tokenize(corpus)
            tok_counter = Counter(toks)
            entries.append(
                _IndexEntry(
                    name=name,
                    name_key=_phrase_key(name),
                    category=category,
                    description=desc,
                    triggers=triggers,
                    tokens=tok_counter,
                    length=max(len(toks), 1),
                    name_tokens=name_tokens,
                    trigger_tokens=trigger_tokens,
                )
            )
            for term in tok_counter:
                df[term] += 1
        self._entries = entries
        self._by_name = {entry.name: entry for entry in entries}
        self._df = df
        self._avgdl = sum(e.length for e in entries) / len(entries) if entries else 1.0

    # -- BM25 scoring ----------------------------------------------------------

    def _score(
        self,
        query_tokens: list[str],
        entry: _IndexEntry,
        k1: float = 1.5,
        b: float = 0.75,
        *,
        query_key: str = "",
    ) -> float:
        """Compute BM25 relevance score for an entry against query tokens.

        Name, trigger and exact-name signals are added on top of the BM25
        description score so a capability's own identifier always outranks a
        passing mention in another tool's prose.

        Args:
            query_tokens: Tokenized query terms.
            entry: The index entry to score.
            k1: BM25 k1 parameter (term saturation).
            b: BM25 b parameter (length normalization).
            query_key: Normalized query phrase for exact-name matching.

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
        query_terms = set(query_tokens)
        score += _NAME_TOKEN_BOOST * len(query_terms & entry.name_tokens)
        score += _TRIGGER_TOKEN_BOOST * len(query_terms & entry.trigger_tokens)
        if query_key == entry.name_key:
            score += _EXACT_NAME_BOOST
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
        exclude_set = frozenset(exclude or ())
        cache_key = (str(query or "").strip().lower(), top_k, category, exclude_set)
        cached = self._search_cache.get(cache_key)
        if cached is not None:
            self._search_cache.move_to_end(cache_key)
            ranked = cached
        else:
            query_key = _phrase_key(query)
            scored: list[tuple[float, _IndexEntry]] = []
            for entry in self._entries:
                if entry.name in exclude_set:
                    continue
                if category and entry.category != category:
                    continue
                s = self._score(qtokens, entry, query_key=query_key)
                if s > 0:
                    scored.append((s, entry))
            scored.sort(key=lambda item: item[0], reverse=True)
            ranked = [(entry.name, score) for score, entry in scored[:top_k]]
            self._search_cache[cache_key] = ranked
            if len(self._search_cache) > _SEARCH_CACHE_LIMIT:
                self._search_cache.popitem(last=False)
        results: list[dict[str, Any]] = []
        for name, score in ranked:
            tool = self.registry.get(name)
            if tool is None:
                continue
            entry = self._by_name.get(name)
            if entry is None:
                continue
            results.append(
                {
                    "name": entry.name,
                    "category": entry.category,
                    "description": entry.description,
                    "parameters": getattr(tool, "input_schema", {}),
                    "score": round(score, 3),
                }
            )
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

    def get_default_tool_names(self) -> list[str]:
        """Return the host built-in tool names carried by the default payload.

        :data:`BASE_TOOLS` plus the harness loop-control tools
        (:data:`CONTROL_TOOLS`), restricted to what is actually registered.
        Plugin / MCP / bundled tools stay callable but are not listed here --
        they are explored through ``manage(action="discover")``.
        """
        self._ensure_built()
        return sorted(
            name
            for name in self.registry.list_tools()
            if name in BASE_TOOLS or name in CONTROL_TOOLS
        )

    def is_default_tool(self, name: str) -> bool:
        """Return whether *name* is part of the default model-facing payload."""
        if name not in BASE_TOOLS and name not in CONTROL_TOOLS:
            return False
        return name in self.registry.list_tools()

    def is_tool_callable(self, name: str) -> bool:
        """Return whether *name* exists in the live tool registry.

        Execution uses this predicate so a name that is not currently
        registered (for example a tool from a disabled plugin) cannot be
        invoked.  Registration is callability; the default payload is only
        what the model is told about up front.
        """
        return name in self.registry.list_tools()

    def search_plugins(self, query: str, *, top_k: int = 5) -> list[dict[str, Any]]:
        """Search installed plugins (activated or dormant) by manifest text.

        Args:
            query: Natural-language description of the capability.
            top_k: Maximum results.

        Returns:
            Cards with name, display_name, description, tools, ``installed``
            (always ``True`` -- every listed plugin is already installed),
            enabled, active and score.  Nothing here installs anything; a
            disabled plugin contributes no tools, and an inactive enabled plugin
            (e.g. one whose activation was deferred) appears with
            ``active: False`` until started with ``manage(action="plugin_activate")``.
        """
        try:
            from encre.plugins.registry import get_shared_plugin_registry

            registry = get_shared_plugin_registry()
        except Exception:
            return []
        if registry is None:
            return []
        qtokens = _bm25_tokenize(query)
        if not qtokens:
            return []
        manifests = registry.list_all()
        signature = (id(registry), *(id(manifest) for manifest in manifests))
        if self._plugin_cache is not None and self._plugin_cache[0] == signature:
            _, cached_manifests, docs, df, avgdl = self._plugin_cache
            manifests = cached_manifests
        else:
            docs = []
            for manifest in manifests:
                tools = [str(t) for t in (getattr(manifest, "provides_tools", None) or [])]
                corpus = " ".join(
                    (
                        manifest.name,
                        manifest.name.replace("-", " "),
                        str(getattr(manifest, "display_name", "") or ""),
                        _positive_text(str(getattr(manifest, "description", "") or "")),
                        " ".join(str(t) for t in (getattr(manifest, "tags", None) or [])),
                        " ".join(tools),
                    )
                )
                docs.append(frozenset(_bm25_tokenize(corpus)))
            df, avgdl = _bm25_stats(docs)
            self._plugin_cache = (signature, manifests, docs, df, avgdl)
        active = set(registry.list_activated())
        scores = _bm25_scores(qtokens, docs, df=df, avgdl=avgdl)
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
                "enabled": not bool(registry.is_plugin_disabled(manifest.name)),
                "active": manifest.name in active,
                "score": round(score, 3),
            }
            for score, manifest in ranked
        ]

    def expose_tool(self, name: str) -> bool:
        """Expose a discovered registered tool in subsequent model payloads.

        The default payload stays restricted to :data:`BASE_TOOLS`; a tool
        returned by ``manage(action="discover")`` is added only after the
        model has asked for it, with its real description and full schema, so
        the next request can actually call it.  Exposure is lookup-only and
        never registers or activates anything.
        """
        self._ensure_built()
        key = str(name or "").strip()
        if not key or key not in self.registry.list_tools():
            return False
        if key not in self._exposed:
            self._exposed.add(key)
            self._payload_cache.clear()
        return True

    def get_default_tools_payload(
        self,
        fmt: str = "openai",
        profile: Any = None,
    ) -> list[dict[str, Any]]:
        """Materialize the default model-facing tool payload as backend dicts.

        Built-in default tools are reduced to name + bare argument structure
        (usage is explored via ``manage(action="discover")`` and guide skills).
        Tools explicitly returned by discover are appended with their full
        description and schema so the model can call them on the next step.
        ``profile`` (a resolved
        :class:`~encre.backends.model_profiles.ModelProfile`) can further
        restrict the default names for weak models; it never affects
        callability or discovered tools.
        """
        self._ensure_built()
        profile_key = profile.cache_key if profile is not None else None
        exposed = tuple(sorted(self._exposed))
        cache_key = (self._signature, fmt, profile_key, exposed)
        cached = self._payload_cache.get(cache_key)
        if cached is not None:
            return cached

        default_names = self.get_default_tool_names()
        if profile is not None:
            default_names = profile.filter_tool_names(default_names)
        default_set = set(default_names)
        names = list(default_names)
        for name in exposed:
            if name not in default_set and self.registry.get(name) is not None:
                names.append(name)
        out: list[dict[str, Any]] = []
        for name in names:
            tool = self.registry.get(name)
            if tool is None:
                continue
            if fmt == "anthropic":
                spec = tool_to_anthropic_format(tool)
            else:
                spec = tool_to_openai_format(tool)
            out.append(_bare_spec(spec) if name in default_set else spec)
        self._payload_cache[cache_key] = out
        return out


__all__ = ["BASE_TOOLS", "CONTROL_TOOLS", "ToolDiscovery"]

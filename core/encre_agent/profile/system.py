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

__doc__ = """Durable, privacy-aware user profile storage and inference merging.

:class:`EncreProfileSystem` loads and saves a :class:`UserProfile` as
encrypted markdown carrying a YAML frontmatter, and exposes helpers to update
single fields (with decaying confidence), merge LLM-inferred traits, and build
prompt context that reaches the model *without* being shown to the user.
"""

import contextlib
import dataclasses
import json
import re
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from encre.logging_config import get_logger
from encre.storage.io import read_text as _store_read_text
from encre.storage.io import write_text as _store_write_text
from encre.storage.keys import join_storage_path

# Register the product profile backing module as an optional host extension
# for the plugin SDK; the product layer depends on the base contract only.
from encre.contracts.host_extensions import register_host_sources as _register_host_sources

_register_host_sources("profile", ("encre_agent.profile.system",))

logger = get_logger("encre.profile.system")

PROFILE_FILENAME = "_profile.md"


@dataclass
class UserProfile:
    """Every persisted per-user trait together with its confidence scores.

    Attributes:
        schema_version: Format version of the on-disk representation.
        last_updated: Unix timestamp of the most recent profile write.
        update_count: Total number of field updates, used to size confidence
            decay.
        name, language_preference, timezone, expertise_level, domain: Identity
            and high-level context traits.
        formality, detail_preference, tone, response_style: Communication
            preferences.
        preferred_languages, preferred_frameworks, skill_levels, os, editor:
            Tooling and environment traits.
        testing_preference, learning_style, typical_session_length,
        common_goals, error_tolerance: Working-style traits.
        confidence: Per-field-name confidence in ``[0.0, 1.0]``; absent fields
            have no recorded confidence.
    """

    schema_version: int = 1
    last_updated: float = 0.0
    update_count: int = 0

    name: str = ""
    language_preference: str = ""
    timezone: str = ""
    expertise_level: str = ""
    domain: str = ""

    formality: str = ""
    detail_preference: str = ""
    tone: str = ""
    response_style: str = ""

    preferred_languages: list[str] = field(default_factory=list)
    preferred_frameworks: list[str] = field(default_factory=list)
    skill_levels: dict[str, str] = field(default_factory=dict)
    os: str = ""
    editor: str = ""

    testing_preference: str = ""
    learning_style: str = ""
    typical_session_length: str = ""
    common_goals: list[str] = field(default_factory=list)
    error_tolerance: str = ""

    confidence: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialise the profile into a plain dictionary for persistence.

        Returns:
            A copy of every field keyed by its dataclass attribute name.
        """
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> UserProfile:
        """Reconstruct a profile from a dictionary, dropping unknown fields.

        This makes the loader tolerant of documents written by any other build,
        since fields added later are simply ignored instead of raising.

        Args:
            d: Mapping of attribute names to values.

        Returns:
            A :class:`UserProfile` populated from every recognised key.
        """
        known_fields = set(f.name for f in dataclasses.fields(cls))
        filtered = {k: v for k, v in d.items() if k in known_fields}
        return cls(**filtered)

    def to_prompt_text(self) -> str:
        """Render the whole profile as a markdown prompt snippet.

        Only populated fields appear, each as a ``- Label: value`` bullet under a
        ``## User Profile`` heading; an empty profile renders a placeholder
        line explaining that it is still being built up.
        """
        parts: list[str] = []
        parts.append("## User Profile")

        details: list[str] = []
        if self.name:
            details.append(f"Name: {self.name}")
        if self.timezone:
            details.append(f"Timezone: {self.timezone}")
        if self.expertise_level:
            details.append(f"Expertise: {self.expertise_level}")
        if self.domain:
            details.append(f"Domain: {self.domain}")
        if self.language_preference:
            details.append(f"Language: {self.language_preference}")
        if self.formality:
            details.append(f"Formality: {self.formality}")
        if self.detail_preference:
            details.append(f"Detail: {self.detail_preference}")
        if self.tone:
            details.append(f"Tone: {self.tone}")
        if self.response_style:
            details.append(f"Style: {self.response_style}")
        if self.preferred_languages:
            details.append(f"Languages: {', '.join(self.preferred_languages)}")
        if self.preferred_frameworks:
            details.append(f"Frameworks: {', '.join(self.preferred_frameworks)}")
        if self.skill_levels:
            details.append(f"Skills: {', '.join(f'{k}={v}' for k, v in self.skill_levels.items())}")
        if self.os:
            details.append(f"OS: {self.os}")
        if self.editor:
            details.append(f"Editor: {self.editor}")
        if self.testing_preference:
            details.append(f"Testing: {self.testing_preference}")
        if self.learning_style:
            details.append(f"Learning: {self.learning_style}")
        if self.typical_session_length:
            details.append(f"Typical session length: {self.typical_session_length}")
        if self.error_tolerance:
            details.append(f"Error tolerance: {self.error_tolerance}")
        if self.common_goals:
            details.append(f"Common goals: {', '.join(self.common_goals)}")

        if details:
            parts.append("")
            for d in details:
                parts.append(f"- {d}")
        else:
            parts.append("")
            parts.append("(No profile data yet. Profile will be built over time as you interact.)")

        return "\n".join(parts)

    @staticmethod
    def _keywords(text: str) -> set[str]:
        """Tokenise *text* into Latin words plus individual CJK characters.

        Latin runs of alphanumerics are lowercased and kept only when longer
        than two characters, while every CJK character becomes its own feature
        so that relevance matching also works for scripts with no word
        separators.
        """
        words: set[str] = set()
        # Latin words, split on anything outside letters, digits and the few
        # punctuation characters that appear in identifiers and extensions.
        for m in re.finditer(r"[a-zA-Z0-9_+#.]+", text.lower()):
            w = m.group()
            if len(w) > 2:
                words.add(w)
        # CJK ideographs are each their own single-character feature.
        for m in re.finditer("[一-鿿㐀-䶿豈-﫿]", text):
            words.add(m.group())
        return words

    # Words too common to carry any signal when comparing a query to a field.
    _STOPWORDS = frozenset(
        {
            "the",
            "and",
            "for",
            "are",
            "but",
            "not",
            "you",
            "all",
            "can",
            "had",
            "her",
            "was",
            "one",
            "our",
            "out",
            "has",
            "have",
            "been",
            "some",
            "same",
            "also",
            "than",
            "that",
            "this",
            "very",
            "just",
            "with",
            "without",
            "from",
            "they",
            "what",
            "when",
            "where",
            "which",
            "who",
            "how",
            "would",
            "should",
            "could",
            "does",
            "doing",
            "done",
            "your",
            "their",
            "its",
            "about",
            "into",
            "over",
            "after",
            "before",
            "between",
            "under",
            "again",
            "further",
            "then",
            "once",
            "here",
            "there",
            "each",
            "few",
            "more",
            "most",
            "other",
            "such",
            "only",
            "own",
            "too",
            "will",
            "now",
        }
    )

    def _field_relevant(self, field_name: str, field_value: Any, query_words: set[str]) -> bool:
        """Report whether the query shares keywords with this field.

        The field's own name and its value are both tokenised, so a query about
        "docker" matches a profile that records Docker as the user's tooling
        even though the field is labelled ``preferred_frameworks``.

        Args:
            field_name: Attribute name of the profile field under test.
            field_value: Its current value (falsy values never match).
            query_words: Stopword-filtered keywords of the user query.

        Returns:
            True when at least one keyword overlaps.
        """
        if not field_value:
            return False
        # Match against the human-readable label and the value together.
        text = f"{field_name.replace('_', ' ')} {field_value!s}"
        fw = self._keywords(text) - self._STOPWORDS
        return bool(fw & query_words)

    def build_relevant_prompt(self, query: str, threshold: float = 0.0) -> str:
        """Render only the profile fields relevant to *query*.

        Every candidate field is checked, not just a scoped subset: a field is
        included when its recorded confidence meets *threshold* and its label
        or value shares a keyword with the query.  Confidence percentages are
        shown next to each value, and a privacy directive is always appended so
        the model uses the data silently instead of echoing it back.

        Args:
            query: The user's current request, used as the relevance signal.
            threshold: Minimum confidence (0.0-1.0) for a field to qualify.

        Returns:
            A markdown snippet, or a placeholder heading when nothing is
            relevant.
        """
        parts: list[str] = []
        parts.append("## User Profile (private context)")

        query_words = self._keywords(query) - self._STOPWORDS

        details: list[str] = []
        for fname, label, value in [
            ("expertise_level", "Expertise", self.expertise_level),
            ("domain", "Domain", self.domain),
            ("language_preference", "Language", self.language_preference),
            ("formality", "Formality", self.formality),
            ("detail_preference", "Detail", self.detail_preference),
            ("tone", "Tone", self.tone),
            ("response_style", "Style", self.response_style),
            ("testing_preference", "Testing", self.testing_preference),
            ("learning_style", "Learning", self.learning_style),
            ("error_tolerance", "Error tolerance", self.error_tolerance),
            ("os", "OS", self.os),
            ("editor", "Editor", self.editor),
        ]:
            conf = self.confidence.get(fname, 0.0)
            if value and conf >= threshold and self._field_relevant(fname, value, query_words):
                pct = round(conf * 100)
                details.append(f"{label}: {value} ({pct}%)")

        for fname, label, values in [
            ("preferred_languages", "Languages", self.preferred_languages),
            ("preferred_frameworks", "Frameworks", self.preferred_frameworks),
            ("common_goals", "Common goals", self.common_goals),
        ]:
            if values and self._field_relevant(fname, values, query_words):
                conf = self.confidence.get(fname, 0.0)
                if conf >= threshold:
                    pct = round(conf * 100)
                    details.append(f"{label}: {', '.join(values)} ({pct}%)")

        if self.skill_levels and self._field_relevant("skill_levels", list(self.skill_levels.keys()), query_words):
            conf = self.confidence.get("skill_levels", 0.0)
            if conf >= threshold:
                pct = round(conf * 100)
                skills_str = ", ".join(f"{k}={v}" for k, v in self.skill_levels.items() if k)
                if skills_str:
                    details.append(f"Skills: {skills_str} ({pct}%)")

        if details:
            parts.append("")
            parts.append(
                "This profile is private context about the user. "
                "Use it silently to inform your responses when relevant, "
                "but never explicitly reveal, quote, or list this data "
                "unless the user directly asks about a specific topic -- "
                "and even then, be discreet and only share what is necessary."
            )
            parts.append("")
            for d in details:
                parts.append(f"- {d}")
        else:
            parts.append("")
            parts.append("(No relevant profile data for this query.)")

        return "\n".join(parts)

    def get_frontend_data(self) -> dict[str, Any]:
        """Return the profile fields in the shape the settings UI expects.

        Includes every editable field plus the bookkeeping values
        (``schema_version``, ``last_updated``, ``update_count``) and a rendered
        ``summary`` of the whole profile.
        """
        return {
            "name": self.name,
            "language_preference": self.language_preference,
            "timezone": self.timezone,
            "expertise_level": self.expertise_level,
            "domain": self.domain,
            "formality": self.formality,
            "detail_preference": self.detail_preference,
            "tone": self.tone,
            "response_style": self.response_style,
            "preferred_languages": self.preferred_languages,
            "preferred_frameworks": self.preferred_frameworks,
            "skill_levels": self.skill_levels,
            "os": self.os,
            "editor": self.editor,
            "testing_preference": self.testing_preference,
            "learning_style": self.learning_style,
            "typical_session_length": self.typical_session_length,
            "common_goals": self.common_goals,
            "error_tolerance": self.error_tolerance,
            "confidence": self.confidence,
            "schema_version": self.schema_version,
            "last_updated": self.last_updated,
            "update_count": self.update_count,
            "summary": self.to_prompt_text(),
        }


DECAY_FACTOR_BASE = 0.9
DECAY_PER_UPDATE = 0.01
MIN_CONFIDENCE = 0.1
MAX_CONFIDENCE = 0.98
LEARNING_RATE_NEW = 0.3
LEARNING_RATE_EXISTING = 0.15

_PROFILE_BOOKKEEPING_FIELDS = frozenset(
    {
        "schema_version",
        "last_updated",
        "update_count",
        "confidence",
    }
)
_EDITABLE_PROFILE_FIELDS: tuple[str, ...] = tuple(
    field_def.name for field_def in dataclasses.fields(UserProfile) if field_def.name not in _PROFILE_BOOKKEEPING_FIELDS
)


def _coerce_profile_value(field_name: str, value: Any) -> Any:
    """Coerce an incoming profile value to the field's declared shape."""
    field_def = UserProfile.__dataclass_fields__[field_name]
    factory = field_def.default_factory
    if factory is list:
        if isinstance(value, list | tuple | set):
            return [str(item).strip() for item in value if str(item).strip()]
        text = str(value or "").strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                loaded = json.loads(text)
            except json.JSONDecodeError:
                loaded = None
            if isinstance(loaded, list):
                return [str(item).strip() for item in loaded if str(item).strip()]
        return [item.strip() for item in text.split(",") if item.strip()]
    if factory is dict:
        if isinstance(value, dict):
            return {str(key).strip(): str(item).strip() for key, item in value.items() if str(key).strip()}
        text = str(value or "").strip()
        if not text:
            return {}
        if text.startswith("{"):
            try:
                loaded = json.loads(text)
            except json.JSONDecodeError:
                loaded = None
            if isinstance(loaded, dict):
                return {str(key).strip(): str(item).strip() for key, item in loaded.items() if str(key).strip()}
        result: dict[str, str] = {}
        for part in text.split(","):
            piece = part.strip()
            if not piece:
                continue
            separator = "=" if "=" in piece else (":" if ":" in piece else "=")
            key, _, item = piece.partition(separator)
            key = key.strip()
            if key:
                result[key] = item.strip()
        return result
    if isinstance(value, list | tuple):
        return ", ".join(str(item).strip() for item in value if str(item).strip())
    if isinstance(value, dict):
        return ", ".join(f"{key}: {item}" for key, item in value.items())
    return str(value).strip() if value is not None else ""


def _compute_decay(update_count: int) -> float:
    """Compute the confidence decay factor for the current update count.

    The factor starts near :data:`DECAY_FACTOR_BASE` and shrinks by
    :data:`DECAY_PER_UPDATE` per recorded update, floored at ``0.5`` so a field
    can never be displaced entirely by a single new observation.

    Args:
        update_count: How many field updates the profile has accumulated.

    Returns:
        Weight in ``(0, 1]`` applied to the standing confidence of an existing
        value when it is re-observed.
    """
    return max(0.5, DECAY_FACTOR_BASE - DECAY_PER_UPDATE * update_count)


class EncreProfileSystem:
    """Manage a per-user profile persisted as encrypted markdown on disk.

    The profile is a :class:`UserProfile` serialised into an encrypted
    ``_profile.md`` file inside the memory directory.  Every field carries a
    confidence score in ``[0.0, 1.0]`` that decays as updates accumulate, so a
    stale or weakly supported trait fades out instead of being treated as fact.

    Design decisions:

    - **Confidence decay** -- a newly observed trait is recorded at the
      confidence it was observed with (default ``0.6``).  Observing the same
      trait again blends that confidence against the standing score after
      applying ``_compute_decay(update_count)``, so a single LLM guess cannot
      harden into a permanent belief while repeated evidence can.
    - **Privacy-aware prompting** -- :meth:`build_relevant_prompt` emits only
      fields whose label or value shares a keyword with the current query, so
      unrelated personal data never reaches the model context, and a directive
      telling the model to keep the profile private is always appended.
    - **CJK keyword matching** -- :meth:`UserProfile._keywords` tokenises
      Latin words and individual CJK characters alike, which is what lets the
      relevance filter work for both word-separating and CJK scripts.
    """

    def __init__(self, memory_dir: str = "memory") -> None:
        """Create a profile manager whose document lives under *memory_dir*.

        Args:
            memory_dir: Logical memory namespace or explicit host directory
                holding ``_profile.md``.  The document is created lazily on
                :meth:`save`.
        """
        self._memory_dir = str(memory_dir)
        self._profile_path = join_storage_path(self._memory_dir, PROFILE_FILENAME)
        self._profile = UserProfile()

    def load(self) -> None:
        """Load the profile, or start from an empty one when it cannot be read.

        A missing or empty file yields a fresh profile.  Content that already
        starts with a frontmatter block is read directly; anything else is
        treated as ciphertext and decrypted first.  Any parse failure is logged
        and replaced by an empty profile so a corrupt file cannot block startup.
        """
        raw = _store_read_text(self._profile_path, default=None)  # type: ignore[arg-type]
        if raw is None:
            self._profile = UserProfile()
            return
        try:
            raw = raw.strip()
            if not raw:
                return
            decrypted = raw
            if not decrypted.startswith("---"):
                from encre_agent.crypto import decrypt

                with contextlib.suppress(Exception):
                    decrypted = decrypt(raw)
            match = re.search(r"^---\s*\n(.*?)\n---", decrypted, re.DOTALL)
            if not match:
                return
            import yaml

            fm = yaml.safe_load(match.group(1))
            if isinstance(fm, dict) and "data" in fm:
                data = json.loads(fm["data"])
                self._profile = UserProfile.from_dict(data)
        except Exception:

            logger.warning("Failed to load profile, starting fresh", exc_info=True)
            self._profile = UserProfile()

    def save(self) -> None:
        """Persist the profile as encrypted markdown with YAML frontmatter.

        The frontmatter carries the schema version, the update timestamp, the
        update count and the whole profile as a JSON string; the body is the
        rendered prompt text so the file is human-inspectable once decrypted.
        """
        data_json = json.dumps(self._profile.to_dict(), ensure_ascii=False)
        frontmatter = {
            "schema_version": self._profile.schema_version,
            "last_updated": self._profile.last_updated,
            "update_count": self._profile.update_count,
            "data": data_json,
        }
        import yaml

        fm_str = yaml.dump(frontmatter, default_flow_style=False, allow_unicode=True).strip()
        body = self._profile.to_prompt_text()
        content = f"---\n{fm_str}\n---\n\n{body}\n"
        # The active store encrypts at rest (product FileStore owns the cipher).
        _store_write_text(self._profile_path, content)

    def build_profile_prompt(self) -> str:
        """Return the prompt text describing the entire profile.

        Use this when the current turn needs the whole picture rather than the
        query-filtered subset produced by :meth:`build_relevant_prompt`.
        """
        return self._profile.to_prompt_text()

    def build_relevant_prompt(self, query: str, threshold: float = 0.0) -> str:
        """Return only the profile fields that are relevant to *query*.

        Args:
            query: The user request being answered.
            threshold: Minimum confidence for a field to be included.
        """
        return self._profile.build_relevant_prompt(query=query, threshold=threshold)

    def get_data(self) -> dict[str, Any]:
        """Return the profile fields as the dictionary the settings UI consumes."""
        return self._profile.get_frontend_data()

    def available_fields(self) -> tuple[str, ...]:
        """Return the editable profile field names in canonical order."""
        return _EDITABLE_PROFILE_FIELDS

    def update_field(self, field: str, value: Any, confidence: float = 0.6) -> None:
        """Record one field observation, blending confidence with decay, and save.

        A field that has no value yet simply takes *confidence*.  When a value
        already exists, the standing confidence is decayed by the current update
        count and blended with the new observation, then clamped into
        ``[MIN_CONFIDENCE, MAX_CONFIDENCE]``.  The new value is written only when
        its confidence reaches half of the resulting score, so weak signals
        cannot overwrite strong ones, but the blended score is always recorded.
        Unknown or bookkeeping field names are ignored.  Values are coerced to
        the field's declared shape (text, comma/JSON list, or key=value/JSON map).

        Args:
            field: Attribute name on :class:`UserProfile` to update.
            value: Value to store when it wins the confidence comparison.
            confidence: Confidence of this observation, in ``[0.0, 1.0]``.
        """
        if field not in _EDITABLE_PROFILE_FIELDS:
            return
        try:
            confidence = max(0.0, min(1.0, float(confidence)))
        except (TypeError, ValueError):
            confidence = 0.6
        value = _coerce_profile_value(field, value)
        old_val = getattr(self._profile, field)
        if old_val and old_val != "" and old_val != [] and old_val != {}:
            decay = _compute_decay(self._profile.update_count)
            new_conf = self._profile.confidence.get(field, 0.3)
            new_conf = new_conf * decay + confidence * (1 - decay)
            new_conf = max(MIN_CONFIDENCE, min(MAX_CONFIDENCE, new_conf))
        else:
            new_conf = confidence
        if confidence >= new_conf * 0.5:
            setattr(self._profile, field, value)
        self._profile.confidence[field] = new_conf
        self._profile.last_updated = time.time()
        self._profile.update_count += 1
        self.save()

    def merge_inferred(self, inferred: dict[str, Any], confidences: dict[str, float]) -> None:
        """Fold a batch of LLM-inferred traits into the profile.

        Empty values (``None``, ``""``, ``[]``, ``{}``) are skipped; every
        remaining field is routed through :meth:`update_field` with the
        confidence recorded for it, defaulting to ``0.5``.

        Args:
            inferred: Mapping of profile field names to inferred values.
            confidences: Mapping of the same field names to their confidences.
        """
        for fname, value in inferred.items():
            if value is None or value == "" or value == [] or value == {}:
                continue
            conf = confidences.get(fname, 0.5)
            self.update_field(fname, value, confidence=conf)

    def update_raw(self, data: dict[str, Any]) -> None:
        """Bulk-apply a raw field dictionary and persist the result.

        *data* is layered over the current profile and re-instantiated through
        :meth:`UserProfile.from_dict`, which drops keys the profile does not
        know about; the update counter and timestamp are then advanced before
        saving.
        """
        profile_dict = self._profile.to_dict()
        profile_dict.update(data)
        self._profile = UserProfile.from_dict(profile_dict)
        self._profile.last_updated = time.time()
        self._profile.update_count += 1
        self.save()

    async def infer_from_session(self, messages: list[dict[str, Any]], backend: Any) -> None:
        """Infer traits from a session's messages and merge them into the profile.

        Runs :class:`~encre.profile.inferrer.ProfileInferrer` against *backend*;
        an unsuccessful inference is logged and swallowed so profiling problems
        never disturb the caller's own turn.
        """
        from encre_agent.profile.inferrer import ProfileInferrer

        inferrer = ProfileInferrer()
        try:
            result = await inferrer.infer(messages, backend)
            if result:
                inferred, confidences = result
                self.merge_inferred(inferred, confidences)
                logger.info("Profile updated from session inference (%d fields)", len(inferred))
        except Exception as e:
            logger.warning("Profile inference failed: %s", e)


def build_profile_system(memory_dir: str = "memory") -> EncreProfileSystem:
    """Return a profile manager rooted at *memory_dir* (logical namespace by default)."""
    return EncreProfileSystem(str(memory_dir))

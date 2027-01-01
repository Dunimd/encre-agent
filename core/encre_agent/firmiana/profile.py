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

__doc__ = """Firmiana's user-owned identity profile and persona briefs.

The persona brief used to be derived only from inferred memory evidence.  A
flagship personal agent also needs an explicit, user-editable identity: the
conversational style it defaults to and how proactively it reaches out.  Those
choices live in ``<data>/firmiana/profile.json`` (product layer, never harness
config) and feed the prompt context for both the Firmiana conversation and
unattended self-runs.  Firmiana's display name is a fixed product identity and
is never user-editable.

Explicit profile choices are a *default*; the remembered stable profile and the
user's live instructions still refine or override them in the moment.
"""

import threading
import time
from pathlib import Path
from typing import Any

from encre.logging_config import get_logger
from encre.storage.io import read_json, write_json
from encre.storage.keys import storage_key

from encre_agent.firmiana import prompts
from encre_agent.firmiana.activity import FirmianaActivityLog, record_activity

logger = get_logger(__name__)

__all__ = [
    "FIRMIANA_DISPLAY_NAME",
    "FIRMIANA_PROACTIVITY_LEVELS",
    "FIRMIANA_STYLES",
    "FirmianaProfileStore",
    "get_firmiana_profile_store",
    "profile_brief",
]

FIRMIANA_DISPLAY_NAME = "Firmiana"
FIRMIANA_STYLES: tuple[str, ...] = ("balanced", "concise", "warm", "direct")
FIRMIANA_PROACTIVITY_LEVELS: tuple[str, ...] = ("quiet", "balanced", "active")
_PROFILE_FIELDS: tuple[str, ...] = ("style", "proactivity")
_DEFAULT_PROFILE: dict[str, Any] = {
    "name": FIRMIANA_DISPLAY_NAME,
    "style": "balanced",
    "proactivity": "balanced",
}

_STYLE_GUIDANCE: dict[str, str] = {
    "balanced": "Lead with the answer, then add only the context that helps. Friendly and efficient.",
    "concise": "Keep replies short and high-signal. Prefer bullets and direct verbs; skip pleasantries.",
    "warm": "Be warm, encouraging and conversational while staying clear and useful.",
    "direct": "Be candid and decisive: state the recommendation first, then the reasoning and next action.",
}
_PROACTIVITY_GUIDANCE: dict[str, str] = {
    "quiet": "Reach out only when something is genuinely important or the user asked to be followed up.",
    "balanced": "Reach out when there is a concrete reason worth the user's attention; otherwise stay quiet.",
    "active": "Check in and follow up on active goals when you have something useful to add, while still respecting quiet hours and limits.",
}


def _coerce_choice(value: Any, allowed: tuple[str, ...], fallback: str) -> str:
    picked = str(value or "").strip().lower()
    return picked if picked in allowed else fallback


class FirmianaProfileStore:
    """Persisted, validated profile for the product-layer personal agent."""

    def __init__(self, root: Path | None = None) -> None:
        self._root = root
        self._lock = threading.Lock()
        self._activity = FirmianaActivityLog(root) if root is not None else None

    def _path(self) -> str:
        if self._root is not None:
            return str(Path(self._root) / "profile.json")
        return storage_key("firmiana", "profile.json")

    def _read(self) -> dict[str, Any]:
        raw: dict[str, Any] = {}
        try:
            loaded = read_json(self._path(), default=None)
            if isinstance(loaded, dict):
                raw = loaded
        except Exception:
            logger.debug("profile load skipped", exc_info=True)
        profile: dict[str, Any] = {
            "name": FIRMIANA_DISPLAY_NAME,
            "style": _coerce_choice(raw.get("style"), FIRMIANA_STYLES, _DEFAULT_PROFILE["style"]),
            "proactivity": _coerce_choice(
                raw.get("proactivity"),
                FIRMIANA_PROACTIVITY_LEVELS,
                _DEFAULT_PROFILE["proactivity"],
            ),
        }
        updated = raw.get("updated_at")
        if isinstance(updated, (int, float)):
            profile["updated_at"] = float(updated)
        return profile

    def get(self) -> dict[str, Any]:
        """Return the current profile snapshot (always complete)."""
        with self._lock:
            return self._read()

    def update(self, **changes: Any) -> dict[str, Any]:
        """Validate and persist a partial profile update."""
        allowed = set(_PROFILE_FIELDS)
        provided = {key: value for key, value in changes.items() if value is not None}
        unknown = sorted(set(provided) - allowed)
        if unknown:
            raise ValueError(f"unknown profile field(s): {', '.join(unknown)}")
        with self._lock:
            current = self._read()
            before = {key: current.get(key) for key in allowed}
            updated = dict(current)
            if "style" in provided:
                style = str(provided["style"] or "").strip().lower()
                if style not in FIRMIANA_STYLES:
                    raise ValueError(
                        f"style must be one of: {', '.join(FIRMIANA_STYLES)}"
                    )
                updated["style"] = style
            if "proactivity" in provided:
                level = str(provided["proactivity"] or "").strip().lower()
                if level not in FIRMIANA_PROACTIVITY_LEVELS:
                    raise ValueError(
                        "proactivity must be one of: "
                        + ", ".join(FIRMIANA_PROACTIVITY_LEVELS)
                    )
                updated["proactivity"] = level
            if all(updated.get(key) == before.get(key) for key in allowed):
                return current
            updated["updated_at"] = time.time()
            write_json(self._path(), updated)
        changed = sorted(key for key in allowed if updated.get(key) != before.get(key))
        try:
            record = self._activity.record if self._activity is not None else record_activity
            record(
                "profile_updated",
                title=FIRMIANA_DISPLAY_NAME,
                detail=str(updated.get("style") or ""),
                metadata={"changed": changed},
            )
        except Exception:
            logger.debug("profile activity record failed", exc_info=True)
        return updated


_shared_profile: FirmianaProfileStore | None = None
_profile_lock = threading.Lock()


def get_firmiana_profile_store() -> FirmianaProfileStore:
    """Return the process-wide Firmiana profile store (created lazily)."""
    global _shared_profile
    with _profile_lock:
        if _shared_profile is None:
            _shared_profile = FirmianaProfileStore()
        return _shared_profile


def profile_brief() -> str:
    """Render the explicit profile block for Firmiana prompt context."""
    try:
        profile = get_firmiana_profile_store().get()
    except Exception:
        profile = dict(_DEFAULT_PROFILE)
    return prompts.load(
        "profile",
        name=FIRMIANA_DISPLAY_NAME,
        style_guidance=_STYLE_GUIDANCE.get(
            str(profile.get("style") or ""), _STYLE_GUIDANCE["balanced"]
        ),
        proactivity_guidance=_PROACTIVITY_GUIDANCE.get(
            str(profile.get("proactivity") or ""), _PROACTIVITY_GUIDANCE["balanced"]
        ),
    )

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

from encre.utils.task_tracking import track_task


import asyncio
import re
import time
from typing import Any

from ._judgment_common import (
    _CORRECTION_PATTERNS as _CORRECTION_PATTERNS,
    _DECISION_FLAGS as _DECISION_FLAGS,
    _DECISION_KINDS as _DECISION_KINDS,
    _DECISION_PATTERNS as _DECISION_PATTERNS,
    _DECISION_WEAK_PATTERNS as _DECISION_WEAK_PATTERNS,
    _INNER_EVENT_FIELDS as _INNER_EVENT_FIELDS,
    _SURPRISE_PATTERNS as _SURPRISE_PATTERNS,
    logger as logger,
)
from ._judgment_signals import Experience as Experience, MemoryCandidate as MemoryCandidate


class _SignificancePublishMixin:
    def _error_detail(self, experience: Experience, lowered: str, meta: dict[str, Any]) -> str:
        if experience.kind in ("error", "exception", "tool_error"):
            return f"error experience kind ({experience.kind})"
        if self._meta_error(meta):
            return "metadata error/failure flag"
        if "traceback (most recent call last)" in lowered:
            return "traceback detected"
        if _matches(lowered, _SURPRISE_PATTERNS):
            return "surprise/contradiction pattern"
        return "error signal"

    def _decision_score(self, experience: Experience, lowered: str, meta: dict[str, Any]) -> float:
        """Score a goal-advancing decision or commitment."""
        if any(bool(meta.get(flag)) for flag in _DECISION_FLAGS):
            return 1.0
        if experience.kind in _DECISION_KINDS:
            return 0.9
        if _matches(lowered, _DECISION_PATTERNS):
            return 0.85
        if _matches(lowered, _DECISION_WEAK_PATTERNS):
            return 0.45
        return 0.0

    def _suggest_type(self, experience: Experience, scores: dict[str, float]) -> str:
        """Suggest a graph node kind from the fired signals and experience kind.

        * a goal-advancing decision or a stated commitment -> ``decision``;
        * a correction or constraint about how to work -> ``preference``;
        * a failure lesson -> ``lesson``;
        * a repeated pattern or strong association -> ``fact``;
        * anything else (a lived event) -> ``episode``.
        """
        # A real failure's takeaway is always knowledge about what went
        # wrong, even when the message text also sounds like a directive
        # ("always run ruff first") -- the error evidence wins the typing.
        if scores.get("error_or_surprise") and (experience.metadata or {}).get("is_error"):
            return "lesson"
        if scores.get("standing_assertion"):
            # A paraphrased re-assertion of an earlier directive is a
            # standing user preference.
            return "preference"
        if scores.get("entity_focus"):
            # An extension of knowledge about an already-tracked subject.
            return "fact"
        if scores.get("key_decision"):
            return "decision"
        if scores.get("user_correction"):
            return "preference"
        if scores.get("error_or_surprise"):
            return "lesson"
        if scores.get("repeated_pattern"):
            return "fact"
        if scores.get("strong_association"):
            return "fact"
        return "episode"

    def detach(self, bus: Any | None = None) -> None:
        """Detach from one bus (or all attached buses) via SubscriptionRegistry."""
        from encre.triggers import get_shared_registry

        registry = get_shared_registry()
        targets = list(self._attached) if bus is None else [id(bus)]
        for bid in targets:
            token = self._reg_subs.pop(bid, None)
            if token is not None:
                registry.unregister(token)
            self._attached.discard(bid)
        if not self._attached:
            self._attached_bus = None

    def _on_event(self, event: Any) -> None:
        """Bus observer: judge one event and publish significant candidates."""
        experience = self.experience_from_event(event)
        if experience is None:
            return
        candidate = self.judge(experience)
        self.record(experience)
        if candidate is None:
            self._maybe_replay(experience)
            return
        self.publish_candidate(self._attached_bus, candidate)

    def publish_candidate(self, bus: Any, candidate: MemoryCandidate) -> Any:
        """Publish a candidate on ``bus`` as a ``"memory_candidate"`` event.

        Args:
            bus: The event backbone (``publish(kind, session_id=..., payload=...)``).
            candidate: The candidate to announce.

        Returns:
            The bus's event object, or ``None`` when publishing is refused.
        """
        if bus is None:
            return None
        try:
            return bus.publish(
                "memory_candidate",
                session_id=candidate.session_id,
                payload=candidate.to_dict(),
                refs=list(candidate.source_refs),
            )
        except Exception:
            logger.warning("failed to publish memory_candidate", exc_info=True)
            return None

    def schedule_judgment(self, experiences: Any, bus: Any) -> asyncio.Task | None:
        """Judge ``experiences`` off the critical path and publish candidates.

        Judgment is scheduled as a background task so the caller (e.g. the
        end-of-turn phase) never waits on it.  Returns the task so callers
        that *do* want to await it (tests, shutdown) can.

        Args:
            experiences: Iterable of :class:`Experience`.
            bus: The event backbone to publish significant candidates on.

        Returns:
            The created :class:`asyncio.Task`, or ``None`` when no running
            loop is available.
        """
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return None
        task = loop.create_task(self._judge_and_publish(list(experiences), bus))
        track_task(task, self._tasks)
        return task

    async def _judge_and_publish(self, experiences: list[Experience], bus: Any) -> None:
        """Background worker for :meth:`schedule_judgment`.

        When a model verifier is attached, the math-approved candidates pass
        through it first and only the returned subset is published; a
        fail-closed verifier (empty return) publishes nothing, so junk can
        never bypass the model gate through a degraded path.
        """
        try:
            candidates = self.judge_batch(experiences)
            if candidates and self._verifier is not None:
                try:
                    kept = await self._verifier(candidates)
                    if kept is not None:
                        candidates = list(kept)
                except Exception:
                    logger.warning(
                        "model verification failed; publishing math-approved candidates",
                        exc_info=True,
                    )
            for candidate in candidates:
                self.publish_candidate(bus, candidate)
        except Exception:
            logger.warning("background judgment failed", exc_info=True)

    @staticmethod
    def experience_from_event(event: Any) -> Experience | None:
        """Convert a ledger event into an :class:`Experience`.

        Returns ``None`` for events that carry no judgeable content (phase
        noise, empty payloads, our own ``memory_candidate`` echoes).
        """
        kind = str(getattr(event, "kind", "") or "")
        if not kind or kind == "memory_candidate":
            return None
        session_id = str(getattr(event, "session_id", "") or "")
        refs = [str(r) for r in (getattr(event, "refs", None) or [])]
        event_id = str(getattr(event, "event_id", "") or "")
        if event_id:
            refs.append(event_id)
        payload = getattr(event, "payload", None) or {}
        ts = float(getattr(event, "ts", 0.0) or time.time())

        if not isinstance(payload, dict):
            return None
        # The loop publishes typed lifecycle events wrapped as
        # ``{"event": event}``; the judgeable fields live on the inner event.
        payload = _unwrap_event_payload(payload)

        # Resolve the experience kind from the event kind and payload.
        exp_kind = kind
        if kind.startswith("phase:"):
            phase = kind[len("phase:") :]
            if phase in ("turn_end", "turn_started", "turn_start"):
                exp_kind = "turn_end"
            else:
                return None
        if kind.startswith("user_message"):
            exp_kind = "user_message"

        content = _extract_content(payload)
        if not content:
            return None

        metadata: dict[str, Any] = {
            key: payload[key]
            for key in (
                "is_error",
                "error",
                "failed",
                "exception",
                "traceback",
                "tool_name",
                "success",
                "source",
                "correction",
                "decision",
                "emphasis",
                "goal_met",
                "milestone",
                "repeated",
            )
            if key in payload
        }
        if exp_kind in ("error", "exception", "tool_error"):
            metadata.setdefault("is_error", True)
        if "correction" in kind:
            metadata.setdefault("correction", True)
        if "decision" in kind:
            metadata.setdefault("decision", True)

        return Experience(
            kind=exp_kind,
            content=content,
            session_id=session_id,
            refs=refs,
            metadata=metadata,
            ts=ts,
        )


def _extract_content(payload: dict[str, Any]) -> str:
    """Pull the most meaningful text out of an event payload."""
    for key in ("content", "text", "result", "message", "summary", "error"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value
    nested = payload.get("experience")
    if isinstance(nested, dict):
        value = nested.get("content")
        if isinstance(value, str) and value.strip():
            return value
    return ""


def _unwrap_event_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Merge the ``{"event": <typed event>}`` envelope into a flat dict.

    The loop publishes typed lifecycle events wrapped as ``{"event": event}``
    (:meth:`encre.events.stream.EventStream.publish`), so the judge reads the
    *inner* event's fields: dataclass-style objects contribute their known
    scalar fields, nested dicts are merged wholesale.  A plain payload
    (direct bus publish) passes through unchanged.
    """
    inner = payload.get("event")
    if inner is None or isinstance(inner, str | bytes):
        return payload
    merged = dict(payload)
    if isinstance(inner, dict):
        merged.update(inner)
        return merged
    for name in _INNER_EVENT_FIELDS:
        value = getattr(inner, name, None)
        if value is not None:
            merged[name] = value
    return merged


def _matches(text: str, patterns: tuple[str, ...]) -> bool:
    """Return ``True`` when ``text`` matches any regex in ``patterns``."""
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns)


def looks_like_correction(text: str) -> bool:
    """Whether ``text`` reads as a correction or constraint from the user.

    Exposes the *same* pattern set the significance judge uses for its
    ``user_correction`` signal, so the turn-outcome binder and the memory
    judge agree on one definition of "the user corrected me" instead of two
    drifting ones.  An empty or whitespace-only prompt is never a correction.

    Args:
        text: The user's new prompt.

    Returns:
        ``True`` when a correction/constraint phrase is present.
    """
    lowered = str(text or "").strip().lower()
    if not lowered:
        return False
    return _matches(lowered, _CORRECTION_PATTERNS)

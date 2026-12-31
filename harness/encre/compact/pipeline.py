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

__doc__ = """Unified context-compression pipeline.

Runs before every API call in the agent loop.  The ORDER matters:

1. **Autocompact decision first** -- pure token arithmetic on the real
   request size (messages + system prompt + tool schemas).  When it fires,
   the pipeline returns the message list *untouched* and the caller runs
   the model-driven summary on the ORIGINAL context.  Destructive cleanup
   must never run first: the summariser needs the raw tool outputs and
   full history to produce a faithful summary.
2. **Preventive cleanup** -- only when no compaction is needed: the tool
   result budget, image offload, superseded-summary collapse and pressure-gated
   microcompact.  These keep the request lean early, and because they only
   trim outputs older than the recent window, nothing the model still needs is
   affected.

Each stage feeds its transformed message list into the next, so the
effects actually reach the API call.  Evidence markers contributed by the
loop (verification evidence, plan state) can be passed via
``protected_texts`` and survive the deterministic stages verbatim.
"""


import copy
import time
from dataclasses import dataclass, field
from typing import Any

from encre.logging_config import get_logger

logger = get_logger("encre.compact.pipeline")


@dataclass
class StageResult:
    name: str
    msgs_before: int = 0
    msgs_after: int = 0
    tokens_before: int = 0
    tokens_after: int = 0
    did_work: bool = False
    detail: str = ""


#: Stages that only *decide* whether a later, separate compaction should run.
#: They never rewrite the message list, so ``did_work`` on them must not be
#: read as "the messages changed".
_DECISION_ONLY_STAGES = frozenset({"autocompact"})


@dataclass
class PipelineReport:
    stages: list[StageResult] = field(default_factory=list)
    messages: list[dict[str, Any]] = field(default_factory=list)
    needs_compact: bool = False
    compact_trigger_detail: str = ""

    def add_stage(self, stage: StageResult) -> None:
        self.stages.append(stage)

    @property
    def total_tokens_saved(self) -> int:
        return sum(s.tokens_before - s.tokens_after for s in self.stages if s.did_work)

    @property
    def changed(self) -> bool:
        """Whether any rewriting stage actually modified the message list.

        This is the authoritative "did the pipeline alter the conversation?"
        signal.  ``messages`` is always *some* list -- :meth:`CompactionPipeline.run`
        builds new list objects at every stage boundary -- so callers must
        never infer change from object identity; they must ask this property.
        Reading it as identity is what made the loop rewrite the session
        branch (and rebind ``session.messages``) on every single turn even
        when nothing was compacted.

        The decision-only stages (:data:`_DECISION_ONLY_STAGES`) are excluded:
        ``autocompact`` merely reports that a separate compaction *should* run
        and leaves the list untouched.
        """
        return any(
            s.did_work for s in self.stages if s.name not in _DECISION_ONLY_STAGES
        )


class CompactionPipeline:
    """Unified compression pipeline.

    Usage::

        pipeline = CompactionPipeline(compact_engine)
        report = await pipeline.run(messages, backend=backend, config=config)
        if report.needs_compact:
            # schedule async compact task (caller's responsibility)
    """

    def __init__(self, compact_engine: Any = None) -> None:
        # Share the caller's CompactEngine: circuit-breaker counters,
        # cooldowns and the pre-compact cache live on the engine, so a
        # privately-constructed second instance would split-brain those
        # against the loop's own engine.  When omitted, an engine is
        # lazily constructed for standalone use.
        self._compact_engine: Any = compact_engine
        # Cached-microcompact state (Anthropic cache_edits).  Owned here so
        # the strategy lives in the pipeline instead of the model phase.
        self._cache_edits_state: Any = None

    def cache_edits_stage(self, messages: list[dict[str, Any]], *, enabled: bool) -> Any:
        """Register tool results and queue cache evictions for this request.

        This is the pipeline's cached-microcompact strategy: it records the
        ``tool_use`` ids visible to the outgoing request and, once enough are
        registered, queues an Anthropic ``cache_edits`` deletion block that
        the API layer attaches.  Only Anthropic honours the block; other
        backends receive ``None`` and pay no cost.

        Args:
            messages: Messages about to be sent to the backend.
            enabled: Whether prompt caching (and therefore cache editing) is
                active this turn.

        Returns:
            The :class:`~encre.backends.cache_edits.CacheEditsState` to hand to the
            backend, or ``None`` when cache editing is disabled.
        """
        if not enabled:
            return None
        from encre.backends.cache_edits import (
            create_cache_edits_block,
            create_state,
            get_tool_results_to_delete,
            register_tool_results,
        )

        if self._cache_edits_state is None:
            self._cache_edits_state = create_state()
        state = self._cache_edits_state
        register_tool_results(state, messages)
        to_delete = get_tool_results_to_delete(state)
        if to_delete:
            create_cache_edits_block(state, to_delete)
        return state

    def reset_cache_edits(self) -> None:
        """Discard the cached-microcompact state (e.g. on session switch)."""
        self._cache_edits_state = None

    async def run(
        self,
        messages: list[dict[str, Any]],
        *,
        backend: Any,
        config: Any,
        extra_tokens: int = 0,
        compact_engine: Any = None,
        protected_texts: list[str] | None = None,
    ) -> PipelineReport:
        """Run the compression pipeline.

        ``extra_tokens`` is the fixed per-request overhead (system prompt +
        tool schemas) added to the autocompact trigger check so it compares
        the REAL request size against the window, not just the messages.

        ``compact_engine`` optionally injects the caller's existing
        :class:`~encre.compact.engine.CompactEngine` so the pipeline stages
        share its state with the rest of the loop.

        ``protected_texts`` carries core-contributed evidence markers
        (verification evidence, plan state): tool results containing any of
        them survive microcompact verbatim.
        """
        if compact_engine is not None:
            self._compact_engine = compact_engine
        report = PipelineReport(messages=list(messages))
        window = backend.context_window_size() if backend else 128_000
        est_tokens = _count_tokens(messages)

        # Stage 0: autocompact decision -- always FIRST and side-effect free.
        # When the request is over budget, the caller summarises the original
        # context; running collapse/microcompact beforehand would hand the
        # summariser already-erased tool outputs and produce a lossy summary.
        slot_budget = getattr(config, "max_tokens", None) or getattr(
            config, "max_output_tokens", 32_768,
        )
        s = self._stage_compact_check(
            messages, window, est_tokens,
            max_output_tokens=slot_budget, extra_tokens=extra_tokens,
        )
        report.add_stage(s)
        if s.did_work:
            report.needs_compact = True
            report.compact_trigger_detail = s.detail
            # Leave the list untouched for the summariser.
            report.messages = messages
            return report

        # Stage 0.5: image offload (older image blocks become text stubs)
        if getattr(config, "enable_image_offload", True):
            s, messages = self._stage_image_offload(messages, est_tokens)
            report.add_stage(s)
            if s.did_work:
                est_tokens = s.tokens_after

        # Stage 0.6: session memory compact (collapse superseded summaries)
        if getattr(config, "enable_session_memory_compact", True):
            s, messages = self._stage_session_memory(messages, est_tokens)
            report.add_stage(s)
            if s.did_work:
                est_tokens = s.tokens_after

        # Stage 1: tool result budget
        if getattr(config, "enable_tool_result_budget", True):
            s, messages = await self._stage_budget(messages, config, est_tokens)
            report.add_stage(s)
            if s.did_work and s.tokens_after < est_tokens:
                est_tokens = s.tokens_after

        # Stage 2: microcompact (only past the high-water mark)
        s, messages = await self._stage_microcompact(
            messages, window, est_tokens, protected_texts=protected_texts,
        )
        report.add_stage(s)
        if s.did_work:
            est_tokens = s.tokens_after

        report.messages = messages
        return report

    def _stage_image_offload(
        self,
        messages: list[dict[str, Any]],
        est_tokens: int,
    ) -> tuple[StageResult, list[dict[str, Any]]]:
        """Replace older image blocks with text stubs (keep the latest two)."""
        new_msgs, offloaded = offload_old_images(messages, keep_recent=2)
        if offloaded <= 0:
            return (
                StageResult(
                    name="image_offload",
                    msgs_before=len(messages),
                    msgs_after=len(messages),
                    tokens_before=est_tokens,
                    tokens_after=est_tokens,
                    did_work=False,
                ),
                messages,
            )
        new_tokens = _count_tokens(new_msgs)
        return (
            StageResult(
                name="image_offload",
                msgs_before=len(messages),
                msgs_after=len(new_msgs),
                tokens_before=est_tokens,
                tokens_after=new_tokens,
                did_work=True,
                detail=f"offloaded {offloaded} image block(s)",
            ),
            new_msgs,
        )

    def _stage_session_memory(
        self,
        messages: list[dict[str, Any]],
        est_tokens: int,
    ) -> tuple[StageResult, list[dict[str, Any]]]:
        """Collapse superseded compaction summaries to the latest one."""
        summary_indices = [
            idx
            for idx, message in enumerate(messages)
            if isinstance(message, dict) and message.get("is_compact_summary")
        ]
        if len(summary_indices) <= 1:
            return (
                StageResult(
                    name="session_memory",
                    msgs_before=len(messages),
                    msgs_after=len(messages),
                    tokens_before=est_tokens,
                    tokens_after=est_tokens,
                    did_work=False,
                ),
                messages,
            )
        latest = summary_indices[-1]
        dropped = len(summary_indices) - 1
        new_msgs = [
            message
            for idx, message in enumerate(messages)
            if idx == latest or idx not in summary_indices
        ]
        new_tokens = _count_tokens(new_msgs)
        return (
            StageResult(
                name="session_memory",
                msgs_before=len(messages),
                msgs_after=len(new_msgs),
                tokens_before=est_tokens,
                tokens_after=new_tokens,
                did_work=True,
                detail=f"collapsed {dropped} superseded summary message(s)",
            ),
            new_msgs,
        )

    async def _stage_budget(
        self,
        messages: list[dict[str, Any]],
        config: Any,
        est_tokens: int,
    ) -> tuple[StageResult, list[dict[str, Any]]]:
        from encre.tool_output_store import apply_tool_result_budget

        max_per = getattr(config, "max_tool_result_chars", 20_000)
        max_agg = getattr(config, "aggregate_tool_budget", 500_000)
        new_msgs = apply_tool_result_budget(
            messages,
            max_per_result=max_per,
            max_aggregate=max_agg,
        )
        new_tokens = _count_tokens(new_msgs)
        return (
            StageResult(
                name="tool_result_budget",
                msgs_before=len(messages),
                msgs_after=len(new_msgs),
                tokens_before=est_tokens,
                tokens_after=new_tokens,
                did_work=(new_tokens < est_tokens),
                detail=f"per={max_per} agg={max_agg}",
            ),
            new_msgs,
        )

    async def _stage_microcompact(
        self,
        messages: list[dict[str, Any]],
        window: int,
        est_tokens: int,
        protected_texts: list[str] | None = None,
    ) -> tuple[StageResult, list[dict[str, Any]]]:
        engine = self._get_compact_engine()
        if engine.should_microcompact(messages, window):
            micro = await engine.microcompact(
                messages, window, protected_texts=protected_texts,
            )
            # microcompact truncates content in place without dropping
            # messages, so message count is not a work signal -- compare
            # token estimates before/after instead.
            new_tokens = _count_tokens(micro)
            if new_tokens < est_tokens:
                return (
                    StageResult(
                        name="microcompact",
                        msgs_before=len(messages),
                        msgs_after=len(micro),
                        tokens_before=est_tokens,
                        tokens_after=new_tokens,
                        did_work=True,
                    ),
                    micro,
                )
        return (
            StageResult(
                name="microcompact",
                msgs_before=len(messages),
                msgs_after=len(messages),
                tokens_before=est_tokens,
                tokens_after=est_tokens,
                did_work=False,
            ),
            messages,
        )

    def _stage_compact_check(
        self,
        messages: list[dict[str, Any]],
        window: int,
        est_tokens: int,
        max_output_tokens: int = 32_768,
        extra_tokens: int = 0,
    ) -> StageResult:
        engine = self._get_compact_engine()
        if engine.should_compact(
            messages, window,
            max_output_tokens=max_output_tokens, extra_tokens=extra_tokens,
        ):
            return StageResult(
                name="autocompact",
                did_work=True,
                detail=f"triggered tokens={est_tokens}+{extra_tokens} window={window}",
            )
        return StageResult(name="autocompact", did_work=False)

    def _get_compact_engine(self):
        if self._compact_engine is None:
            from encre.compact.engine import CompactEngine

            self._compact_engine = CompactEngine()
        return self._compact_engine


@dataclass
class UsageAnchor:
    """Ground-truth input-token anchor with local estimate calibration."""

    actual_tokens: int = 0
    estimated_tokens: int = 0
    recorded_at: float = 0.0
    model: str = ""
    valid: bool = False

    def record(
        self,
        *,
        actual_tokens: int,
        estimated_tokens: int,
        model: str = "",
    ) -> dict[str, Any]:
        """Record provider ground truth paired with the matching estimate."""
        self.actual_tokens = max(0, int(actual_tokens or 0))
        self.estimated_tokens = max(0, int(estimated_tokens or 0))
        self.model = model or ""
        self.recorded_at = time.time()
        self.valid = self.actual_tokens > 0
        return self.to_dict()

    def reset(self, *, reason: str = "") -> None:
        """Invalidate the anchor after a context-changing operation."""
        self.actual_tokens = 0
        self.estimated_tokens = 0
        self.model = ""
        self.recorded_at = 0.0
        self.valid = False
        self.last_reset_reason = reason

    def calibrate(self, estimated_tokens: int) -> int:
        """Calibrate a fresh local estimate against the anchor when valid."""
        estimate = max(0, int(estimated_tokens or 0))
        if not self.valid:
            return estimate
        return max(0, self.actual_tokens + (estimate - self.estimated_tokens))

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-native snapshot for persistence and telemetry."""
        return {
            "valid": self.valid,
            "actual_tokens": self.actual_tokens,
            "estimated_tokens": self.estimated_tokens,
            "model": self.model,
            "recorded_at": self.recorded_at,
            "delta": (
                self.actual_tokens - self.estimated_tokens if self.valid else 0
            ),
        }


def _count_tokens(messages: list[dict[str, Any]]) -> int:
    from encre.utils.tokens import count_message_tokens

    return count_message_tokens(messages or [])


_IMAGE_BLOCK_TYPES = frozenset({"image", "image_url", "input_image"})
_STUB_TEXT = "[image offloaded to save context]"


def _iter_image_slots(messages: list[dict[str, Any]]) -> list[tuple[int, str, int]]:
    slots: list[tuple[int, str, int]] = []
    for msg_index, message in enumerate(messages):
        content = message.get("content")
        if isinstance(content, list):
            for block_index, block in enumerate(content):
                if (
                    isinstance(block, dict)
                    and str(block.get("type", "")) in _IMAGE_BLOCK_TYPES
                ):
                    slots.append((msg_index, "content", block_index))
        images = message.get("images")
        if isinstance(images, list):
            for image_index in range(len(images)):
                slots.append((msg_index, "images", image_index))
    return slots


def offload_old_images(
    messages: list[dict[str, Any]],
    *,
    keep_recent: int = 2,
) -> tuple[list[dict[str, Any]], int]:
    """Replace older image blocks with text stubs, returning a new list."""
    slots = _iter_image_slots(messages)
    if len(slots) <= max(0, keep_recent):
        return messages, 0
    cutoff = len(slots) - max(0, keep_recent)
    offload_set = set(slots[:cutoff])
    result = copy.deepcopy(messages)
    dropped_by_message: dict[int, int] = {}
    for msg_index, kind, slot_index in offload_set:
        message = result[msg_index]
        if kind == "content":
            content = message.get("content")
            if isinstance(content, list) and slot_index < len(content):
                content[slot_index] = {"type": "text", "text": _STUB_TEXT}
        elif kind == "images":
            images = message.get("images")
            if isinstance(images, list) and slot_index < len(images):
                images[slot_index] = None
                dropped_by_message[msg_index] = dropped_by_message.get(msg_index, 0) + 1
    for msg_index, dropped in dropped_by_message.items():
        message = result[msg_index]
        images = message.get("images")
        if isinstance(images, list):
            kept = [img for img in images if img is not None]
            if kept:
                message["images"] = kept
            else:
                message.pop("images", None)
        note = f"[{dropped} image(s) {_STUB_TEXT.strip('[]')}]"
        content = message.get("content")
        if isinstance(content, str):
            message["content"] = (content + "\n" + note) if content else note
        elif isinstance(content, list):
            content.append({"type": "text", "text": note})
    return result, cutoff

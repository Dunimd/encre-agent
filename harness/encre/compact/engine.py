#!/usr/bin/env python3
# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

__doc__ = """Model-driven context compaction -- Claude Code style.

Architecture
------------
There is ONE compaction mechanism: the model reads the conversation and
produces a structured summary.  No heuristic truncation, no fixed turn
counts -- pure token arithmetic decides when to compact.

The pipeline runs **before every API call** in the agent loop:

1. **Decision** -- pure token arithmetic against the canonical trigger
   (:func:`compact_trigger_tokens`).  When it fires, the message list is
   left untouched and the summariser receives the original context.

2. **Preventive cleanup** -- only when no compaction is needed:
   deterministic tool-result budgeting and microcompact (old tool results only).

3. **Traditional compact** -- the model summarises the conversation into a
   9-section structured block.

4. **Reactive compact** -- emergency summarisation when the API returns a
   400 / context-length-exceeded error.

Background precompute
---------------------
Below the trigger (:data:`PRECOMPUTE_TRIGGER_RATIO` of it) the loop may call
:meth:`CompactEngine.precompute_summary` in the background.  The summary call
consumes its own stream, so nothing reaches the frontend, and the result is
reused by :meth:`CompactEngine.compact` only when the exact compact request
still hashes to the same fingerprint (messages after budget fitting + compact
prompt + any ``[compact-directive]``); otherwise it is discarded.

Compact agent
-------------
The summarisation call uses the **same backend** as the main loop, but:
- Thinking is disabled
- No tools are offered
- The prompt is bounded to the provider window minus the summary slot

The summary is inserted as a pair of boundary messages:

    [role: compact_boundary]
    [role: user, is_compact_summary: true, content: <summary>]

Anchor protection
-----------------
The FIRST user message (task definition) and the LAST 4 complete turns
are never removed.  They are spliced into the compacted result after
the summary.

Boundary format
---------------
Messages carry an ``is_compact_boundary`` marker so the frontend can
render a visual divider, and ``is_compact_summary`` so the model can
distinguish the summary from real user input.
"""

import hashlib
import json
import time
from typing import Any

# Re-export compaction helpers (backward-compat: external code imports them
# from this module).  Kept explicit (not ``import *``) so static analysis
# can see every name the engine orchestrates.
from encre.compact._compaction import (  # noqa: F401
    _ANALYSIS_BLOCK_RE,
    _COMPACT_PROMPT,
    _PRIMARY_REQUEST_RE,
    _SUMMARY_BLOCK_RE,
    _SUMMARY_SECTION_REMINDER,
    _budget_fallback,
    _build_compacted,
    _build_native_compacted,
    _fit_text_to_tokens,
    _estimate_message_tokens,
    _generate_summary,
    _is_synthetic_user_message,
    _keep_recent_for_window,
    _prepare_compact_input,
    _sanitize_tool_groups,
    _SectionValidation,
    _segmented_rescue,
    _split_native_compaction_input,
    _validate_summary_sections,
    compact_summary_token_budget,
    extract_user_requirements,
)
from encre.logging_config import get_logger
from encre.utils.tokens import count_message_tokens

logger = get_logger("encre.compact")

# ── Thresholds ────────────────────────────────────────

AUTOCOMPACT_BUFFER_TOKENS = 13_000   # how far below the effective window we trigger
MICROCOMPACT_TRIGGER_RATIO = 0.55    # preventive cleanup only past this share of the window
MICROCOMPACT_CACHE_TTL_MINUTES = 30  # clear tool results older than this
MICROCOMPACT_KEEP_RECENT_TURNS = 5   # keep this many recent turns during microcompact
COMPACT_MAX_OUTPUT_TOKENS = 16_384   # max tokens for the summary response
# Headroom kept free when building the summarisation request: the history is
# trimmed to the provider window minus the summary slot and this safety gap.
COMPACT_INPUT_SAFETY_TOKENS = 4_000
MAX_CONSECUTIVE_COMPACT_FAILURES = 3  # circuit breaker
_PRE_COMPACT_CACHE_MAX_SESSIONS = 8   # LRU cap on archived pre-compact sessions

# Anti-thrash thresholds (Hermes/Claude autocompact port): a compaction that
# frees less than this fraction of the pre-compact token count is "ineffective";
# after two consecutive ineffective passes automatic compaction backs off.  A
# summary-LLM failure puts summarisation into this many seconds of cooldown.
_INEFFECTIVE_COMPACT_MIN_SAVE = 0.10
_COMPACT_FAILURE_COOLDOWN_SECONDS = 60.0
# Growth a context must show over the view a compaction just installed before
# automatic compaction may run again.  Without it, a compaction whose output
# is still above the trigger (the kept turns alone exceed it) re-fires on every
# loop iteration: each pass re-summarises the same irreducible content, wipes
# the model's working memory and burns one summary call per step.  Growth is
# compared on the message segment only (the per-request overhead is constant).
_RECOMPACT_GROWTH_TOKENS = 2_000
_RECOMPACT_GROWTH_RATIO = 0.05

# Background summary precompute.  When the live context enters the band
# [ratio * trigger, trigger) the loop may generate the summary ahead of the
# real compaction, so the expensive model call happens while the main model
# is still streaming instead of stalling the turn at the trigger.  The
# result is kept per session and reused only when the exact compact request
# (messages after budget fitting + the compact prompt + any directive) still
# hashes to the same fingerprint, and it is discarded once stale.
PRECOMPUTE_TRIGGER_RATIO = 0.85
_PRECOMPUTED_SUMMARY_TTL_SECONDS = 900.0
_PRECOMPUTED_CACHE_MAX_SESSIONS = 8

# Three-tier tool classification for microcompact:
#   CLEARABLE: large one-shot outputs, safe to wipe entirely
#   SUMMARIZABLE: outputs where the head/structure matters -- keep first 200 chars
#   PROTECTED: outputs that must NEVER be cleared (diffs, errors, patches)
CLEARABLE_TOOLS = frozenset({
    "web_search", "web_fetch", "pdf", "image",
    "spreadsheet", "document", "media",
})
SUMMARIZABLE_TOOLS = frozenset({
    "bash", "grep", "glob", "file_read", "file_write",
    "file_edit", "git", "lsp", "notebook", "database",
    "docker", "browser", "deploy",
    "test_runner", "lint_format",
})
PROTECTED_TOOLS = frozenset({
    "apply_patch",  # edits are irreplaceable
})


def compact_trigger_tokens(
    context_window: int,
    max_output_tokens: int = 32_768,
) -> int:
    """Return the single authoritative compaction trigger, in tokens.

    Mirrors Claude Code's autocompact math::

        effective = context_window - min(max_output_tokens, 32_768)
        trigger   = effective - buffer

    The buffer is 13K on large windows but scales down on small windows so
    an 8K model still gets a real ceiling instead of compacting every turn.
    This is the ONE place the trigger is computed; the pre-model phase, the
    post-tool check and the pipeline all call it.
    """
    if context_window <= 0:
        return 0
    effective = context_window - min(max_output_tokens, 32_768)
    buffer = min(AUTOCOMPACT_BUFFER_TOKENS, max(1_000, int(effective * 0.15)))
    return max(1, effective - buffer)


def is_over_compact_threshold(
    messages: list[dict[str, Any]],
    context_window: int,
    max_output_tokens: int = 32_768,
    extra_tokens: int = 0,
) -> bool:
    """Return True when the request size exceeds the compaction trigger.

    ``extra_tokens`` is the fixed per-request overhead (system prompt +
    tool schemas) absent from *messages*; ignoring it makes the trigger
    fire too late on memory-heavy agents.
    """
    if not messages or context_window <= 0:
        return False
    threshold = compact_trigger_tokens(context_window, max_output_tokens)
    return count_message_tokens(messages) + max(0, extra_tokens) > threshold


# ── Compact summary prompt ────────────────────────────────────

class CompactEngine:
    """Model-driven context compaction engine.

    Provides three levels:

    1. :meth:`microcompact` -- cheap, no API call.  Clears old tool results.
    2. :meth:`compact` -- the model reads the conversation and produces a
       structured summary.  This is the primary mechanism.
    3. :meth:`should_compact` -- pure token arithmetic: should we compact?

    The engine is designed to be called **before every API call** in the
    agent loop.  It does NOT modify session state -- it returns new
    message lists that the caller can choose to adopt.

    **Archive cache (host-side)**: Before compaction, original messages are
    kept in a bounded in-memory cache keyed by ``session_id`` (and the raw
    turns remain in the append-only session history).  Host/UI callers can
    read the latest snapshot via :meth:`get_archive`; the model is NOT given
    an archive-retrieval tool, so prompts must not promise that capability.
    """

    def __init__(self) -> None:
        """Initialise the compaction engine.

        Sets up the consecutive-failure counter used by the circuit
        breaker and the bounded in-memory pre-compact message cache exposed
        via :meth:`get_archive`.
        """
        self._failure_count = 0
        self._last_compact_turn = -1
        # Pre-compact message cache: maps session_id → list of original
        # messages before the most recent compaction.  Saved BEFORE compact
        # runs for host-side inspection/recovery via get_archive().  Capped
        # (LRU, oldest sessions evicted) so long-lived processes do not
        # accumulate full message lists forever.
        self._pre_compact_cache: dict[str, list[dict[str, Any]]] = {}
        # Anti-thrash guards (port of Hermes/Claude autocompact): consecutive
        # compactions that saved little (< _INEFFECTIVE_COMPACT_MIN_SAVE%) make
        # future automatic compactions skip until real progress, and summary-LLM
        # failures put summarisation into a cooldown window instead of retrying
        # immediately in a hot loop.
        self._ineffective_compaction_count = 0
        self._summary_failure_cooldown_until = 0.0
        # Message-segment token count of the view the last compaction installed.
        # Drives :meth:`should_skip_recompaction`; 0 means "nothing compacted
        # yet in this process", which disables the guard.
        self._last_output_tokens = 0
        # Precomputed summaries keyed by session id:
        # session_id -> (compact-request fingerprint, summary, created_at).
        self._precomputed_summaries: dict[str, tuple[str, str, float]] = {}

    def sanitize(
        self, messages: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Fix broken tool_call groups left by context trimming.

        Strips orphaned tool results and incomplete assistant tool_call
        blocks that would cause 400 errors from backends.
        """
        return _sanitize_tool_groups(messages)

    # ── Decision ───────────────────────────────────────

    def should_compact(
        self,
        messages: list[dict[str, Any]],
        context_window: int,
        max_output_tokens: int = 32_768,
        *,
        min_turns: int = 0,
        extra_tokens: int = 0,
    ) -> bool:
        """Return True if the token count exceeds the compact threshold.

        The threshold mirrors Claude Code's autocompact math::

            effective_window = context_window - min(max_output_tokens, 32_768)
            trigger           = effective_window - AUTOCOMPACT_BUFFER_TOKENS

        This fires BEFORE context is dangerously full so the model has
        headroom to consume the summary.  ``extra_tokens`` accounts for the
        fixed per-request overhead (system prompt + tool schemas) that is
        not part of *messages*; without it the trigger under-estimates the
        real request size and compaction starts too late.

        The decision is pure token arithmetic delegated to
        :func:`is_over_compact_threshold` (the single source of truth).  A
        two-message conversation holding one giant tool output must still
        compact, so no turn-count gate applies by default (``min_turns``
        stays for explicit callers).
        """
        if not messages:
            return False
        if min_turns and len(messages) < min_turns * 2:
            return False
        return is_over_compact_threshold(
            messages,
            context_window,
            max_output_tokens=max_output_tokens,
            extra_tokens=extra_tokens,
        )

    def note_compacted_tokens(self, tokens: int) -> None:
        """Record the message-segment size of the view a compaction installed.

        Called by every path that adopts a compaction result (pre-model phase,
        post-tool phase, ``/compact``, pipeline overlay), so the re-compaction
        guard sees the real output size regardless of which producer ran.
        """
        self._last_output_tokens = max(0, int(tokens))

    def should_skip_recompaction(
        self,
        messages: list[dict[str, Any]],
        *,
        growth_tokens: int = _RECOMPACT_GROWTH_TOKENS,
        growth_ratio: float = _RECOMPACT_GROWTH_RATIO,
    ) -> bool:
        """Return True when compacting again would only re-summarise the same view.

        The trigger is pure token arithmetic, so a compaction whose *output*
        still sits above it (the verbatim keep-window alone exceeds it) makes
        the next loop iteration decide to compact again -- on every step.
        Each pass re-summarises identical content: the model loses its working
        memory, and one summary call is burned per iteration.

        Compaction may therefore only re-run once the message segment grew
        past the last installed view by ``growth_tokens`` or ``growth_ratio``,
        whichever is larger.  The per-request overhead is excluded on both
        sides: it is constant, so it cannot be what a compaction removes.
        """
        if self._last_output_tokens <= 0 or not messages:
            return False
        allowed = self._last_output_tokens + max(
            growth_tokens, int(self._last_output_tokens * growth_ratio),
        )
        return count_message_tokens(messages) <= allowed

    def should_microcompact(
        self,
        messages: list[dict[str, Any]],
        context_window: int,
    ) -> bool:
        """Return True if microcompact could free meaningful space.

        Microcompact is a *preventive* cleanup that runs below the autocompact
        trigger: it clears tool outputs older than the recent window, which
        keeps the request cheap and delays the expensive summary.  It must
        stay below the trigger (roughly 64% on a 128K window) or it would
        never run; it must stay well above the old 40% mark so a session
        under no real pressure keeps its evidence intact.
        """
        if context_window <= 0:
            return False
        est = count_message_tokens(messages)
        return est > context_window * MICROCOMPACT_TRIGGER_RATIO

    def should_precompute(
        self,
        messages: list[dict[str, Any]],
        context_window: int,
        max_output_tokens: int = 32_768,
        *,
        extra_tokens: int = 0,
    ) -> bool:
        """Return True when a background summary precompute is worthwhile.

        The precompute band sits directly below the compaction trigger
        (``PRECOMPUTE_TRIGGER_RATIO`` of it).  Generating the summary here
        moves the expensive model call off the critical path: by the time
        the trigger fires, ``compact()`` only has to validate and assemble
        the cached result.

        Above the trigger, compaction itself runs -- no point precomputing a
        summary the authoritative pass is about to regenerate; below the
        band the summary would be stale long before it is used, so the call
        would be wasted.

        ``extra_tokens`` is the fixed per-request overhead (system prompt +
        tool schemas), mirroring :func:`is_over_compact_threshold`.
        """
        if not messages or context_window <= 0:
            return False
        threshold = compact_trigger_tokens(context_window, max_output_tokens)
        if threshold <= 0:
            return False
        size = count_message_tokens(messages) + max(0, extra_tokens)
        return threshold * PRECOMPUTE_TRIGGER_RATIO <= size < threshold

    # ── Precompute (summary ahead of the trigger) ──────────────────

    def _build_compact_request(
        self,
        messages: list[dict[str, Any]],
        backend: Any,
        system_prompt: str = "",
    ) -> tuple[list[dict[str, Any]], int, int]:
        """Build the exact summarisation request shared by every caller.

        Both the authoritative :meth:`compact` and the background
        :meth:`precompute_summary` must construct the request identically --
        the fingerprint that decides whether a precomputed summary is still
        valid is taken from this result.

        Returns:
            Tuple ``(compact_msgs, window, input_budget)``.
        """
        try:
            window = backend.context_window_size()
        except Exception:
            window = 0
        summary_slot = (
            min(COMPACT_MAX_OUTPUT_TOKENS, max(1, window // 4))
            if window > 0 else COMPACT_MAX_OUTPUT_TOKENS
        )
        input_budget = (
            max(2_000, window - summary_slot - COMPACT_INPUT_SAFETY_TOKENS)
            if window > 0 else 0
        )
        compact_msgs = _prepare_compact_input(
            messages, system_prompt, token_budget=input_budget,
        )
        return compact_msgs, window, input_budget

    @staticmethod
    def _compact_fingerprint(compact_msgs: list[dict[str, Any]]) -> str:
        """Hash the compact request so a cached summary can be validated.

        Any change to the fitted conversation, the compact prompt or a
        plugin/core ``[compact-directive]`` message changes the digest and
        invalidates the precomputed summary -- the summary must never be
        reused for content it did not read.
        """
        payload = json.dumps(
            compact_msgs, sort_keys=True, ensure_ascii=False, default=str,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    async def precompute_summary(
        self,
        messages: list[dict[str, Any]],
        backend: Any,
        *,
        system_prompt: str = "",
        enable_caching: bool = False,
        session_id: str = "",
    ) -> bool:
        """Generate a summary ahead of the compaction trigger.

        Best-effort: failures never touch the circuit breaker or the failure
        cooldown, because a speculative precompute must not change how the
        authoritative compaction behaves.  The stream is consumed locally by
        :func:`_generate_summary`, so nothing reaches the frontend (no
        spurious "thinking" text).

        Args:
            messages: Context messages to summarise.
            backend: Backend used for the summary call.
            system_prompt: System prompt that will accompany the compacting
                turn (part of the request shape).
            enable_caching: Whether prompt caching is active this turn.
            session_id: Session key for the per-session cache.

        Returns:
            ``True`` when a valid summary is cached for *session_id*.
        """
        if self._failure_count >= MAX_CONSECUTIVE_COMPACT_FAILURES:
            return False
        if getattr(backend, "supports_native_compaction", lambda: False)():
            # Native compaction runs one authoritative server call at
            # compaction time; speculating a local summary would be wasted.
            return False
        if time.time() < self._summary_failure_cooldown_until:
            return False
        compact_msgs, _window, _budget = self._build_compact_request(
            messages, backend, system_prompt,
        )
        fingerprint = self._compact_fingerprint(compact_msgs)
        cached = self._precomputed_summaries.get(session_id)
        if (
            cached is not None
            and cached[0] == fingerprint
            and time.time() - cached[2] < _PRECOMPUTED_SUMMARY_TTL_SECONDS
        ):
            return True
        summary_budget = compact_summary_token_budget(_window)
        try:
            summary = await _generate_summary(
                backend, compact_msgs, enable_caching=enable_caching,
                max_tokens=summary_budget,
            )
        except Exception as exc:
            logger.info("precompute failed: %s", exc)
            return False
        if not summary or len(summary) < 100:
            logger.info("precompute produced no usable summary")
            return False
        validation = _validate_summary_sections(summary)
        if not validation.critical_ok:
            logger.info(
                "precompute discarded (missing critical sections %s)",
                validation.missing,
            )
            return False
        summary = _fit_text_to_tokens(summary, summary_budget)
        self._precomputed_summaries.pop(session_id, None)
        self._precomputed_summaries[session_id] = (
            fingerprint, summary, time.time(),
        )
        while len(self._precomputed_summaries) > _PRECOMPUTED_CACHE_MAX_SESSIONS:
            oldest = next(iter(self._precomputed_summaries))
            self._precomputed_summaries.pop(oldest, None)
        logger.info(
            "precomputed summary ready session=%s chars=%d input=%dk",
            session_id or "-", len(summary),
            count_message_tokens(compact_msgs) // 1000,
        )
        return True

    def _take_precomputed_summary(
        self, session_id: str, fingerprint: str,
    ) -> str | None:
        """Return the cached summary only if it still matches *fingerprint*.

        The entry is consumed either way: a summary generated for a
        different request is worthless once the request changed, and keeping
        it would only mask the mismatch.
        """
        entry = self._precomputed_summaries.pop(session_id, None)
        if entry is None:
            return None
        cached_fingerprint, summary, created_at = entry
        if cached_fingerprint != fingerprint:
            logger.info("precomputed summary discarded (context changed)")
            return None
        if time.time() - created_at > _PRECOMPUTED_SUMMARY_TTL_SECONDS:
            logger.info("precomputed summary discarded (stale)")
            return None
        return summary

    def reset_precomputed(self, session_id: str | None = None) -> None:
        """Drop cached summaries for one session, or all of them."""
        if session_id is None:
            self._precomputed_summaries.clear()
        else:
            self._precomputed_summaries.pop(session_id, None)

    # ── Microcompact (no API call) ─────────────────────────────────

    async def microcompact(
        self,
        messages: list[dict[str, Any]],
        _context_window: int,
        keep_recent_turns: int = MICROCOMPACT_KEEP_RECENT_TURNS,
        protected_texts: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Clear old tool results to free cache-able space.

        Three-tier strategy (per-tool classification):
        - CLEARABLE:  full wipe → ``[Previous tool output cleared]``
        - SUMMARIZABLE: keep first 200 chars + length hint
        - PROTECTED:  never touch (apply_patch, etc.)

        Preserves:
        - System messages
        - All user messages
        - The last *keep_recent_turns* assistant messages and their tools
        - Tool results within the recent window
        - All PROTECTED tool outputs everywhere
        - Tool results whose content contains one of *protected_texts*
          (core-contributed evidence preservation; see
          ``VerificationLedger.preservation_notes``)

        Returns a NEW message list.  Does not mutate the input.
        """
        if len(messages) < keep_recent_turns * 2:
            return list(messages)

        # Evidence markers: any tool result carrying one of these snippets
        # is preserved verbatim.  Markers are truncated to 120 chars to keep
        # the substring scan cheap on long envelopes.
        markers = [
            t.strip()[:120] for t in (protected_texts or []) if str(t).strip()
        ]

        # Find the cutoff: the keep_recent_turns-th assistant from the end
        assistant_count = 0
        cutoff = 0
        for i in range(len(messages) - 1, -1, -1):
            if messages[i].get("role") == "assistant":
                assistant_count += 1
                if assistant_count >= keep_recent_turns:
                    cutoff = i
                    break

        if cutoff == 0:
            return list(messages)

        result: list[dict[str, Any]] = []
        cleared = 0
        summarised = 0
        for i, msg in enumerate(messages):
            if i < cutoff and msg.get("role") == "tool":
                tool_name = msg.get("name", "")
                # PROTECTED: never touch
                if tool_name in PROTECTED_TOOLS:
                    result.append(msg)
                    continue
                content = msg.get("content", "")
                if not isinstance(content, str) or len(content) <= 200:
                    result.append(msg)
                    continue
                # Evidence preservation: a tool result holding a protected
                # snippet (verification evidence, plan state) is never
                # cleared or summarised -- the post-compaction verify gates
                # still need it.
                if markers and any(m in content for m in markers):
                    result.append(msg)
                    continue
                new_msg = dict(msg)
                if tool_name in CLEARABLE_TOOLS:
                    new_msg["content"] = "[Previous tool output cleared]"
                    cleared += 1
                elif tool_name in SUMMARIZABLE_TOOLS:
                    # Keep first 200 chars + total length hint so the
                    # model can still see the head (often contains
                    # the matching line, error message, or file head)
                    head = content[:200]
                    tail = f"\n... [truncated; {len(content) - 200} chars cleared]"
                    new_msg["content"] = head + tail
                    summarised += 1
                else:
                    # Unknown tool: behave like SUMMARIZABLE (safe default)
                    head = content[:200]
                    tail = f"\n... [truncated; {len(content) - 200} chars cleared]"
                    new_msg["content"] = head + tail
                    summarised += 1
                result.append(new_msg)
                continue
            result.append(msg)

        if cleared or summarised:
            logger.info(
                "cleared=%d summarised=%d kept %d recent turns",
                cleared, summarised, keep_recent_turns,
            )
        return result

    # ── Traditional compact (model-driven) ─────────────────────────────

    async def compact(
        self,
        messages: list[dict[str, Any]],
        backend: Any,  # BaseBackend instance
        turn_count: int = 0,
        system_prompt: str = "",
        workspace_context: str = "",
        session_id: str = "",
        *,
        enable_caching: bool = False,
        force: bool = False,
        tools: list[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]] | None:
        """Run context compaction, preferring a provider-native checkpoint.

        Backends that advertise ``supports_native_compaction()`` are compacted
        server-side first (see :meth:`_try_native_compaction`); failures or
        non-shrinking results fall back to model-driven summarisation via
        *backend*.  Returns a new message list with:
        - System message preserved
        - Summary inserted as user message with ``is_compact_summary: True``
        - Last 2 turns preserved after the summary

        **Archive cache (host-side)**: Before compaction, the original messages
        are cached in ``_pre_compact_cache`` keyed by *session_id* for
        host-side inspection/recovery via :meth:`get_archive`.  The compacted
        result carries a truthful compaction notice: earlier turns are out of
        the active context and the model has no archive-retrieval tool, so it
        must re-read files or ask the user when a detail is missing.

        Returns ``None`` if summarisation fails (circuit breaker open,
        API error, etc.).
        """
        # The summary must stay small relative to the active model window;
        # otherwise compaction can leave a 128K model with a ~100K context.
        try:
            _initial_window = backend.context_window_size()
        except Exception:
            _initial_window = 0
        summary_budget = compact_summary_token_budget(_initial_window)
        # ── Anti-thrash guards (port of Hermes/Claude autocompact) ─────
        # Skip automatic compaction when recent compactions saved little (the
        # context is dominated by irreducible recent turns) or when the summary
        # LLM recently failed -- otherwise we burn LLM calls re-compacting the
        # same near-limit context in a hot loop.  ``force=True`` (reactive /
        # overflow recovery) bypasses these so a genuine overflow is always
        # handled.
        if not force:
            if self._ineffective_compaction_count >= 2:
                logger.warning(
                    "skipping -- %d consecutive ineffective compactions",
                    self._ineffective_compaction_count,
                )
                return _budget_fallback(
                    messages, backend.context_window_size(), keep_recent=8,
                )
            if time.time() < self._summary_failure_cooldown_until:
                logger.warning(
                    "skipping -- summary LLM in cooldown until %.1f",
                    self._summary_failure_cooldown_until,
                )
                return _budget_fallback(
                    messages, backend.context_window_size(), keep_recent=8,
                )

        if self._failure_count >= MAX_CONSECUTIVE_COMPACT_FAILURES:
            logger.warning(
                "circuit breaker open -- %d consecutive failures, "
                "attempting segmented rescue",
                self._failure_count,
            )
            # P1: circuit-breaker rescue -- before surrendering to budget
            # truncation, try to summarise in segments.  This is more
            # likely to succeed because each segment is smaller and less
            # likely to hit a context-overflow error.
            rescued = await _segmented_rescue(
                messages, backend, self._failure_count, summary_budget=summary_budget,
            )
            if rescued is not None:
                self._failure_count = 0
                return rescued
            # Final fallback: keep more recent turns than the legacy
            # 4-turn budget so we lose less middle context.
            logger.warning(
                "segmented rescue failed -- falling back to "
                "extended budget truncation",
            )
            return _budget_fallback(messages, backend.context_window_size(), keep_recent=8)

        # Save pre-compact messages to archive cache BEFORE compaction
        if session_id:
            # LRU refresh: re-insert so recency order is maintained, then
            # evict the oldest sessions beyond the cap.
            self._pre_compact_cache.pop(session_id, None)
            self._pre_compact_cache[session_id] = list(messages)
            while len(self._pre_compact_cache) > _PRE_COMPACT_CACHE_MAX_SESSIONS:
                oldest = next(iter(self._pre_compact_cache))
                self._pre_compact_cache.pop(oldest, None)

        # Provider-native compaction: one server-side call yields a signed
        # block / encrypted checkpoint that we replay verbatim, preferring it
        # over the local summariser whenever the provider supports it.  Any
        # failure or non-shrinking result falls through to the local path.
        native_compacted = await self._try_native_compaction(
            messages,
            backend,
            window=_initial_window,
            summary_budget=summary_budget,
            workspace_context=workspace_context,
            tools=tools,
            turn_count=turn_count,
        )
        if native_compacted is not None:
            return native_compacted

        # Build the compact prompt -- strip images/documents and BOUND the
        # request to the provider window.  The old implementation sent the
        # whole history plus the prompt: on a small-window model (or a 1M
        # session switched to a 128K model) the summarisation call itself
        # overflowed, every attempt 400'd, and the session fell back to
        # blunt truncation -- the "compaction failed" the user sees.
        compact_msgs, _window, _input_budget = self._build_compact_request(
            messages, backend, system_prompt,
        )

        est = count_message_tokens(compact_msgs)
        logger.info(
            "starting turn=%d input=%dk budget=%dk window=%dk failures=%d",
            turn_count, est // 1000, _input_budget // 1000,
            _window // 1000, self._failure_count,
        )

        # A background precompute may already have summarised this exact
        # request (fingerprint over the fitted messages + compact prompt +
        # any plugin directive).  Reuse it and skip the model call; a
        # mismatched or stale entry is consumed and discarded by the getter.
        fingerprint = self._compact_fingerprint(compact_msgs)
        summary = self._take_precomputed_summary(session_id, fingerprint)
        _reused_precomputed = summary is not None
        if summary is not None:
            logger.info(
                "reusing precomputed summary turn=%d chars=%d",
                turn_count, len(summary),
            )
        else:
            try:
                summary = await _generate_summary(
                    backend, compact_msgs, enable_caching=enable_caching,
                    max_tokens=summary_budget,
                )
            except Exception as exc:
                logger.warning("API call failed: %s", exc, exc_info=True)
                self._failure_count += 1
                # P1: try segmented rescue before plain budget fallback
                rescued = await _segmented_rescue(
                messages, backend, self._failure_count, summary_budget=summary_budget,
            )
                if rescued is not None:
                    self._failure_count = 0
                    return rescued
                return _budget_fallback(messages, backend.context_window_size(), keep_recent=8)

        if not summary or len(summary) < 100:
            logger.warning("empty or too-short summary (%d chars)",
                           len(summary) if summary else 0)
            self._failure_count += 1
            rescued = await _segmented_rescue(
                messages, backend, self._failure_count, summary_budget=summary_budget,
            )
            if rescued is not None:
                self._failure_count = 0
                return rescued
            return _budget_fallback(messages, backend.context_window_size(), keep_recent=8)

        # P2: structural check.  Only the sections that carry the binding
        # information (intent, every user message, current work) are
        # mandatory; a missing "Key Technical Concepts" heading is cosmetic
        # and must not throw away an otherwise usable summary.  One reminder
        # retry at most -- a retry loop in a near-limit context is exactly
        # what stalls compaction and produces repeated turns.  A precomputed
        # summary already passed the critical-section check when it was
        # generated, so it is reused as-is: a cosmetic missing heading must
        # not reintroduce the synchronous model call the precompute removed.
        validation = _validate_summary_sections(summary)
        if not validation.ok and not _reused_precomputed:
            logger.info(
                "summary missing sections %s -- one reminder retry",
                validation.missing,
            )
            try:
                retry_summary = await _generate_summary(
                    backend, compact_msgs, extra_instruction=_SUMMARY_SECTION_REMINDER,
                    enable_caching=enable_caching, max_tokens=summary_budget,
                )
                if retry_summary and len(retry_summary) >= 100:
                    retry_validation = _validate_summary_sections(retry_summary)
                    improved = len(retry_validation.missing) < len(validation.missing)
                    if retry_validation.ok or improved:
                        summary = retry_summary
                        validation = retry_validation
            except Exception as retry_exc:
                logger.warning("section-reminder retry failed: %s", retry_exc)
        if not validation.critical_ok:
            # The summary cannot be used to resume work (no intent / no user
            # messages / no current state).  Try a segmented pass, then a
            # budget fallback -- accepting it would silently lose the task.
            logger.warning(
                "summary lacks critical sections %s -- rescuing",
                validation.missing,
            )
            self._failure_count += 1
            rescued = await _segmented_rescue(
                messages, backend, self._failure_count, summary_budget=summary_budget,
            )
            if rescued is not None:
                self._failure_count = 0
                return rescued
            return _budget_fallback(messages, backend.context_window_size(), keep_recent=8)

        self._failure_count = 0
        self._last_compact_turn = turn_count
        # Enforce the summary budget even if the model ignored the prompt.
        _budgeted = _fit_text_to_tokens(summary, summary_budget)
        if _budgeted != summary:
            logger.info(
                "summary trimmed %d -> %d chars (budget %d tokens)",
                len(summary), len(_budgeted), summary_budget,
            )
            summary = _budgeted

        # P5: scrub stale architecture-contract blocks out of the summary.
        # The system prompt carries the binding "Architecture Contract" block;
        # compaction may snapshot it into the summary, and once a newer
        # contract supersedes it the stale copy must not survive -- otherwise
        # the model anchors on outdated architecture after compacting.
        try:
            from encre.modes.architecture_contract import scrub_contract_mentions
            scrubbed = scrub_contract_mentions(summary)
            if scrubbed and scrubbed != summary:
                logger.info("scrubbed stale contract block from summary (chars %d->%d)",
                            len(summary), len(scrubbed))
                summary = scrubbed
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
        # Build the compacted message list
        try:
            _window_tokens = backend.context_window_size()
        except Exception:
            _window_tokens = 0
        # Retain the recent verbatim tail within ~16% of the window, matching
        # the reference compaction backends; below that everything old is
        # summarised by the model.
        tail_budget = int(_window_tokens * 0.16) if _window_tokens > 0 else 0
        compacted = _build_compacted(
            messages, summary, workspace_context, system_prompt, session_id,
            tail_token_budget=tail_budget,
        )
        new_est = count_message_tokens(compacted)
        # A compaction must never grow or barely shrink the context.  Short
        # sessions with a few huge messages kept their entire tail verbatim,
        # so "27% -> 28%" happened.  Fall back to the summary-only view
        # (system + summary + archive hint) whenever the tail-preserving
        # result fails to save at least 10%.
        if est > 0 and (
            new_est >= est
            or (_window_tokens > 0 and new_est > int(_window_tokens * 0.40))
            or (est - new_est) / est < _INEFFECTIVE_COMPACT_MIN_SAVE
        ):
            summary_only = _build_compacted(
                messages, summary, workspace_context, system_prompt, session_id,
                summary_only=True,
            )
            summary_only_est = count_message_tokens(summary_only)
            if summary_only_est < new_est:
                compacted = summary_only
                new_est = summary_only_est
                logger.info(
                    "summary-only fallback applied turn=%d tokens %dk->%dk",
                    turn_count, est // 1000, new_est // 1000,
                )
        logger.info(
            "done turn=%d msgs %d->%d tokens %dk->%dk "
            "(summary %d chars, sections %d/%d)",
            turn_count, len(messages), len(compacted),
            est // 1000, new_est // 1000, len(summary),
            len(validation.found), 9,
        )

        # ── Post-compact fit check + ineffective tracking (Hermes port) ──
        try:
            _window = backend.context_window_size()
        except Exception:
            _window = 0
        self._record_compaction_result(est, new_est, _window)

        return compacted

    async def _try_native_compaction(
        self,
        messages: list[dict[str, Any]],
        backend: Any,
        *,
        window: int,
        summary_budget: int,
        workspace_context: str,
        tools: list[dict[str, Any]] | None,
        turn_count: int,
    ) -> list[dict[str, Any]] | None:
        """Run provider-native compaction and build its replayable view.

        Older messages are sent to the provider; the latest real user turn
        (and whatever else fits in the recent-tail budget) stays verbatim
        after the checkpoint so a pending request still has its instruction.
        The provider's opaque record is persisted on the synthetic boundary
        message and projected verbatim by the matching backend.  Returns
        ``None`` (caller uses the local summary path) when native compaction
        is unsupported, fails, returns no usable record, or does not shrink.
        """
        if not getattr(backend, "supports_native_compaction", lambda: False)():
            return None
        tail_budget = int(window * 0.16) if window > 0 else 0
        older, tail = _split_native_compaction_input(
            messages, tail_token_budget=tail_budget,
        )
        if not any(msg.get("role") != "system" for msg in older):
            return None
        try:
            result = await backend.native_compact(
                older,
                max_tokens=summary_budget,
                tools=tools,
            )
        except Exception as exc:
            logger.info("native compaction unavailable: %s", exc)
            return None
        if result is None or not getattr(result, "is_valid", lambda: False)():
            return None
        try:
            record = result.to_record()
        except Exception:
            return None
        if not isinstance(record, dict):
            return None
        system_messages = [
            msg for msg in messages if msg.get("role") == "system"
        ]
        compacted = _build_native_compacted(
            system_messages,
            record,
            str(getattr(result, "summary", "") or ""),
            tail,
            workspace_context=workspace_context,
        )
        before = count_message_tokens(messages)
        after = count_message_tokens(compacted)
        if before > 0 and after >= before:
            logger.info(
                "native compaction did not shrink context (%dk -> %dk)",
                before // 1000, after // 1000,
            )
            return None
        self._failure_count = 0
        self._last_compact_turn = turn_count
        try:
            effective_window = int(backend.context_window_size() or 0)
        except Exception:
            effective_window = 0
        self._record_compaction_result(before, after, effective_window)
        logger.info(
            "native compaction done turn=%d msgs %d->%d tokens %dk->%dk protocol=%s",
            turn_count, len(messages), len(compacted), before // 1000,
            after // 1000, getattr(result, "protocol", ""),
        )
        return compacted

    def _record_compaction_result(
        self,
        before_tokens: int,
        after_tokens: int,
        window: int,
    ) -> None:
        """Update ineffective-compaction tracking for one installed view."""
        _save_ratio = (before_tokens - after_tokens) / before_tokens if before_tokens else 0.0
        if after_tokens >= window > 0:
            logger.warning(
                "result still over context %dk >= %dk -- treating as ineffective",
                after_tokens // 1000, window // 1000,
            )
            self._ineffective_compaction_count += 1
            self._summary_failure_cooldown_until = time.time() + _COMPACT_FAILURE_COOLDOWN_SECONDS
        elif _save_ratio < _INEFFECTIVE_COMPACT_MIN_SAVE:
            logger.warning(
                "saved only %.1f%% (ineffective) -- streak=%d",
                _save_ratio * 100, self._ineffective_compaction_count + 1,
            )
            self._ineffective_compaction_count += 1
        else:
            self._ineffective_compaction_count = 0

    def get_archive(self, session_id: str) -> list[dict[str, Any]] | None:
        """Retrieve pre-compact messages for *session_id* from the archive cache.

        Returns ``None`` if no archive exists for this session.
        """
        return self._pre_compact_cache.get(session_id)

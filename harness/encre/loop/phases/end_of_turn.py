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

__doc__ = """End-of-turn phase: the turn tail of the former monolithic ``_run_impl``.

Extracted verbatim from the recovery phase module.  Contains the budget
grace call, the turn counter, repetitive tool-call detection + guardrail
ladder, telemetry, evolution reflection, turn-end hooks, rollback commit
and terminal cleanup.
"""


import asyncio
import contextlib
import re
import time
from collections import Counter
from typing import TYPE_CHECKING, Any

from encre.capabilities.process import TerminalSessionManager
from encre.events.lifecycle import TurnEnded
from encre.features import adapters as _features
from encre.logging_config import get_logger
from encre.loop.phase_api import LoopPhase, PhaseContext, PhaseResult
from encre.loop.stability import BudgetState, build_grace_message
from encre.loop.turn_ctx import TurnContext
from encre.loop.turn_state.transition import TurnTransition
from encre.prompts.loader import PromptLoader
from encre.utils.backend_clone import thinking_off_clone as _thinking_off_clone
from encre.utils.loop_helpers import (
    _GUARDRAIL_BLOCK_AFTER,
    _GUARDRAIL_HALT_AFTER,
    _GUARDRAIL_WARN_AFTER,
    _NO_PROGRESS_AFTER,
    _STUCK_LOOP_THRESHOLD,
    _VERIFY_TOOL_NAMES,
    _canonical_tool_signature,
    _is_idempotent_tool,
    _result_digest,
    _summarize_verify_result,
    tool_call_name,
)
from encre.utils.tokens import estimate_tokens
from encre.utils.verification_ledger import (
    _extract_exit_code,
    classify_verification_outcome,
)

if TYPE_CHECKING:
    # Annotation-only: ``Experience`` is resolved at runtime through
    # :mod:`encre.features.adapters`, the declared feature seam.
    from encre.memdir.judgment import Experience

logger = get_logger(__name__)

# Cap for the guardrail counters: both are consecutive-turn signals, so
# entries for signatures that stopped repeating are dead weight in a long
# session.  When a counter exceeds this many entries, the oldest (least
# recently touched) entries are evicted.
_GUARDRAIL_COUNT_MAX_ENTRIES = 128

# Model-assisted memory gate.  The significance judge's math threshold is a
# cheap pre-filter; this prompt is the final arbiter.  The model MUST answer
# with a single worth score and nothing else -- thinking is force-disabled on
# the scorer backend clone and the prompt forbids any explanation.
# Language-neutral: it names content CATEGORIES, never vocabulary.
# Text lives in ``prompts/memdir/memory_scorer.prompt`` so prompt copy is never
# hardcoded in Python, like every other prompt in the system.
_MEMORY_SCORER_PROMPT = PromptLoader().load("memory_scorer", category="memdir")

#: Minimum worth score (0.0-1.0) for a math-approved candidate to be kept.
_MEMORY_SCORE_KEEP_THRESHOLD = 0.5


# Precompiled: called once per turn on the raw model answer.
_SCORE_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")


def _parse_memory_score(text: str) -> float:
    """Extract the model's worth score from its answer.

    Tolerates 0-10 and 0-100 answer scales by normalising down to 0.0-1.0.
    An unparsable answer returns 0.0: the model gate is mandatory, so an
    answer without any score is an unverified candidate and must not be
    written -- a silent fail-open here is exactly how junk memories flood
    the graph.

    Args:
        text: The raw model answer (expected to be just a number).

    Returns:
        The clamped worth score in ``[0.0, 1.0]``.
    """
    match = _SCORE_NUMBER_RE.search(text or "")
    if not match:
        return 0.0
    value = float(match.group())
    if value > 1.0:
        value /= 10.0 if value <= 10.0 else 100.0
    return min(1.0, max(0.0, value))


def _make_memory_verifier(backend: Any):
    """Build the model-assisted verifier injected into the significance judge.

    EVERY candidate that cleared the math threshold gets its own bounded,
    non-streaming call to the currently active model (a thinking-disabled
    clone of the loop's backend), and the model answers with exactly one
    worth score: higher = more worth remembering, lower = less.  Candidates
    scoring below :data:`_MEMORY_SCORE_KEEP_THRESHOLD` are dropped; anything
    else passes through unchanged.

    The gate is fail-closed -- verification is mandatory, never advisory.
    A missing scorer, a failed score call or an unparsable answer all drop
    the candidate: a fail-open degradation here is how raw tool output and
    conversation noise flood the memory graph with worthless nodes.  The
    math pre-filter stays cheap and offline; the model is the arbiter of
    what actually persists.
    """
    scorer = _thinking_off_clone(backend)

    async def verify(candidates: list[Any]) -> list[Any]:
        if not candidates:
            return candidates
        if scorer is None:
            logger.warning(
                "memory verifier unavailable; dropping %d candidate(s)",
                len(candidates),
            )
            return []
        from encre.contracts.ports import ModelPort
        from encre.model_gateway import create_model_port

        gateway: ModelPort = create_model_port(scorer)
        out: list[Any] = []
        for candidate in candidates:
            try:
                messages = [
                    {"role": "system", "content": _MEMORY_SCORER_PROMPT},
                    {"role": "user", "content": str(candidate.content or "")[:500]},
                ]
                full_text = await gateway.complete(messages, max_tokens=16)
                score = _parse_memory_score(full_text)
            except Exception as _score_exc:
                logger.warning(
                    "memory score call failed (%s); dropping candidate content=%r",
                    type(_score_exc).__name__,
                    str(candidate.content or "")[:80],
                )
                score = 0.0
            if score >= _MEMORY_SCORE_KEEP_THRESHOLD:
                out.append(candidate)
            else:
                logger.debug(
                    "memory candidate dropped by model score={:.2f} content={!r}",
                    score,
                    str(candidate.content or "")[:80],
                )
        return out

    return verify


def _prune_recent_entries(
    counts: dict[str, int],
    max_entries: int = _GUARDRAIL_COUNT_MAX_ENTRIES,
) -> None:
    """Evict the oldest entries when ``counts`` exceeds ``max_entries``.

    Callers pop-and-reinsert on every update, so dict insertion order
    reflects recency; dropping from the front evicts stale entries first.
    """
    excess = len(counts) - max_entries
    if excess <= 0:
        return
    for key in list(counts.keys())[:excess]:
        counts.pop(key, None)


async def _cleanup_terminal_sessions() -> None:
    """Kill all persistent terminal sessions from the finished turn."""
    with contextlib.suppress(Exception):
        await TerminalSessionManager.instance().cleanup_all()


class PhaseEndOfTurnMixin:
    """Turn tail bookkeeping for one agent turn."""

    async def _phase_end_of_turn(self, t: TurnContext, *, final_exit: bool = False) -> None:
        """Turn tail: grace call, guardrail ladder, telemetry, bookkeeping.

        Args:
            t: The shared turn context.
            final_exit: True when converged from a ``TurnExit`` that already
                ended the run (normal text-only finish); skips scheduling a
                budget grace message that would have no follow-up model call.

        Returns:
            None.  Sets ``t.do_break`` when the guardrail ladder halts the
            session (mirrors the original ``break`` statement).
        """
        t.end_of_turn_done = True
        # ── Budget grace call ─────────────────────────────────────
        # When the token budget is exhausted, give the model one final
        # call to wrap up.  Mirrors Hermes agent's budget grace call.
        if t.backend_usage and not t.budget_usage_accounted:
            t.budget_usage_accounted = True
            self._budget_state.add_usage(
                t.backend_usage.get("output_tokens", 0)
                + t.backend_usage.get("input_tokens", 0)
            )
            self.session.metadata[BudgetState.META_KEY] = self._budget_state.checkpoint()
        if (
            not final_exit
            and self._budget_state.is_exhausted
            and self._budget_state.can_grace
        ):
            self._budget_state.use_grace()
            if self._state is not None:
                self._state.transitions.record(
                    TurnTransition.BUDGET_GRACE,
                    turn=self.session.turn_count,
                    detail=f"used={self._budget_state.used_tokens}/{self._budget_state.max_tokens}",
                )
            logger.info("budget exhausted, using grace call turn=%d", self.session.turn_count)
            self.session.add_message("user", build_grace_message(), is_synthetic=True)
            self._budget_state.grace_enabled = False

        # Don't yield an assistant_boundary here -- doing so makes the frontend
        # split the response into separate bubbles after every tool-calling
        # turn.  All model output within a single user turn (including post-tool
        # follow-ups) stays in one assistant message on both session and UI.

        self.session.turn_count += 1
        # A completed model/tool iteration re-arms the per-turn retry budget
        # for the next iteration.  Retry iterations skip this phase, so their
        # spent budget stays charged until they either recover or stop.
        self.recovery_engine.budget.reset_turn()
        # The turn is over: hand the next (independent) turn its own tool-call
        # id namespace.  Retry paths that skip this phase (END_TURN/EXIT) keep
        # the current token on purpose so a re-issued call reuses its card.
        t.rotate_tool_id_token()
        # Clean turn end: drop the turn-resume checkpoint.  A surviving marker
        # past this point would wrongly tell the next turn start that steps
        # are pending when the turn actually finished cleanly.
        self.session.clear_tool_resume()
        turn_latency = (time.time() - t.turn_start) * 1000

        # ── Repetitive tool-call loop detection + guardrail ladder ──
        # Detect when the model is genuinely stuck: same tool+args across
        # consecutive turns.  Different queries with the same tool name
        # (e.g. web_search with different queries) are fine.
        # Escalation (port of Hermes tool_guardrails.py):
        #   warn  (>= _GUARDRAIL_WARN_AFTER)  -> inject guidance
        #   block (>= _GUARDRAIL_BLOCK_AFTER) -> feed a synthetic error
        #   halt  (>= _GUARDRAIL_HALT_AFTER)  -> hard-stop the turn
        turn_sigs: list[str] = []
        _canonical = _canonical_tool_signature
        _turn_sigs_set: set[str] = set()
        _turn_sig_names: dict[str, str] = {}
        for tc in t.assistant_tool_calls:
            func = tc.get("function", {})
            func = func if isinstance(func, dict) else {}
            name = tool_call_name(tc)
            args_raw = func.get("arguments", tc.get("arguments", ""))
            # Normalize whitespace so formatting differences (newlines vs
            # single-line JSON, extra indentation) don't hide a true repeat.
            args_key = ("".join((args_raw or "").split()))[:80]
            turn_sigs.append(f"{name}:{args_key}")
            # Canonical-hash fingerprint for the guardrail ladder.  Only
            # consecutive-turn repeats accumulate: a signature that did not
            # appear on the previous turn resets to 1, so legitimate but
            # scattered use of a common tool never triggers a false halt.
            sig = _canonical(name, args_raw)
            _turn_sigs_set.add(sig)
            _turn_sig_names[sig] = name
            if sig in self._guardrail_prev_sigs:
                _prev = self._guardrail_call_counts.get(sig, 1)
                # pop+reinsert marks the signature as recently touched so
                # the prune below never evicts an active repeat streak.
                self._guardrail_call_counts.pop(sig, None)
                self._guardrail_call_counts[sig] = _prev + 1
            else:
                self._guardrail_call_counts.pop(sig, None)
                self._guardrail_call_counts[sig] = 1
        self._guardrail_prev_sigs = _turn_sigs_set
        # Bound the counter: entries for signatures that stopped repeating
        # would otherwise accumulate unboundedly across a long session.
        _prune_recent_entries(self._guardrail_call_counts)
        if turn_sigs:
            self._recent_tool_names.append(tuple(turn_sigs))
            if len(self._recent_tool_names) > 20:
                self._recent_tool_names.pop(0)

            # No-progress detection for idempotent read-only tools: when
            # the same tool returns a byte-identical result on repeat, the
            # model is re-reading the same data (a stall), even if the args
            # differ cosmetically.
            for p in t.prepared:
                pname = p.get("name", "")
                # A verification tool's evidence is judged from its *real*
                # outcome signal (exit code / failure count / ok flag), never
                # from "the command executed without a tool error": a pytest
                # run reporting 50 failures exits cleanly as far as the tool
                # layer is concerned and must be recorded as FAILED evidence.
                # Unparseable results fail closed (recorded as not passed).
                if pname in _VERIFY_TOOL_NAMES and not p.get("skip"):
                    _vresult = str(p.get("result", ""))
                    _voutcome = classify_verification_outcome(pname, _vresult)
                    _vexit = _extract_exit_code(_vresult)
                    if _voutcome is None:
                        _vpassed, _vdetail = False, "unparseable result"
                    else:
                        _vpassed, _vdetail = _voutcome
                    self._verif_ledger.record_verification(
                        pname, _vpassed,
                        summary=_summarize_verify_result(pname, _vresult, _vpassed),
                        exit_code=_vexit,
                        detail=_vdetail,
                    )
                # Plan-Do-Review (WORKSPACE): record the tool call against
                # the current step so lightweight review can judge step
                # completion from real tool outcomes, not narrative.
                if self._pdr_active and not p.get("skip"):
                    self._pdr.record_tool_call(
                        turn=self.session.turn_count,
                        tool_name=pname,
                        args=p.get("args") or {},
                        result=str(p.get("result", "")),
                        is_error=bool(p.get("is_error", False)),
                    )
                if _is_idempotent_tool(pname) and not p.get("is_error"):
                    pdigest = _result_digest(str(p.get("result", "")))
                    _dkey = f"{pname}:{pdigest}"
                    if self._guardrail_no_progress_digests.get(pname) == pdigest:
                        _prev_np = self._guardrail_no_progress_counts.get(_dkey, 0)
                        # pop+reinsert keeps recency ordering for the prune.
                        self._guardrail_no_progress_counts.pop(_dkey, None)
                        self._guardrail_no_progress_counts[_dkey] = _prev_np + 1
                    else:
                        self._guardrail_no_progress_counts.pop(_dkey, None)
                        self._guardrail_no_progress_counts[_dkey] = 1
                    self._guardrail_no_progress_digests[pname] = pdigest
                    if self._guardrail_no_progress_counts.get(_dkey, 0) >= _NO_PROGRESS_AFTER:
                        logger.warning(
                            "idempotent tool %s returned identical result %dx "
                            "turn=%d -- no progress, injecting guidance",
                            pname, self._guardrail_no_progress_counts[_dkey],
                            self.session.turn_count,
                        )
                        p["result"] = (
                            f"{p.get('result', '')}\n\n[NO-PROGRESS] `{pname}` returned "
                            "an identical result on repeated calls with no state change. "
                            "Stop re-reading the same data and choose a different action."
                        )

            # Bound the no-progress counter the same way as the call counter.
            _prune_recent_entries(self._guardrail_no_progress_counts)

            # Detect repetitive tool-loops even when tools are failing:
            # a model stuck re-invoking the same tool+args (often the
            # exact failing call) is the most common runaway scenario,
            # and _record_stuck_event only injects guidance -- it never
            # aborts -- so firing on error turns is safe and desirable.
            if len(self._recent_tool_names) >= _STUCK_LOOP_THRESHOLD:
                # Light-tier models settle into identical-call loops faster
                # and dig deeper per lap, so trip them earlier.
                _thr = 4 if self._model_profile().is_light else _STUCK_LOOP_THRESHOLD
                # Count each distinct signature across the window so that an
                # alternating pattern (A,B,A,B,...) is caught as stuck, not
                # just a strictly-consecutive repeat.
                recent = self._recent_tool_names[-_thr:]
                _counts = Counter(recent)
                _repeated_sig, _repeated_count = _counts.most_common(1)[0]
                if _repeated_count >= _thr:
                    logger.warning(
                        "repetitive tool-loop: %s x%d turn=%d",
                        _repeated_sig, _repeated_count, self.session.turn_count,
                    )
                    self._record_stuck_event(_repeated_sig)
                    self._set_task_stage("discover", reason="stuck loop recovery")
                    self._refresh_working_set(t.prompt, t.prepared)

            # Guardrail escalation on the most-repeated canonical signature.
            if self._guardrail_call_counts:
                _top_sig, _top_count = max(
                    self._guardrail_call_counts.items(), key=lambda kv: kv[1],
                )
                if _top_count >= _GUARDRAIL_HALT_AFTER and not self._guardrail_halt:
                    # Last resort for a stuck light-tier model before killing
                    # the turn: escalate to a stronger model the user already
                    # configured (one-shot per session; the escalation clears
                    # the detection windows so the new model starts clean).
                    if self._try_tier_escalation(
                        f"guardrail halt: {_top_sig} x{_top_count}"
                    ):
                        logger.warning(
                            "guardrail HALT bypassed via tier escalation, turn continues"
                        )
                    else:
                        self._guardrail_halt = True
                        logger.error(
                            "guardrail HALT: %s called %dx -- stopping turn %d",
                            _top_sig, _top_count, self.session.turn_count,
                        )
                        self._record_stuck_event((_top_sig,))
                        self._set_task_stage("discover", reason="guardrail halt")
                        t.do_break = True
                        return
                if _top_count >= _GUARDRAIL_BLOCK_AFTER:
                    # Feed a synthetic block result so the model sees the call
                    # was refused rather than silently looping again.
                    _blocked_name = _turn_sig_names.get(_top_sig, "")
                    for p in t.prepared:
                        if _blocked_name and p.get("name") == _blocked_name:
                            p["result"] = (
                                f"[GUARDRAIL-BLOCK] `{_blocked_name}` has been called "
                                f"{_top_count} times in a loop and is blocked. Stop invoking "
                                "this identical call; choose a different tool or action."
                            )
                    logger.warning(
                        "guardrail BLOCK: %s called %dx turn=%d",
                        _top_sig, _top_count, self.session.turn_count,
                    )
                elif _top_count >= _GUARDRAIL_WARN_AFTER:
                    logger.warning(
                        "guardrail WARN: %s called %dx turn=%d",
                        _top_sig, _top_count, self.session.turn_count,
                    )
                    self._record_stuck_event((_top_sig,))

        if not t.backend_usage:
            _input_est = estimate_tokens(t.prompt or "")
            _output_est = estimate_tokens(t.assistant_content or "")
            t.backend_usage = {"input_tokens": _input_est, "output_tokens": _output_est}
        self._emit_turn_metrics(
            turn_number=self.session.turn_count,
            event_count=t.turn_events,
            latency_ms=turn_latency,
            token_usage=t.backend_usage,
            model=getattr(self.backend, "model", "") or self.config.model,
            channel=self._state_mgr.get("channel", "normal"),
        )

        # Evolution: reflex + meta-cognition
        tool_outcomes: list[dict[str, Any]] = [
            {
                "tool_name": p.get("name", ""),
                "is_error": bool(p.get("is_error") or (p.get("skip") and p.get("error"))),
                "semantic_type": p.get("semantics", {}).get("semantic_type", ""),
            }
            for p in t.prepared
        ]
        self._maybe_record_turn_summary(t.prompt, t.prepared, tool_outcomes)
        self._refresh_working_set(t.prompt, t.prepared)
        self.reflex.reflect(
            turn_number=self.session.turn_count,
            tool_results=tool_outcomes,
            turn_latency_ms=turn_latency,
        )
        self.meta.assess_turn(
            prompt=t.prompt,
            tool_results=tool_outcomes,
        )

        # Evolution: pair a surviving answer with any pending rejection so a
        # rollback -> re-answer sequence becomes a lesson.  The turn ending
        # cleanly (no rollback since it started) is the "second attempt half"
        # of the signal.  Best effort; never blocks the turn.
        if not getattr(t, "was_rolled_back", False):
            try:
                from encre.features.adapters import get_shared_lesson_store
                get_shared_lesson_store().note_accepted_answer(
                    t.prompt, t.assistant_content or "",
                )
            except Exception:
                logger.debug("exception suppressed", exc_info=True)

        # ── Diurnal autonomy (strict sidecar, user path untouched) ──
        # Record the activity timestamp on the shared governor (a user turn
        # is both the idle-clock reset and the engagement signal for past
        # autonomous runs) and ensure this loop's heartbeat task is running.
        # Both calls are additive, non-blocking and failure-isolated: any
        # autonomy-side fault logs and moves on, never affecting the turn.
        _engine = self.evolution_engine
        _proactive = getattr(_engine, "proactive", None) if _engine is not None else None
        if _proactive is not None:
            try:
                _proactive.note_activity()
            except Exception:
                logger.debug("exception suppressed", exc_info=True)
            try:
                _features.get_shared_autonomy_governor(self.evolution_engine).ensure_started()
            except Exception:
                logger.debug("exception suppressed", exc_info=True)

        await self.hook_system.emit_turn_end(self.session.turn_count)
        self.event_stream.publish(TurnEnded(
            turn=self.session.turn_count, event_count=t.turn_events,
        ))
        # Trigger background review every N turns (fire-and-forget)
        if self.reviewer is not None:
            self._turn_end_reviewer_task = asyncio.create_task(self.reviewer.on_turn_end(self))
        # Significance judgment -- the ONLY path into memory.  This phase
        # never writes memory itself: it collects this turn's experiences,
        # hands them to the judge as a background task, and lets the judge
        # publish `memory_candidate` events on the event backbone.  Anything
        # below the threshold is dropped silently (no event, no write).
        self._dispatch_significance_judgment(t)
        # Behaviour -> safety-policy reflow.  Corrections are recorded at three
        # call sites (execute / tools / tool executor); this single turn-tail
        # hook covers all of them without touching any of those sites.
        self._dispatch_safety_reflow()
        # Turn-end backbone trigger: the graph curator and the competence
        # tracker run their per-turn passes on the ``phase:turn_end`` kind.
        # The typed stream's TurnEnded event carries a ``lifecycle:`` kind and
        # is a UI projection, so this must be published directly on the
        # backbone -- without it the per-turn curation pass never fires.
        _bus = self._resolve_event_bus()
        if _bus is not None:
            try:
                _publish = getattr(_bus, "publish", None)
                if callable(_publish):
                    _publish(
                        "phase:turn_end",
                        session_id=getattr(self.session, "id", "") or "",
                        payload={"turn": self.session.turn_count},
                    )
            except Exception:
                logger.debug(
                    "turn-end trigger publish failed",
                    exc_info=True,
                )
        # Commit BEFORE the significance judge runs: the judge persists memory
        # nodes asynchronously, and those must belong to the turn they were
        # judged from -- not to whatever turn happens to be in flight when the
        # task finally executes.
        _commit_turn = self.session.turn_count
        self.rollback.commit(self.session, f"turn_{_commit_turn}")

        # Persistent terminal sessions stay alive across model/tool rounds
        # within a run (so `cd` / env state carries over between calls); they
        # are cleaned once per run in the runner's teardown, not on every
        # inner turn iteration.

        # Record successful turn completion as NEXT_TURN
        if self._state is not None:
            self._state.transitions.record(
                TurnTransition.NEXT_TURN,
                turn=self.session.turn_count,
            )

    # -- Significance judgment (the only memory entry point) ----------------

    def _resolve_event_bus(self) -> Any:
        """Return the event backbone, if one is wired into the loop.

        The append-only :class:`~encre.events.ledger.EventSourcedBus` is
        being introduced into the loop wiring; different call sites name the
        attribute differently, so probe the known names.  Returns ``None``
        when no backbone is available, in which case judgment is skipped
        entirely (memory is never written through any other path).
        """
        for name in ("event_bus", "ledger_bus", "events_bus"):
            bus = getattr(self, name, None)
            if bus is not None:
                return bus
        return None

    def _collect_turn_experiences(self, t: TurnContext) -> list[Experience]:
        """Collect this turn's judgeable experiences.

        Covers the user's message for the turn (where corrections and
        emphasis live) and every tool result (where errors, surprises and
        key outcomes live).  Raw stream noise is not collected.

        Args:
            t: The shared turn context.

        Returns:
            The experiences to hand to the significance judge.
        """
        session_id = getattr(self.session, "id", "") or ""
        experiences: list[Experience] = []
        # Self-evolution observation (satellites, both exception-isolated and
        # never allowed to disturb judgment): the style tracker folds the
        # user's message into rolling script/length statistics.
        style_tracker = getattr(self, "style_tracker", None)
        if style_tracker is not None and t.prompt:
            try:
                style_tracker.observe_user_message(t.prompt)
            except Exception:
                logger.debug("style observation failed", exc_info=True)
        # ``t.prompt`` is run-scoped and therefore re-seen on every turn of
        # the same run.  Judge it only once per distinct prompt: otherwise a
        # neutral prompt would be mistaken for a "repeated pattern" on the
        # second turn and falsely clear the significance threshold.
        if t.prompt and t.prompt != getattr(self, "_last_judged_prompt", None):
            self._last_judged_prompt = t.prompt
            experiences.append(_features.Experience(
                kind="user_message",
                content=t.prompt,
                session_id=session_id,
                # Turn attribution: rollback paths archive memories recorded
                # by discarded turns, so every experience must carry the
                # turn number it was produced in.
                metadata={"source": "turn_prompt", "turn": self.session.turn_count},
                ts=t.turn_start or time.time(),
            ))
        for p in t.prepared:
            result = str(p.get("result", "") or "")
            if not result:
                continue
            refs = [
                str(r) for r in (
                    p.get("tool_call_id") or p.get("id") or ""
                ) if r
            ]
            experiences.append(_features.Experience(
                kind="tool_result",
                content=result,
                session_id=session_id,
                refs=refs,
                metadata={
                    "tool_name": str(p.get("name", "") or ""),
                    "is_error": bool(p.get("is_error", False)),
                    "source": "tool_result",
                    "turn": self.session.turn_count,
                },
            ))
        return experiences

    def _dispatch_significance_judgment(self, t: TurnContext) -> None:
        """Send this turn's experiences to the judge without blocking.

        Judgment runs as a background task (``asyncio.create_task`` inside
        the judge), so the turn tail never waits on it.  Candidates that
        clear the threshold are published by the judge as ``memory_candidate``
        events on the backbone; nothing is persisted here.

        Args:
            t: The shared turn context.

        Returns:
            None.
        """
        bus = self._resolve_event_bus()
        if bus is None:
            return
        judge = getattr(self, "_significance_judge", None)
        if judge is None:
            # The ``strong_association`` signal reads existing memory through
            # the single retrieval path (associative recall over the layer
            # store).  When the memory subsystem is unavailable the engine is
            # ``None`` and the signal stays inactive.  The model verifier is
            # the final gate after the math threshold: it drops tool noise
            # and markup junk and extracts subject keywords that feed the
            # assisted lexicon (so recurring names become entity hubs).
            judge = _features.SignificanceJudge(
                recall_engine=getattr(self, "recall_engine", None),
                verifier=_make_memory_verifier(getattr(self, "backend", None)),
                replay_sink=getattr(self, "arbitration_replay_sink", None),
            )
            self._significance_judge = judge
        experiences = self._collect_turn_experiences(t)
        # Competence observation: the mechanical shape of this turn (which
        # tools ran, how many failed) feeds the task-class growth curves.
        # Exception-isolated like every satellite; scoring itself happens on
        # the turn-end event through the bus.
        competence = getattr(self, "competence_tracker", None)
        if competence is not None:
            try:
                tool_names = [str(p.get("name") or "") for p in t.prepared if p.get("name")]
                tool_errors = sum(1 for p in t.prepared if p.get("is_error"))
                if tool_names or tool_errors:
                    competence.observe_turn_activity(
                        getattr(self.session, "id", "") or "",
                        tool_names=tool_names,
                        tool_errors=tool_errors,
                    )
            except Exception:
                logger.debug("competence observation failed", exc_info=True)
        if not experiences:
            return
        try:
            judge.schedule_judgment(experiences, bus)
        except Exception:
            logger.debug(
                "significance judgment dispatch failed",
                exc_info=True,
            )
        # Opportunistic arbitration: a small, bounded slice of the funnel is
        # drained off the critical path so edge-band and contradiction tasks
        # do not wait for the periodic window.  Without a model the tasks stay
        # pending (the executor holds them); fully exception-isolated.
        executor = getattr(self, "arbitration_executor", None)
        if executor is not None:
            try:
                task = asyncio.get_running_loop().create_task(executor.drain_async(3))
                # Retained so the fire-and-forget drain cannot be GC'd mid-run.
                self._arbitration_drains = getattr(self, "_arbitration_drains", set())
                track_task(task, self._arbitration_drains)
            except RuntimeError:
                logger.debug("arbitration drain task not scheduled (loop closing)")

    def _dispatch_safety_reflow(self) -> None:
        """Compile newly learned corrections into permission policies.

        The feedback learner records user corrections at three call sites
        (``loop/phases/execute.py``, ``loop/phases/tools.py`` and
        ``tools/executor.py``); this single turn-tail hook deliberately covers
        all of them.  It runs the learned-policy reflow only when the learner's
        record count changed since the previous run, so an unchanged turn costs
        one integer comparison and never rewrites the policy document -- i.e.
        at most one reflow per turn.  On a change the reflow compiles the
        records, persists the encrypted policy document and pushes the entries
        into the Rust permission engine
        (``apply`` = compile -> persist -> sync), which is what turns a
        correction into a real authorization decision.

        A failure here must never affect turn teardown, so everything is caught
        and logged -- but logged loudly: a policy that did not reach disk is
        lost on restart, so the error names the storage path instead of hiding
        at debug level.  The record count is advanced only after a successful
        reflow, so a transient fault is retried on the next turn.

        Returns:
            None.
        """
        reflow = getattr(self, "_policy_reflow", None)
        if reflow is None:
            return
        learner = getattr(self, "feedback", None)
        count = getattr(learner, "record_count", None)
        if not isinstance(count, int):
            return
        if count == getattr(self, "_last_reflow_record_count", -1):
            return
        try:
            reflow.apply(session_id=getattr(self.session, "id", "") or "")
        except Exception:
            logger.error(
                "learned safety policies were NOT saved to %s "
                "(they will be lost on restart); retrying next turn",
                getattr(reflow, "storage_path", "<unknown>"),
                exc_info=True,
            )
            return
        self._last_reflow_record_count = count


class EndOfTurnPhase(LoopPhase):
    """Turn-scoped phase: end-of-turn bookkeeping.

    Wraps :meth:`PhaseEndOfTurnMixin._phase_end_of_turn` -- the exact code
    the runner used to call last inside every turn iteration (grace call,
    guardrail ladder, telemetry, evolution, hooks, rollback).  This is the
    phase that owns the historical ``t.do_break`` checkpoint after the turn
    tail (guardrail halt): when it completes with that flag set, the
    pipeline leaves the turn loop -- expressed here as
    :attr:`PhaseAction.END_RUN`.
    """

    name = "end_of_turn"
    finalizes_turn_exit = True

    async def run(self, ctx: PhaseContext) -> PhaseResult:
        t = ctx.turn
        await self._loop._phase_end_of_turn(t, final_exit=bool(t.final_exit))
        # Lazy plugins may listen for turn boundaries (``turn_end``).
        self._loop._emit_plugin_event("turn_end")
        if t.do_break:
            t.do_break = False
            return PhaseResult.end_run("end-of-turn guardrail halted the session")
        return PhaseResult.continue_()

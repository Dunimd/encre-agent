#!/usr/bin/env python3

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

"""The Ember trigger bus: turn real agent milestones into restrained reports.

The bus turns two classes of real agent state into gated ``ember_message``
reports on the ``ember-main`` surface, each passing the
:class:`~encre.improve.autonomy.gate.ProactiveReportGate` before it may be spoken:

* **"ask the user" ``uncertainty_check``** (idle-gated) -- the self-evolution
  funnel made a *low-confidence destructive* arbitration call (a ``discard`` /
  ``replace`` below :data:`_UNCERTAINTY_CONFIDENCE_FLOOR`); Ember surfaces the
  actual memory at stake so the user can veto rather than let it land silently.
* **B-class ``memory_followup``** (idle-gated) -- a standing commitment's
  reminder came due; Ember nudges the user about the open loop.  The Ember
  governor's single commitment scan announces each stage transition as a
  ``commitment_due`` surface event; the bus only voices it.

An autonomy self-run finishing is *not* voiced: the governor executes bounded
work in the background and the user asked for it, so a "task finished" ping is
noise.  :func:`build_task_progress_report` remains the pure text builder for
that announcement shape, but nothing on the bus routes ``autonomy_run`` into
it any more.

Arrival path (mirrors the evolution mirror, no new IPC)::

    arbitration audit / governor commitment scan
      -> event_bus.publish("arbitration_verdict" | "commitment_due", ...)
      -> SelfEvolutionEngine._dispatch_listeners(event)  # bus-kind mirror
      -> ProactiveReportBus._on_event(kind, event)            # this bus
      -> gate.allow(<msg kind>) -> emit_ember_report(payload)
      -> SelfEvolutionEngine.notify_surface("ember_message", "ember-main", payload)
      -> app.py's Ember surface listener -> broadcast_event("ember_message", ...)

The ``memory_followup`` path has no upstream bus event of its own: the Ember
governor's single commitment scan announces each stage transition as a
``commitment_due`` surface event, which this bus voices through the gate.

The bus listens on the shared
:class:`~encre.improve.evolution.engine.SelfEvolutionEngine` surface mirror
(``arbitration_verdict`` is a mirrored bus kind), so it needs
no direct reference to any loop or the gateway: it rides the exact same
in-process listener path the evolution timeline already uses.  Registering it
once per process (via :func:`get_shared_proactive_report_bus`) is enough; ``add_event_listener``
de-dupes by callback identity.

Report shape (external-research value ladder, layers 4-5): a *specific* claim
about what just happened plus structured ``evidence``, never an empty-recall
ping.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from encre.improve.autonomy.gate import ProactiveReportGate
from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = [
    "EMBER_SESSION_ID",
    "ProactiveReportBus",
    "build_memory_followup_report",
    "build_task_progress_report",
    "build_uncertainty_check_report",
    "emit_ember_report",
    "get_shared_proactive_report_bus",
]

#: The surface session Ember speaks on.  This is the single source of truth;
#: the gateway (``encre.server.session_manager``) re-exports it.
EMBER_SESSION_ID = "ember-main"

#: The wire/surface kind app.py broadcasts (matches ``encode_ember_message``).
_REPORT_SURFACE_KIND = "ember_message"

#: The retired A-class message kind; still carried by
#: :func:`build_task_progress_report` so the pure builder keeps one shape.
_TASK_PROGRESS_KIND = "task_progress"

#: The B-class kind: a memory-driven follow-up (a due commitment reminds the
#: user of an open loop).  Idle-gated -- the user didn't ask for it.
_MEMORY_FOLLOWUP_KIND = "memory_followup"

#: The "ask the user" kind: self-evolution hit a genuinely uncertain verdict
#: (a low-confidence destructive arbitration) worth confirming with a human.
#: Idle-gated -- unrequested, so it only speaks when the user is around.
_UNCERTAINTY_CHECK_KIND = "uncertainty_check"

#: The bus kind :func:`build_task_progress_report` records as its evidence
#: source.  The bus does not consume it any more (autonomy runs stay silent).
_SOURCE_KIND = "autonomy_run"

#: The governor's scan announcement: a commitment stage transition came due.
#: One scanner (the governor), many consumers -- the bus only voices it.
_COMMITMENT_DUE_KIND = "commitment_due"

#: The mirrored bus kind carrying an arbitration verdict (already in the
#: engine's ``_MIRRORED_KINDS``, so it reaches ``_on_event`` for free).
_ARBITRATION_VERDICT_KIND = "arbitration_verdict"

#: Verdict actions that change/throw away a memory -- the destructive ones a
#: low-confidence call is worth confirming before it lands.
_DESTRUCTIVE_ARBITRATION_ACTIONS = frozenset({"discard", "replace"})

#: Verdict confidence below which a destructive action counts as "uncertain".
_UNCERTAINTY_CONFIDENCE_FLOOR = 0.5


def emit_ember_report(payload: dict[str, Any]) -> bool:
    """Push one fully-formed Ember payload onto the ``ember-main`` surface.

    The harness-side exit.  Rides
    :meth:`~encre.improve.evolution.engine.SelfEvolutionEngine.notify_surface`,
    the same in-process door the dream's timer thread uses -- thread-safe by
    construction (a listener owns its own loop hop).  Returns True when the
    event was dispatched to surface listeners (delivery to clients is the
    gateway's concern and is fire-and-forget).
    """
    try:
        from encre.improve.evolution.engine import get_shared_evolution_engine

        engine = get_shared_evolution_engine()
    except Exception:
        logger.debug("[ember] no shared engine to emit on", exc_info=True)
        return False
    if engine is None:
        return False
    try:
        engine.notify_surface(_REPORT_SURFACE_KIND, EMBER_SESSION_ID, payload)
        return True
    except Exception:
        logger.debug("[ember] surface emit failed", exc_info=True)
        return False


def build_task_progress_report(event: Any) -> dict[str, Any] | None:
    """Build the (now silent) A-class progress report from an ``autonomy_run`` event.

    Kept as the pure text builder for the self-run announcement shape; the bus
    no longer routes ``autonomy_run`` into it, because a completed autonomous
    task is work the user asked for and does not need an Ember ping.

    Args:
        event: The mirrored bus event (``.payload`` = the announce dict the
            heartbeat published: ``kind`` / ``reason`` / ``max_turns`` /
            ``session_id``).

    Returns:
        A ready-to-emit ``ember_message`` payload, or ``None`` when the event
        carries nothing reportable (so a malformed announce is dropped, not
        spoken as an empty ping).
    """
    payload = getattr(event, "payload", None)
    if not isinstance(payload, dict):
        return None
    duty_kind = str(payload.get("kind") or "").strip()
    reason = str(payload.get("reason") or "").strip()
    autonomy_session = str(payload.get("session_id") or "").strip()
    max_turns = payload.get("max_turns")
    if not (duty_kind or reason or autonomy_session):
        # Nothing specific to say -- an empty-recall ping is exactly what the
        # restraint gate exists to prevent, so drop it.
        return None
    subject = reason or duty_kind
    next_step = "建议下一步：在会话里查看该子会话的产出，或告诉我是否继续推进。"  # noqa: RUF001
    text = (
        f"刚完成一次自主任务：{subject}。"  # noqa: RUF001
        f"（类型 {duty_kind or 'n/a'}，"  # noqa: RUF001
        f"子会话 {autonomy_session or 'n/a'}，"  # noqa: RUF001
        f"轮次上限 {max_turns if max_turns is not None else 'n/a'}）"  # noqa: RUF001
        f" {next_step}"
    )
    evidence: dict[str, Any] = {
        "source": _SOURCE_KIND,
        "duty_kind": duty_kind,
        "reason": reason,
        "autonomy_session_id": autonomy_session,
        "max_turns": max_turns,
    }
    return {
        "session_id": EMBER_SESSION_ID,
        "text": text,
        "kind": _TASK_PROGRESS_KIND,
        "evidence": evidence,
        "ts": datetime.now(UTC).isoformat(),
    }


def build_uncertainty_check_report(event: Any) -> dict[str, Any] | None:
    """Build one "ask the user" report from an ``arbitration_verdict`` event.

    The self-evolution funnel just made a call about a memory.  When that call
    is *destructive* (``discard`` / ``replace``) *and* low-confidence, it is
    exactly the kind of uncertain step the user may want to veto -- so we ask
    rather than let it land silently.  Anything else (high-confidence, or a
    keep/promote action) is not uncertainty and is dropped.

    Args:
        event: The mirrored bus event (``.payload`` = ``{task_id, kind,
            action, confidence, reason, excerpt}``, published by the
            arbitration audit).  ``excerpt`` is the truncated memory text, so
            the user is told *which* memory is at stake.

    Returns:
        A ready-to-emit ``ember_message`` payload, or ``None`` when the verdict
        is not a genuine uncertainty worth interrupting for.
    """
    payload = getattr(event, "payload", None)
    if not isinstance(payload, dict):
        return None
    action = str(payload.get("action") or "").strip().lower()
    if action not in _DESTRUCTIVE_ARBITRATION_ACTIONS:
        return None
    try:
        confidence = float(payload.get("confidence"))
    except (TypeError, ValueError):
        return None
    if confidence >= _UNCERTAINTY_CONFIDENCE_FLOOR:
        return None
    arb_kind = str(payload.get("kind") or "").strip()
    reason = str(payload.get("reason") or "").strip()
    task_id = str(payload.get("task_id") or "").strip()
    excerpt = str(payload.get("excerpt") or "").strip()
    action_label = "丢弃" if action == "discard" else "替换"
    # Name the memory itself when the audit shipped an excerpt; fall back to
    # the arbitration kind only when there was nothing to quote.  A report
    # that cannot say what it is about is the empty-recall ping this bus
    # exists to avoid.
    target = f"「{excerpt}」" if excerpt else f"一条记忆（{arb_kind or '未知类型'}）"  # noqa: RUF001
    text = (
        f"自进化时遇到一个拿不准的判断，想跟你确认一下：{target}"  # noqa: RUF001
        f"我倾向{action_label}，但把握不大（置信度 {confidence:.0%}）。"  # noqa: RUF001
        f"{('理由：' + reason) if reason else ''}"  # noqa: RUF001
        "要保留它还是按我的判断处理？"  # noqa: RUF001
    )
    evidence: dict[str, Any] = {
        "source": _ARBITRATION_VERDICT_KIND,
        "arbitration_kind": arb_kind,
        "action": action,
        "confidence": confidence,
        "reason": reason,
        "task_id": task_id,
        "excerpt": excerpt,
    }
    return {
        "session_id": EMBER_SESSION_ID,
        "text": text,
        "kind": _UNCERTAINTY_CHECK_KIND,
        "evidence": evidence,
        "ts": datetime.now(UTC).isoformat(),
    }


def build_memory_followup_report(entry: Any, stage: int) -> dict[str, Any] | None:
    """Build one B-class memory-driven follow-up from a due commitment.

    A standing commitment's reminder time arrived -- an open loop the user
    asked to be held to.  This is the user-facing nudge (the governor's own
    commitment branch self-runs silently when idle; this is the complementary
    path for when the user is present).

    Args:
        entry: The due commitment ``MemoryEntry``.
        stage: Its notification stage (from ``iter_due_commitments``).

    Returns:
        A ready-to-emit ``ember_message`` payload, or ``None`` when the entry
        carries no usable content.
    """
    content = " ".join(str(getattr(entry, "content", "") or "").split())
    if not content:
        return None
    meta = getattr(entry, "metadata", {}) or {}
    deadline = meta.get("deadline_ts")
    deadline_note = ""
    if deadline:
        try:
            stamp = datetime.fromtimestamp(float(deadline), UTC).strftime("%m-%d %H:%M")
            deadline_note = f"（截止 {stamp}）"  # noqa: RUF001
        except (TypeError, ValueError, OSError):
            deadline_note = ""
    text = f"提醒你一件之前答应的事：{content}{deadline_note}。需要我现在跟进，还是先放着？"  # noqa: RUF001
    evidence: dict[str, Any] = {
        "source": "due_commitment",
        "id": str(getattr(entry, "id", "") or ""),
        "deadline_ts": deadline,
        "notify_stage": stage,
    }
    return {
        "session_id": EMBER_SESSION_ID,
        "text": text,
        "kind": _MEMORY_FOLLOWUP_KIND,
        "evidence": evidence,
        "ts": datetime.now(UTC).isoformat(),
    }


class ProactiveReportBus:
    """Listens for agent milestones and speaks them on ``ember-main``, gated.

    One instance per process (see :func:`get_shared_proactive_report_bus`).  Its
    ``_on_event`` is registered as a surface listener on the shared
    evolution engine, so it observes every mirrored bus event and filters for
    the kinds it owns (``arbitration_verdict`` for uncertainty checks,
    ``commitment_due`` for memory follow-ups).  A re-entrant call is impossible:
    the surface emit re-enters the listener list with kind ``ember_message``,
    which this bus ignores.
    """

    def __init__(self, gate: ProactiveReportGate | None = None) -> None:
        self._gate = gate if gate is not None else ProactiveReportGate()
        #: The engine this bus listens on (set by :func:`get_shared_proactive_report_bus`).
        self._engine: Any = None

    def _emit_gated(self, report: dict[str, Any], kind: str) -> None:
        """Gate one built report and emit it; charge budget only on dispatch."""
        try:
            allowed = self._gate.allow(kind)
        except Exception:
            logger.debug("[ember] gate check failed", exc_info=True)
            return
        if not allowed:
            return
        if emit_ember_report(report):
            # Charge only on a real dispatch so a failed emit keeps budget.
            self._gate.record()

    def _on_event(self, kind: str, event: Any) -> None:
        """Consume one mirrored surface event (never raises).

        Routes by kind: ``arbitration_verdict`` -> "ask the user" uncertainty
        check (idle-gated), ``commitment_due`` -> B-class memory follow-up
        (idle-gated; announced by the governor's single commitment scan).
        ``autonomy_run`` is deliberately ignored: a finished self-run is work
        the user asked for, not an update worth pushing into Ember.
        """
        kind = str(kind or "")
        if kind == _ARBITRATION_VERDICT_KIND:
            builder_msg_kind = _UNCERTAINTY_CHECK_KIND
            build = lambda: build_uncertainty_check_report(event)  # noqa: E731
        elif kind == _COMMITMENT_DUE_KIND:
            builder_msg_kind = _MEMORY_FOLLOWUP_KIND
            payload = event if isinstance(event, dict) else {}
            entry = payload.get("entry")
            stage = payload.get("stage")

            def build() -> dict[str, Any] | None:
                if entry is None:
                    return None
                return build_memory_followup_report(entry, stage)

        else:
            return
        try:
            report = build()
        except Exception:
            logger.debug("[ember] report build failed", exc_info=True)
            return
        if report is None:
            return
        self._emit_gated(report, builder_msg_kind)


#: Process-level singleton (one Ember voice, one shared gate state).
_shared_proactive_report_bus: ProactiveReportBus | None = None


def get_shared_proactive_report_bus(engine: Any = None) -> ProactiveReportBus:
    """Return the process-wide :class:`ProactiveReportBus`, registering it once.

    The first caller's ``engine`` (normally the shared evolution engine) gets
    this bus registered as a surface listener; later calls are no-ops because
    ``add_event_listener`` de-dupes by callback identity.  This is the only
    supported construction path, mirroring
    :func:`~encre.improve.evolution.engine.get_shared_evolution_engine`.
    B-class memory follow-ups arrive as ``commitment_due`` events announced
    by the Ember governor's single commitment scan -- the bus has no private
    poll thread.

    Args:
        engine: The engine to listen on (the shared evolution engine).

    Returns:
        The shared Ember trigger bus singleton.
    """
    global _shared_proactive_report_bus
    if _shared_proactive_report_bus is None:
        _shared_proactive_report_bus = ProactiveReportBus()
    if engine is not None:
        _shared_proactive_report_bus._engine = engine
        try:
            engine.add_event_listener(_shared_proactive_report_bus._on_event)
        except Exception:
            logger.debug("[ember] listener registration failed", exc_info=True)
    return _shared_proactive_report_bus


#: Kept for symmetry with the clock-free default (unused today; the gate reads
#: the wall clock).  Imported by tests that need a stable ``now``.
_REPORT_NOW = time.time

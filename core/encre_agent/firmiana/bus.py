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

__doc__ = """The Firmiana trigger bus: turn real agent milestones into restrained reports.

The bus turns two classes of real agent state into gated ``firmiana_message``
reports on the ``firmiana-main`` surface, each passing the
:class:`~encre_agent.firmiana.gate.ProactiveReportGate` before it may be spoken:

* **"ask the user" ``uncertainty_check``** -- the self-evolution
  funnel made a *low-confidence destructive* arbitration call (a ``discard`` /
  ``replace`` below :data:`_UNCERTAINTY_CONFIDENCE_FLOOR`); Firmiana surfaces
  the actual memory at stake so the user can veto rather than let it land
  silently.
* **B-class ``memory_followup``** -- a standing commitment's
  reminder came due; Firmiana nudges the user about the open loop.  The
  The autonomy governor's single commitment scan announces each stage transition
  as a ``commitment_due`` surface event; the bus only voices it.

An autonomy self-run finishing is *not* voiced: the governor executes bounded
work in the background and the user asked for it, so a "task finished" ping is
noise.  Firmiana's own proactive conversations are not routed through this bus
either: they are initiated explicitly by Firmiana through the governor's
``firmiana_speak`` (authorized by the ``proactive`` scope).

Arrival path (product-layer surface, no evolution-engine dependency)::

    arbitration audit / governor commitment scan / content watch
      -> ProactiveReportBus._on_event / _on_watch_report
      -> gate.allow(<msg kind>) -> emit_firmiana_report(payload)
      -> registered surface listeners (server pushes ``firmiana_message``)
      -> the message is persisted to the ``firmiana-main`` transcript

The shared evolution engine mirror is used only for the evolution-derived
sources (``arbitration_verdict`` / ``commitment_due``); delivery itself is a
plain product-layer listener registry, so direct speech and task results keep
working even when no evolution engine is running.  Registering the bus once per
process (via :func:`get_shared_proactive_report_bus`) is enough; the server
also registers its surface listener with
:func:`register_firmiana_surface_listener`.
"""

import threading
import time
from collections.abc import Callable
from typing import Any

from encre.logging_config import get_logger
from encre.time_format import format_datetime

from encre_agent.firmiana.constants import FIRMIANA_SESSION_ID
from encre_agent.firmiana.gate import ProactiveReportGate

logger = get_logger(__name__)

__all__ = [
    "FIRMIANA_SESSION_ID",
    "ProactiveReportBus",
    "build_memory_followup_report",
    "build_uncertainty_check_report",
    "emit_firmiana_report",
    "get_shared_proactive_report_bus",
    "register_firmiana_surface_listener",
]

#: Product-layer surface listeners: callables receiving one ``firmiana_message``
#: payload.  The server registers the WebSocket/persist adapter; other embedders
#: can register their own sink without booting the evolution engine.
_surface_listeners: list[Callable[[dict[str, Any]], Any]] = []
_surface_lock = threading.Lock()


def register_firmiana_surface_listener(
    listener: Callable[[dict[str, Any]], Any],
) -> Callable[[], None]:
    """Register a product-layer receiver for ``firmiana_message`` payloads.

    Returns an unsubscribe callable.  Registration is idempotent per callable.
    """
    if not callable(listener):
        raise TypeError("Firmiana surface listener must be callable")
    with _surface_lock:
        if listener not in _surface_listeners:
            _surface_listeners.append(listener)

    def _unregister() -> None:
        with _surface_lock:
            if listener in _surface_listeners:
                _surface_listeners.remove(listener)

    return _unregister

#: The B-class kind: a memory-driven follow-up (a due commitment reminds the
#: user of an open loop); restrained by the shared gate, not by user idleness.
_MEMORY_FOLLOWUP_KIND = "memory_followup"

#: The "ask the user" kind: self-evolution hit a genuinely uncertain verdict
#: (a low-confidence destructive arbitration) worth confirming with a human.
#: Restrained by the shared gate (quiet hours, budget, min-gap, grant).
_UNCERTAINTY_CHECK_KIND = "uncertainty_check"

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


def emit_firmiana_report(payload: dict[str, Any]) -> bool:
    """Dispatch one fully-formed Firmiana payload to product surface listeners.

    This is a plain product-layer fan-out (thread-safe by construction: each
    listener owns its own loop hop).  It deliberately does not ride the shared
    evolution engine, so Firmiana's own proactive voice, task results and watch
    alerts remain available even when the self-evolution engine is absent.
    Returns True when at least one listener accepted the payload.
    """
    with _surface_lock:
        listeners = list(_surface_listeners)
    if not listeners:
        return False
    delivered = 0
    dead: list[Callable[[dict[str, Any]], Any]] = []
    for listener in listeners:
        try:
            listener(payload)
            delivered += 1
        except Exception:
            dead.append(listener)
            logger.debug("surface listener failed", exc_info=True)
    if dead:
        with _surface_lock:
            for listener in dead:
                if listener in _surface_listeners:
                    _surface_listeners.remove(listener)
    if delivered == 0:
        return False
    try:
        from encre_agent.firmiana.activity import record_activity

        text = " ".join(str(payload.get("text") or "").split())
        record_activity(
            "message_sent",
            title=text[:160],
            detail=str(payload.get("kind") or ""),
            metadata={"kind": str(payload.get("kind") or ""), "source": "firmiana"},
        )
    except Exception:
        logger.debug("activity record failed", exc_info=True)
    return True


def build_uncertainty_check_report(event: Any) -> dict[str, Any] | None:
    """Build one "ask the user" report from an ``arbitration_verdict`` event.

    Args:
        event: The mirrored bus event (``.payload`` = ``{task_id, kind,
            action, confidence, reason, excerpt}``).

    Returns:
        A ready-to-emit ``firmiana_message`` payload, or ``None`` when the
        verdict is not a genuine uncertainty worth interrupting for.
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
        "session_id": FIRMIANA_SESSION_ID,
        "text": text,
        "kind": _UNCERTAINTY_CHECK_KIND,
        "evidence": evidence,
        "ts": time.time(),
    }


def build_memory_followup_report(entry: Any, stage: int) -> dict[str, Any] | None:
    """Build one B-class memory-driven follow-up from a due commitment.

    Args:
        entry: The due commitment entry.
        stage: Its notification stage (from ``iter_due_commitments``).

    Returns:
        A ready-to-emit ``firmiana_message`` payload, or ``None`` when the entry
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
            stamp = format_datetime(float(deadline), include_year=False)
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
        "session_id": FIRMIANA_SESSION_ID,
        "text": text,
        "kind": _MEMORY_FOLLOWUP_KIND,
        "evidence": evidence,
        "ts": time.time(),
    }


class ProactiveReportBus:
    """Listens for agent milestones and speaks them on ``firmiana-main``, gated.

    One instance per process (see :func:`get_shared_proactive_report_bus`).  Its
    ``_on_event`` is registered as a surface listener on the shared
    evolution engine, so it observes every mirrored bus event and filters for
    the kinds it owns (``arbitration_verdict`` for uncertainty checks,
    ``commitment_due`` for memory follow-ups).  A re-entrant call is impossible:
    the surface emit re-enters the listener list with kind ``firmiana_message``,
    which this bus ignores.
    """

    def __init__(self, gate: ProactiveReportGate | None = None) -> None:
        self._gate = gate if gate is not None else ProactiveReportGate()
        #: The engine this bus listens on (set by :func:`get_shared_proactive_report_bus`).
        self._engine: Any = None
        self._trigger_attached = False
        self._attach_trigger_subscriptions()

    def _attach_trigger_subscriptions(self) -> None:
        """Subscribe to content_watch changes through the Firmiana watch interface."""
        if self._trigger_attached:
            return
        try:
            from encre_agent.firmiana.watch import subscribe_watch_changes

            subscribe_watch_changes(self._on_watch_report)
            self._trigger_attached = True
        except Exception:
            logger.debug("content_watch trigger subscription failed", exc_info=True)

    def _on_watch_report(self, report: dict[str, Any]) -> None:
        """Voice one normalized ``watch_update`` report through the shared gate."""
        self._emit_gated(report, "watch_update")

    @property
    def gate(self) -> ProactiveReportGate:
        """The process-shared restraint gate this bus charges."""
        return self._gate

    def _emit_gated(self, report: dict[str, Any], kind: str) -> None:
        """Gate one built report and emit it; charge budget only on dispatch."""
        try:
            allowed = self._gate.allow(kind)
        except Exception:
            logger.debug("gate check failed", exc_info=True)
            return
        if not allowed:
            return
        if emit_firmiana_report(report):
            # Charge only on a real dispatch so a failed emit keeps budget.
            self._gate.record()

    def _on_event(self, kind: str, event: Any) -> None:
        """Consume one mirrored surface event (never raises).

        Routes by kind: ``arbitration_verdict`` -> "ask the user" uncertainty
        check, ``commitment_due`` -> B-class memory follow-up (announced by the
        governor's single commitment scan).  Both use the shared restraint gate.
        ``autonomy_run`` is deliberately ignored: a finished self-run is work
        the user asked for, not an update worth pushing into Firmiana.
        """
        kind = str(kind or "")
        if kind == _ARBITRATION_VERDICT_KIND:
            builder_msg_kind = _UNCERTAINTY_CHECK_KIND
            build = lambda: build_uncertainty_check_report(event)  # noqa: E731
        elif kind == _COMMITMENT_DUE_KIND:
            builder_msg_kind = _MEMORY_FOLLOWUP_KIND
            raw = event if isinstance(event, dict) else getattr(event, "payload", None)
            payload = raw if isinstance(raw, dict) else {}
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
            logger.debug("report build failed", exc_info=True)
            return
        if report is None:
            return
        self._emit_gated(report, builder_msg_kind)


#: Process-level singleton (one Firmiana voice, one shared gate state).
_shared_proactive_report_bus: ProactiveReportBus | None = None
_bus_lock = threading.Lock()


def get_shared_proactive_report_bus(engine: Any = None) -> ProactiveReportBus:
    """Return the process-wide :class:`ProactiveReportBus`, registering it once.

    The first caller's ``engine`` (normally the shared evolution engine) gets
    this bus registered as a surface listener; later calls only register a
    newly supplied engine.  The bus also subscribes once to the normalized
    watch-report stream from :mod:`encre_agent.firmiana.watch`, so web/RSS
    watches surface through the same gated proactive path.
    """
    global _shared_proactive_report_bus
    with _bus_lock:
        if _shared_proactive_report_bus is None:
            _shared_proactive_report_bus = ProactiveReportBus()
        bus = _shared_proactive_report_bus
    if engine is not None and bus._engine is not engine:
        bus._engine = engine
        try:
            engine.add_event_listener(bus._on_event)
        except Exception:
            logger.debug("listener registration failed", exc_info=True)
    return bus

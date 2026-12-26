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

"""The Firmiana trigger bus: turn real agent milestones into restrained reports.

The bus turns two classes of real agent state into gated ``firmiana_message``
reports on the ``firmiana-main`` surface, each passing the
:class:`~encre.improve.autonomy.gate.ProactiveReportGate` before it may be spoken:

* **"ask the user" ``uncertainty_check``** (idle-gated) -- the self-evolution
  funnel made a *low-confidence destructive* arbitration call (a ``discard`` /
  ``replace`` below :data:`_UNCERTAINTY_CONFIDENCE_FLOOR`); Firmiana surfaces the
  actual memory at stake so the user can veto rather than let it land silently.
* **B-class ``memory_followup``** (idle-gated) -- a standing commitment's
  reminder came due; Firmiana nudges the user about the open loop.  The Firmiana
  governor's single commitment scan announces each stage transition as a
  ``commitment_due`` surface event; the bus only voices it.

An autonomy self-run finishing is *not* voiced: the governor executes bounded
work in the background and the user asked for it, so a "task finished" ping is
noise.  Firmiana's own proactive conversations are not routed through this bus
either: they are initiated explicitly by Firmiana through the governor's
``firmiana_speak`` (authorized by the ``proactive`` scope).

Arrival path (mirrors the evolution mirror, no new IPC)::

    arbitration audit / governor commitment scan
      -> event_bus.publish("arbitration_verdict" | "commitment_due", ...)
      -> SelfEvolutionEngine._dispatch_listeners(event)  # bus-kind mirror
      -> ProactiveReportBus._on_event(kind, event)            # this bus
      -> gate.allow(<msg kind>) -> emit_firmiana_report(payload)
      -> SelfEvolutionEngine.notify_surface("firmiana_message", "firmiana-main", payload)
      -> app.py's Firmiana surface listener -> broadcast_event("firmiana_message", ...)

The ``memory_followup`` path has no upstream bus event of its own: the Firmiana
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

import json
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from encre.capabilities.fs import open_append, write_text
from encre.improve.autonomy.gate import ProactiveReportGate
from encre.logging_config import get_logger
from encre.time_format import format_datetime
from encre.tools.path_guard import set_extra_path_roots_policy

logger = get_logger(__name__)

__all__ = [
    "FIRMIANA_SCOPES",
    "FIRMIANA_SESSION_ID",
    "FirmianaAuthority",
    "ProactiveReportBus",
    "build_memory_followup_report",
    "build_uncertainty_check_report",
    "emit_firmiana_report",
    "get_firmiana_authority",
    "get_shared_proactive_report_bus",
]

#: The surface session Firmiana speaks on.  This is the single source of truth;
#: the gateway (``encre.server.session_manager``) re-exports it.
FIRMIANA_SESSION_ID = "firmiana-main"

#: The wire/surface kind app.py broadcasts (matches ``encode_firmiana_message``).
_REPORT_SURFACE_KIND = "firmiana_message"

#: The B-class kind: a memory-driven follow-up (a due commitment reminds the
#: user of an open loop).  Idle-gated -- the user didn't ask for it.
_MEMORY_FOLLOWUP_KIND = "memory_followup"

#: The "ask the user" kind: self-evolution hit a genuinely uncertain verdict
#: (a low-confidence destructive arbitration) worth confirming with a human.
#: Idle-gated -- unrequested, so it only speaks when the user is around.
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
    """Push one fully-formed Firmiana payload onto the ``firmiana-main`` surface.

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
        logger.debug("[firmiana] no shared engine to emit on", exc_info=True)
        return False
    if engine is None:
        return False
    try:
        engine.notify_surface(_REPORT_SURFACE_KIND, FIRMIANA_SESSION_ID, payload)
        return True
    except Exception:
        logger.debug("[firmiana] surface emit failed", exc_info=True)
        return False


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
        A ready-to-emit ``firmiana_message`` payload, or ``None`` when the verdict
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
        "session_id": FIRMIANA_SESSION_ID,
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
        "ts": datetime.now(UTC).isoformat(),
    }


# ---------------------------------------------------------------------------
# Firmiana authority: deny-by-default capability grants for the built-in
# always-on steward.  Persisted under <data>/firmiana/grants.json.
# ---------------------------------------------------------------------------

FIRMIANA_SCOPES: tuple[str, ...] = (
    "memory",
    "evolution",
    "proactive",
    "files",
    "browser",
    "computer",
    "system",
)

_DEFAULT_GRANTS: dict[str, bool] = {
    "memory": True,
    "evolution": True,
    "proactive": True,
    "files": False,
    "browser": False,
    "computer": False,
    "system": False,
}

_SCOPE_DESCRIPTIONS: dict[str, str] = {
    "memory": "Organize, consolidate and groom long-term memory through the memory tools",
    "evolution": "Run reflection, verification and rollback for self-evolution",
    "proactive": "Talk to the user proactively, start conversations and create tasks for them",
    "files": "Read and write files under the user's home directory",
    "browser": "Operate the browser tool on the user's behalf",
    "computer": "Operate desktop/computer-use tools on the user's behalf",
    "system": "Full tool surface for autonomous runs (all tools, including writes)",
}


class FirmianaAuthority:
    """Persisted grant ledger and audit trail for Firmiana capabilities."""

    def __init__(self, root: Path | None = None) -> None:
        self._root = root
        self._lock = threading.Lock()
        self._grants = self._load()

    def _dir(self) -> Path:
        if self._root is not None:
            return Path(self._root)
        from encre.pluginapi.memory import get_data_dir

        return Path(get_data_dir("firmiana"))

    def _grants_path(self) -> Path:
        return self._dir() / "grants.json"

    def _audit_path(self) -> Path:
        return self._dir() / "audit.jsonl"

    def _load(self) -> dict[str, bool]:
        grants = dict(_DEFAULT_GRANTS)
        try:
            raw = json.loads(self._grants_path().read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for scope in FIRMIANA_SCOPES:
                    if scope in raw:
                        grants[scope] = bool(raw[scope])
        except Exception:
            logger.debug("[firmiana] grants load skipped", exc_info=True)
        return grants

    def grants(self) -> dict[str, bool]:
        """Return a snapshot of every scope's grant state."""
        with self._lock:
            return dict(self._grants)

    def scopes(self) -> list[dict[str, Any]]:
        """Return UI-facing scope descriptors with grant state."""
        with self._lock:
            return [
                {
                    "scope": scope,
                    "granted": bool(self._grants.get(scope, False)),
                    "description": _SCOPE_DESCRIPTIONS.get(scope, ""),
                }
                for scope in FIRMIANA_SCOPES
            ]

    def is_granted(self, scope: str) -> bool:
        """Whether *scope* is currently granted to Firmiana."""
        with self._lock:
            return bool(self._grants.get(scope, False))

    def set_grant(
        self,
        scope: str,
        granted: bool,
        *,
        reason: str = "",
        actor: str = "user",
    ) -> dict[str, Any]:
        """Persist one grant/revoke decision and audit it."""
        if scope not in FIRMIANA_SCOPES:
            raise ValueError(f"unknown Firmiana scope: {scope}")
        with self._lock:
            self._grants[scope] = bool(granted)
            snapshot = dict(self._grants)
            try:
                path = self._grants_path()
                write_text(path, json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")
            except Exception:
                logger.warning("[firmiana] grants persist failed", exc_info=True)
        self.audit(
            "authorize",
            scope=scope,
            granted=bool(granted),
            reason=str(reason or "")[:300],
            actor=actor,
        )
        return {"scope": scope, "granted": bool(granted), "grants": snapshot}

    def audit(self, event: str, **payload: Any) -> None:
        """Append one audit record; failures are logged, never raised."""
        record = {
            "ts": time.time(),
            "event": str(event),
            **{k: v for k, v in payload.items() if v is not None},
        }
        try:
            path = self._audit_path()
            with open_append(path, encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception:
            logger.debug("[firmiana] audit append failed", exc_info=True)

    def recent_audit(self, limit: int = 12) -> list[dict[str, Any]]:
        """Return the tail of the audit trail for the product card."""
        rows: list[dict[str, Any]] = []
        try:
            for line in self._audit_path().read_text(encoding="utf-8").splitlines():
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if isinstance(item, dict):
                    rows.append(item)
        except Exception:
            return []
        return rows[-max(1, int(limit)):]


_shared_authority: FirmianaAuthority | None = None
_authority_lock = threading.Lock()


def get_firmiana_authority() -> FirmianaAuthority:
    """Return the process-wide Firmiana authority (created lazily)."""
    global _shared_authority
    with _authority_lock:
        if _shared_authority is None:
            _shared_authority = FirmianaAuthority()
        return _shared_authority


def _firmiana_extra_path_roots(session_id: str) -> list[str]:
    """Extra roots Firmiana can access; home access requires the files grant."""
    if session_id != FIRMIANA_SESSION_ID:
        return []
    from encre.config import get_data_dir

    roots = [str(get_data_dir() / "sessions")]
    if get_firmiana_authority().is_granted("files"):
        home = str(Path.home())
        if home not in roots:
            roots.append(home)
    return roots


set_extra_path_roots_policy(_firmiana_extra_path_roots)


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

    def _emit_gated(self, report: dict[str, Any], kind: str) -> None:
        """Gate one built report and emit it; charge budget only on dispatch."""
        try:
            allowed = self._gate.allow(kind)
        except Exception:
            logger.debug("[firmiana] gate check failed", exc_info=True)
            return
        if not allowed:
            return
        if emit_firmiana_report(report):
            # Charge only on a real dispatch so a failed emit keeps budget.
            self._gate.record()

    def _on_event(self, kind: str, event: Any) -> None:
        """Consume one mirrored surface event (never raises).

        Routes by kind: ``arbitration_verdict`` -> "ask the user" uncertainty
        check (idle-gated), ``commitment_due`` -> B-class memory follow-up
        (idle-gated; announced by the governor's single commitment scan).
        ``autonomy_run`` is deliberately ignored: a finished self-run is work
        the user asked for, not an update worth pushing into Firmiana.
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
            logger.debug("[firmiana] report build failed", exc_info=True)
            return
        if report is None:
            return
        self._emit_gated(report, builder_msg_kind)


#: Process-level singleton (one Firmiana voice, one shared gate state).
_shared_proactive_report_bus: ProactiveReportBus | None = None


def get_shared_proactive_report_bus(engine: Any = None) -> ProactiveReportBus:
    """Return the process-wide :class:`ProactiveReportBus`, registering it once.

    The first caller's ``engine`` (normally the shared evolution engine) gets
    this bus registered as a surface listener; later calls are no-ops because
    ``add_event_listener`` de-dupes by callback identity.  This is the only
    supported construction path, mirroring
    :func:`~encre.improve.evolution.engine.get_shared_evolution_engine`.
    B-class memory follow-ups arrive as ``commitment_due`` events announced
    by the Firmiana governor's single commitment scan -- the bus has no private
    poll thread.

    Args:
        engine: The engine to listen on (the shared evolution engine).

    Returns:
        The shared Firmiana trigger bus singleton.
    """
    global _shared_proactive_report_bus
    if _shared_proactive_report_bus is None:
        _shared_proactive_report_bus = ProactiveReportBus()
    if engine is not None:
        _shared_proactive_report_bus._engine = engine
        try:
            engine.add_event_listener(_shared_proactive_report_bus._on_event)
        except Exception:
            logger.debug("[firmiana] listener registration failed", exc_info=True)
    return _shared_proactive_report_bus

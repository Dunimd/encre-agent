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
import contextlib
import hashlib
import weakref
from typing import Any
from encre.logging_config import get_logger

logger = get_logger('encre.improve.evolution.engine')


def _project_key(workspace: str) -> str:
    """Stable, short workspace id used as the memory scope.

    Hashing keeps the stored field short and machine-independent (the same
    tree on another drive letter still resolves to its own id), while an empty
    workspace stays empty: "no workspace" means portable, never "match
    nothing".
    """
    text = str(workspace or "").strip().rstrip("\\/").lower()
    if not text:
        return ""
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


class _SelfEvolutionRuntimeMixin:
    def mark_autonomy_run(
        self,
        session_id: str,
        *,
        kind: str,
        reason: str,
        parent_session_id: str = "",
    ) -> None:
        """Register a machine-initiated (autonomy) run by its session id.

        Called by the loop heartbeat right before the IDLE self-run starts.
        The registry drives two guarantees: the intake door re-stamps every
        memory candidate the run produces with its origin, and the session
        surfaces can route self-produced sessions away from the user's
        conversation list (their only entry point is the evolution graph).

        Args:
            session_id: Pre-assigned id of the autonomy sub-session.
            kind: Plan kind (``commitment`` or ``memory_groom``).
            reason: Human-readable justification from the plan.
            parent_session_id: The host session that ran the heartbeat.
        """
        sid = str(session_id or "").strip()
        if not sid:
            return
        self._autonomy_runs[sid] = {
            "origin": "autonomy",
            "origin_run": sid,
            "origin_plan": str(kind or ""),
            "origin_reason": str(reason or ""),
            "parent_session_id": str(parent_session_id or ""),
        }
        # Bounded registry: autonomy runs are short-lived; keep the newest.
        if len(self._autonomy_runs) > 64:
            for stale in list(self._autonomy_runs)[:-64]:
                self._autonomy_runs.pop(stale, None)

    def autonomy_origin_for(self, session_id: str) -> dict[str, Any] | None:
        """The origin stamp for a registered autonomy session, or ``None``."""
        return self._autonomy_runs.get(str(session_id or ""))

    def add_event_listener(self, fn: Any) -> None:
        """Register a sync ``fn(kind, event)`` surface listener.

        Listeners receive the mirrored bus events (see ``_MIRRORED_KINDS``)
        from every attached backbone.  A listener that raises is isolated:
        it is logged and dropped, never propagated into the publisher.  When
        buses were attached before any listener existed, the mirror
        subscription is installed on them here, so late listeners (the
        desktop server registers after the first loop wired) still observe
        every subsequent event.
        """
        if not callable(fn) or fn in self._event_listeners:
            return
        self._event_listeners.append(fn)
        for bus in list(self._buses):
            self._ensure_mirror_subscriptions(bus, late=True)

    def _ensure_mirror_subscriptions(self, bus: Any, *, late: bool) -> None:
        """Ensure one registry-owned mirror subscription per (engine, bus, kind).

        Deterministic ``name`` makes repeated calls idempotent in the shared
        registry, eliminating the N-listener -> N^2 duplicate delivery bug.
        """
        from encre.triggers import get_shared_registry

        if not hasattr(self, "_mirror_subs"):
            self._mirror_subs: dict[int, list[Any]] = {}
        bid = id(bus)
        if bid in self._mirror_subs:
            return
        registry = get_shared_registry()
        tokens: list[Any] = []
        try:
            for mirrored in self._MIRRORED_KINDS:
                token = registry.subscribe_kinds(
                    owner="improve.evolution.mirror",
                    kinds=mirrored,
                    handler=self._dispatch_listeners,
                    bus=bus,
                    name=f"evolution_mirror:{id(self):x}:{bid:x}:{mirrored}",
                )
                tokens.append(token)
            self._mirror_subs[bid] = tokens
        except Exception:
            for token in tokens:
                registry.unregister(token)
            level = logger.debug if late else logger.warning
            level("[evolution.engine] surface mirror subscribe failed", exc_info=True)

    def detach_bus(self, bus: Any) -> None:
        """Unwire mirror subscriptions for *bus* from SubscriptionRegistry."""
        from encre.triggers import get_shared_registry

        tokens = getattr(self, "_mirror_subs", {}).pop(id(bus), [])
        registry = get_shared_registry()
        for token in tokens:
            registry.unregister(token)
        if bus in self._buses:
            with contextlib.suppress(ValueError):
                self._buses.remove(bus)
        self._attached_buses.discard(id(bus))

    def _dispatch_listeners(self, event: Any) -> None:
        """Mirror one bus event to every surface listener (never raises)."""
        if not self._event_listeners:
            return
        kind = str(getattr(event, "kind", "") or "")
        for fn in list(self._event_listeners):
            try:
                fn(kind, event)
            except Exception:
                logger.debug("surface listener failed", exc_info=True)
                with contextlib.suppress(ValueError):
                    self._event_listeners.remove(fn)

    def _prune_runtimes(self) -> list[Any]:
        """Drop dead bindings and return the live loops, newest first."""
        live: list[Any] = []
        kept: list[weakref.ref] = []
        for ref in reversed(self._runtime_bindings):
            loop = ref()
            if loop is None:
                continue
            kept.append(ref)
            live.append(loop)
        kept.reverse()
        self._runtime_bindings = kept
        return live

    def _resolve_backend(self) -> Any:
        """Newest live loop backend, or ``None`` when no runtime is bound."""
        for loop in self._prune_runtimes():
            backend = getattr(loop, "backend", None)
            if backend is not None:
                return backend
        return None

    def _resolve_registry(self) -> Any:
        """Newest live loop tool registry, or ``None`` when none is bound."""
        for loop in self._prune_runtimes():
            registry = getattr(loop, "tool_registry", None)
            if registry is not None:
                return registry
        return None

    @staticmethod
    def _workspace_of(loop: Any) -> str:
        """Workspace root exposed by one loop (``""`` when it has none)."""
        config = getattr(loop, "config", None)
        workspace = str(getattr(config, "workspace", "") or "")
        if workspace:
            return workspace
        return str(getattr(loop, "workspace", "") or "")

    def _resolve_workspace(self) -> str:
        """Newest live loop's workspace root, or ``""`` when unresolvable.

        The deep-exploration mining family scans the *user's actual working
        tree*; the workspace belongs to loops, so it resolves through the
        same live bindings as the backend and the registry.
        """
        for loop in self._prune_runtimes():
            workspace = self._workspace_of(loop)
            if workspace:
                return workspace
        return ""

    def _restore_satellites(self) -> None:
        """Load persisted satellite state exactly once (process-wide).

        Previously the loop wiring re-loaded the learner on every loop
        construction; with the singleton engine the restore happens here, at
        the one place the satellites are owned.
        """
        for satellite in (self.learner,):
            load = getattr(satellite, "load", None)
            if load is None:
                continue
            try:
                load()
            except Exception:
                logger.warning(
                    "satellite restore failed", exc_info=True,
                )

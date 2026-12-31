#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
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

from __future__ import annotations

__doc__ = """Unified bus-subscription registry (SPEC I.2).

All production subscriptions to an ``EventSourcedBus`` go through this
registry so duplicate handlers and invisible fan-out cannot creep in.
Subscribers register a :class:`Subscription` plus a callable ``handler(event)``
and keep the returned ``Subscription`` token; ``unregister(token)`` removes the
exact dispatched closures from the exact bus(es) they were wired to.

Guarantees:

* **No duplicate subscriptions.**  ``register`` is idempotent per
  :meth:`Subscription.key` — the same logical subscription registered twice
  returns the first registration object unchanged.
* **Exact teardown.**  ``unregister`` passes the exact dispatch closure to
  ``bus.unsubscribe(kind, dispatch)`` on every bus it was wired to, so handlers
  never leak or keep firing after detach/close.
* **Per-bus isolation.**  A registration made with ``bus=...`` is wired only to
  that bus (never replayed onto another loop's bus when ``attach_bus`` runs
  later).  Unbound registrations (``bus=None``) replay onto attached buses.
* **No pinning of buses or subscriber instances.**  Buses are tracked via weak
  references where supported, and bound-method handlers are held through
  ``weakref.WeakMethod`` so a shared process-wide registry never keeps a
  discarded store/engine instance alive solely because it once subscribed.
  Plain functions and lambdas are held strongly (callers own their lifetime).
* **Auditable wildcards.**  ``"*"`` subscriptions are accepted for genuine
  bridges, counted in :meth:`wildcard_count` and listed in :meth:`describe`.
"""


import inspect
import threading
import uuid
import weakref
from collections.abc import Iterable
from typing import Any, Callable

from encre.logging_config import get_logger
from encre.triggers.model import Action, Subscription, TriggerSource

logger = get_logger(__name__)

__all__ = [
    "SubscriptionRegistry",
    "get_shared_registry",
    "reset_shared_registry",
]

_HandlerResolver = Callable[[], Callable[[Any], Any] | None]


def _bus_ref(bus: Any) -> Callable[[], Any]:
    """Weak reference when possible; strong fallback for exotic test doubles."""
    try:
        return weakref.ref(bus)
    except TypeError:
        return lambda b=bus: b


def _handler_resolver(handler: Callable[[Any], Any]) -> _HandlerResolver:
    """Weak resolver for bound methods; strong holder for plain callables."""
    if inspect.ismethod(handler) and getattr(handler, "__self__", None) is not None:
        wm = weakref.WeakMethod(handler)
        return wm
    return lambda h=handler: h


class SubscriptionRegistry:
    """Single place where bus subscriptions are declared and wired."""

    def __init__(self, bus: Any | None = None) -> None:
        self._subs: dict[tuple[str, str, str, str, str], Subscription] = {}
        self._handlers: dict[tuple[str, str, str, str, str], _HandlerResolver] = {}
        self._targets: dict[tuple[str, str, str, str, str], Any | None] = {}
        # key -> list of (bus_ref, kind, dispatch_callable) wired onto buses
        self._wires: dict[tuple[str, str, str, str, str], list[tuple[Callable[[], Any], str, Any]]] = {}
        self._buses: list[Callable[[], Any]] = []
        self._bus: Any | None = None
        self._lock = threading.RLock()
        if bus is not None:
            self.attach_bus(bus)

    def _live_attached_buses(self) -> list[Any]:
        out: list[Any] = []
        alive: list[Callable[[], Any]] = []
        for ref in self._buses:
            b = ref()
            if b is not None:
                alive.append(ref)
                if not any(existing is b for existing in out):
                    out.append(b)
        self._buses = alive
        if self._bus is not None and not any(b is self._bus for b in out):
            self._bus = out[-1] if out else None
        return out

    def _prune_dead(self) -> None:
        """Drop subscriptions whose bound-method receiver died.

        Must be called with ``self._lock`` held (``unregister`` re-acquires the
        re-entrant lock).  Pruning on ``register`` is essential: per-instance
        subscription names derived from ``id(self)`` can be reused by CPython
        after a receiver is garbage-collected, and a stale entry for a dead
        receiver must never satisfy a new registration.
        """
        dead_keys = [
            key for key, resolver in list(self._handlers.items())
            if resolver() is None
        ]
        for key in dead_keys:
            sub = self._subs.get(key)
            if sub is not None:
                self.unregister(sub)

    def attach_bus(self, bus: Any) -> None:
        """Bind registry to ``bus`` and wire unbound subscriptions onto it.

        Subscriptions registered with an explicit ``bus=`` target are not
        replayed onto a different bus (multi-loop isolation).
        """
        with self._lock:
            live = self._live_attached_buses()
            self._bus = bus
            if any(b is bus for b in live):
                return
            self._buses.append(_bus_ref(bus))
            for key, sub in list(self._subs.items()):
                if self._targets.get(key) is None and key not in self._wired_buses_for_bus(bus, key):
                    resolver = self._handlers.get(key)
                    if resolver is not None and resolver() is not None:
                        self._wire(sub, resolver, bus, append_only=True)

    def _wired_buses_for_bus(self, bus: Any, key: tuple) -> dict[str, bool]:
        seen: dict[str, bool] = {}
        for ref, kind, _ in self._wires.get(key, []):
            b = ref()
            if b is bus:
                seen[kind] = True
        return seen

    def detach_bus(self, bus: Any) -> int:
        """Unwire all subscriptions on ``bus`` and stop tracking it; returns count."""
        removed = 0
        with self._lock:
            for key, wires in list(self._wires.items()):
                keep: list[tuple[Callable[[], Any], str, Any]] = []
                for ref, kind, dispatch in wires:
                    b = ref()
                    if b is bus:
                        removed += 1
                        try:
                            bus.unsubscribe(kind, dispatch)
                        except Exception as exc:
                            logger.debug("detach_bus unsubscribe failed for {}: {}", kind, exc)
                    elif b is not None:
                        keep.append((ref, kind, dispatch))
                self._wires[key] = keep
            self._buses = [ref for ref in self._buses if ref() is not None and ref() is not bus]
            if self._bus is bus:
                live = self._live_attached_buses()
                self._bus = live[-1] if live else None
        return removed

    def register(
        self,
        subscription: Subscription,
        handler: Callable[[Any], Any],
        *,
        bus: Any | None = None,
    ) -> Subscription:
        """Register ``subscription`` -> ``handler(event)``.

        ``bus`` binds this subscription strictly to that bus instance; when
        omitted, the subscription wires to all currently attached buses (and
        replays onto future ``attach_bus`` calls).
        """
        with self._lock:
            self._prune_dead()
            key = subscription.key()
            existing = self._subs.get(key)
            if existing is not None:
                return existing
            resolver = _handler_resolver(handler)
            self._subs[key] = subscription
            self._handlers[key] = resolver
            self._targets[key] = bus

            if bus is not None:
                targets = [bus]
            else:
                targets = self._live_attached_buses()
                if not targets and self._bus is not None:
                    targets = [self._bus]

            for b in targets:
                self._wire(subscription, resolver, b, append_only=False)
            logger.debug(
                "registered {} kinds={} action={}",
                subscription.key(),
                subscription.kinds,
                subscription.action.value,
            )
            return subscription

    def subscribe_kinds(
        self,
        *,
        owner: str,
        kinds: str | Iterable[str],
        handler: Callable[[Any], Any],
        bus: Any = None,
        name: str = "",
        source: TriggerSource = TriggerSource.EVENT,
    ) -> Subscription:
        """Convenience API for internal observers (``Action.OBSERVE``).

        Returns a :class:`Subscription` token to pass to ``unregister``.
        Generates a unique ``name`` when omitted so two instances never collide.
        """
        kinds_tuple = (kinds,) if isinstance(kinds, str) else tuple(kinds)
        if not kinds_tuple:
            raise ValueError("subscribe_kinds requires at least one event kind")
        sub = Subscription(
            owner=owner,
            source=source,
            kinds=kinds_tuple,
            action=Action.OBSERVE,
            name=name or f"{owner}:{uuid.uuid4().hex[:12]}",
        )
        self.register(sub, handler, bus=bus)
        return sub

    def unregister(self, subscription: Subscription) -> bool:
        """Unsubscribe ``subscription`` everywhere it was wired. Idempotent."""
        with self._lock:
            key = subscription.key()
            if key not in self._subs:
                return False
            wires = self._wires.pop(key, [])
            self._subs.pop(key, None)
            self._handlers.pop(key, None)
            self._targets.pop(key, None)
        # Unwire outside lock (bus.unsubscribe may call back into observers).
        for ref, kind, dispatch in wires:
            b = ref()
            if b is None:
                continue
            try:
                b.unsubscribe(kind, dispatch)
            except Exception as exc:
                logger.debug("unsubscribe failed for {}: {}", kind, exc)
        logger.debug("unregistered {}", key)
        return True

    def _wire(self, sub: Subscription, resolver: _HandlerResolver, bus: Any, *, append_only: bool = False) -> None:
        wires = self._wires.setdefault(sub.key(), [])

        def _dispatch(event: Any, *, _sub: Subscription = sub, _resolver: _HandlerResolver = resolver) -> Any:
            handler = _resolver()
            if handler is None:
                return None
            ev_kind = str(getattr(event, "kind", "") or "")
            payload = getattr(event, "payload", None)
            if isinstance(event, dict):
                ev_kind = str(event.get("kind") or ev_kind)
                payload = event.get("payload", payload)
            if not _sub.matches(ev_kind, payload):
                return None
            return handler(event)

        ref = _bus_ref(bus)
        for kind in dict.fromkeys(sub.kinds):
            bus.subscribe(kind, _dispatch)
            wires.append((ref, kind, _dispatch))
            if kind == "*" and not append_only:
                logger.warning("wildcard subscription by '{}' — audit via describe()", sub.owner)

    def describe(self) -> list[dict[str, Any]]:
        with self._lock:
            self._prune_dead()
            return [
                {
                    "owner": s.owner,
                    "source": s.source.value,
                    "kinds": list(s.kinds),
                    "action": s.action.value,
                    "policy": s.notify_policy,
                    "name": s.name,
                    "bound_bus": self._targets.get(k) is not None,
                }
                for k, s in self._subs.items()
            ]

    def wildcard_count(self) -> int:
        with self._lock:
            self._prune_dead()
            return sum(1 for s in self._subs.values() if "*" in s.kinds)

    def publish(self, event: Any) -> None:
        """Forward an event to the bound bus (used by trigger firing glue)."""
        bus = self._bus
        if bus is not None and hasattr(bus, "publish"):
            kind = getattr(event, "kind", str(event))
            bus.publish(kind, payload=getattr(event, "payload", event))


_SHARED: SubscriptionRegistry | None = None
_SHARED_LOCK = threading.Lock()


def get_shared_registry(bus: Any | None = None) -> SubscriptionRegistry:
    global _SHARED
    with _SHARED_LOCK:
        if _SHARED is None:
            _SHARED = SubscriptionRegistry(bus)
        elif bus is not None:
            _SHARED.attach_bus(bus)
        return _SHARED


def reset_shared_registry() -> None:
    """Clear shared registry state (tests only)."""
    global _SHARED
    with _SHARED_LOCK:
        old = _SHARED
        _SHARED = None
    if old is not None:
        for key in list(old._subs.keys()):
            old.unregister(old._subs[key])

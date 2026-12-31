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

__doc__ = """``EventPort`` adapter over the append-only event backbone.

The kernel publishes observations through the :class:`~encre.contracts.ports.EventPort`
seam and never talks to a concrete sink.  :class:`BusEventPort` is the single
production adapter: it accepts a versioned
:class:`~encre.contracts.events.EventEnvelope` and appends it to the session's
:class:`~encre.events.ledger.EventSourcedBus`, which persists it and fans it
out to every subscriber (telemetry, transport projections, plugin taps).

Keeping the translation in one adapter is what makes the bus the only
observation exit: producers emit an event, consumers subscribe to the bus,
and no producer needs to know which consumers exist.
"""


from typing import Any

from encre.contracts.events import EventEnvelope
from encre.events.ledger import EventSourcedBus

__all__ = ["BusEventPort"]


class BusEventPort:
    """Append envelopes to one :class:`EventSourcedBus`.

    Args:
        bus: The backbone that persists and fans events out.
        session_id: Default session id stamped on envelopes that do not carry
            one.  Envelopes with an explicit ``session_id`` win, which lets a
            delegated sub-agent emit events owned by its parent session.
    """

    def __init__(self, bus: EventSourcedBus, *, session_id: str = "") -> None:
        self._bus = bus
        self._session_id = session_id

    @property
    def bus(self) -> EventSourcedBus:
        """The backing bus (read-only access for wiring and diagnostics)."""
        return self._bus

    def publish(self, envelope: EventEnvelope) -> None:
        """Append ``envelope`` to the backbone.

        The bus isolates observer failures and never raises on a closed
        bus, so publishing is safe from any phase.  The envelope's
        ``payload`` is forwarded verbatim; non-serialisable values are
        degraded by the bus at persistence time, not here, so in-memory
        subscribers still see the live objects.

        Args:
            envelope: The versioned event to record.
        """
        self._bus.publish(
            envelope.kind,
            session_id=envelope.session_id or self._session_id,
            payload=envelope.payload,
            refs=envelope.refs,
        )

    def set_session_id(self, session_id: str) -> None:
        """Update the default session id (e.g. after a session rebind)."""
        self._session_id = str(session_id or "")

    def snapshot(self) -> dict[str, Any]:
        """Return a small liveness record for diagnostics."""
        return {
            "session_id": self._session_id,
            "bus": self._bus.name,
            "count": self._bus.count,
            "closed": self._bus.closed,
        }

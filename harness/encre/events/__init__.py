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

__doc__ = """Typed event infrastructure for the Encre agent.

Exports:

* :class:`EventSourcedBus` -- the single append-only event backbone; it also
  carries named-phase lifecycle hooks with the historical
  ``pre_model_request`` semantics.
* :class:`BusEventPort` -- the ``EventPort`` adapter that appends versioned
  envelopes to the backbone (the kernel's only observation exit).
* :class:`LedgerEvent` -- a single entry in the append-only ledger.
* :class:`EventStream` -- typed publish/subscribe fan-out stream with async
  iteration, projected over the backbone (the single contract between the
  loop and every event consumer: frontend transport, plugin taps, telemetry).
* ``PHASE_*`` constants -- well-known phase names.
* ``KIND_CONFIG_RELOADED`` -- the kind published on the backbone when a live
  loop re-applies its configuration (see :mod:`encre.loop.hot_reload`).
* Session-lifecycle events (:mod:`~encre.events.lifecycle`) -- typed
  ``SessionEvent`` dataclasses published through the backbone, including
  :class:`ConfigReloaded` for a hot reload.
* Wire projection (:mod:`~encre.events.wire`) -- the single source of truth
  that maps an ``AgentEvent`` onto the frame every transport ships.
* Retry observations (:mod:`~encre.events.retry`) -- the canonical
  :class:`RetryObservation` published on the backbone as ``retry``; the wire
  frame and telemetry retry records are projections of that one record.
"""

from encre.events.ledger import (
    KIND_CONFIG_RELOADED,
    PHASE_PRE_MODEL_REQUEST,
    PHASE_SESSION_END,
    PHASE_SESSION_START,
    PHASE_TURN_END,
    PHASE_TURN_START,
    EventSourcedBus,
    LedgerEvent,
)
from encre.events.lifecycle import (
    CheckpointCreated,
    CompactionCompleted,
    ConfigReloaded,
    EffectIntentRecorded,
    EffectObservationRecorded,
    PromptCacheReported,
    SessionEnded,
    SessionEvent,
    SessionStarted,
    TurnEnded,
    TurnStarted,
    UserMessagePersisted,
)
from encre.events.port import BusEventPort
from encre.events.retry import KIND_RETRY, RetryObservation
from encre.events.stream import EventStream

_WIRE_EXPORTS = frozenset(
    {
        "SessionSnapshot",
        "SnapshotNeed",
        "WireFrame",
        "project_event",
        "session_snapshot_need",
    }
)


def __getattr__(name: str) -> object:
    """Resolve wire-projection exports on first access.

    ``encre.utils.types`` imports the retry record from this package, while
    :mod:`encre.events.wire` imports the ``AgentEvent`` types back from
    ``encre.utils.types``.  Keeping the wire re-exports lazy breaks that
    import cycle without moving the projection or retry record out of the
    events package.
    """
    if name in _WIRE_EXPORTS:
        from encre.events import wire

        return getattr(wire, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "KIND_CONFIG_RELOADED",
    "KIND_RETRY",
    "PHASE_PRE_MODEL_REQUEST",
    "PHASE_SESSION_END",
    "PHASE_SESSION_START",
    "PHASE_TURN_END",
    "PHASE_TURN_START",
    "BusEventPort",
    "CheckpointCreated",
    "CompactionCompleted",
    "ConfigReloaded",
    "EffectIntentRecorded",
    "EffectObservationRecorded",
    "EventSourcedBus",
    "EventStream",
    "LedgerEvent",
    "PromptCacheReported",
    "RetryObservation",
    "SessionEnded",
    "SessionEvent",
    "SessionSnapshot",
    "SessionStarted",
    "SnapshotNeed",
    "TurnEnded",
    "TurnStarted",
    "UserMessagePersisted",
    "WireFrame",
    "project_event",
    "session_snapshot_need",
]

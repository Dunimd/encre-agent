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

"""Ember: the agent's own restrained voice on the ``ember-main`` surface.

Ember is how the agent proactively reports *itself* to the user -- not a chat
reply to a request, but a self-initiated, evidence-typed message.  Two classes,
each gated by :class:`~encre.improve.autonomy.gate.ProactiveReportGate`:

* ``uncertainty_check`` -- self-evolution hit a low-confidence destructive
  verdict and wants the user to confirm before it lands (idle-gated).  The
  message quotes the memory at stake, never just its arbitration kind.
* ``memory_followup`` -- a standing commitment came due; a nudge about the
  open loop (idle-gated).

A finished autonomous self-run is deliberately silent: it is work the user
asked for, so no ``task_progress`` ping is pushed into Ember.  The pure text
builder (:func:`build_task_progress_report`) is still exported for callers
that need that announcement shape on another surface.

Restraint is the whole point: every message passes quiet hours, a daily budget,
a minimum gap, and an idle gate before it may be spoken.

The flagship facade is :class:`~encre.improve.autonomy.bus.ProactiveReportBus`: it listens
on the shared evolution engine's surface mirror (and polls for due commitments),
builds an evidence report, gates it, and emits it onto ``ember-main`` (surfaced by
app.py's Ember listener as an ``ember_message`` broadcast).
"""

from __future__ import annotations

from encre.improve.autonomy.bus import (
    EMBER_SESSION_ID,
    ProactiveReportBus,
    build_memory_followup_report,
    build_task_progress_report,
    build_uncertainty_check_report,
    emit_ember_report,
    get_shared_proactive_report_bus,
)
from encre.improve.autonomy.gate import ProactiveReportGate
from encre.improve.autonomy.governor import AutonomyGovernor, get_shared_autonomy_governor
from encre.improve.autonomy.persona import persona_brief, steward_brief

__all__ = [
    "EMBER_SESSION_ID",
    "AutonomyGovernor",
    "ProactiveReportBus",
    "ProactiveReportGate",
    "build_memory_followup_report",
    "build_task_progress_report",
    "build_uncertainty_check_report",
    "emit_ember_report",
    "get_shared_autonomy_governor",
    "get_shared_proactive_report_bus",
    "persona_brief",
    "steward_brief",
]

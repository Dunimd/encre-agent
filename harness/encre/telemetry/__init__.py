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

__doc__ = """Telemetry subsystem for Encre.

Groups the two formerly top-level ``telemetry*`` modules into one package:

* :mod:`encre.telemetry.recorder` -- the :class:`EncreTelemetry` structured
  event recorder (turn / tool-call / retry records, redaction);
* :mod:`encre.telemetry.subscriber` -- the backbone subscriber that feeds the
  recorder from domain/metrics events (telemetry never receives direct kernel
  calls);
* :mod:`encre.telemetry.otlp` -- the optional OTLP exporter bridge.
"""

from encre.events.retry import RetryObservation
from encre.telemetry.recorder import (
    EncreTelemetry,
    ToolCallRecord,
    TurnRecord,
)
from encre.telemetry.spans import TelemetrySpanSubscriber
from encre.telemetry.subscriber import TelemetrySubscriber

__all__ = [
    "EncreTelemetry",
    "RetryObservation",
    "TelemetrySpanSubscriber",
    "TelemetrySubscriber",
    "ToolCallRecord",
    "TurnRecord",
]

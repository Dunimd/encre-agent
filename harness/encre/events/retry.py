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

__doc__ = """Canonical retry observation published on the unified event stream.

One failed request can produce retries at several layers: the transport
backoff inside a backend call, the loop's transient-error recovery, or a
fallback-model switch.  They all funnel into :class:`RetryObservation`, which
the loop publishes as a ``retry`` envelope through the
:class:`~encre.contracts.ports.EventPort` seam.

Consumers are projections over that one record:

* the frontend receives it as the transient ``retry`` wire frame;
* :class:`~encre.telemetry.subscriber.TelemetrySubscriber` folds it into
  :class:`~encre.telemetry.recorder.EncreTelemetry` retry statistics.

Keeping the record here means neither the telemetry recorder nor the wire
types own a second, drifting retry shape.
"""


"""Retry observation re-exported from :mod:`encre.utils.types`.

The canonical :class:`RetryObservation` dataclass and ``KIND_RETRY`` live in
``encre.utils.types`` (which the wire projection already imports as its event
vocabulary).  This module keeps the historical import path so event consumers
and telemetry keep referencing one record type.
"""

from encre.utils.types import KIND_RETRY, RetryObservation

__all__ = ["KIND_RETRY", "RetryObservation"]

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

__doc__ = """The single subscription layer for every agent trigger source.

Historically four systems subscribed to the event backbone on their own
(scheduler, hooks, commitment scan, stream bridge) and five components used
``bus.subscribe("*")`` wildcard filters that received *every* event and
filtered internally.  This package is the fix: one declarative
:class:`Subscription` model, one :class:`SubscriptionRegistry` that dedupes
by stable key, subscribes only the explicit kinds a subscriber actually
handles, and exposes :meth:`SubscriptionRegistry.describe` so "who listens
to what" is always answerable instead of invisible.

Every new trigger source (time, hook, in-process event, file change,
content watch, commitment, gateway message) MUST register through
:meth:`SubscriptionRegistry.register` — direct ``bus.subscribe`` calls in
feature code are the legacy path and are being migrated.
"""

from encre.triggers.model import (
    Action,
    NotifyPolicy,
    Subscription,
    TriggerSource,
    should_notify,
)
from encre.triggers.registry import (
    SubscriptionRegistry,
    get_shared_registry,
    reset_shared_registry,
)

__all__ = [
    "Action",
    "NotifyPolicy",
    "Subscription",
    "SubscriptionRegistry",
    "TriggerSource",
    "get_shared_registry",
    "reset_shared_registry",
    "should_notify",
]

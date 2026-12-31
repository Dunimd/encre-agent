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

__doc__ = """Declarative model for triggers and subscriptions.

A *trigger source* produces events; a *subscription* declares what one
listener cares about and what to do about it.  The model is deliberately
plain data: it serialises, it compares by value through :meth:`Subscription.key`,
and the :class:`SubscriptionRegistry` uses that key to guarantee that the
same logical subscription is never wired twice.
"""


import enum
from dataclasses import dataclass, field
from typing import Any, Callable


class NotifyPolicy(enum.Enum):
    """When a finished or changed thing may reach the user.

    ``ALWAYS``    -- voice every occurrence.
    ``ON_CHANGE`` -- voice only when the result differs from the previous
                     run (the default: repeated identical outputs are noise).
    ``ON_FAILURE``-- voice only failures; successes are silent.
    ``DIGEST``    -- never voice immediately; accumulate for a periodic digest.
    ``NEVER``     -- fully silent; the result lands in the ledger only.
    """

    ALWAYS = "always"
    ON_CHANGE = "on_change"
    ON_FAILURE = "on_failure"
    DIGEST = "digest"
    NEVER = "never"


class TriggerSource(enum.Enum):
    """Where a subscription's events come from."""

    TIME = "time"                # scheduler: cron / one-shot / workflow
    HOOK = "hook"                # lifecycle hooks (24 kinds)
    EVENT = "event"              # in-process backbone events
    FILE = "file"                # on_file_change watchers
    CONTENT = "content"          # external content: url diff / rss / api
    COMMITMENT = "commitment"    # governor commitment scan
    GATEWAY = "gateway"          # inbound IM / platform messages


class Action(enum.Enum):
    """What a subscription does when its event fires."""

    WAKE_AGENT = "wake_agent"    # hand the event to the agent for reasoning
    NOTIFY_USER = "notify_user"  # voice to the user (through the gate)
    RUN_WORKFLOW = "run_workflow"  # execute a bound workflow / job
    OBSERVE = "observe"          # passive internal observer (no wake, no user voice)


def should_notify(
    policy: NotifyPolicy | str,
    *,
    changed: bool,
    failed: bool,
) -> bool:
    """Decide whether an occurrence may be voiced, per :class:`NotifyPolicy`.

    Args:
        policy: The subscription's policy (enum or raw string value).
        changed: Whether this occurrence differs from the previous one.
        failed: Whether this occurrence is a failure.

    Returns:
        True when the occurrence may reach the user-facing path.
    """
    if isinstance(policy, str):
        try:
            policy = NotifyPolicy(policy)
        except ValueError:
            policy = NotifyPolicy.ON_CHANGE
    if failed:
        return policy is not NotifyPolicy.NEVER
    if policy is NotifyPolicy.ALWAYS:
        return True
    if policy is NotifyPolicy.ON_CHANGE:
        return changed
    if policy is NotifyPolicy.ON_FAILURE:
        return False
    if policy is NotifyPolicy.DIGEST:
        return False
    return False  # NEVER


@dataclass(frozen=True)
class Subscription:
    """One logical trigger subscription.

    Attributes:
        owner: Who declared it (module or plugin id).  Part of the identity.
        source: The trigger source producing the events.
        kinds: Explicit event kinds this subscription handles.  ``"*"``
            is allowed for genuine semantic bridges but is audited by the
            registry; feature code should always list explicit kinds.
        action: What to do when the event fires.
        name: Human-readable label; part of the identity.
        notify_policy: Voicing policy for user-facing results.
        filter: Optional extra predicate over the event payload.
        metadata: Free-form details (workflow id, watch target, ...).
    """

    owner: str
    source: TriggerSource
    kinds: tuple[str, ...]
    action: Action = Action.WAKE_AGENT
    name: str = ""
    notify_policy: NotifyPolicy = NotifyPolicy.ON_CHANGE
    filter: Callable[[Any], bool] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def key(self) -> tuple[str, str, str, str, str]:
        """Stable identity used by the registry to deduplicate."""
        kinds = ",".join(sorted(set(self.kinds)))
        return (self.owner, self.source.value, kinds, self.action.value, self.name)

    def matches(self, kind: str, payload: Any = None) -> bool:
        """Whether ``kind`` (and optionally the payload) passes this sub."""
        if "*" not in self.kinds and kind not in self.kinds:
            return False
        if self.filter is None:
            return True
        try:
            return bool(self.filter(payload))
        except Exception:
            return False

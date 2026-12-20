#!/usr/bin/env python3

# Copyright (c) 2025-2026 Wenze Wei. All Rights Reserved.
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


"""Shared constants for the peer dialogue channel.

Split out of :mod:`encre.swarm.dialogue` so both the domain model and the
tool factories (:mod:`encre.swarm.dialogue_tools`) can read them without a
circular import; ``dialogue`` re-exports every name.
"""

from __future__ import annotations

#: Physical cap on one agent's pending inbox (oldest-evicted).  NOT a send
#: policy -- sends are never refused for count; this only bounds RAM.
PENDING_QUEUE_CAP: int = 200

#: Cap on a single message body (chars).  Oversized bodies are truncated
#: with a marker instead of refused -- the channel is unlimited by policy.
MAX_MESSAGE_CHARS: int = 8000

#: Allowed structured kinds for peer messages.
MESSAGE_KINDS: tuple = (
    "question", "finding", "request", "review_request", "handoff", "interrupt",
)

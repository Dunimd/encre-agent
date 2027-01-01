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

__doc__ = """Typed session-lifecycle events published on the loop's event stream.

These events mirror the session/turn lifecycle the hook system observes
(``on_session_start``, ``on_turn_start``, ``on_checkpoint``, ``on_turn_end``,
``on_session_end``, ``on_user_message_persisted``) but are delivered on the
typed :class:`~encre.events.EventStream`, so every consumer of agent output
-- frontend transport, plugin taps, telemetry -- sees the full lifecycle
through the single event contract.
"""

from dataclasses import dataclass
from typing import Any


@dataclass
class SessionStarted:
    """A run started for a session (after the system prompt is built)."""
    session_id: str


@dataclass
class SessionEnded:
    """A run finished; ``reason`` is ``"cancelled"`` or ``"max_tokens"``."""
    session_id: str
    reason: str


@dataclass
class TurnStarted:
    """A turn iteration began (before the pre-model compaction phase)."""
    turn: int


@dataclass
class TurnEnded:
    """A turn iteration finished; ``event_count`` is the AgentEvent count."""
    turn: int
    event_count: int


@dataclass
class CheckpointCreated:
    """A session checkpoint was persisted for the turn."""
    turn: int
    label: str


@dataclass
class CompactionCompleted:
    """Context compaction produced a new persisted view overlay."""

    session_id: str
    branch_id: str
    boundary_id: str
    reason: str
    strategy: str
    old_tokens: int
    new_tokens: int
    old_count: int
    new_count: int


@dataclass
class EffectIntentRecorded:
    """A side-effecting capability declared its intent before execution."""

    session_id: str
    intent_id: str
    capability_id: str
    side_effect: str
    idempotency: str
    turn_key: str = ""
    args_hash: str = ""


@dataclass
class EffectObservationRecorded:
    """Terminal observation of a previously recorded effect intent."""

    session_id: str
    intent_id: str
    capability_id: str
    status: str
    result_summary: str = ""
    error_code: str = ""
    verified: bool = False


@dataclass
class PromptCacheReported:
    """Per-request prompt-cache prefix diagnostics and usage hit rate."""

    session_id: str
    turn: int
    model: str
    prompt_tokens_total: int
    cache_read_tokens: int
    cache_creation_tokens: int
    hit_rate: float
    prefix_hash: str
    first_changed_index: int
    changed_kind: str
    tools_changed: bool
    source_fields: tuple[str, ...] = ()
    first_changed_label: str = ""
    first_changed_section: str = ""
    first_changed_block_index: int = -1
    cache_invalidated: bool = False
    cache_boundary_breached: bool = False
    stable_segments: int = 0
    segment_count: int = 0
    total_bytes: int = 0
    cache_read_source: str = ""
    cache_write_source: str = ""
    cumulative_hit_rate: float = 0.0
    cumulative_requests: int = 0
    cumulative_prompt_tokens_total: int = 0
    cumulative_cache_read_tokens: int = 0
    cumulative_cache_creation_tokens: int = 0

    def to_payload(self) -> dict[str, Any]:
        """Return the JSON-native diagnostic fields shared by wire and telemetry."""
        return {
            "turn": self.turn,
            "model": self.model,
            "prompt_tokens_total": self.prompt_tokens_total,
            "cache_read_tokens": self.cache_read_tokens,
            "cache_creation_tokens": self.cache_creation_tokens,
            "hit_rate": self.hit_rate,
            "prefix_hash": self.prefix_hash,
            "first_changed_index": self.first_changed_index,
            "first_changed_label": self.first_changed_label,
            "first_changed_section": self.first_changed_section,
            "first_changed_block_index": self.first_changed_block_index,
            "changed_kind": self.changed_kind,
            "tools_changed": self.tools_changed,
            "cache_invalidated": self.cache_invalidated,
            "cache_boundary_breached": self.cache_boundary_breached,
            "stable_segments": self.stable_segments,
            "segment_count": self.segment_count,
            "total_bytes": self.total_bytes,
            "cache_read_source": self.cache_read_source,
            "cache_write_source": self.cache_write_source,
            "cumulative_hit_rate": self.cumulative_hit_rate,
            "cumulative_requests": self.cumulative_requests,
            "cumulative_prompt_tokens_total": self.cumulative_prompt_tokens_total,
            "cumulative_cache_read_tokens": self.cumulative_cache_read_tokens,
            "cumulative_cache_creation_tokens": self.cumulative_cache_creation_tokens,
            "source_fields": list(self.source_fields),
        }


@dataclass
class UserMessagePersisted:
    """The user message was flushed to durable storage.

    ``content`` carries the verbatim user text so memory-side observers
    (the significance judge) can judge what the user actually said; the
    transcript itself is the durable record, this field feeds cognition.
    """
    session_id: str
    content: str = ""


@dataclass
class ConfigReloaded:
    """A live loop re-applied its configuration without being rebuilt.

    Published alongside the ``config_reloaded`` entry on the append-only
    backbone, so a plugin or telemetry tap sees the reload through the same
    typed contract as the rest of the lifecycle.  This is not an ``AgentEvent``
    and therefore projects to no transport frame: reload is administrative,
    and a client that needs to re-read settings should do so explicitly.
    """

    session_id: str
    config_fingerprint: str = ""
    config_changed: bool = False
    surfaces: tuple[str, ...] = ()
    skills_reloaded: int = 0
    warnings: tuple[str, ...] = ()


SessionEvent = (
    SessionStarted
    | SessionEnded
    | TurnStarted
    | TurnEnded
    | CheckpointCreated
    | UserMessagePersisted
    | ConfigReloaded
    | CompactionCompleted
    | EffectIntentRecorded
    | EffectObservationRecorded
    | PromptCacheReported
)

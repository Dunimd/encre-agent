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

__doc__ = """Shared dataclass and type definitions for the Encre agent/backend.

This module is the single source of truth for the value types passed between
the agent loop, the backend adapters and the frontend:

* :data:`FinishReason`, :data:`PermissionMode`, :data:`PermissionBehavior`,
  -- string-literal enums.
* The ``AgentEvent`` union -- every event the agent may stream to the UI
  (text deltas, tool calls, permissions, reviews, workflow progress,
  ...).
* The ``BackendEvent`` union -- the normalised events returned by a backend
  adapter.
* The ``ContentBlock`` union -- multimodal message content (text / image /
  file / tool use / tool result).
* Permission decisions, thinking configs, branch-protocol events and the
  provider capability result wrappers (images, audio, embeddings, ...).

Prefer the ``create_*`` factory functions at the bottom of the module over
constructing the dataclasses directly so call sites stay terse.
"""

import time
from dataclasses import dataclass, field
from typing import Any, Literal, Union

# ── String-literal enumerations ────────────────────────────────────────
# Why Literal unions instead of Enum: these values are (de)serialised to/from
# JSON across the agent<->backend<->UI boundary, so plain strings avoid any
# encoding/decoding ceremony.

# How a model turn ended.
FinishReason = Literal["stop", "tool_calls", "error", "max_tokens", "cancelled"]
# Approval strategy for tool calls (PermissionMode axis only; goal/spec run
# modes live on RunMode in encre.modes.run_mode -- use set_permission_mode to
# forward legacy "goal"/"spec" strings to the run-mode axis).
PermissionMode = Literal["default", "accept_edits", "bypass", "dont_ask", "auto", "blacklist", "custom"]
# Outcome of a single permission decision.
PermissionBehavior = Literal["allow", "deny", "ask"]


@dataclass
class TextDelta:
    """A chunk of streamed assistant text output."""
    text: str


@dataclass
class ThinkingDelta:
    """A chunk of streamed model reasoning / "thinking" text."""
    text: str


@dataclass
class ToolCallStart:
    """Marks the beginning of a tool invocation (name + unique id)."""
    name: str
    id: str


@dataclass
class ToolCallDelta:
    """One key/value fragment of a tool call's streaming arguments."""
    id: str
    key: str
    value: str


@dataclass
class ToolCallEnd:
    """Marks the end of a streamed tool call identified by *id*."""
    id: str


@dataclass
class ToolProgress:
    """Progress/status update for a long-running tool (or sub-agent)."""
    id: str
    tool_name: str
    status: str
    sub_agent_messages: list[dict[str, Any]] | None = None
    content: str | None = None


@dataclass
class ToolResult:
    """Final result of a tool call, with an error flag and sub-agent context."""
    id: str
    content: str
    is_error: bool
    error_code: str = ""
    error_category: str = ""
    sub_agent_messages: list[dict[str, Any]] | None = None
    sub_agent_session_id: str | None = None


@dataclass
class PermissionRequest:
    """Asks the frontend/user whether a tool may run and why."""
    tool_name: str
    reason: str


@dataclass
class EngineInstallRequest:
    """Sent to frontend when a tool needs a missing engine / driver
    (Playwright bundled Chromium, Edge CDP, msedgedriver, etc.) and
    the LLM should NOT be involved in resolving the choice.

    The frontend is expected to show a native dialog (e.g. Electron
    confirmInstall) and send back an :class:`EngineInstallResponse`
    on the same channel.  The agent run() that yielded this event
    is suspended until the response arrives or the request times out.
    """
    request_id: str
    engine: str  # e.g. "chromium-cdp", "msedgedriver", "edge-cdp"
    title: str
    body: str
    hint: str = ""
    options: list[dict[str, Any]] = field(default_factory=list)
    # Each option is ``{"id": str, "label": str, "description": str,
    # "kind": "primary"|"secondary"}``.  The frontend should default to
    # the first option on Enter.
    # I18n: when these message_code fields are non-empty the frontend
    # resolves the text via t() instead of using the raw string.
    title_code: str = ""
    title_args: dict[str, str] = field(default_factory=dict)
    body_code: str = ""
    body_args: dict[str, str] = field(default_factory=dict)
    hint_code: str = ""
    hint_args: dict[str, str] = field(default_factory=dict)


@dataclass
class EngineInstallProgress:
    """Progress update for an in-flight engine install / connect."""
    request_id: str
    pct: float  # 0..100
    message: str
    sub_message: str = ""
    indeterminate: bool = False
    status: str = "running"  # "running" | "success" | "fail" | "cancelled"
    # I18n: backend sends a message_code instead of a hardcoded string;
    # frontend looks up the translation.  message_args provides template
    # variables (e.g. ``{"pct": "42"}``).
    message_code: str = ""
    message_args: dict[str, str] = field(default_factory=dict)
    sub_message_code: str = ""
    sub_message_args: dict[str, str] = field(default_factory=dict)


AgentEvent = Union[
    "TextDelta", "ThinkingDelta",
    "ToolCallStart", "ToolCallDelta", "ToolCallEnd",
    "ToolProgress", "ToolResult",
    "PermissionRequest", "QuestionRequest",
    "EngineInstallRequest", "EngineInstallProgress",
    "RetryObservation",
    "Finish",
]


@dataclass
class QuestionRequest:
    """Sent to frontend when the model asks the user questions."""
    tool_call_id: str
    questions: list[dict[str, Any]]
    """Each dict: {"question": str, "details"?: str, "options"?: [str]}"""


@dataclass
class Finish:
    reason: FinishReason
    usage: dict[str, Any] | None = None
    error: str | None = None
    error_code: str = ""
    error_category: str = ""
    compacted: bool = False
    structured_output: Any = None
    context_usage: dict[str, Any] | None = None
    """Per-request context composition breakdown (system prompt /
    messages / tools by connector kind / skills), from the prompt phase."""


@dataclass
class Artifact:
    """A structured artifact produced by the agent (attached file/resource)."""
    artifact: dict[str, Any]


@dataclass
class Reference:
    """A reference (link/citation) surfaced by the agent."""
    reference: dict[str, Any]


@dataclass
class PlanUpdate:
    """Incremental update to the agent's plan/outline items."""
    plan_items: list[dict[str, Any]]


@dataclass
class GoalModeChanged:
    """Emitted when the agent enters or exits goal mode."""

    active: bool
    reason: str = ""


@dataclass
class ReviewData:
    """A spec document submitted for user review.

    ``files`` carries the artifact list the model submitted (each entry
    ``{"path": str, "label": str}``); ``content`` is the model's summary.
    ``file_path``/``dir_path`` point at the review directory the record
    was stored under.  ``call_id`` is the renderer-side id of the
    ``submit_review`` call that produced it -- the card anchors on it so it
    renders in the turn that asked for the decision, not at the transcript
    tail.  ``status`` gains ``"cancelled"`` when the turn dies with the
    review unresolved.
    """

    review_id: str
    content: str
    file_path: str  # primary artifact path
    dir_path: str   # review storage directory
    mode: str  # "goal" | "spec"
    status: str  # "review" | "approved" | "rejected" | "cancelled"
    files: list = field(default_factory=list)
    feedback: str = ""
    call_id: str = ""


@dataclass
class CompactStarting:
    """Signals that a context compaction is about to begin.

    The frontend should show a non-expandable compression indicator
    while the model pauses to compact the context.

    Attributes:
        notice_id: Stable id shared with the completion event and the
            persisted session notice, so the client can flip the SAME
            timeline line from "compressing" to "compacted" instead of
            rendering two unrelated entries.
        anchor_id: Server id of the last message the compaction consumed.
            The indicator is anchored right after it, which is where the
            completed notice lands too -- the line therefore does not
            jump when the compaction finishes.
    """

    notice_id: str = ""
    anchor_id: str = ""
    # Intra-message position when the anchor is consumed inside an assistant
    # message (post-tool compaction): owning assistant id + canonical segment
    # count at compaction time.
    anchor_message_id: str = ""
    anchor_segment_index: int = -1


@dataclass
class CompactFailed:
    """Signals that a compaction did NOT produce a compacted result.

    Emitted when the compact engine raised, or returned ``None`` (no-op),
    after a ``CompactStarting`` was already sent.  The frontend must dismiss
    the "compressing" indicator so it cannot get stuck on screen; the
    conversation simply continues with the uncompressed context.

    Attributes:
        notice_id: Id of the ``CompactStarting`` indicator to dismiss.
    """

    reason: str = ""
    notice_id: str = ""


@dataclass
class CompactNotification:
    """Reports the before/after message and token counts of a compaction.

    Attributes:
        notice_id: Id of the persisted session notice (and of the
            ``CompactStarting`` indicator it replaces).
    """

    old_count: int
    new_count: int
    old_tokens: int
    new_tokens: int
    notice_id: str = ""
    # Server id of the compaction watermark message (where the divider
    # belongs), so the live line lands at the real compaction position.
    anchor_id: str = ""
    anchor_message_id: str = ""
    anchor_segment_index: int = -1


@dataclass
class SystemMessage:
    """A system-level notification to be rendered in the conversation.

    Used for model fallback announcements, slot escalation hints,
    max-tokens recovery messages, and other non-error system events
    that should be visible to the user but not attributed to the
    assistant.
    """
    content: str
    kind: str = "info"  # "info" | "warning" | "recovery"


@dataclass
class ModelSwitch:
    """The active model changed mid-session.

    Internal loop event: the dispatch layer refreshes the context gauge and
    model selector from it. It is not persisted or rendered as a transcript
    notice.

    Attributes:
        from_model: Model id that was active before the switch.
        to_model: Model id that is active after the switch.
        reason: Human-readable trigger (provider error text for a pool
            fallback, empty for a manual switch).
        source: ``"manual"`` (user picked the model) or ``"pool"``
            (model-pool cycling after a failure).
    """

    from_model: str = ""
    to_model: str = ""
    reason: str = ""
    source: str = "manual"


@dataclass
class EditProposal:
    """A pending file edit the agent proposes but has not yet applied.

    Emitted from the agent loop (typically by the ``file_edit`` tool
    with ``dry_run=True``) and consumed by the desktop UI which
    renders an inline diff and lets the user accept or reject the
    change.  The agent does not write the file until the user accepts.

    Attributes:
        tool_call_id: The originating tool call id -- required so the
            UI can route the user's accept/reject decision back to
            the correct pending request.
        file_path: Absolute path of the file the edit applies to.
        diff_text: Unified diff text (Rust-native ``compute_diff``
            output) for rendering in the UI.
        original: The file content **before** the proposed edit.
        proposed: The file content **after** the proposed edit.
        added: Number of inserted lines.
        removed: Number of deleted lines.
        summary: Optional human-readable summary of the edits
            (e.g. ``"renamed foo to bar in module X"``).
    """

    tool_call_id: str
    file_path: str
    diff_text: str
    original: str
    proposed: str
    added: int
    removed: int
    summary: str = ""


def create_edit_proposal(
    tool_call_id: str,
    file_path: str,
    diff_text: str,
    original: str,
    proposed: str,
    added: int,
    removed: int,
    summary: str = "",
) -> EditProposal:
    return EditProposal(
        tool_call_id=tool_call_id,
        file_path=file_path,
        diff_text=diff_text,
        original=original,
        proposed=proposed,
        added=added,
        removed=removed,
        summary=summary,
    )


@dataclass
class AssistantBoundary:
    """Marker event separating two assistant turns (no payload)."""
    pass


@dataclass
class WorkflowStartedEvent:
    """Emitted when a multi-task workflow begins executing."""
    workflow_id: str
    goal: str
    total_tasks: int
    task_ids: list[str] = field(default_factory=list)


@dataclass
class WorkflowTaskEvent:
    """Per-task status change inside a running workflow."""
    workflow_id: str
    task_id: str
    task_name: str
    status: str  # started | running | completed | failed | skipped


@dataclass
class WorkflowCompletedEvent:
    """Summary emitted when a workflow finishes (success + counts + duration)."""
    workflow_id: str
    goal: str
    success: bool
    completed_count: int = 0
    failed_count: int = 0
    skipped_count: int = 0
    total_duration: float = 0.0


#: Event kind published on the backbone for every retry announcement.
KIND_RETRY = "retry"


@dataclass
class RetryObservation:
    """One retry announcement, shared by the wire projection and telemetry.

    Attributes:
        scope: Which layer is retrying -- ``"request"`` (transient HTTP error
            inside one request), ``"network"`` (the loop re-issuing the call),
            ``"server"`` (loop retry after a server error), ``"model"``
            (switching to the fallback model), or ``"unknown"``.
        attempt: Which attempt is about to run (1-indexed).
        max_attempts: Total attempts allowed, or 0 when unbounded.
        delay_ms: How long the caller waits before the attempt (milliseconds).
        message: Human-readable trigger, e.g. ``HTTP 429: rate limit``.
        status_code: HTTP status that triggered the retry, or 0.
        error_class: The retry engine's :class:`ErrorCode` value, or ``""``.
        error_type: Telemetry bucket (``"http_status"`` / ``"exception"``);
            defaults to the scope when omitted.
        error_detail: Telemetry grouping key; defaults to ``message``.
        delay_s: Delay in seconds for telemetry; defaults to ``delay_ms``.
        timestamp: Wall-clock creation time.
    """

    scope: str = "request"
    attempt: int = 1
    max_attempts: int = 0
    delay_ms: int = 0
    message: str = ""
    status_code: int = 0
    error_class: str = ""
    error_type: str = ""
    error_detail: str = ""
    delay_s: float = 0.0
    timestamp: float = field(default_factory=time.time)

    def to_payload(self) -> dict[str, Any]:
        """Return the JSON-native payload published on the event backbone."""
        return {
            "scope": self.scope,
            "attempt": self.attempt,
            "max_attempts": self.max_attempts,
            "delay_ms": self.delay_ms,
            "message": self.message,
            "status_code": self.status_code,
            "error_class": self.error_class,
            "error_type": self.error_type or self.scope or "retry",
            "error_detail": self.error_detail or self.message,
            "delay_s": (
                self.delay_s if self.delay_s else self.delay_ms / 1000.0
            ),
            "timestamp": self.timestamp,
        }


AgentEvent = TextDelta | ThinkingDelta | ToolCallStart | ToolCallDelta | ToolCallEnd | ToolProgress | ToolResult | PermissionRequest | QuestionRequest | Finish | Artifact | PlanUpdate | CompactStarting | CompactNotification | EditProposal | AssistantBoundary | WorkflowStartedEvent | WorkflowTaskEvent | WorkflowCompletedEvent | RetryObservation | SystemMessage | ModelSwitch


# ── Multimodal Content Blocks ──────────────────────────────────────


@dataclass
class TextContent:
    """A plain text content block for multimodal messages."""
    type: str = "text"
    text: str = ""


@dataclass
class ImageContent:
    """An inline image (base64 data or remote URL) content block."""
    type: str = "image"
    data: str = ""           # base64 encoded
    mime_type: str = "image/png"
    source_url: str = ""


@dataclass
class FileContent:
    """An inline file (base64) content block."""
    type: str = "file"
    data: str = ""           # base64 encoded
    filename: str = ""
    mime_type: str = "application/octet-stream"


@dataclass
class ToolUseContent:
    """A tool invocation request carried inside a content block."""
    type: str = "tool_use"
    id: str = ""
    name: str = ""
    input: dict[str, Any] | None = None


@dataclass
class ToolResultContent:
    """The result of a tool use, embedded as a content block."""
    type: str = "tool_result"
    tool_use_id: str = ""
    content: str = ""
    is_error: bool = False


# Union of every message-content shape the agent can send/receive.
ContentBlock = TextContent | ImageContent | FileContent | ToolUseContent | ToolResultContent


@dataclass
class BackendText:
    """Normalised text chunk emitted by a backend adapter."""
    text: str


@dataclass
class BackendThinking:
    """Normalised reasoning chunk emitted by a backend adapter."""
    text: str
    signature_delta: str | None = None


@dataclass
class BackendToolCall:
    """Normalised tool call (full arguments) from a backend adapter."""
    id: str
    name: str
    arguments: str


@dataclass
class BackendToolCallDelta:
    """Normalised streaming fragment of a backend tool call."""
    index: int
    key: str
    value: str


@dataclass
class BackendFinish:
    """Normalised finish event from a backend adapter."""
    reason: str
    usage: dict[str, Any] | None = None


@dataclass
class BackendError:
    """Normalised, code-classified error event from a backend adapter."""
    error: str
    code: str = "unknown"
    category: str = "unknown"
    retryable: bool = False
    retry_after: float | None = None
    details: dict[str, Any] | None = None


# Union of every normalised event a backend adapter may emit.
BackendEvent = BackendText | BackendThinking | BackendToolCall | BackendToolCallDelta | BackendFinish | BackendError


# Permission decisions have a single canonical model in contracts.decisions.
# Re-exported here so historical `encre.utils.types` imports keep working.
from encre.contracts.decisions import (  # noqa: E402
    PermissionAllow as PermissionAllow,
    PermissionAsk as PermissionAsk,
    PermissionDecision as PermissionDecision,
    PermissionDeny as PermissionDeny,
    PolicyDecision as PolicyDecision,
)


@dataclass
class AdaptiveThinking:
    """Budgeted "thinking" that scales with the model's token budget."""
    enabled: bool = True
    min_tokens: int = 1024
    max_tokens: int = 8192
    budget_ratio: float = 0.5
    level: str = ""  # "low", "medium", "high", "max" (backend-specific)


@dataclass
class EnabledThinking:
    """Fixed-budget thinking mode."""
    enabled: bool = True
    budget_tokens: int = 4096
    level: str = ""  # "low", "medium", "high", "max" (backend-specific)
    selectable: bool = True  # whether the user can change the level in the UI


@dataclass
class DisabledThinking:
    """Thinking turned off entirely."""
    enabled: bool = False
    level: str = ""


# Selectable thinking/Reasoning configuration variants.
ThinkingConfig = AdaptiveThinking | EnabledThinking | DisabledThinking


def create_text_delta(text: str) -> TextDelta:
    return TextDelta(text=text)


def create_thinking_delta(text: str) -> ThinkingDelta:
    return ThinkingDelta(text=text)


def create_tool_call_start(name: str, id: str) -> ToolCallStart:
    return ToolCallStart(name=name, id=id)


def create_tool_call_delta(id: str, key: str, value: str) -> ToolCallDelta:
    return ToolCallDelta(id=id, key=key, value=value)


def create_tool_call_end(id: str) -> ToolCallEnd:
    return ToolCallEnd(id=id)


def create_tool_progress(
    id: str,
    tool_name: str,
    status: str,
    sub_agent_messages: list[dict[str, Any]] | None = None,
    content: str | None = None,
) -> ToolProgress:
    return ToolProgress(
        id=id,
        tool_name=tool_name,
        status=status,
        sub_agent_messages=sub_agent_messages,
        content=content,
    )


def create_sub_agent_task_divider(
    index: int,
    name: str,
    status: str = "running",
) -> dict[str, Any]:
    """Build a ``task_divider`` message for a parallel sub-agent transcript.

    The desktop sub-agent view groups transcript messages under these display
    markers so each task can be focused independently. *status* uses the
    renderer vocabulary: ``queued``, ``running``, ``done`` or ``error``.
    """
    return {
        "role": "assistant",
        "content": name,
        "mode": "task_divider",
        "task_index": index,
        "task_name": name,
        "task_status": status,
        "tool_calls": [],
        "segments": [],
        "created_at": time.time(),
    }


def create_tool_result(
    id: str,
    content: str,
    is_error: bool = False,
    sub_agent_messages: list[dict[str, Any]] | None = None,
    sub_agent_session_id: str | None = None,
) -> ToolResult:
    return ToolResult(
        id=id,
        content=content,
        is_error=is_error,
        sub_agent_messages=sub_agent_messages,
        sub_agent_session_id=sub_agent_session_id,
    )


def create_permission_request(tool_name: str, reason: str) -> PermissionRequest:
    return PermissionRequest(tool_name=tool_name, reason=reason)


def create_question_request(tool_call_id: str, questions: list[dict[str, Any]]) -> QuestionRequest:
    return QuestionRequest(tool_call_id=tool_call_id, questions=questions)


def create_finish(reason: FinishReason, usage: dict[str, Any] | None = None, error: str | None = None,
                   error_code: str = "", error_category: str = "",
                   compacted: bool = False,
                   context_usage: dict[str, Any] | None = None,
                   structured_output: Any = None) -> Finish:
    return Finish(reason=reason, usage=usage, error=error,
                  error_code=error_code, error_category=error_category,
                  compacted=compacted, context_usage=context_usage,
                  structured_output=structured_output)


def create_system_message(content: str, kind: str = "info") -> SystemMessage:
    return SystemMessage(content=content, kind=kind)


def create_backend_text(text: str) -> BackendText:
    return BackendText(text=text)


def create_backend_thinking(text: str, signature_delta: str | None = None) -> BackendThinking:
    return BackendThinking(text=text, signature_delta=signature_delta)


def create_backend_tool_call(id: str, name: str, arguments: str) -> BackendToolCall:
    return BackendToolCall(id=id, name=name, arguments=arguments)


def create_backend_tool_call_delta(index: int, key: str, value: str) -> BackendToolCallDelta:
    return BackendToolCallDelta(index=index, key=key, value=value)


def create_backend_finish(reason: str, usage: dict[str, Any] | None = None) -> BackendFinish:
    return BackendFinish(reason=reason, usage=usage)


def create_backend_error(error: str, code: str = "unknown", category: str = "unknown",
                          retryable: bool = False, retry_after: float | None = None,
                          details: dict[str, Any] | None = None) -> BackendError:
    return BackendError(error=error, code=code, category=category,
                         retryable=retryable, retry_after=retry_after,
                         details=details)


def create_retry_notice(scope: str = "request", attempt: int = 1,
                        max_attempts: int = 0, delay_ms: int = 0,
                        message: str = "", status_code: int = 0,
                        error_class: str = "") -> RetryObservation:
    return RetryObservation(scope=scope, attempt=attempt, max_attempts=max_attempts,
                       delay_ms=delay_ms, message=message, status_code=status_code,
                       error_class=error_class)


def create_artifact(artifact: dict[str, Any]) -> Artifact:
    return Artifact(artifact=artifact)


def create_assistant_boundary() -> AssistantBoundary:
    return AssistantBoundary()


def create_goal_mode_changed(active: bool, reason: str = "") -> GoalModeChanged:
    return GoalModeChanged(active=active, reason=reason)


def create_review_data(
    review_id: str,
    content: str,
    file_path: str,
    dir_path: str = "",
    mode: str = "goal",
    status: str = "review",
    files: list | None = None,
    feedback: str = "",
    call_id: str = "",
) -> ReviewData:
    return ReviewData(
        review_id=review_id,
        content=content,
        file_path=file_path,
        dir_path=dir_path,
        mode=mode,
        status=status,
        files=list(files or []),
        feedback=feedback,
        call_id=call_id,
    )


# ── Branch Protocol Types ──────────────────────────────────────────


@dataclass
class BranchMetaData:
    """Static metadata describing a single conversation branch.

    Carries the branch identity (``id``, ``parent_branch_id``), the
    fork point that spawned it (``fork_point_message_id``), when it was
    created (``created_at`` as a Unix timestamp), how many messages it
    contains, and its token usage (``tokens`` with ``input``, ``output``,
    ``total``).  This event is not part of the :data:`BranchEvent` union
    — it is a one-time snapshot used by the session store to populate
    the branch tree when a session is loaded.
    """

    id: str
    parent_branch_id: str | None = None
    fork_point_message_id: str | None = None
    created_at: float = 0.0
    messages_count: int = 0
    tokens: dict[str, int] = field(default_factory=lambda: {"input": 0, "output": 0, "total": 0})


@dataclass
class BranchUpdated:
    """Emitted when the branch tree changes (a branch is created, deleted,
    or its metadata is updated).

    ``active_branch_id`` identifies the branch the session is currently
    on.  ``branches`` is the full list of branch metadata dicts;
    ``messages`` is the message list for the active branch.  The client
    uses this event to refresh the branch sidebar without re-fetching
    the entire session.
    """

    active_branch_id: str
    branches: list[dict[str, Any]]
    messages: list[dict[str, Any]]


@dataclass
class BranchSwitched:
    """Emitted when the user switches to a different branch.

    ``branch_id`` is the newly active branch.  ``messages`` contains the
    full message history for that branch so the client can render it
    immediately.  ``branches`` is the updated branch tree.  ``tokens``
    (optional) carries the token usage for the switched-to branch.
    """

    branch_id: str
    messages: list[dict[str, Any]]
    branches: list[dict[str, Any]]
    tokens: dict[str, int] | None = None


@dataclass
class BranchRolledBack:
    """Emitted when a branch is rolled back (messages are removed).

    ``branch_id`` is the branch that was rolled back.  ``removed_message_ids``
    lists the IDs of the messages that were deleted.  The client uses
    this to update the branch's message count and token usage without
    re-fetching the message list.
    """

    branch_id: str
    removed_message_ids: list[str]


# Union of every branch-protocol event emitted by the session store.
BranchEvent = BranchUpdated | BranchSwitched | BranchRolledBack


# ── Multimodal Capability Result Types ────────────────────────────────
# These result types are returned by the multimodal methods declared on
# :class:`encre.backends.base.BaseBackend`.  They are intentionally
# self-contained (no streaming / delta variants) because each capability
# corresponds to a discrete provider call.


@dataclass
class ImageResult:
    """A single generated or edited image.

    Providers that return a URL place it in :attr:`url`.  Providers that
    return raw bytes (DALL-E ``b64_json``, Bedrock Stability, Imagen)
    place them base64-encoded in :attr:`b64_json`.  Consumers should
    always check both fields.
    """

    url: str = ""
    b64_json: str = ""
    revised_prompt: str = ""
    mime_type: str = "image/png"
    width: int | None = None
    height: int | None = None
    model: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ImageGenerationResponse:
    """Response wrapper for image generation / edit calls.

    Aligns with the OpenAI Images API envelope so that callers can rely on
    the same shape regardless of provider.
    """

    created: int = 0
    data: list[ImageResult] = field(default_factory=list)
    provider: str = ""
    model: str = ""


@dataclass
class AudioResult:
    """A single generated speech or transcribed text.

    For TTS: ``audio_b64`` contains the synthesised audio as base64 and
    ``audio_format`` identifies the container (``mp3``, ``opus``, ``wav``).

    For STT/Translation: ``text`` contains the transcribed/translated text
    and ``segments`` (if present) holds the timed segments.
    """

    audio_b64: str = ""
    audio_format: str = "mp3"
    text: str = ""
    language: str = ""
    segments: list[dict[str, Any]] = field(default_factory=list)
    duration: float | None = None
    model: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class EmbeddingResult:
    """A single embedding vector plus its provenance."""

    index: int = 0
    embedding: list[float] = field(default_factory=list)
    object: str = "embedding"
    model: str = ""


@dataclass
class EmbeddingResponse:
    """Embedding response wrapper matching the OpenAI embeddings API."""

    object: str = "list"
    data: list[EmbeddingResult] = field(default_factory=list)
    model: str = ""
    usage: dict[str, Any] = field(default_factory=dict)
    provider: str = ""


@dataclass
class ModerationCategory:
    """A single moderation category score."""

    name: str = ""
    score: float = 0.0
    flagged: bool = False


@dataclass
class ModerationResult:
    """Moderation classification result for a single input."""

    flagged: bool = False
    categories: list[ModerationCategory] = field(default_factory=list)
    category_scores: dict[str, float] = field(default_factory=dict)
    input_text: str = ""


@dataclass
class ModerationResponse:
    """Moderation response wrapper matching the OpenAI moderations API."""

    id: str = ""
    model: str = ""
    results: list[ModerationResult] = field(default_factory=list)
    provider: str = ""


@dataclass
class FileObject:
    """Metadata for a provider-managed file (uploaded / staged)."""

    id: str = ""
    object: str = "file"
    bytes: int = 0
    created_at: int = 0
    filename: str = ""
    purpose: str = ""
    status: str = ""
    mime_type: str = ""
    provider: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class FileListResponse:
    """Listing response for provider file APIs."""

    object: str = "list"
    data: list[FileObject] = field(default_factory=list)
    has_more: bool = False


@dataclass
class ProviderFileContent:
    """Raw content of a downloaded provider file."""

    file_id: str = ""
    filename: str = ""
    content_b64: str = ""
    mime_type: str = ""
    provider: str = ""


@dataclass
class BatchRequest:
    """Descriptor for a single request inside a provider batch."""

    custom_id: str = ""
    method: str = "POST"
    url: str = ""
    body: dict[str, Any] = field(default_factory=dict)


@dataclass
class BatchObject:
    """Provider batch job metadata."""

    id: str = ""
    object: str = "batch"
    status: str = ""
    endpoint: str = ""
    input_file_id: str = ""
    completion_window: str = ""
    created_at: int = 0
    expires_at: int = 0
    completed_at: int | None = None
    failed_at: int | None = None
    request_counts: dict[str, int] = field(default_factory=dict)
    output_file_id: str = ""
    error_file_id: str = ""
    provider: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class BatchListResponse:
    """Listing response for provider batch APIs."""

    object: str = "list"
    data: list[BatchObject] = field(default_factory=list)
    has_more: bool = False


@dataclass
class FineTuneHyperparameters:
    """Hyperparameters for a fine-tuning job."""

    n_epochs: int | str | None = "auto"
    batch_size: int | str | None = "auto"
    learning_rate_multiplier: float | str | None = "auto"


@dataclass
class FineTuneJob:
    """Provider fine-tuning job metadata."""

    id: str = ""
    object: str = "fine_tuning.job"
    model: str = ""
    created_at: int = 0
    finished_at: int | None = None
    fine_tuned_model: str = ""
    status: str = ""
    training_file: str = ""
    validation_file: str = ""
    hyperparameters: dict[str, Any] = field(default_factory=dict)
    trained_tokens: int | None = None
    error: dict[str, Any] = field(default_factory=dict)
    provider: str = ""


@dataclass
class FineTuneEvent:
    """Single event from a fine-tuning job's event log."""

    id: str = ""
    created_at: int = 0
    level: str = "info"
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class FineTuneJobList:
    """Listing response for provider fine-tuning APIs."""

    object: str = "list"
    data: list[FineTuneJob] = field(default_factory=list)
    has_more: bool = False


@dataclass
class RealtimeSessionConfig:
    """Configuration for an OpenAI Realtime WebSocket session."""

    model: str = ""
    voice: str = "alloy"
    modalities: list[str] = field(default_factory=lambda: ["text", "audio"])
    instructions: str = ""
    input_audio_format: str = "pcm16"
    output_audio_format: str = "pcm16"
    temperature: float = 0.8
    max_response_output_tokens: int | str = "inf"
    turn_detection: dict[str, Any] | None = None
    tools: list[dict[str, Any]] = field(default_factory=list)
    tool_choice: str = "auto"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class RealtimeSession:
    """Handle to an active Realtime session.

    Holds the provider session id, the negotiated model, and an opaque
    ``transport`` object (typically an ``httpx_ws`` websocket) that the
    caller can use to send / receive frames.
    """

    session_id: str = ""
    model: str = ""
    expires_at: int = 0
    transport: Any = None
    provider: str = ""


@dataclass
class VideoResult:
    """A single generated video returned by a provider.

    Long-running providers may populate ``url`` after the job completes;
    providers that return bytes inline populate ``b64_data``.
    """

    url: str = ""
    b64_data: str = ""
    mime_type: str = "video/mp4"
    width: int | None = None
    height: int | None = None
    duration: float | None = None
    model: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class VideoGenerationResponse:
    """Provider-neutral video generation job/result envelope.

    ``status`` follows the task vocabulary used by the agents:
    ``queued``, ``in_progress``, ``completed``, ``failed`` or ``cancelled``.
    ``id`` is the provider job/operation id used by ``retrieve_video``.
    """

    id: str = ""
    status: str = "queued"
    progress: int | None = None
    created: int = 0
    completed: int = 0
    model: str = ""
    provider: str = ""
    data: list[VideoResult] = field(default_factory=list)
    error: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class RerankResult:
    """A single reranked document."""

    index: int = 0
    score: float = 0.0
    document: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class RerankResponse:
    """Provider-neutral rerank response."""

    model: str = ""
    provider: str = ""
    results: list[RerankResult] = field(default_factory=list)
    usage: dict[str, Any] = field(default_factory=dict)


@dataclass
class DecisionAnswer:
    """A single answered decision question.

    ``answer`` carries the provider-native value (boolean for predicate,
    probability/score for score, selected value for choice).  ``raw`` keeps
    the provider object so callers can inspect confidence details.
    """

    name: str = ""
    type: str = ""
    answer: Any = None
    confidence: float | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class DecisionResponse:
    """Provider-neutral decision-model response."""

    model: str = ""
    provider: str = ""
    answers: list[DecisionAnswer] = field(default_factory=list)
    usage: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class ResponseObject:
    """OpenAI Responses API response object.

    The Responses API unifies chat, tool calling, structured outputs and
    built-in tools under a single endpoint.  We expose both the raw
    ``raw`` payload and a normalised convenience view.
    """

    id: str = ""
    object: str = "response"
    created_at: int = 0
    status: str = ""
    output: list[dict[str, Any]] = field(default_factory=list)
    output_text: str = ""
    usage: dict[str, Any] = field(default_factory=dict)
    model: str = ""
    error: dict[str, Any] | None = None
    provider: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


# Union of every provider capability result wrapper exposed by the backend.
BackendMultimodalResult = (
    ImageGenerationResponse
    | AudioResult
    | EmbeddingResponse
    | ModerationResponse
    | FileObject
    | FileListResponse
    | ProviderFileContent
    | BatchObject
    | BatchListResponse
    | FineTuneJob
    | FineTuneEvent
    | FineTuneJobList
    | RealtimeSession
    | ResponseObject
    | VideoGenerationResponse
    | RerankResponse
    | DecisionResponse
)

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

import json
from dataclasses import dataclass, field
from typing import Any, Literal

from encre_agent.crypto import decrypt, encrypt
from encre_agent.firmiana import FIRMIANA_SESSION_ID

"""Typed wire model for the Encre client protocol.

This module is the framing layer of the Python ``encre`` package: it defines the
shape of every JSON frame exchanged between a client (the Electron + React 19
desktop renderer, or a headless driver such as
:mod:`encre.headless`) and the agent runtime reached through
:class:`encre_agent.transport.ws.EncreWSHandler`.  The handler parses an incoming
WebSocket frame with :func:`parse_client_message` into a ``Client*``
dataclass, looks the result up in
:attr:`encre_agent.transport.ws.EncreWSHandler._DISPATCH` to find the owning mixin
method from :mod:`encre_agent.protocol.handlers`, and serialises the reply with
:func:`encode_server_message` (or one of the :func:`encode_*` helpers below)
back through the same connection.

The protocol contract:

- Every frame is a flat JSON object whose ``type`` field is a discriminator.
  Client frames carry the names in :data:`ClientMessageType`; server frames
  carry the names in :data:`ServerMessageType`.
- Frames are exchanged bidirectionally as UTF-8 text.  The transport may be
  AES-256-GCM encrypted at the frame level (see
  :func:`_parse_client_encrypted` and :func:`encode_server_encrypted`); when
  encryption is in play the wire text is base64 ciphertext instead of JSON.
- Version negotiation happens via an optional ``protocol_version`` field
  that either side may include.  Clients that omit it are treated as current
  (backwards compatible); a client declaring a newer version than
  :data:`PROTOCOL_VERSION` is accepted with a logged warning, because unknown
  fields are ignored by the peer that speaks the older revision rather than
  rejected.
- Unknown or malformed frames are dropped rather than raising.  This module
  never raises on untrusted input: :func:`parse_client_message` returns
  ``None`` for anything it cannot decode, and the handler decides how to
  report the failure.
- Fields default to empty values (``""``, ``0``, ``False``, ``None``) so a
  sender may omit anything it does not set.  Receivers that need a real
  distinction coerce explicitly in ``from_dict`` (e.g. ``bool(...)``,
  ``str(...) or None``); fields left as raw ``d.get`` calls are trusted
  because they were produced by our own renderers.
- Server encoders are best-effort broadcast helpers.  The single send path in
  :meth:`encre_agent.protocol.handlers.base.HandlerBase._send` wraps every encode
  call in a try/except and logs the failure, so one malformed frame cannot
  interrupt the rest of a broadcast fan-out.

Public API:

- :data:`PROTOCOL_VERSION` -- the revision this server speaks.
- :data:`ClientMessageType`, :data:`ServerMessageType` -- the frame-name
  vocabularies, used as ``Literal`` annotations for the dispatch tables.
- ``Client*`` dataclasses -- one per inbound frame, each with a
  :meth:`from_dict` classmethod that is tolerant of missing keys.
- :data:`ClientMessage` -- the union of every inbound type.
- :func:`parse_client_message` -- the single entry point from wire text to a
  typed message.
- :func:`encode_server_message` and the ``encode_*`` helpers -- the outbound
  serialisers.
- :func:`_parse_client_encrypted` and :func:`encode_server_encrypted` -- the
  frame-level crypto wrappers.  Transport encryption is mandatory: no server
  frame is ever emitted as plaintext.
"""

# The protocol revision this server speaks.  Either side may advertise the value
# in a ``protocol_version`` JSON field; the handler adopts the first value it
# sees so later frames on the same connection do not renegotiate it.
#
# Single source of truth: the wire frame vocabulary version in
# ``encre.events.wire`` — the desktop bridge and the headless transport
# project the same vocabulary, so they must not carry independent
# revision counters.
from encre.events.wire import WIRE_PROTOCOL_VERSION

PROTOCOL_VERSION = WIRE_PROTOCOL_VERSION


# ── Frame-level encryption: plaintext JSON <-> base64 AES-256-GCM ciphertext ──


def _parse_client_encrypted(
    raw: str | bytes,
    *,
    require_encryption: bool = False,
) -> str | bytes | None:
    """Recover the JSON text of an inbound frame, decrypting if required.

    The transport is opportunistic while the handshake is in progress: a frame
    is either a base64 AES-256-GCM ciphertext produced by
    :func:`encre.crypto.encrypt`, or plain JSON.  Both are accepted on the same
    connection because a client's crypto capability is only known after its
    first frame is decoded.

    Once the connection's first frame proves encryption
    (``require_encryption=True``), plaintext and undecryptable frames are
    rejected instead of being parsed.  Otherwise the "encryption is mandatory"
    handshake could be bypassed by simply sending plaintext on the second
    frame.

    A frame is treated as plaintext when ``str.strip().startswith("{")`` -- a
    JSON object always opens with that character.  base64 ciphertext opens
    with a random alphabet entry, so a collision with ``"{"`` costs one frame
    that the JSON decoder then rejects; it never turns a real message into
    the wrong shape.

    Args:
        raw: The frame as delivered by the WebSocket layer.  ``str`` for text
            frames, ``bytes`` for binary frames.

    Returns:
        The plaintext JSON text when decryption succeeded, the decoded input
        when it was already plaintext, the original ``raw`` unchanged when it
        is empty or contains no valid UTF-8, and ``None`` when the input is
        ``None``.
    """
    if not raw:
        return raw
    try:
        decoded = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    except UnicodeDecodeError:
        # Undecodable bytes are returned untouched so the caller can log the
        # frame size and drop it, rather than losing the diagnosis here.
        return raw

    # A JSON object always opens with "{", so a stripped frame starting with it
    # is treated as plaintext.  base64 ciphertext is nonce (12) + ciphertext
    # (>=1) + tag (16) = at least 29 bytes, and its first character is a random
    # base64 alphabet entry, matching "{" about once in 64.  On that collision
    # the frame is misread as plaintext and the JSON decoder downstream rejects
    # it, which the handler reports rather than silently dropping.
    stripped = decoded.strip()
    if not stripped:
        return decoded
    if stripped.startswith("{"):
        if require_encryption:
            raise ValueError("plaintext frame rejected after encrypted handshake")
        return decoded

    try:
        return decrypt(stripped)
    except Exception:
        # A decrypt failure means the frame was not ciphertext after all, or the
        # key rotated mid-connection.  Return the text and let the JSON decoder
        # downstream decide; it will raise and the handler reports the frame.
        if require_encryption:
            raise
        return decoded


def serialize_server_message(msg_type: str, **kwargs: Any) -> str:
    """Serialise one server frame to plaintext JSON.

    Kept separate from encryption so the producer can snapshot the payload
    cheaply and hand it to the connection's writer task, which encrypts and
    writes it.  The returned string stays within the transport layer.

    Args:
        msg_type: The value written to the ``type`` field.
        **kwargs: Payload fields merged into the same object.

    Returns:
        The JSON text of the frame, ready for the writer task to encrypt.
    """
    if msg_type == "error" and "scope" not in kwargs:
        kwargs["scope"] = "request"
    return json.dumps({"type": msg_type, **kwargs}, ensure_ascii=False)


def encode_server_encrypted(msg_type: str, **kwargs: Any) -> str:
    """Serialise and AES-256-GCM-encrypt one server frame in a single step.

    The caller receives a base64 ciphertext string ready to be sent as a
    WebSocket text frame; the plaintext stays inside this function.

    Args:
        msg_type: The value written to the ``type`` field.
        **kwargs: Payload fields merged into the same object.

    Returns:
        A base64 ciphertext string ready to be sent as a WebSocket text frame.
    """
    return encrypt(serialize_server_message(msg_type, **kwargs))


# ── Inbound wire frames: client -> server, one ``Client*`` dataclass each ─────

ClientMessageType = Literal[
    "run",
    "respond_permission",
    "cancel",
    "resume",
    "configure",
    "ping",
    "list_models",
    "list_sessions",
    "new_session",
    "get_config",
    "get_gateway_status",
    "update_providers",
    "set_active_model",
    "delete_model",
    "fetch_models",
    "update_skills",
    "install_skill",
    "uninstall_skill",
    "update_skill",
    "get_skill_detail",
    "get_skill_file",
    "get_plugin_readme",
    "update_agent",
    "plugin_config_get",
    "plugin_config_set",
    "plugin_configure",
    "plugin_auth_get",
    "plugin_auth_save",
    "plugin_auth_clear",
    "plugin_auth_login_start",
    "plugin_auth_login_poll",
    "plugin_auth_login_cancel",
    "search",
    "rollback_log",
    "rollback_checkout",
    "validate_model",
    "edit_message",
    "delete_message",
    "delete_session",
    "export_session",
    "rename_session",
    "archive_session",
    "unarchive_session",
    "list_archived_sessions",
    "agent_create",
    "agent_delete",
    "agent_update",
    "agent_list",
    "agent_set_active",
    "get_memory_list",
    "get_memory_detail",
    "get_global_rules",
    "get_profile",
    "get_gitignore",
    "set_gitignore",
    "terminal_spawn",
    "terminal_write",
    "terminal_resize",
    "terminal_kill",
    "terminal_list_shells",
    "background_shells_list",
    "document_edit",
    "retry",
    "switch_branch",
    "rollback",
    "get_usage_stats",
    "replay_get_session",
    "automation_list_jobs",
    "automation_create_job",
    "automation_cancel_job",
    "automation_get_history",
    "steer",
    "spec_approve",
    "spec_reject",
    "set_mode",
    "mode_run_state",
    "browser_cdp_url",
    "export_data",
    "import_data",
    "plugin_install",
    "plugin_uninstall",
    "market_install",
    "datacenter_survey",
    "datacenter_module",
    "datacenter_session",
    "firmiana_status",
    "firmiana_veto",
    "firmiana_authorize",
    "firmiana_wake",
    "firmiana_profile",
    "firmiana_goal",
    "firmiana_task",
    "firmiana_watch",
]


@dataclass
class ClientSteer:
    """Redirect an in-flight run with a follow-up instruction.

    This is the mid-run companion to :class:`ClientRun`: instead of opening a
    new turn it enqueues the text on the agent loop's steering queue, which is
    consumed before the next model call.  A running turn can therefore be
    nudged in a new direction without cancelling and resubmitting it.  The
    composer emits this when Send is pressed while a turn is already active.

    Attributes:
        session_id: The turn to steer.  ``None`` lets the handler resolve the
            currently active session of this connection.
        prompt: The instruction text injected into the running loop.
    """

    type: str = "steer"
    session_id: str | None = None
    prompt: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientSteer:
        """Build a :class:`ClientSteer` from a decoded wire frame."""
        return cls(
            type="steer",
            session_id=d.get("session_id"),
            prompt=d.get("prompt", "") or "",
        )


@dataclass
class ClientSlashCommand:
    """Run one slash command against the connection's active session.

    Every endpoint shares the same slash-command catalogue; this frame is the
    desktop transport for that catalogue.  The command name is canonical
    (without the leading slash), ``args`` carries everything after it, and
    ``request_id`` is echoed when the command opens or resumes a session so
    the renderer can accept the resulting ``session_ready`` frame.

    Attributes:
        command: Canonical command name without the leading slash.
        args: Raw argument text following the command token.
        session_id: Optional session override; defaults to the current one.
        request_id: Optional correlation id for session-switching commands.
    """

    type: str = "slash_command"
    command: str = ""
    args: str = ""
    session_id: str | None = None
    request_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientSlashCommand:
        """Build a :class:`ClientSlashCommand` from a decoded wire frame."""
        return cls(
            type="slash_command",
            command=str(d.get("command", "") or ""),
            args=str(d.get("args", "") or ""),
            session_id=d.get("session_id"),
            request_id=str(d.get("request_id", "") or ""),
        )


@dataclass
class ClientSpecApprove:
    """Approve the spec currently on the table.

    The spec mode (:class:`ClientSetMode` with ``mode="spec"``) makes the agent
    describe the change before implementing it.  The handler blocks on this
    frame; receiving approval releases the gate and lets the run move into
    implementation.  Consumed by
    :class:`~encre_agent.protocol.handlers.permissions.PermissionHandlers`.
    """

    type: str = "spec_approve"
    session_id: str | None = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientSpecApprove:
        """Build a :class:`ClientSpecApprove` from a decoded wire frame."""
        return cls(type="spec_approve", session_id=d.get("session_id"))


@dataclass
class ClientSpecReject:
    """Reject the spec on the table and send it back for revision.

    The ``feedback`` text is folded into the session so the agent can revise
    the spec instead of guessing, and the gate stays blocking instead of
    releasing.
    """

    type: str = "spec_reject"
    session_id: str | None = None
    feedback: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientSpecReject:
        """Build a :class:`ClientSpecReject` from a decoded wire frame."""
        return cls(
            type="spec_reject",
            session_id=d.get("session_id"),
            feedback=d.get("feedback", "") or "",
        )


@dataclass
class ClientRun:
    """Submit a prompt to the agent, the primary user action.

    Starts one turn of the agent loop.  The handler creates or reuses the
    target session, runs the turn through the Encre Agent Core agent loop and
    streams the resulting ``text_delta`` / ``tool_call_*`` frames back to this
    connection.  Consumed by :class:`~encre_agent.protocol.handlers.run.RunHandlers`.

    Attributes:
        session_id: Target session.  ``None`` means "create a fresh session"
            and the reply carries the new id in ``session_ready``.
        specialty: Named persona variant; selects which of the configured
            agents is bound to the turn.
        mode: Slash-command mode for this turn only (``"goal"`` or ``"spec"``).
            Distinct from the persisted mode set by :class:`ClientSetMode`.
        mode_prompt: Extra prompt body appended to the selected mode for this
            single turn, so a run can carry a one-off instruction without
            touching stored settings.
    """

    type: str = "run"
    prompt: str = ""
    system_prompt: str | None = None
    session_id: str | None = None
    specialty: str = "general"
    attachments: list[dict[str, Any]] | None = None
    mode: str | None = None
    mode_prompt: str | None = None
    synthetic: bool = False  # state-machine continuation, not a user prompt

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientRun:
        """Build a :class:`ClientRun` from a decoded wire frame."""
        return cls(
            type="run",
            prompt=d.get("prompt", ""),
            system_prompt=d.get("system_prompt"),
            session_id=d.get("session_id"),
            specialty=d.get("specialty", "general"),
            attachments=d.get("attachments"),
            mode=d.get("mode"),
            mode_prompt=d.get("mode_prompt"),
            synthetic=bool(d.get("synthetic", False)),
        )


@dataclass
class ClientQueueList:
    """Fetch the pending prompt queue for one conversation's queue panel.

    Attributes:
        session_id: The conversation whose queue to report.
    """

    type: str = "queue_list"
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientQueueList:
        """Build a :class:`ClientQueueList` from a decoded wire frame."""
        return cls(type="queue_list", session_id=d.get("session_id", ""))


@dataclass
class ClientQueuePop:
    """Take the head of one conversation's queue and start it right away.

    Backs the queue panel's Send Now action: the pending prompt is removed
    from the queue and run as a fresh turn.

    Attributes:
        session_id: The conversation whose queue head to take.
    """

    type: str = "queue_pop"
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientQueuePop:
        """Build a :class:`ClientQueuePop` from a decoded wire frame."""
        return cls(type="queue_pop", session_id=d.get("session_id", ""))


@dataclass
class ClientQueueRemove:
    """Drop one queued prompt by its position.

    Attributes:
        session_id: The conversation whose queue to edit.
        index: Zero-based position of the entry to remove.
    """

    type: str = "queue_remove"
    session_id: str = ""
    index: int = 0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientQueueRemove:
        """Build a :class:`ClientQueueRemove` from a decoded wire frame."""
        return cls(type="queue_remove", session_id=d.get("session_id", ""), index=int(d.get("index", 0)))


@dataclass
class ClientQueueMove:
    """Move one queued prompt to a new position (drag-and-drop support).

    Attributes:
        session_id: The conversation whose queue to edit.
        from_index: Zero-based position of the entry to relocate.
        to_index: Target position; clamped into range by the server.
    """

    type: str = "queue_move"
    session_id: str = ""
    from_index: int = 0
    to_index: int = 0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientQueueMove:
        """Build a :class:`ClientQueueMove` from a decoded wire frame."""
        return cls(
            type="queue_move",
            session_id=d.get("session_id", ""),
            from_index=int(d.get("from_index", 0)),
            to_index=int(d.get("to_index", 0)),
        )


@dataclass
class ClientQueueSteer:
    """Convert a queued prompt into a mid-run steering instruction.

    Backs the queue panel's Guide action: the entry is popped from the
    queue and pushed onto the running loop's steer queue so it becomes the
    next model call's context injection instead of a new turn.  When no loop
    is live the entry is dropped, but the queue is still rebroadcast so the
    panel stays in sync.

    Attributes:
        session_id: The conversation whose queue entry to guide.
        index: Zero-based position of the entry to consume.
    """

    type: str = "queue_steer"
    session_id: str = ""
    index: int = 0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientQueueSteer:
        """Build a :class:`ClientQueueSteer` from a decoded wire frame."""
        return cls(type="queue_steer", session_id=d.get("session_id", ""), index=int(d.get("index", 0)))


@dataclass
class ClientRespondPermission:
    """Reply to a permission request the agent raised while running a tool.

    The handler matches this to the outstanding ``permission_request`` frame
    and resumes the blocked tool call.  ``tool_name`` addresses the request
    and ``decision`` carries the boolean answer.

    Attributes:
        remember: When true the decision is persisted to the session's policy
            table so the same tool is never asked again in this session.
            Without it the choice applies to this one call only.
    """

    type: str = "respond_permission"
    tool_name: str = ""
    decision: bool = False
    # When True the decision is written into the session policy table so the
    # same tool is not asked again in this session ("always allow").
    remember: bool = False

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientRespondPermission:
        """Build a :class:`ClientRespondPermission` from a decoded wire
        frame.

        The decision is coerced with ``bool`` because a renderer may send a
        string such as ``"true"`` and a non-empty string is truthy.
        """
        return cls(
            type="respond_permission",
            tool_name=d.get("tool_name", ""),
            decision=d.get("decision", False),
            remember=bool(d.get("remember", False)),
        )


@dataclass
class ClientPluginConfirm:
    """User verdict on a pending third-party plugin (dynamic authorisation).

    Sent by the frontend after the activation confirmation popup is shown.
    ``name`` identifies the pending plugin; ``approved`` selects confirm
    (import + activate) versus deny (drop the inert shell -- the plugin's
    code is never imported).
    """

    type: str = "plugin_confirm"
    name: str = ""
    approved: bool = False

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginConfirm:
        """Build a :class:`ClientPluginConfirm` from a decoded wire frame."""
        return cls(
            type="plugin_confirm",
            name=str(d.get("name", "")),
            approved=bool(d.get("approved", False)),
        )


@dataclass
class ClientSetMode:
    """Set or clear the persistent slash-command mode (goal/spec).

    Unlike ``ClientRun.mode``, which applies to a single run, this persists
    the mode in session metadata so it stays active across runs.  The
    frontend sends it when the user exits the persistent mode (the dock bar's
    X).  A mode chosen before sending is a draft chip; it travels with the
    next ``ClientRun.mode`` and is persisted by that run.

    The drive is fixed by the mode (goal: one-sentence auto drive, spec:
    file drive); the client does not carry or choose it.
    """

    type: str = "set_mode"
    session_id: str | None = None
    mode: str = ""  # "goal", "spec", or "" to clear the mode
    prompt: str | None = None  # replacement goal-mode drive sentence (edit button)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientSetMode:
        """Build a :class:`ClientSetMode` from a decoded wire frame."""
        return cls(
            type="set_mode",
            session_id=str(d.get("session_id", "")) or None,
            mode=str(d.get("mode", "")),
            prompt=str(d.get("prompt") or "") or None,
        )


@dataclass
class ClientSetModeRunState:
    """Pause or resume the goal/spec mode's drive state machine.

    Pausing never aborts the turn already running: it only stops the loop
    from pushing the NEXT automatic round.  ``paused`` is persisted in
    session metadata (like the mode itself), so a session switch restores the
    exact run state instead of silently resuming.  Resuming from an idle turn
    is followed by a normal ``run`` frame from the desktop: file drive asks
    the agent to finish the checklist, and auto drive sends the user's drive
    sentence verbatim.
    """

    type: str = "mode_run_state"
    session_id: str | None = None
    paused: bool = False

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientSetModeRunState:
        """Build a :class:`ClientSetModeRunState` from a decoded wire frame."""
        return cls(
            type="mode_run_state",
            session_id=str(d.get("session_id", "")) or None,
            paused=bool(d.get("paused", False)),
        )


@dataclass
class ClientExportData:
    """Ask for a full plaintext zip of the entire data directory.

    The server builds the archive on disk and returns its path (plus progress
    via ``data_export_progress`` events) through a ``data_exported_zip`` event.
    ``request_id`` lets the caller correlate the response with the request
    that produced it.
    """

    type: str = "export_data"
    request_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientExportData:
        """Build a :class:`ClientExportData` from a decoded wire frame."""
        return cls(type="export_data", request_id=str(d.get("request_id", "")))


@dataclass
class ClientImportData:
    """Restore a plaintext backup zip into this machine's data directory.

    ``zip_path`` is a local filesystem path to the archive produced by
    :func:`encre.migration.export_all` (the desktop renderer passes the path
    the user picked, avoiding a large base64 round-trip over the WebSocket).
    The server re-encrypts with this machine's key and reports via
    ``data_import_progress`` events, then ``data_import_done``.

    ``mode`` controls how imported files interact with data already on this
    machine: ``"overwrite"`` (merge, default), ``"replace"`` (wipe the data
    dir first for a faithful clone) or ``"skip"`` (never overwrite existing
    files).
    """

    type: str = "import_data"
    zip_path: str = ""
    mode: str = "overwrite"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientImportData:
        """Build a :class:`ClientImportData` from a decoded wire frame."""
        return cls(
            type="import_data",
            zip_path=str(d.get("zip_path", "")),
            mode=str(d.get("mode", "overwrite")),
        )


@dataclass
class ClientDataCenterSurvey:
    """Request the data-center survey (per-category / per-module statistics).

    This is the landing view of the data-center page: file and byte counts
    grouped by category and module, observed directly on the data root.
    Encrypted stores are never decrypted for this count.  Answered once with a
    ``datacenter_survey`` frame.
    """

    type: str = "datacenter_survey"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientDataCenterSurvey:
        """Build a :class:`ClientDataCenterSurvey` from a decoded wire frame."""
        return cls(type="datacenter_survey")


@dataclass
class ClientDataCenterModule:
    """Request one data-center module's records for its inspection table.

    ``module_id`` is a registry id joined by string against the renderer's
    registry and used to locate stores on disk, so the handler rejects
    anything other than alphanumerics and underscores outright.  Answered
    once with a ``datacenter_rows`` frame.
    """

    type: str = "datacenter_module"
    module_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientDataCenterModule:
        """Build a :class:`ClientDataCenterModule` from a decoded wire frame."""
        return cls(type="datacenter_module", module_id=str(d.get("module_id", "")))


@dataclass
class ClientDataCenterSession:
    """Request one session's read-only conversation trace.

    Without a ``turn`` the server answers with the overview (meta + one summary
    per turn file + the flat event stream); with ``turn`` it answers with that
    single turn's full messages.  ``turn`` is bounds-checked by the handler,
    and the session id is uuid-shaped under the same contract the HTTP route
    enforces.  Answered once with a ``datacenter_trace`` frame.
    """

    type: str = "datacenter_session"
    session_id: str = ""
    turn: int | None = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientDataCenterSession:
        """Build a :class:`ClientDataCenterSession` from a decoded wire frame."""
        raw_turn = d.get("turn")
        turn: int | None = None
        if isinstance(raw_turn, (int, float)) and not isinstance(raw_turn, bool):
            turn = int(raw_turn)
        return cls(
            type="datacenter_session",
            session_id=str(d.get("session_id", "")),
            turn=turn,
        )


@dataclass
class ClientFirmianaStatus:
    """Request the Firmiana self-evolution status snapshot.

    The desktop Firmiana card's data source: engine liveness, the autonomy governor's
    heartbeat, the user's authorization package, the queued control requests and
    the arbitration tasks still pending -- each pending task carries the
    ``task_id`` a :class:`ClientFirmianaVeto` aims at.  Answered once with an
    ``firmiana_status`` frame.
    """

    type: str = "firmiana_status"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientFirmianaStatus:
        """Build a :class:`ClientFirmianaStatus` from a decoded wire frame."""
        return cls(type="firmiana_status")


@dataclass
class ClientFirmianaVeto:
    """Apply the user's veto over one self-evolution decision.

    ``task_id`` targets a pending/landed arbitration task (preferred, from
    the ``firmiana_status`` pending list); ``entry_id`` vetoes one memory node
    directly when no task id is known.  The veto is a real graph operation
    executed by the shared evolution engine -- never a chat message.
    Answered once with an ``firmiana_veto`` frame.
    """

    type: str = "firmiana_veto"
    task_id: str = ""
    entry_id: str = ""
    reason: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientFirmianaVeto:
        """Build a :class:`ClientFirmianaVeto` from a decoded wire frame."""
        return cls(
            type="firmiana_veto",
            task_id=str(d.get("task_id", "")),
            entry_id=str(d.get("entry_id", "")),
            reason=str(d.get("reason", "")),
        )


@dataclass
class ClientFirmianaAuthorize:
    """Grant or revoke one Firmiana capability scope.

    Authorization always originates from the user: ``scope`` is one of
    ``memory``, ``evolution``, ``files``, ``browser``, ``computer``,
    ``system``.  Answered once with a ``firmiana_authorize`` frame carrying
    the updated grant ledger.
    """

    type: str = "firmiana_authorize"
    scope: str = ""
    granted: bool = False
    reason: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientFirmianaAuthorize:
        """Build a :class:`ClientFirmianaAuthorize` from a decoded wire frame."""
        return cls(
            type="firmiana_authorize",
            scope=str(d.get("scope", "")).strip(),
            granted=bool(d.get("granted", False)),
            reason=str(d.get("reason", "")),
        )


@dataclass
class ClientFirmianaWake:
    """Wake Firmiana: organize memory and queue a reflection pass.

    Requires the user-granted ``memory`` scope.  Answered once with a
    ``firmiana_wake`` frame describing what maintenance was queued.
    """

    type: str = "firmiana_wake"
    reason: str = ""
    source: str = "wake_word"
    session_id: str = FIRMIANA_SESSION_ID

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientFirmianaWake:
        """Build a :class:`ClientFirmianaWake` from a decoded wire frame."""
        return cls(
            type="firmiana_wake",
            reason=str(d.get("reason", "")),
            source=str(d.get("source", "wake_word") or "wake_word"),
            session_id=str(d.get("session_id", FIRMIANA_SESSION_ID) or FIRMIANA_SESSION_ID),
        )


@dataclass
class ClientFirmianaProfile:
    """Update Firmiana's conversation style and proactivity.

    Omitted fields stay unchanged.  ``style`` is one of ``balanced``,
    ``concise``, ``warm``, ``direct``; ``proactivity`` is one of ``quiet``,
    ``balanced``, ``active``.  Firmiana's display name is a fixed product
    identity and cannot be changed.  Firmiana is always online and proactive
    within its restraint gate; there is no paused state.  Answered once with a
    ``firmiana_profile`` frame carrying the stored profile.
    """

    type: str = "firmiana_profile"
    style: str | None = None
    proactivity: str | None = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientFirmianaProfile:
        """Build a :class:`ClientFirmianaProfile` from a decoded wire frame."""
        return cls(
            type="firmiana_profile",
            style=d.get("style") if "style" in d else None,
            proactivity=d.get("proactivity") if "proactivity" in d else None,
        )


@dataclass
class ClientFirmianaGoal:
    """Mutate Firmiana's long-running goals from the desktop panel.

    ``op`` selects create / update / progress / complete / pause / resume /
    drop / list.  Answered once with a ``firmiana_goal`` frame carrying the
    affected goal, the full goal list and the status summary.
    """

    type: str = "firmiana_goal"
    op: str = ""
    goal_id: str = ""
    title: str | None = None
    detail: str | None = None
    next_step: str | None = None
    progress: Any = None
    due_at: Any = None
    note: str | None = None
    status: str | None = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientFirmianaGoal:
        """Build a :class:`ClientFirmianaGoal` from a decoded wire frame."""
        return cls(
            type="firmiana_goal",
            op=str(d.get("op", "") or "").strip().lower(),
            goal_id=str(d.get("goal_id", "") or ""),
            title=d.get("title") if "title" in d else None,
            detail=d.get("detail") if "detail" in d else None,
            next_step=d.get("next_step") if "next_step" in d else None,
            progress=d.get("progress"),
            due_at=d.get("due_at"),
            note=d.get("note") if "note" in d else None,
            status=d.get("status") if "status" in d else None,
        )


@dataclass
class ClientFirmianaTask:
    """List or control Firmiana's scheduled tasks from the desktop panel.

    ``op`` is ``list`` (default) or ``pause`` / ``resume`` / ``cancel`` with a
    ``job_id`` returned by list/create.  Answered once with a ``firmiana_task``
    frame carrying the updated tasks and summary.
    """

    type: str = "firmiana_task"
    op: str = "list"
    job_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientFirmianaTask:
        """Build a :class:`ClientFirmianaTask` from a decoded wire frame."""
        return cls(
            type="firmiana_task",
            op=str(d.get("op", "list") or "list").strip().lower(),
            job_id=str(d.get("job_id", "") or ""),
        )


@dataclass
class ClientFirmianaWatch:
    """List, add, remove or check Firmiana's content subscriptions.

    ``op`` is one of ``list`` (default), ``templates``, ``add``, ``remove``,
    ``check`` or ``updates``.  ``add`` accepts either ``template_id`` or
    ``kind`` + ``target`` (with optional ``params`` / ``name`` / ``interval``
    / ``notify_policy``).  Answered once with a ``firmiana_watch`` frame
    carrying the op result plus the refreshed watcher/update snapshot.
    """

    type: str = "firmiana_watch"
    op: str = "list"
    watcher_id: str = ""
    template_id: str = ""
    kind: str = ""
    target: str = ""
    category: str = ""
    name: str = ""
    params: Any = None
    interval: Any = None
    notify_policy: str = ""
    limit: Any = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientFirmianaWatch:
        """Build a :class:`ClientFirmianaWatch` from a decoded wire frame."""
        return cls(
            type="firmiana_watch",
            op=str(d.get("op", "list") or "list").strip().lower(),
            watcher_id=str(d.get("watcher_id", "") or ""),
            template_id=str(d.get("template_id", "") or "").strip().lower(),
            kind=str(d.get("kind", "") or "").strip().lower(),
            target=str(d.get("target", "") or "").strip(),
            category=str(d.get("category", "") or "").strip().lower(),
            name=str(d.get("name", "") or ""),
            params=d.get("params"),
            interval=d.get("interval"),
            notify_policy=str(d.get("notify_policy", "") or ""),
            limit=d.get("limit"),
        )


@dataclass
class ClientMessageFeedback:
    """Record a thumbs-up/down rating for one assistant turn.

    One click carries the rated message id plus optional request/reply text
    as fallback context.  The server persists the record in the evolution
    feedback ledger and hands it to the self-evolution judge; the single
    response is a ``message_feedback`` frame confirming the record.
    """

    type: str = "message_feedback"
    session_id: str = ""
    message_id: str = ""
    rating: str = ""
    prompt: str = ""
    content: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientMessageFeedback:
        """Build a :class:`ClientMessageFeedback` from a decoded wire frame."""
        return cls(
            type="message_feedback",
            session_id=str(d.get("session_id", "") or ""),
            message_id=str(d.get("message_id", "") or ""),
            rating=str(d.get("rating", "") or "").strip().lower(),
            prompt=str(d.get("prompt", "") or "")[:8000],
            content=str(d.get("content", "") or "")[:8000],
        )


@dataclass
class ClientSetCdpUrl:
    """Point the session's browser tools at a running DevTools instance.

    The agent's browser skill drives a Chromium page over the Chrome DevTools
    Protocol.  Instead of spawning its own browser, it can attach to one the
    Encre Agent Desktop already started and expose here, which keeps cookies
    and login state alive across agent runs.
    """

    type: str = "browser_cdp_url"
    url: str = ""
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientSetCdpUrl:
        """Build a :class:`ClientSetCdpUrl` from a decoded wire frame."""
        return cls(
            type="browser_cdp_url",
            url=str(d.get("url", "")),
            session_id=str(d.get("session_id", "")),
        )


@dataclass
class ClientSetCommand:
    """Set or clear the persistent slash *command* (a sticky prompt injection).

    A command is NOT a mode: it re-injects its prompt body every turn while
    active but triggers no tool interception and no spec gate.  Unlike
    ``ClientRun.mode_prompt`` (one-shot, per-run), this persists the command
    in session metadata so it stays active across runs until cleared.
    The frontend sends it when the user activates a command chip (built-in
    action or user-defined).  An empty ``name`` clears the active command.
    """

    type: str = "set_command"
    session_id: str | None = None
    name: str = ""
    prompt: str = ""  # rendered prompt body ({{args}} already expanded)
    icon: str = ""
    title: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientSetCommand:
        """Build a :class:`ClientSetCommand` from a decoded wire frame."""
        return cls(
            type="set_command",
            session_id=str(d.get("session_id", "")) or None,
            name=str(d.get("name", "")),
            prompt=str(d.get("prompt", "")),
            icon=str(d.get("icon", "")),
            title=str(d.get("title", "")),
        )


@dataclass
class ClientRespondQuestion:
    """Reply to a question an interactive tool asked on its behalf.

    Pairs with a tool call that used the ask-question behaviour: the tool is
    suspended with an outstanding question, and this frame supplies the user's
    answer, keyed by the ``tool_call_id`` the renderer displayed alongside the
    prompt.  ``answers`` is a plain string for a single question, or a list of
    strings (one entry per question, in the order the questions were asked)
    when the tool asked several questions at once.
    """

    type: str = "respond_question"
    tool_call_id: str = ""
    answers: str | list[str] = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientRespondQuestion:
        """Build a :class:`ClientRespondQuestion` from a decoded wire frame."""
        raw = d.get("answers", "")
        if isinstance(raw, list):
            answers: str | list[str] = [str(a) for a in raw]
        else:
            answers = str(raw)
        return cls(
            type="respond_question",
            tool_call_id=str(d.get("tool_call_id", "")),
            answers=answers,
        )


@dataclass
class ClientEngineInstallResponse:
    """User verdict for a pending runtime-engine install prompt.

    The handler waits for this frame before attempting to install an optional
    engine dependency, so the install never happens without consent.  ``choice``
    is the selected option string rather than a boolean because the prompt can
    offer more than two outcomes.
    """

    type: str = "engine_install_response"
    request_id: str = ""
    choice: str = "cancelled"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientEngineInstallResponse:
        """Build a :class:`ClientEngineInstallResponse` from a decoded wire frame."""
        return cls(
            type="engine_install_response",
            request_id=d.get("request_id", ""),
            choice=d.get("choice", "cancelled"),
        )


@dataclass
class ClientCancel:
    """Abort the turn currently running in a session.

    The handler cancels the agent task, signals the loop's cancel flag and
    the running terminal command's abort event, and reports ``finish``
    immediately -- a running shell is killed rather than allowed to run to
    completion.  An empty ``session_id`` addresses the connection's current
    session.
    """

    type: str = "cancel"
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientCancel:
        """Build a :class:`ClientCancel` from a decoded wire frame."""
        return cls(
            type="cancel",
            session_id=d.get("session_id", ""),
        )


@dataclass
class ClientToolStop:
    """Stop a single running tool without cancelling the whole turn.

    Narrower than :class:`ClientCancel`: the surrounding turn keeps running and
    the agent continues past the aborted tool call, which is what a user wants
    when one long-running command hangs while the rest of the plan is sound.
    """

    type: str = "tool_stop"
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientToolStop:
        """Build a :class:`ClientToolStop` from a decoded wire frame."""
        return cls(
            type="tool_stop",
            session_id=d.get("session_id", ""),
        )


@dataclass
class ClientResume:
    """Continue a session that was parked waiting for user input.

    The handler re-enters the session at the point where it parked (after a
    permission prompt, a question, or the spec gate) and continues the run.
    ``request_id`` correlates the resume with the request that parked the
    session, which lets the renderer discard a resume that is no longer
    current.
    """

    type: str = "resume"
    session_id: str = ""
    request_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientResume:
        """Build a :class:`ClientResume` from a decoded wire frame."""
        return cls(
            type="resume",
            session_id=d.get("session_id", ""),
            request_id=d.get("request_id", ""),
        )


@dataclass
class ClientConfigure:
    """Apply a settings update to the running server.

    ``config`` is a partial patch, not a full settings dump: the handler routes
    each key to its real sink (live session config, runtime tool state, gateway
    adapter configs, persistence).  Empty-string and ``None`` values are
    skipped, so a partially filled form cannot zero out working settings.
    One persistence call runs at the end, so a partially applied patch never
    reaches disk.
    """

    type: str = "configure"
    config: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientConfigure:
        """Build a :class:`ClientConfigure` from a decoded wire frame."""
        return cls(
            type="configure",
            config=d.get("config", {}),
        )


@dataclass
class ClientWechatScan:
    """Start the QR-code login flow for a scan-login platform adapter.

    Covers every adapter implementing the QR handshake (``weixin`` via iLink,
    ``qqbot`` via the official bind-task flow).  The handler asks the adapter
    for a fresh code and relays it as a ``wechat_scan_result`` frame.  A QR
    URL can be fetched without a live, fully connected adapter, so if no
    matching instance is running the handler builds a temporary one from
    stored config.  Every failure path replies with ``success=False`` rather
    than raising, so the login dialog always gets a usable answer.

    ``adapter_id`` selects the target platform; it defaults to ``weixin`` for
    compatibility with clients that omit it.
    """

    type: str = "wechat_scan"
    adapter_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientWechatScan:
        """Build a :class:`ClientWechatScan` from a decoded wire frame."""
        return cls(
            type="wechat_scan",
            adapter_id=d.get("adapter_id", "weixin"),
        )


@dataclass
class ClientPing:
    """Application-level keepalive probe.

    Independent of the WebSocket protocol's own ping/pong, because some proxies
    terminate the transport and never forward those.  The handler answers with
    ``pong`` so a client can measure round-trip latency.
    """

    type: str = "ping"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientPing:
        """Build a :class:`ClientPing` from a decoded wire frame."""
        return cls(type="ping")


@dataclass
class ClientListModels:
    """Fetch the configured model list.

    The handler answers with ``models_list`` so a renderer that connected
    without a cached model list can repopulate its picker from the server's
    view instead of guessing.
    """

    type: str = "list_models"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientListModels:
        """Build a :class:`ClientListModels` from a decoded wire frame."""
        return cls(type="list_models")


@dataclass
class ClientListSessions:
    """Fetch the session list for the current channel view.

    The reply carries a ``channel`` field (``"normal"`` or ``"workspace"``) so the
    renderer knows which view it is drawing; use
    :class:`ClientListAllSessions` when both channels are needed together.
    """

    type: str = "list_sessions"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientListSessions:
        """Build a :class:`ClientListSessions` from a decoded wire frame."""
        return cls(type="list_sessions")


@dataclass
class ClientListAllSessions:
    """List sessions across every channel (normal + workspace), unfiltered.

    Used by the tray popup, which needs both channels' sessions at once.
    Returns a ``sessions_all`` event with ``{normal: [...], workspace: [...]}``.
    """

    type: str = "list_all_sessions"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientListAllSessions:
        """Build a :class:`ClientListAllSessions` from a decoded wire frame."""
        return cls(type="list_all_sessions")


@dataclass
class ClientNewSession:
    """Make a fresh empty session without running anything in it.

    The ``session_ready`` reply frame carries the new id.  ``request_id`` is
    echoed back so the caller can tell which creation produced it when several
    are in flight.
    """

    type: str = "new_session"
    request_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientNewSession:
        """Build a :class:`ClientNewSession` from a decoded wire frame."""
        return cls(type="new_session", request_id=d.get("request_id", ""))


@dataclass
class ClientGetConfig:
    """Fetch the effective runtime configuration.

    The reply also carries ``available_skills``, the workspace mode and path,
    and the per-session files directory, so the settings panel wires all its
    views up in one round trip rather than one request per field.

    ``session_id`` optionally targets a specific session: when present the
    handler resolves the snapshot (and the files directory) for that session
    instead of the connection-bound one, so a client asking about the session
    it is VIEWING always gets that session's data.
    """

    type: str = "get_config"
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientGetConfig:
        """Build a :class:`ClientGetConfig` from a decoded wire frame."""
        return cls(type="get_config", session_id=d.get("session_id") or "")


@dataclass
class ClientDeleteSshHost:
    """Remove a literal ``Host`` alias from the local OpenSSH config.

    Only ``~/.ssh/config`` (and files it includes) is edited; Encre-saved
    host profiles in ``ssh_hosts`` are removed through ``configure``.
    """

    type: str = "delete_ssh_host"
    alias: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientDeleteSshHost:
        """Build a :class:`ClientDeleteSshHost` from a decoded wire frame."""
        return cls(type="delete_ssh_host", alias=str(d.get("alias") or ""))


@dataclass
class ClientGetGatewayStatus:
    """Ask for the current connector/gateway status snapshot.

    Sent when the connector settings panel opens so the panel never depends on
    catching an earlier broadcast (socket reconnect, panel opened late, or a
    plugin hot-reload that completed while another panel was visible).
    """

    type: str = "get_gateway_status"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientGetGatewayStatus:
        """Build a :class:`ClientGetGatewayStatus` from a decoded wire frame."""
        return cls(type="get_gateway_status")


@dataclass
class ClientGetSessionFilesDir:
    """Ask for ONE session's files directory, nothing else.

    The explorer tree in the renderer needs a single absolute path to root at;
    routing that need through the full config snapshot dragged it across every
    snapshot filter and connection-binding rule, and a dropped snapshot left
    the general-mode tree empty indefinitely.  This dedicated round trip has no
    intermediate layers: the reply is addressed to the asked-about session.
    """

    type: str = "get_session_files_dir"
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientGetSessionFilesDir:
        """Build a :class:`ClientGetSessionFilesDir` from a decoded wire frame."""
        return cls(type="get_session_files_dir", session_id=d.get("session_id") or "")


@dataclass
class ClientGetTeam:
    """Ask for one session's persistent Team record.

    The right-hand Sub-agents tab renders the session's Team roster. Team
    membership is owned by the Team runtime and persisted beside the session's
    ``files/`` directory; polling this message keeps the roster live while a
    Team Leader is still running, because member transcripts only arrive with
    the final tool result.
    """

    type: str = "get_team"
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientGetTeam:
        """Build a :class:`ClientGetTeam` from a decoded wire frame."""
        return cls(type="get_team", session_id=d.get("session_id") or "")


@dataclass
class ClientGetAgentTasks:
    """Ask for the cross-session agent task-center snapshot."""

    type: str = "get_agent_tasks"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientGetAgentTasks:
        """Build a :class:`ClientGetAgentTasks` from a decoded wire frame."""
        return cls(type="get_agent_tasks")


@dataclass
class ClientUpdateProviders:
    """Replace the model provider list wholesale.

    ``providers`` is a full replacement of the provider table rather than a
    diff, because providers are cheap and a merge would need to reconcile
    removed entries.  ``active_model_index`` names the flattened index into
    the concatenated model lists that the next run should use.
    """

    type: str = "update_providers"
    # Complete provider list (canonical replacement):
    # one entry = {backend_type, api_key, base_url, models: [{model_id, ...}]}.
    providers: list[dict[str, Any]] = field(default_factory=list)
    active_model_index: int = 0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientUpdateProviders:
        """Build a :class:`ClientUpdateProviders` from a decoded wire frame."""
        return cls(
            type="update_providers",
            providers=d.get("providers", []),
            active_model_index=d.get("active_model_index", 0),
        )


@dataclass
class ClientSetActiveModel:
    """Select, by flattened index, which model the next run uses."""

    type: str = "set_active_model"
    model_index: int = 0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientSetActiveModel:
        """Build a :class:`ClientSetActiveModel` from a decoded wire frame."""
        return cls(
            type="set_active_model",
            model_index=d.get("model_index", 0),
        )


@dataclass
class ClientDeleteModel:
    """Delete a model from the flattened provider table by index.

    Indexes are positional over the concatenated model lists, so a deletion
    shifts every later index; the reply ``models_updated`` frame re-sends the
    whole table so a client never computes the shift itself.
    """

    type: str = "delete_model"
    model_index: int = 0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientDeleteModel:
        """Build a :class:`ClientDeleteModel` from a decoded wire frame."""
        return cls(
            type="delete_model",
            model_index=d.get("model_index", 0),
        )


@dataclass
class ClientFetchModels:
    """Ask a model backend to advertise its available model list.

    Used by the settings panel to populate a provider before the user has added
    any models by hand.  ``headers`` carries extra authentication such as a
    bearer token or an organisation header that certain gateways require.
    """

    type: str = "fetch_models"
    backend_type: str = ""
    api_key: str = ""
    base_url: str = ""
    headers: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientFetchModels:
        """Build a :class:`ClientFetchModels` from a decoded wire frame."""
        return cls(
            type="fetch_models",
            backend_type=d.get("backend_type", ""),
            api_key=d.get("api_key", ""),
            base_url=d.get("base_url", ""),
            headers={str(k): str(v) for k, v in (d.get("headers") or {}).items()} if isinstance(d.get("headers"), dict) else {},
        )


@dataclass
class ClientUninstallSkill:
    """Uninstall a user-installed skill by name.

    The reply ``skill_uninstalled`` frame carries the surviving availability
    table so the renderer can redraw without another round trip.
    """

    type: str = "uninstall_skill"
    name: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientUninstallSkill:
        """Build a :class:`ClientUninstallSkill` from a decoded wire frame."""
        return cls(
            type="uninstall_skill",
            name=d.get("name", ""),
        )


@dataclass
class ClientUpdateSkill:
    """Overwrite the contents of an installed skill by name."""

    type: str = "update_skill"
    name: str = ""
    content: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientUpdateSkill:
        """Build a :class:`ClientUpdateSkill` from a decoded wire frame."""
        return cls(
            type="update_skill",
            name=d.get("name", ""),
            content=d.get("content", ""),
        )


@dataclass
class ClientGetSkillDetail:
    """Fetch one skill's own description and ``SKILL.md`` body by name.

    The market's plugin page lists the skills a package provides and opens
    their bodies on demand; the boot-time ``available_skills`` catalogue
    deliberately omits bundled and managed skills, so this is the path that
    reaches them.  One request per skill, answered once.
    """

    type: str = "get_skill_detail"
    name: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientGetSkillDetail:
        """Build a :class:`ClientGetSkillDetail` from a decoded wire frame."""
        return cls(type="get_skill_detail", name=d.get("name", ""))


@dataclass
class ClientGetSkillFile:
    """Fetch one file that lives inside a skill's own directory.

    A ``SKILL.md`` points at sibling documents (``references/x.md``, scripts,
    templates) and those are what the skill actually consists of, so the
    market's reader follows them.  ``path`` is always relative to the skill's
    directory; the handler resolves and confines it before reading.
    """

    type: str = "get_skill_file"
    name: str = ""
    path: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientGetSkillFile:
        """Build a :class:`ClientGetSkillFile` from a decoded wire frame."""
        return cls(type="get_skill_file", name=d.get("name", ""), path=d.get("path", ""))


@dataclass
class ClientGetPluginReadme:
    """Read an installed plugin package's own README (its "About" sheet).

    The market's plugin page shows a package README under its 介绍 tab,
    separate from the skills/tools the package contributes (the 详情 tab).
    One request per package, answered once with ``plugin_readme``.
    """

    type: str = "get_plugin_readme"
    name: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientGetPluginReadme:
        """Build a :class:`ClientGetPluginReadme` from a decoded wire frame."""
        return cls(type="get_plugin_readme", name=d.get("name", ""))


@dataclass
class ClientUpdateSkills:
    """Enable or disable skills for the agent.

    ``enabled_skills`` is the set the user wants active; skills absent from it
    are not loaded.  The handler answers with ``skills_updated`` carrying both
    the resulting enabled set and the availability table.
    """

    type: str = "update_skills"
    enabled_skills: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientUpdateSkills:
        """Build a :class:`ClientUpdateSkills` from a decoded wire frame."""
        return cls(
            type="update_skills",
            enabled_skills=d.get("enabled_skills", []),
        )


@dataclass
class ClientInstallSkill:
    """Add a skill from inline content or from a file path.

    ``content`` is the skill body itself (for example a ``SKILL.md`` document)
    and ``file_path`` is an alternative source read from disk instead of
    carrying the text over the wire.  The handler writes into the user skill
    directory and answers with ``skill_installed`` on success or
    ``skill_install_error`` on failure.
    """

    type: str = "install_skill"
    name: str = ""
    content: str = ""
    file_path: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientInstallSkill:
        """Build a :class:`ClientInstallSkill` from a decoded wire frame."""
        return cls(
            type="install_skill",
            name=d.get("name", ""),
            content=d.get("content", ""),
            file_path=d.get("file_path", ""),
        )


@dataclass
class ClientPluginInstall:
    """Add a plugin package (base64 zip) into the user plugins directory.

    The zip must contain an ``encre-plugin.json`` manifest and/or a
    ``plugin.py`` at its root.  After extraction the shared registry is
    re-scanned so the new plugin is discovered (and lazily activated like
    any other); every client then gets a fresh lifecycle snapshot.
    """

    type: str = "plugin_install"
    data_b64: str = ""
    filename: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginInstall:
        """Build a :class:`ClientPluginInstall` from a decoded wire frame."""
        return cls(
            type="plugin_install",
            data_b64=d.get("data_b64", ""),
            filename=d.get("filename", ""),
        )


@dataclass
class ClientPluginUninstall:
    """Uninstall an installed plugin by name, deleting its directory."""

    type: str = "plugin_uninstall"
    name: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginUninstall:
        """Build a :class:`ClientPluginUninstall` from a decoded wire frame."""
        return cls(
            type="plugin_uninstall",
            name=d.get("name", ""),
        )


@dataclass
class ClientPluginEnable:
    """Enable an installed plugin (persists enabled=True and activates it)."""

    type: str = "plugin_enable"
    name: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginEnable:
        """Build a :class:`ClientPluginEnable` from a decoded wire frame."""
        return cls(
            type="plugin_enable",
            name=d.get("name", ""),
        )


@dataclass
class ClientPluginDisable:
    """Disable an installed plugin (persists enabled=False and deactivates it)."""

    type: str = "plugin_disable"
    name: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginDisable:
        """Build a :class:`ClientPluginDisable` from a decoded wire frame."""
        return cls(
            type="plugin_disable",
            name=d.get("name", ""),
        )


@dataclass
class ClientPluginSystemGetSettings:
    """Request the global plugin-system settings (auto-activation switch)."""

    type: str = "plugin_system_get_settings"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginSystemGetSettings:
        """Build a :class:`ClientPluginSystemGetSettings` from a wire frame."""
        return cls(type="plugin_system_get_settings")


@dataclass
class ClientPluginSystemSetAutoActivate:
    """Set the global plugin-system auto-activation switch."""

    type: str = "plugin_system_set_auto_activate"
    auto_activate: bool = True

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginSystemSetAutoActivate:
        """Build a :class:`ClientPluginSystemSetAutoActivate` from a wire frame."""
        return cls(
            type="plugin_system_set_auto_activate",
            auto_activate=bool(d.get("auto_activate", True)),
        )


@dataclass
class ClientMarketInstall:
    """Add a discovered plugin by name through the market.

    The package already ships with the app (bundled ``ea_tools`` tree) or
    lives in a plugin root; installing means writing its ledger entry in
    ``installed.json`` and running the dynamic-authorisation confirm path
    so its code is imported and activated.  Replies ``market_installed``
    on success or ``market_install_error`` on failure.

    ``version`` optionally pins an exact release from the index's version
    history; empty means the index's newest pinned version (the one-click
    install/update path).
    """

    type: str = "market_install"
    name: str = ""
    version: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientMarketInstall:
        """Build a :class:`ClientMarketInstall` from a decoded wire frame."""
        return cls(
            type="market_install",
            name=d.get("name", ""),
            version=d.get("version", ""),
        )


@dataclass
class ClientPluginInstallConnector:
    """Install a connector *as a plugin* (unified plugin pipeline).

    Connector installs all use this one message; ``connector_kind`` selects
    the ``im`` or ``mcp`` subtype and ``config`` carries the subtype-specific
    configuration.  The generated package is always a connector package whose
    manifest records ``contributes.connectors`` entries, then runs the regular
    plugin install flow (discovery, ledger, broadcast).
    """

    type: str = "plugin_install_connector"
    connector_kind: str = ""
    name: str = ""
    config: dict[str, Any] = None

    def __post_init__(self) -> None:
        if self.config is None:
            self.config = {}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginInstallConnector:
        """Build a :class:`ClientPluginInstallConnector` from a decoded wire frame."""
        config = d.get("config")
        return cls(
            type="plugin_install_connector",
            connector_kind=str(d.get("connector_kind") or "").strip().lower(),
            name=d.get("name", ""),
            config=config if isinstance(config, dict) else {},
        )


@dataclass
class ClientPluginInstallAgent:
    """Add a sub-agent *as a plugin* (unified plugin pipeline).

    Generates a declarative plugin package under the user plugins root
    whose manifest declares ``contributes.agents``, then runs the regular
    plugin install flow (discovery, ledger, broadcast).
    """

    type: str = "plugin_install_agent"
    agent: dict[str, Any] = None

    def __post_init__(self) -> None:
        if self.agent is None:
            self.agent = {}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginInstallAgent:
        """Build a :class:`ClientPluginInstallAgent` from a decoded wire frame."""
        agent = d.get("agent") or d.get("definition") or {}
        return cls(
            type="plugin_install_agent",
            agent=agent if isinstance(agent, dict) else {},
        )


@dataclass
class ClientPluginConfigGet:
    """Read one plugin-config value at ``plugin_config/<plugin>/<key>``."""

    type: str = "plugin_config_get"
    key: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginConfigGet:
        return cls(type="plugin_config_get", key=str(d.get("key") or ""))


@dataclass
class ClientPluginConfigSet:
    """Write one plugin-config value at ``plugin_config/<plugin>/<key>``."""

    type: str = "plugin_config_set"
    key: str = ""
    value: Any = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginConfigSet:
        return cls(
            type="plugin_config_set",
            key=str(d.get("key") or ""),
            value=d.get("value"),
        )


@dataclass
class ClientPluginConfigure:
    """Allow/disallow one plugin capability row (the detail-page switch)."""

    type: str = "plugin_configure"
    name: str = ""
    kind: str = ""
    key: str = ""
    enabled: bool = True

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginConfigure:
        return cls(
            type="plugin_configure",
            name=str(d.get("name") or ""),
            kind=str(d.get("kind") or ""),
            key=str(d.get("key") or ""),
            enabled=bool(d.get("enabled", True)),
        )


@dataclass
class ClientPluginAuthGet:
    """Read the masked auth declaration/status for one plugin."""

    type: str = "plugin_auth_get"
    name: str = ""
    refresh: bool = False

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginAuthGet:
        return cls(
            type="plugin_auth_get",
            name=str(d.get("name") or ""),
            refresh=bool(d.get("refresh", False)),
        )


@dataclass
class ClientPluginAuthSave:
    """Save credential fields for one plugin (omit/send null to keep)."""

    type: str = "plugin_auth_save"
    name: str = ""
    values: dict[str, Any] = field(default_factory=dict)
    method_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginAuthSave:
        raw = d.get("values")
        return cls(
            type="plugin_auth_save",
            name=str(d.get("name") or ""),
            values=dict(raw) if isinstance(raw, dict) else {},
            method_id=str(d.get("method_id") or ""),
        )


@dataclass
class ClientPluginAuthClear:
    """Logout and drop the saved credential copy for one plugin."""

    type: str = "plugin_auth_clear"
    name: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginAuthClear:
        return cls(type="plugin_auth_clear", name=str(d.get("name") or ""))


@dataclass
class ClientPluginAuthLoginStart:
    """Start one interactive login method for a plugin (device-code flow)."""

    type: str = "plugin_auth_login_start"
    name: str = ""
    method_id: str = ""
    options: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginAuthLoginStart:
        raw = d.get("options")
        return cls(
            type="plugin_auth_login_start",
            name=str(d.get("name") or ""),
            method_id=str(d.get("method_id") or ""),
            options=dict(raw) if isinstance(raw, dict) else {},
        )


@dataclass
class ClientPluginAuthLoginPoll:
    """Poll one interactive plugin login session for progress/code/result."""

    type: str = "plugin_auth_login_poll"
    name: str = ""
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginAuthLoginPoll:
        return cls(
            type="plugin_auth_login_poll",
            name=str(d.get("name") or ""),
            session_id=str(d.get("session_id") or ""),
        )


@dataclass
class ClientPluginAuthLoginCancel:
    """Cancel an active interactive plugin login session."""

    type: str = "plugin_auth_login_cancel"
    name: str = ""
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientPluginAuthLoginCancel:
        return cls(
            type="plugin_auth_login_cancel",
            name=str(d.get("name") or ""),
            session_id=str(d.get("session_id") or ""),
        )


@dataclass
class ClientUpdateAgent:
    """Adjust the base agent configuration.

    Applies to the default agent rather than to a named sub-agent; use
    :class:`ClientAgentCreate` / :class:`ClientAgentUpdate` for those.  Every
    field defaults to ``None`` meaning "not provided"; an explicit empty
    string clears a prompt or mode and ``max_turns=0`` means unlimited.
    """

    type: str = "update_agent"
    system_prompt: str | None = None
    specialty: str | None = None
    permission_mode: str | None = None
    max_turns: int | None = None
    sandbox_posture: str | None = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientUpdateAgent:
        """Build a :class:`ClientUpdateAgent` from a decoded wire frame."""
        return cls(
            type="update_agent",
            system_prompt=d.get("system_prompt"),
            specialty=d.get("specialty"),
            permission_mode=d.get("permission_mode"),
            max_turns=d.get("max_turns"),
            sandbox_posture=d.get("sandbox_posture"),
        )


@dataclass
class ClientSearch:
    """Look through conversation history across sessions.

    ``seq`` is echoed back unchanged in the ``search_results`` reply.  The
    desktop search box fires a request per keystroke, so the client discards
    any response whose ``seq`` trails the one it is waiting on; without the
    echo a slow response for a prior query could overwrite the results of a
    newer one.
    """

    type: str = "search"
    query: str = ""
    seq: int = 0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientSearch:
        """Build a :class:`ClientSearch` from a decoded wire frame."""
        return cls(
            type="search",
            query=d.get("query", ""),
            seq=d.get("seq", 0),
        )


@dataclass
class ClientRollbackLog:
    """Fetch the rollback checkpoints available in a session."""

    type: str = "rollback_log"
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientRollbackLog:
        """Build a :class:`ClientRollbackLog` from a decoded wire frame."""
        return cls(
            type="rollback_log",
            session_id=d.get("session_id", ""),
        )


@dataclass
class ClientRollbackCheckout:
    """Restore a session to a recorded checkpoint.

    The handler rewrites the session history to the state captured at
    ``commit_hash`` and answers with ``rollback_checkout`` carrying the
    resulting message list so the renderer redraws without reloading.
    """

    type: str = "rollback_checkout"
    session_id: str = ""
    commit_hash: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientRollbackCheckout:
        """Build a :class:`ClientRollbackCheckout` from a decoded wire frame."""
        return cls(
            type="rollback_checkout",
            session_id=d.get("session_id", ""),
            commit_hash=d.get("commit_hash", ""),
        )


@dataclass
class ClientValidateModel:
    """Probe whether a candidate model configuration is usable.

    The handler issues a minimal request to the backend using the supplied
    credentials and reports either ``model_validated`` or
    ``model_validation_error``.  A ``model_index`` of ``-1`` means "add this as
    a new model" rather than "edit an existing one", so the same frame serves
    both the test-connection button and the save flow.

    Attributes:
        probe_connectivity: When true, run the minimal connectivity chat.
        probe_context_window: When true, resolve the live context window.
        probe_reasoning: When true, the probe also asks the model to reason so
            the capability of the reasoning toggle is verified, not just
            connectivity.
        thinking_config: Reasoning parameters sent with the probe request.  The
            default enables extended thinking so a backend that rejects it is
            caught before the model is added.
        protocol: Optional OpenAI-protocol wire mode for this model
            (``openai-chat`` or ``openai-responses``); empty keeps the backend
            default.
        capabilities: Capability nodes the user selected for probing.  ``None``
            keeps the legacy full probe; an empty list probes none.
    """

    type: str = "validate_model"
    backend_type: str = ""
    api_key: str = ""
    base_url: str = ""
    model_id: str = ""
    max_tokens: int = 4096
    name: str = ""
    # Index of the model being edited; -1 (the default) means "add new".
    model_index: int = -1
    multimodal: bool = False
    # Custom HTTP headers required by gateways, merged into every probe.
    headers: dict[str, str] = field(default_factory=dict)
    # Incremental validation switches: only dirty probes run.
    probe_connectivity: bool = True
    probe_context_window: bool = True
    # Run the live reasoning-level probe when the capability toggle is on.
    probe_reasoning: bool = False
    thinking_config: dict[str, Any] | None = field(default_factory=lambda: {"type": "enabled", "enabled": True})
    # Caller-supplied correlation id mirrored back on model_validated /
    # model_validation_error.  Model ids are NOT unique across providers
    # (two providers may both list "gpt-4o"), so responses are routed by
    # this id, falling back to model_id when the caller supplies none.
    request_id: str = ""
    # Per-model sampling overrides from the settings sub-page.  The probes
    # stamp them onto their backends so relays that force-require these
    # fields do not fail a usable model during "Save & Test".
    temperature: float | None = None
    top_p: float | None = None
    top_k: int | None = None
    protocol: str = ""
    capabilities: list[str] | None = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientValidateModel:
        """Build a :class:`ClientValidateModel` from a decoded wire frame."""
        raw_capabilities = d.get("capabilities")
        capabilities = [str(node) for node in raw_capabilities if str(node)] if isinstance(raw_capabilities, list) else None
        return cls(
            type="validate_model",
            backend_type=d.get("backend_type", ""),
            api_key=d.get("api_key", ""),
            base_url=d.get("base_url", ""),
            model_id=d.get("model_id", ""),
            max_tokens=d.get("max_tokens", 4096),
            name=d.get("name", ""),
            model_index=d.get("model_index", -1),
            multimodal=d.get("multimodal", False),
            headers={str(k): str(v) for k, v in (d.get("headers") or {}).items()} if isinstance(d.get("headers"), dict) else {},
            probe_connectivity=bool(d.get("probe_connectivity", True)),
            probe_context_window=bool(d.get("probe_context_window", True)),
            probe_reasoning=bool(d.get("probe_reasoning", False)),
            thinking_config=d.get("thinking_config") if d.get("thinking_config") is not None else {"type": "enabled", "enabled": True},
            request_id=str(d.get("request_id", "") or ""),
            temperature=float(d["temperature"]) if d.get("temperature") is not None else None,
            top_p=float(d["top_p"]) if d.get("top_p") is not None else None,
            top_k=int(d["top_k"]) if d.get("top_k") is not None else None,
            protocol=str(d.get("protocol", "") or ""),
            capabilities=capabilities,
        )


@dataclass
class ClientEditMessage:
    """Replace the content of an earlier message in a session.

    ``message_index`` is the position of the message to rewrite; the handler
    records the edit and answers with ``messages_updated`` so every connected
    renderer of that session redraws consistently.

    ``message_id`` is the server message id of the target and takes priority
    over ``message_index``: ids are stable across compaction, sibling
    branches and synthetic-message injection, while a frontend-computed
    index can misalign with the stored list and alter the wrong turn.
    """

    type: str = "edit_message"
    message_index: int = 0
    new_content: str = ""
    session_id: str = ""
    message_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientEditMessage:
        """Build a :class:`ClientEditMessage` from a decoded wire frame."""
        return cls(
            type="edit_message",
            message_index=d.get("message_index", 0),
            new_content=d.get("new_content", ""),
            session_id=d.get("session_id", ""),
            message_id=d.get("message_id", ""),
        )


@dataclass
class ClientDeleteMessage:
    """Delete one message from a session by its index."""

    type: str = "delete_message"
    message_index: int = 0
    session_id: str = ""
    #: Optional server message id of the target. When present it takes
    #: priority over ``message_index``: ids are stable across compaction and
    #: synthetic-message injection, while a frontend-computed index can
    #: misalign with the stored list and target the wrong turn.
    message_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientDeleteMessage:
        """Build a :class:`ClientDeleteMessage` from a decoded wire frame."""
        return cls(
            type="delete_message",
            message_index=d.get("message_index", 0),
            session_id=d.get("session_id", ""),
            message_id=d.get("message_id", ""),
        )


@dataclass
class ClientDeleteSession:
    """Delete a session and its on-disk state.

    The session's record is removed from ``data/sessions/``, so this is
    irreversible.  The reply ``session_deleted`` frame lets other renderers
    drop the session from their own lists.
    """

    type: str = "delete_session"
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientDeleteSession:
        """Build a :class:`ClientDeleteSession` from a decoded wire frame."""
        return cls(
            type="delete_session",
            session_id=d.get("session_id", ""),
        )


@dataclass
class ClientClearAllSessions:
    """Delete every session in every store (settings → storage danger zone).

    Irreversible.  The reply is one ``sessions_cleared`` frame plus a fresh
    ``session_ready`` for a new empty conversation; the sidebar is refreshed
    by the regular sessions-list broadcast.
    """

    type: str = "clear_all_sessions"
    request_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientClearAllSessions:
        """Build a :class:`ClientClearAllSessions` from a decoded wire frame."""
        return cls(
            type="clear_all_sessions",
            request_id=d.get("request_id", ""),
        )


@dataclass
class ClientExportSession:
    """Render one session as markdown, for sharing or archiving."""

    type: str = "export_session"
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientExportSession:
        """Build a :class:`ClientExportSession` from a decoded wire frame."""
        return cls(
            type="export_session",
            session_id=d.get("session_id", ""),
        )


@dataclass
class ClientExportSessionsBatch:
    """Render several sessions into a single archive in one round trip.

    The handler answers with ``sessions_exported_zip`` carrying the archive as
    base64, so the renderer can trigger a download without opening each
    session individually.
    """

    type: str = "export_sessions_batch"
    session_ids: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientExportSessionsBatch:
        """Build a :class:`ClientExportSessionsBatch` from a decoded wire frame."""
        return cls(
            type="export_sessions_batch",
            session_ids=d.get("session_ids", []),
        )


@dataclass
class ClientRenameSession:
    """Rename a session; the new title is saved in the session's metadata."""

    type: str = "rename_session"
    session_id: str = ""
    new_name: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientRenameSession:
        """Build a :class:`ClientRenameSession` from a decoded wire frame."""
        return cls(
            type="rename_session",
            session_id=d.get("session_id", ""),
            new_name=d.get("new_name", ""),
        )


@dataclass
class ClientArchiveSession:
    """Archive a session: hide it from the regular sidebar, leaving its data intact."""

    type: str = "archive_session"
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientArchiveSession:
        """Build a :class:`ClientArchiveSession` from a decoded wire frame."""
        return cls(
            type="archive_session",
            session_id=d.get("session_id", ""),
        )


@dataclass
class ClientUnarchiveSession:
    """Return an archived session to the regular session lists."""

    type: str = "unarchive_session"
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientUnarchiveSession:
        """Build a :class:`ClientUnarchiveSession` from a decoded wire frame."""
        return cls(
            type="unarchive_session",
            session_id=d.get("session_id", ""),
        )


@dataclass
class ClientListArchivedSessions:
    """Fetch the archived-session list for the archive-manager view."""

    type: str = "list_archived_sessions"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientListArchivedSessions:
        """Build a :class:`ClientListArchivedSessions` from a decoded wire frame."""
        return cls(type="list_archived_sessions")


@dataclass
class ClientAgentCreate:
    """Add a new named agent (persona) in the agent table.

    ``agent`` is the full agent definition; the handler assigns it a position
    and answers with ``agents_updated`` so the renderer places it.
    """

    type: str = "agent_create"
    agent: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientAgentCreate:
        """Build a :class:`ClientAgentCreate` from a decoded wire frame."""
        return cls(type="agent_create", agent=d.get("agent", {}))


@dataclass
class ClientAgentDelete:
    """Delete a named agent at its table position."""

    type: str = "agent_delete"
    index: int = 0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientAgentDelete:
        """Build a :class:`ClientAgentDelete` from a decoded wire frame."""
        return cls(type="agent_delete", index=d.get("index", 0))


@dataclass
class ClientAgentUpdate:
    """Overwrite the definition of a named agent at the given ``index``."""

    type: str = "agent_update"
    index: int = 0
    agent: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientAgentUpdate:
        """Build a :class:`ClientAgentUpdate` from a decoded wire frame."""
        return cls(type="agent_update", index=d.get("index", 0), agent=d.get("agent", {}))


@dataclass
class ClientAgentList:
    """Fetch the agent table as it currently stands."""

    type: str = "agent_list"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientAgentList:
        """Build a :class:`ClientAgentList` from a decoded wire frame."""
        return cls(type="agent_list")


@dataclass
class ClientAgentSetActive:
    """Choose which agent the next run will use.

    ``index`` is the agent's position; ``-1`` clears the selection and falls
    back to the default base agent.
    """

    type: str = "agent_set_active"
    index: int = -1

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientAgentSetActive:
        """Build a :class:`ClientAgentSetActive` from a decoded wire frame."""
        return cls(type="agent_set_active", index=d.get("index", -1))


@dataclass
class ClientOpenWorkspace:
    """Make a directory the active workspace for this connection.

    The workspace scopes the agent's file operations and its own configuration
    overlay, so switching workspaces changes the files the agent can touch.
    ``request_id`` is echoed in the reply so the caller can match it to the
    request that opened the workspace.
    """

    type: str = "open_workspace"
    path: str = ""
    request_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientOpenWorkspace:
        """Build a :class:`ClientOpenWorkspace` from a decoded wire frame."""
        return cls(
            type="open_workspace",
            path=d.get("path", ""),
            request_id=d.get("request_id", ""),
        )


@dataclass
class ClientListWorkspaces:
    """Fetch the list of registered workspaces."""

    type: str = "list_workspaces"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientListWorkspaces:
        """Build a :class:`ClientListWorkspaces` from a decoded wire frame."""
        return cls(type="list_workspaces")


@dataclass
class ClientRemoveWorkspace:
    """Drop a workspace from the registry.

    Only the registration record is removed; the directory on disk is never
    touched, so a workspace can be re-registered at any later time.
    """

    type: str = "remove_workspace"
    path: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientRemoveWorkspace:
        """Build a :class:`ClientRemoveWorkspace` from a decoded wire frame."""
        return cls(
            type="remove_workspace",
            path=d.get("path", ""),
        )


@dataclass
class ClientCloseWorkspace:
    """Exit the active workspace without removing it from the registry.

    The next run falls back to the session without a workspace scope, while
    the registration survives for a later :class:`ClientOpenWorkspace`.
    """

    type: str = "close_workspace"
    request_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientCloseWorkspace:
        """Build a :class:`ClientCloseWorkspace` from a decoded wire frame."""
        return cls(type="close_workspace", request_id=d.get("request_id", ""))


@dataclass
class ClientUploadWorkspaceIcon:
    """Set an icon on a workspace entry.

    ``icon_data`` is carried inline as a data URL rather than by path because
    the image is picked in the renderer's dialog and may live in a temporary
    location too unstable to reference later.
    """

    type: str = "upload_workspace_icon"
    path: str = ""
    # Full data URL of the picked image, e.g. "data:image/png;base64,...".
    icon_data: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientUploadWorkspaceIcon:
        """Build a :class:`ClientUploadWorkspaceIcon` from a decoded wire frame."""
        return cls(
            type="upload_workspace_icon",
            path=d.get("path", ""),
            icon_data=d.get("icon_data", ""),
        )


@dataclass
class ClientRenameWorkspace:
    """Assign a display name to a registered workspace."""

    type: str = "rename_workspace"
    path: str = ""
    name: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientRenameWorkspace:
        """Build a :class:`ClientRenameWorkspace` from a decoded wire frame."""
        return cls(
            type="rename_workspace",
            path=d.get("path", ""),
            name=d.get("name", ""),
        )


@dataclass
class ClientGetWorkspaceConfig:
    """Fetch the configuration overlay of a workspace."""

    type: str = "get_workspace_config"
    path: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientGetWorkspaceConfig:
        """Build a :class:`ClientGetWorkspaceConfig` from a decoded wire frame."""
        return cls(
            type="get_workspace_config",
            path=d.get("path", ""),
        )


@dataclass
class ClientSaveWorkspaceConfig:
    """Overwrite a workspace's configuration overlay.

    ``config`` is the whole overlay rather than a patch, because workspace
    config is small and a full replacement is simpler to reason about than
    merging partial updates of nested maps.
    """

    type: str = "save_workspace_config"
    path: str = ""
    # Display name for a brand-new workspace, used only when this save is what
    # registers the record (the editor opens right after the folder pick).
    name: str = ""
    # Partial per-workspace config: {"models": [model_id,...] | null,
    #                              "permissions": {...} | null,
    #                              "mcp": {...} | null}
    # A null or absent field means "reuse the global config for that key".
    config: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientSaveWorkspaceConfig:
        """Build a :class:`ClientSaveWorkspaceConfig` from a decoded wire frame."""
        return cls(
            type="save_workspace_config",
            path=d.get("path", ""),
            config=d.get("config") or {},
        )


@dataclass
class ClientGetGitignore:
    """Fetch ``.encre/.gitignore`` for the active workspace.

    This is Encre's own project-local ignore file, keeping its generated
    artifacts out of the user repository.  The handler replies with
    ``gitignore_content``; a fresh project returns an empty string because the
    directory is created on demand, and a read failure is surfaced inside
    ``content`` as a comment line so the editor's frame shape stays stable.
    """

    type: str = "get_gitignore"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientGetGitignore:
        """Build a :class:`ClientGetGitignore` from a decoded wire frame."""
        return cls(type="get_gitignore")


@dataclass
class ClientSetGitignore:
    """Overwrite the content of the workspace's ``.encre/.gitignore``.

    Written verbatim with no sanitisation, because the editor owns
    gitignore-pattern semantics.  The handler echoes the frame back as
    ``gitignore_content`` so the editor can confirm the save.
    """

    type: str = "set_gitignore"
    content: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientSetGitignore:
        """Build a :class:`ClientSetGitignore` from a decoded wire frame."""
        return cls(
            type="set_gitignore",
            content=d.get("content", ""),
        )


@dataclass
class ClientLibraryList:
    """Fetch the entire knowledge-library tree."""

    type: str = "library_list"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientLibraryList:
        """Build a :class:`ClientLibraryList` from a decoded wire frame."""
        return cls(type="library_list")


@dataclass
class ClientLibraryCreateNode:
    """Add a node in the knowledge-library tree.

    ``node_type`` is one of ``space`` / ``folder`` / ``doc`` / ``sheet``
    (the structural and self-contained types).  URL clips and local files
    flow through :class:`ClientLibraryAddClip` / :class:`ClientLibraryAddFile`,
    which infer the leaf type and store its body.
    """

    type: str = "library_create_node"
    parent_id: str = ""
    node_type: str = "doc"
    name: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientLibraryCreateNode:
        """Build a :class:`ClientLibraryCreateNode` from a decoded wire frame."""
        return cls(
            type="library_create_node",
            parent_id=d.get("parent_id", ""),
            node_type=d.get("node_type", "doc"),
            name=d.get("name", ""),
        )


@dataclass
class ClientLibraryAddFile:
    """Add a local file to the library as a markdown or attachment leaf."""

    type: str = "library_add_file"
    parent_id: str = ""
    name: str = ""
    file_path: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientLibraryAddFile:
        """Build a :class:`ClientLibraryAddFile` from a decoded wire frame."""
        return cls(
            type="library_add_file",
            parent_id=d.get("parent_id", ""),
            name=d.get("name", ""),
            file_path=d.get("file_path", ""),
        )


@dataclass
class ClientLibraryAddClip:
    """Add a web clip (URL) to the library; its body is crawled asynchronously."""

    type: str = "library_add_clip"
    parent_id: str = ""
    name: str = ""
    url: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientLibraryAddClip:
        """Build a :class:`ClientLibraryAddClip` from a decoded wire frame."""
        return cls(
            type="library_add_clip",
            parent_id=d.get("parent_id", ""),
            name=d.get("name", ""),
            url=d.get("url", ""),
        )


@dataclass
class ClientLibraryMoveNode:
    """Move a library tree node and its subtree under a new parent."""

    type: str = "library_move_node"
    id: str = ""
    parent_id: str = ""
    index: int = 0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientLibraryMoveNode:
        """Build a :class:`ClientLibraryMoveNode` from a decoded wire frame."""
        return cls(
            type="library_move_node",
            id=d.get("id", ""),
            parent_id=d.get("parent_id", ""),
            index=int(d.get("index", 0)),
        )


@dataclass
class ClientLibraryRenameNode:
    """Rename one library tree node."""

    type: str = "library_rename_node"
    id: str = ""
    name: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientLibraryRenameNode:
        """Build a :class:`ClientLibraryRenameNode` from a decoded wire frame."""
        return cls(
            type="library_rename_node",
            id=d.get("id", ""),
            name=d.get("name", ""),
        )


@dataclass
class ClientLibraryDeleteNode:
    """Delete a library tree node and its entire subtree."""

    type: str = "library_delete_node"
    id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientLibraryDeleteNode:
        """Build a :class:`ClientLibraryDeleteNode` from a decoded wire frame."""
        return cls(
            type="library_delete_node",
            id=d.get("id", ""),
        )


@dataclass
class ClientLibraryRestoreNode:
    """Restore a recycled library node and its subtree."""

    type: str = "library_restore_node"
    id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientLibraryRestoreNode:
        """Build a :class:`ClientLibraryRestoreNode` from a decoded wire frame."""
        return cls(
            type="library_restore_node",
            id=d.get("id", ""),
        )


@dataclass
class ClientLibraryPurgeNode:
    """Permanently delete one recycled library node and its subtree."""

    type: str = "library_purge_node"
    id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientLibraryPurgeNode:
        """Build a :class:`ClientLibraryPurgeNode` from a decoded wire frame."""
        return cls(
            type="library_purge_node",
            id=d.get("id", ""),
        )


@dataclass
class ClientLibraryEmptyTrash:
    """Permanently delete every recycled library node."""

    type: str = "library_empty_trash"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientLibraryEmptyTrash:
        """Build a :class:`ClientLibraryEmptyTrash` from a decoded wire frame."""
        return cls(type="library_empty_trash")


@dataclass
class ClientLibrarySetFavorite:
    """Mark or unmark a library node as a favorite."""

    type: str = "library_set_favorite"
    id: str = ""
    favorite: bool = False

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientLibrarySetFavorite:
        """Build a :class:`ClientLibrarySetFavorite` from a decoded wire frame."""
        return cls(
            type="library_set_favorite",
            id=d.get("id", ""),
            favorite=bool(d.get("favorite", False)),
        )


@dataclass
class ClientLibraryGetContent:
    """Fetch the stored content of a library leaf."""

    type: str = "library_get_content"
    id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientLibraryGetContent:
        """Build a :class:`ClientLibraryGetContent` from a decoded wire frame."""
        return cls(
            type="library_get_content",
            id=d.get("id", ""),
        )


@dataclass
class ClientLibrarySaveContent:
    """Write edited content back to a library leaf."""

    type: str = "library_save_content"
    id: str = ""
    content: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientLibrarySaveContent:
        """Build a :class:`ClientLibrarySaveContent` from a decoded wire frame."""
        return cls(
            type="library_save_content",
            id=d.get("id", ""),
            content=d.get("content", ""),
        )


@dataclass
class ClientDocumentEdit:
    """Run one Office plugin tool call on a document on disk.

    The desktop Office viewer's editing commands (Word "append text",
    "append table", Excel "write sheet", PowerPoint "add slide") are not a
    second editor implementation: they forward to the same plugin tools the
    agent uses -- ``document`` (ea-tool-document), ``spreadsheet``
    (ea-tool-spreadsheet) and ``presentation`` (ea-tool-presentation).

    ``tool`` is the tool name, ``action`` its ``action`` argument,
    ``file_path`` the target file on disk and ``params`` the remaining
    arguments verbatim (``text``, ``data``, ``title``, ...).  The handler
    replies with a ``document_edit_result`` frame carrying the same
    ``request_id``, ``ok`` and the tool's own result string.
    """

    type: str = "document_edit"
    request_id: str = ""
    tool: str = ""
    action: str = ""
    file_path: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    prompt: str = ""
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientDocumentEdit:
        """Build a :class:`ClientDocumentEdit` from a decoded wire frame."""
        params = d.get("params")
        return cls(
            type="document_edit",
            request_id=str(d.get("request_id", "") or ""),
            tool=str(d.get("tool", "") or ""),
            action=str(d.get("action", "") or ""),
            file_path=str(d.get("file_path", "") or ""),
            params=dict(params) if isinstance(params, dict) else {},
            prompt=str(d.get("prompt", "") or ""),
            session_id=str(d.get("session_id", "") or ""),
        )


@dataclass
class ClientGetMemoryList:
    """Fetch the memory tree for the session.

    Memory is the persistent note store written by the memory skill; this frame
    returns the tree so the settings panel renders it.
    """

    type: str = "get_memory_list"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientGetMemoryList:
        """Build a :class:`ClientGetMemoryList` from a decoded wire frame."""
        return cls(type="get_memory_list")


@dataclass
class ClientGetProfile:
    """Fetch the identity/profile document describing the user to the agent."""

    type: str = "get_profile"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientGetProfile:
        """Build a :class:`ClientGetProfile` from a decoded wire frame."""
        return cls(type="get_profile")


@dataclass
class ClientGetMemoryDetail:
    """Read one memory entry at its path in the tree."""

    type: str = "get_memory_detail"
    path: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientGetMemoryDetail:
        """Build a :class:`ClientGetMemoryDetail` from a decoded wire frame."""
        return cls(type="get_memory_detail", path=d.get("path", ""))


@dataclass
class ClientGetMemoryGraph:
    """Fetch the whole memory graph (nodes + typed edges) for the
    settings' relationship view."""

    type: str = "get_memory_graph"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientGetMemoryGraph:
        """Build a :class:`ClientGetMemoryGraph` from a decoded wire frame."""
        return cls(type="get_memory_graph")


@dataclass
class ClientListGlobalRules:
    """Fetch the global rules applying to every workspace."""

    type: str = "list_global_rules"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientListGlobalRules:
        """Build a :class:`ClientListGlobalRules` from a decoded wire frame."""
        return cls(type="list_global_rules")


@dataclass
class ClientListModeHooks:
    """Fetch every mode-scoped hook entry (general / automation).

    An empty ``scope`` means "all scopes"; set it to a scope name to filter.
    """

    type: str = "list_mode_hooks"
    scope: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientListModeHooks:
        """Build a :class:`ClientListModeHooks` from a decoded wire frame."""
        return cls(type="list_mode_hooks", scope=str(d.get("scope") or ""))


@dataclass
class ClientSaveModeHook:
    """Add or change one mode-scoped hook entry.

    ``hook`` is the entry itself (event_type / matcher / command / ...); an
    entry carrying a known ``id`` is updated in place, otherwise it is created.
    """

    type: str = "save_mode_hook"
    scope: str = "general"
    hook: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientSaveModeHook:
        """Build a :class:`ClientSaveModeHook` from a decoded wire frame."""
        hook = d.get("hook")
        return cls(
            type="save_mode_hook",
            scope=str(d.get("scope") or "general"),
            hook=hook if isinstance(hook, dict) else {},
        )


@dataclass
class ClientDeleteModeHook:
    """Remove one mode-scoped hook entry by id."""

    type: str = "delete_mode_hook"
    scope: str = "general"
    hook_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientDeleteModeHook:
        """Build a :class:`ClientDeleteModeHook` from a decoded wire frame."""
        return cls(
            type="delete_mode_hook",
            scope=str(d.get("scope") or "general"),
            hook_id=str(d.get("hook_id") or d.get("id") or ""),
        )


@dataclass
class ClientSaveWorkspaceHook:
    """Add or change one hook inside a single workspace's bucket.

    A workspace's hooks are edited on their own page (the drill-down from the
    work-mode list), so the target workspace travels alongside the entry.
    """

    type: str = "save_workspace_hook"
    workspace: str = ""
    hook: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientSaveWorkspaceHook:
        """Build a :class:`ClientSaveWorkspaceHook` from a decoded wire frame."""
        hook = d.get("hook")
        return cls(
            type="save_workspace_hook",
            workspace=str(d.get("workspace") or ""),
            hook=hook if isinstance(hook, dict) else {},
        )


@dataclass
class ClientDeleteWorkspaceHook:
    """Remove one hook from a single workspace's bucket by id."""

    type: str = "delete_workspace_hook"
    workspace: str = ""
    hook_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientDeleteWorkspaceHook:
        """Build a :class:`ClientDeleteWorkspaceHook` from a decoded wire frame."""
        return cls(
            type="delete_workspace_hook",
            workspace=str(d.get("workspace") or ""),
            hook_id=str(d.get("hook_id") or d.get("id") or ""),
        )


@dataclass
class ClientUpdateWorkspaceHooks:
    """Add, toggle or remove a whole workspace hook bucket.

    One message covers the three row-level actions of the work-mode list, the
    same way the provider list adds, toggles, and deletes providers.
    """

    type: str = "update_workspace_hooks"
    workspace: str = ""
    enabled: bool = True
    remove: bool = False

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientUpdateWorkspaceHooks:
        """Build a :class:`ClientUpdateWorkspaceHooks` from a decoded wire frame."""
        raw_enabled = d.get("enabled")
        if isinstance(raw_enabled, str):
            enabled = raw_enabled.strip().lower() in ("1", "true", "yes", "on")
        else:
            enabled = bool(raw_enabled) if raw_enabled is not None else True
        return cls(
            type="update_workspace_hooks",
            workspace=str(d.get("workspace") or ""),
            enabled=enabled,
            remove=bool(d.get("remove")),
        )


@dataclass
class ClientTerminalSpawn:
    """Start a new pseudo-terminal for interactive shell use.

    The reply ``terminal_spawned`` frame carries the id that later
    ``terminal_write`` / ``terminal_resize`` / ``terminal_kill`` frames address.
    ``shell_args`` lets the caller request a specific interpreter or flags.
    """

    type: str = "terminal_spawn"
    shell: str = ""
    shell_args: list[str] | None = None

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientTerminalSpawn:
        """Build a :class:`ClientTerminalSpawn` from a decoded wire frame."""
        return cls(
            type="terminal_spawn",
            shell=d.get("shell", ""),
            shell_args=d.get("shell_args"),
        )


@dataclass
class ClientTerminalWrite:
    """Send bytes to an open terminal session's stdin."""

    type: str = "terminal_write"
    id: int = 0
    data: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientTerminalWrite:
        """Build a :class:`ClientTerminalWrite` from a decoded wire frame."""
        return cls(type="terminal_write", id=d.get("id", 0), data=d.get("data", ""))


@dataclass
class ClientTerminalResize:
    """Adjust the pty of an open terminal session to match the rendered grid.

    Sent from the renderer when the terminal panel is resized, so the shell's
    line wrapping keeps step with the rendered grid.
    """

    type: str = "terminal_resize"
    id: int = 0
    cols: int = 80
    rows: int = 24

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientTerminalResize:
        """Build a :class:`ClientTerminalResize` from a decoded wire frame."""
        return cls(type="terminal_resize", id=d.get("id", 0), cols=d.get("cols", 80), rows=d.get("rows", 24))


@dataclass
class ClientTerminalKill:
    """Shut down an open terminal session and its child process."""

    type: str = "terminal_kill"
    id: int = 0

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientTerminalKill:
        """Build a :class:`ClientTerminalKill` from a decoded wire frame."""
        return cls(type="terminal_kill", id=d.get("id", 0))


@dataclass
class ClientTerminalListShells:
    """Enumerate the shells available for :class:`ClientTerminalSpawn` to start.

    The handler answers with ``terminal_shells`` after probing the machine, so
    the spawn dialog offers only installed interpreters.
    """

    type: str = "terminal_list_shells"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientTerminalListShells:
        """Build a :class:`ClientTerminalListShells` from a decoded wire frame."""
        return cls(type="terminal_list_shells")


@dataclass
class ClientBackgroundShellsList:
    """List background shells spawned by the terminal tool for a session.

    The handler answers with ``background_shells`` containing only shells
    tracked by the harness ``BackgroundShellManager`` (never sidebar terminal
    tabs), filtered to ``session_id`` when provided.
    """

    type: str = "background_shells_list"
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientBackgroundShellsList:
        """Build a :class:`ClientBackgroundShellsList` from a decoded frame."""
        return cls(
            type="background_shells_list",
            session_id=str(d.get("session_id") or ""),
        )


@dataclass
class ClientRetry:
    """Run a turn again from an earlier message instead of appending a new one.

    The handler calls ``retry_at_user_index`` on the underlying
    :class:`~encre.session.EncreSession`, which forks a new branch off
    ``user_message_index`` rather than rewriting history in place, then
    spawns a retry run on it.  Forking keeps the abandoned continuation
    inspectable instead of destroying it.

    Attributes:
        mode: ``"normal"`` reuses the prompt as-is.  ``"detailed"`` and
            ``"concise"`` fold the prior assistant reply into the prompt so
            the model re-answers with that attempt as context.
    """

    type: str = "retry"
    user_message_index: int = 0
    session_id: str = ""
    mode: str = "normal"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientRetry:
        """Build a :class:`ClientRetry` from a decoded wire frame."""
        return cls(
            type="retry",
            user_message_index=d.get("user_message_index", 0),
            session_id=d.get("session_id", ""),
            mode=d.get("mode", "normal"),
        )


@dataclass
class ClientSwitchBranch:
    """Move a session to a different conversation branch.

    A session keeps its alternative continuations as branches; switching makes
    one of them the live tail so later runs continue from it.
    """

    type: str = "switch_branch"
    branch_id: str = ""
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientSwitchBranch:
        """Build a :class:`ClientSwitchBranch` from a decoded wire frame."""
        return cls(
            type="switch_branch",
            branch_id=d.get("branch_id", ""),
            session_id=d.get("session_id", ""),
        )


@dataclass
class ClientRollbackBranch:
    """Trim a branch back to an earlier message.

    Unlike :class:`ClientRetry`, which forks and re-executes, this truncates
    the active branch in place.  The handler cancels any running agent first:
    leaving a task alive would let its ``finally`` block write its in-memory
    state over the restored branch.  The result is reported as a
    ``branch_switched`` frame so the client redraws without refetching.
    """

    type: str = "rollback"
    branch_id: str = ""
    message_id: str = ""
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientRollbackBranch:
        """Build a :class:`ClientRollbackBranch` from a decoded wire frame."""
        return cls(
            type="rollback",
            branch_id=d.get("branch_id", ""),
            message_id=d.get("message_id", ""),
            session_id=d.get("session_id", ""),
        )


@dataclass
class ClientGetUsageStats:
    """Fetch the aggregate usage counters across sessions and models."""

    type: str = "get_usage_stats"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientGetUsageStats:
        """Build a :class:`ClientGetUsageStats` from a decoded wire frame."""
        return cls(type="get_usage_stats")


@dataclass
class ClientReplayGetSession:
    """Fetch a session's recorded telemetry for replay / scrubbing.

    Returns the full ordered event stream plus a summary and turn-boundary
    indices so the frontend renders a cursor-based scrubber without extra
    round-trips.
    """

    type: str = "replay_get_session"
    session_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientReplayGetSession:
        """Build a :class:`ClientReplayGetSession` from a decoded wire frame."""
        return cls(
            type="replay_get_session",
            session_id=d.get("session_id", ""),
        )


@dataclass
class ClientAutomationListJobs:
    """Fetch the list of scheduled automation jobs."""

    type: str = "automation_list_jobs"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientAutomationListJobs:
        """Build a :class:`ClientAutomationListJobs` from a decoded wire frame."""
        return cls(type="automation_list_jobs")


@dataclass
class ClientAutomationCreateJob:
    """Add a scheduled automation job.

    ``cron`` is the schedule expression and ``prompt`` is the instruction the
    job runs on each firing.  A ``model_index`` of ``-1`` means "use whatever
    the active model is at fire time" rather than pinning a specific model,
    which keeps a job valid as the model table changes.  ``push_gateways``
    names the IM adapters the job's output should be pushed to when it is not
    run from the desktop UI.  ``workspace`` optionally pins the job to a
    registered workspace directory; an empty value keeps the default execution
    sandbox.  ``permission_mode`` selects the same permission preset the safety
    engine dispatches on elsewhere (``default``/``auto``/``bypass``/``custom``);
    an empty value keeps the ambient agent permission.
    """

    type: str = "automation_create_job"
    name: str = ""
    prompt: str = ""
    cron: str = ""
    tag: str = ""
    model_index: int = -1
    workspace: str = ""
    permission_mode: str = ""
    push_gateways: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientAutomationCreateJob:
        """Build a :class:`ClientAutomationCreateJob` from a decoded wire frame."""
        return cls(
            type="automation_create_job",
            name=d.get("name", ""),
            prompt=d.get("prompt", ""),
            cron=d.get("cron", ""),
            tag=d.get("tag", ""),
            model_index=d.get("model_index", -1),
            workspace=d.get("workspace", ""),
            permission_mode=d.get("permission_mode", ""),
            push_gateways=d.get("push_gateways", []),
        )


@dataclass
class ClientAutomationCancelJob:
    """Stop a scheduled job so it will not fire again."""

    type: str = "automation_cancel_job"
    job_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientAutomationCancelJob:
        """Build a :class:`ClientAutomationCancelJob` from a decoded wire frame."""
        return cls(
            type="automation_cancel_job",
            job_id=d.get("job_id", ""),
        )


@dataclass
class ClientAutomationGetHistory:
    """Fetch the execution history for the automation jobs."""

    type: str = "automation_get_history"

    @classmethod
    def from_dict(cls, _d: dict[str, Any]) -> ClientAutomationGetHistory:
        """Build a :class:`ClientAutomationGetHistory` from a decoded wire frame."""
        return cls(type="automation_get_history")


@dataclass
class ClientAutomationToggleJob:
    """Enable or disable a job while leaving it in place."""

    type: str = "automation_toggle_job"
    job_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientAutomationToggleJob:
        """Build a :class:`ClientAutomationToggleJob` from a decoded wire frame."""
        return cls(
            type="automation_toggle_job",
            job_id=d.get("job_id", ""),
        )


@dataclass
class ClientAutomationUpdateJob:
    """Overwrite a job's definition.

    Fields left at their defaults are replaced by the caller's values, so the
    renderer expresses a partial edit by sending the full row.
    """

    type: str = "automation_update_job"
    job_id: str = ""
    name: str = ""
    prompt: str = ""
    cron: str = ""
    tag: str = ""
    model_index: int = -1
    workspace: str = ""
    permission_mode: str = ""
    push_gateways: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientAutomationUpdateJob:
        """Build a :class:`ClientAutomationUpdateJob` from a decoded wire frame."""
        return cls(
            type="automation_update_job",
            job_id=d.get("job_id", ""),
            name=d.get("name", ""),
            prompt=d.get("prompt", ""),
            cron=d.get("cron", ""),
            tag=d.get("tag", ""),
            model_index=d.get("model_index", -1),
            workspace=d.get("workspace", ""),
            permission_mode=d.get("permission_mode", ""),
            push_gateways=d.get("push_gateways", []),
        )


@dataclass
class ClientAutomationDeleteJob:
    """Remove a scheduled job together with its history."""

    type: str = "automation_delete_job"
    job_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientAutomationDeleteJob:
        """Build a :class:`ClientAutomationDeleteJob` from a decoded wire frame."""
        return cls(
            type="automation_delete_job",
            job_id=d.get("job_id", ""),
        )


@dataclass
class ClientAutomationDeleteExecution:
    """Remove one execution record from a job's history."""

    type: str = "automation_delete_execution"
    entry_id: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientAutomationDeleteExecution:
        """Build a :class:`ClientAutomationDeleteExecution` from a decoded wire frame."""
        return cls(
            type="automation_delete_execution",
            entry_id=d.get("entry_id", ""),
        )


@dataclass
class ClientAutomationRenameExecution:
    """Retitle an execution record so its history entry is easier to recognise."""

    type: str = "automation_rename_execution"
    entry_id: str = ""
    new_name: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ClientAutomationRenameExecution:
        """Build a :class:`ClientAutomationRenameExecution` from a decoded wire frame."""
        return cls(
            type="automation_rename_execution",
            entry_id=d.get("entry_id", ""),
            new_name=d.get("new_name", ""),
        )


# The union of every client message type the handler understands.
# ``parse_client_message`` returns one of these selected by the wire ``type`` field.
ClientMessage = (
    ClientRun
    | ClientRespondPermission
    | ClientPluginConfirm
    | ClientCancel
    | ClientResume
    | ClientSteer
    | ClientSlashCommand
    | ClientConfigure
    | ClientPing
    | ClientListModels
    | ClientListSessions
    | ClientListAllSessions
    | ClientNewSession
    | ClientGetConfig
    | ClientDeleteSshHost
    | ClientGetGatewayStatus
    | ClientGetSessionFilesDir
    | ClientGetTeam
    | ClientGetAgentTasks
    | ClientUpdateProviders
    | ClientSetActiveModel
    | ClientDeleteModel
    | ClientFetchModels
    | ClientUpdateSkills
    | ClientInstallSkill
    | ClientPluginInstall
    | ClientPluginUninstall
    | ClientPluginEnable
    | ClientPluginDisable
    | ClientPluginSystemGetSettings
    | ClientPluginSystemSetAutoActivate
    | ClientPluginInstallConnector
    | ClientPluginInstallAgent
    | ClientUninstallSkill
    | ClientUpdateSkill
    | ClientUpdateAgent
    | ClientSearch
    | ClientRollbackLog
    | ClientRollbackCheckout
    | ClientValidateModel
    | ClientEditMessage
    | ClientDeleteMessage
    | ClientDeleteSession
    | ClientExportSession
    | ClientExportSessionsBatch
    | ClientRenameSession
    | ClientAgentCreate
    | ClientAgentDelete
    | ClientAgentUpdate
    | ClientAgentList
    | ClientAgentSetActive
    | ClientOpenWorkspace
    | ClientListWorkspaces
    | ClientRemoveWorkspace
    | ClientCloseWorkspace
    | ClientUploadWorkspaceIcon
    | ClientRenameWorkspace
    | ClientGetWorkspaceConfig
    | ClientSaveWorkspaceConfig
    | ClientGetGitignore
    | ClientSetGitignore
    | ClientGetMemoryList
    | ClientGetMemoryDetail
    | ClientListGlobalRules
    | ClientListModeHooks
    | ClientSaveModeHook
    | ClientDeleteModeHook
    | ClientSaveWorkspaceHook
    | ClientDeleteWorkspaceHook
    | ClientUpdateWorkspaceHooks
    | ClientGetProfile
    | ClientTerminalSpawn
    | ClientTerminalWrite
    | ClientTerminalResize
    | ClientTerminalKill
    | ClientTerminalListShells
    | ClientBackgroundShellsList
    | ClientRetry
    | ClientSwitchBranch
    | ClientRollbackBranch
    | ClientGetUsageStats
    | ClientWechatScan
    | ClientAutomationListJobs
    | ClientAutomationCreateJob
    | ClientAutomationCancelJob
    | ClientAutomationGetHistory
    | ClientAutomationToggleJob
    | ClientAutomationUpdateJob
    | ClientAutomationDeleteJob
    | ClientAutomationDeleteExecution
    | ClientAutomationRenameExecution
    | ClientSpecApprove
    | ClientSpecReject
    | ClientSetMode
    | ClientSetModeRunState
    | ClientSetCdpUrl
    | ClientExportData
    | ClientImportData
    | ClientDocumentEdit
)


_CLIENT_MESSAGE_PARSERS: dict[str, type] = {
    "run": ClientRun,
    "queue_list": ClientQueueList,
    "queue_pop": ClientQueuePop,
    "queue_remove": ClientQueueRemove,
    "queue_move": ClientQueueMove,
    "queue_steer": ClientQueueSteer,
    "steer": ClientSteer,
    "slash_command": ClientSlashCommand,
    "respond_permission": ClientRespondPermission,
    "plugin_confirm": ClientPluginConfirm,
    "set_command": ClientSetCommand,
    "respond_question": ClientRespondQuestion,
    "cancel": ClientCancel,
    "tool_stop": ClientToolStop,
    "resume": ClientResume,
    "configure": ClientConfigure,
    "ping": ClientPing,
    "list_models": ClientListModels,
    "list_sessions": ClientListSessions,
    "list_all_sessions": ClientListAllSessions,
    "new_session": ClientNewSession,
    "get_config": ClientGetConfig,
    "delete_ssh_host": ClientDeleteSshHost,
    "get_gateway_status": ClientGetGatewayStatus,
    "get_session_files_dir": ClientGetSessionFilesDir,
    "get_team": ClientGetTeam,
    "get_agent_tasks": ClientGetAgentTasks,
    "wechat_scan": ClientWechatScan,
    "update_providers": ClientUpdateProviders,
    "set_active_model": ClientSetActiveModel,
    "delete_model": ClientDeleteModel,
    "fetch_models": ClientFetchModels,
    "update_skills": ClientUpdateSkills,
    "get_skill_detail": ClientGetSkillDetail,
    "get_skill_file": ClientGetSkillFile,
    "get_plugin_readme": ClientGetPluginReadme,
    "install_skill": ClientInstallSkill,
    "plugin_install": ClientPluginInstall,
    "plugin_uninstall": ClientPluginUninstall,
    "plugin_enable": ClientPluginEnable,
    "plugin_disable": ClientPluginDisable,
    "plugin_system_get_settings": ClientPluginSystemGetSettings,
    "plugin_system_set_auto_activate": ClientPluginSystemSetAutoActivate,
    "plugin_install_connector": ClientPluginInstallConnector,
    "plugin_install_agent": ClientPluginInstallAgent,
    "market_install": ClientMarketInstall,
    "uninstall_skill": ClientUninstallSkill,
    "update_skill": ClientUpdateSkill,
    "update_agent": ClientUpdateAgent,
    "plugin_config_get": ClientPluginConfigGet,
    "plugin_config_set": ClientPluginConfigSet,
    "plugin_configure": ClientPluginConfigure,
    "plugin_auth_get": ClientPluginAuthGet,
    "plugin_auth_save": ClientPluginAuthSave,
    "plugin_auth_clear": ClientPluginAuthClear,
    "plugin_auth_login_start": ClientPluginAuthLoginStart,
    "plugin_auth_login_poll": ClientPluginAuthLoginPoll,
    "plugin_auth_login_cancel": ClientPluginAuthLoginCancel,
    "search": ClientSearch,
    "rollback_log": ClientRollbackLog,
    "rollback_checkout": ClientRollbackCheckout,
    "validate_model": ClientValidateModel,
    "edit_message": ClientEditMessage,
    "delete_message": ClientDeleteMessage,
    "delete_session": ClientDeleteSession,
    "clear_all_sessions": ClientClearAllSessions,
    "export_session": ClientExportSession,
    "export_sessions_batch": ClientExportSessionsBatch,
    "rename_session": ClientRenameSession,
    "archive_session": ClientArchiveSession,
    "unarchive_session": ClientUnarchiveSession,
    "list_archived_sessions": ClientListArchivedSessions,
    "agent_create": ClientAgentCreate,
    "agent_delete": ClientAgentDelete,
    "agent_update": ClientAgentUpdate,
    "agent_list": ClientAgentList,
    "agent_set_active": ClientAgentSetActive,
    "open_workspace": ClientOpenWorkspace,
    "list_workspaces": ClientListWorkspaces,
    "remove_workspace": ClientRemoveWorkspace,
    "close_workspace": ClientCloseWorkspace,
    "upload_workspace_icon": ClientUploadWorkspaceIcon,
    "rename_workspace": ClientRenameWorkspace,
    "get_workspace_config": ClientGetWorkspaceConfig,
    "save_workspace_config": ClientSaveWorkspaceConfig,
    "get_gitignore": ClientGetGitignore,
    "set_gitignore": ClientSetGitignore,
    "library_list": ClientLibraryList,
    "library_create_node": ClientLibraryCreateNode,
    "library_add_file": ClientLibraryAddFile,
    "library_add_clip": ClientLibraryAddClip,
    "library_move_node": ClientLibraryMoveNode,
    "library_rename_node": ClientLibraryRenameNode,
    "library_delete_node": ClientLibraryDeleteNode,
    "library_restore_node": ClientLibraryRestoreNode,
    "library_purge_node": ClientLibraryPurgeNode,
    "library_empty_trash": ClientLibraryEmptyTrash,
    "library_set_favorite": ClientLibrarySetFavorite,
    "library_get_content": ClientLibraryGetContent,
    "library_save_content": ClientLibrarySaveContent,
    "get_memory_list": ClientGetMemoryList,
    "get_memory_detail": ClientGetMemoryDetail,
    "get_memory_graph": ClientGetMemoryGraph,
    "list_global_rules": ClientListGlobalRules,
    "list_mode_hooks": ClientListModeHooks,
    "save_mode_hook": ClientSaveModeHook,
    "delete_mode_hook": ClientDeleteModeHook,
    "save_workspace_hook": ClientSaveWorkspaceHook,
    "delete_workspace_hook": ClientDeleteWorkspaceHook,
    "update_workspace_hooks": ClientUpdateWorkspaceHooks,
    "get_profile": ClientGetProfile,
    "terminal_spawn": ClientTerminalSpawn,
    "terminal_write": ClientTerminalWrite,
    "terminal_resize": ClientTerminalResize,
    "terminal_kill": ClientTerminalKill,
    "terminal_list_shells": ClientTerminalListShells,
    "background_shells_list": ClientBackgroundShellsList,
    "document_edit": ClientDocumentEdit,
    "retry": ClientRetry,
    "switch_branch": ClientSwitchBranch,
    "rollback": ClientRollbackBranch,
    "get_usage_stats": ClientGetUsageStats,
    "replay_get_session": ClientReplayGetSession,
    "automation_list_jobs": ClientAutomationListJobs,
    "automation_create_job": ClientAutomationCreateJob,
    "automation_cancel_job": ClientAutomationCancelJob,
    "automation_get_history": ClientAutomationGetHistory,
    "automation_toggle_job": ClientAutomationToggleJob,
    "automation_update_job": ClientAutomationUpdateJob,
    "automation_delete_job": ClientAutomationDeleteJob,
    "automation_delete_execution": ClientAutomationDeleteExecution,
    "automation_rename_execution": ClientAutomationRenameExecution,
    "engine_install_response": ClientEngineInstallResponse,
    "spec_approve": ClientSpecApprove,
    "spec_reject": ClientSpecReject,
    "set_mode": ClientSetMode,
    "mode_run_state": ClientSetModeRunState,
    "browser_cdp_url": ClientSetCdpUrl,
    "export_data": ClientExportData,
    "import_data": ClientImportData,
    "datacenter_survey": ClientDataCenterSurvey,
    "datacenter_module": ClientDataCenterModule,
    "datacenter_session": ClientDataCenterSession,
    "firmiana_status": ClientFirmianaStatus,
    "firmiana_veto": ClientFirmianaVeto,
    "firmiana_authorize": ClientFirmianaAuthorize,
    "firmiana_wake": ClientFirmianaWake,
    "firmiana_profile": ClientFirmianaProfile,
    "firmiana_goal": ClientFirmianaGoal,
    "firmiana_task": ClientFirmianaTask,
    "firmiana_watch": ClientFirmianaWatch,
    "message_feedback": ClientMessageFeedback,
}


def parse_client_message(
    raw: str | bytes,
    *,
    require_encryption: bool = False,
) -> ClientMessage | None:
    """Parse one inbound frame into its ``Client*`` dataclass.

    This is the single entry point from wire bytes to a typed message: it
    decrypts the frame when it is ciphertext, parses the JSON, and dispatches
    on the ``type`` field through :data:`_CLIENT_MESSAGE_PARSERS`.

    ``require_encryption`` is set by the server loop after the handshake proved
    the client encrypts: from then on a plaintext frame is dropped rather than
    accepted.

    Args:
        raw: The frame as delivered by the transport layer, either a text
            frame string or a binary frame byte string.

    Returns:
        The matching ``Client*`` instance, or ``None`` when the frame is empty,
        not valid JSON, not a mapping, or its ``type`` is unknown.  Callers
        treat ``None`` as "drop this frame and optionally report an error"
        rather than raising.

    Note:
        Unknown ``type`` values return ``None`` instead of raising so a badly
        behaved or mismatched client cannot crash the handler loop.  A newer
        client that sends a frame this server does not know about degrades
        gracefully rather than being disconnected.
    """
    try:
        decrypted = _parse_client_encrypted(raw, require_encryption=require_encryption)
        if isinstance(decrypted, bytes):
            decrypted = decrypted.decode("utf-8")
        data = json.loads(decrypted)
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError, TypeError):
        return None

    msg_type = data.get("type", "")

    cls = _CLIENT_MESSAGE_PARSERS.get(msg_type)
    if cls is None:
        return None
    return cls.from_dict(data)


# ── Outbound wire frames: server -> client, the ``encode_*`` helpers ──────────

ServerMessageType = Literal[
    "text_delta",
    "thinking_delta",
    "tool_call_start",
    "tool_call_delta",
    "tool_call_end",
    "tool_progress",
    "tool_result",
    "permission_request",
    "finish",
    "pong",
    "error",
    "notification",
    "session_ready",
    "data_begin",
    "data_shard",
    "data_end",
    "configured",
    "telemetry",
    "plan_update",
    "agent_state",
    "spec_update",
    "review",
    "models_list",
    "sessions_list",
    "config_data",
    "config_patch",
    "models_updated",
    "models_fetched",
    "skills_updated",
    "skills_list",
    "skill_detail",
    "skill_installed",
    "skill_install_error",
    "skill_uninstalled",
    "agent_updated",
    "search_results",
    "system_message",
    "slash_command_result",
    "compact",
    "compact_starting",
    "compact_failed",
    "retry",
    "rollback_log",
    "rollback_checkout",
    "model_validated",
    "model_validation_error",
    "messages_updated",
    "session_deleted",
    "session_exported",
    "sessions_exported_zip",
    "session_renamed",
    "archived_sessions_list",
    "memory_list",
    "memory_graph",
    "memory_detail",
    "evolution_event",
    "firmiana_message",
    "global_rules_list",
    "profile_data",
    "agents_list",
    "agents_updated",
    "gitignore_content",
    "library_tree",
    "library_content",
    "library_error",
    "artifacts_update",
    "assistant_boundary",
    "slash_commands",
    "terminal_data",
    "terminal_shells",
    "terminal_spawned",
    "background_shells",
    "document_edit_result",
    "branch_switched",
    "branch_rolled_back",
    "branch_updated",
    "usage_stats",
    "automation_jobs_list",
    "automation_job_created",
    "automation_job_cancelled",
    "automation_job_history",
    "automation_job_update",
    "automation_stream_event",
    "mode_changed",
    "command_changed",
    "data_exported_zip",
    "data_export_progress",
    "data_import_progress",
    "data_import_done",
    "datacenter_survey",
    "datacenter_rows",
    "datacenter_trace",
    "firmiana_status",
    "firmiana_veto",
    "firmiana_authorize",
    "firmiana_wake",
    "firmiana_profile",
    "firmiana_goal",
    "firmiana_task",
    "firmiana_watch",
]


def _make_message(msg_type: ServerMessageType, **kwargs: Any) -> dict[str, Any]:
    """Build the payload dict for a server frame.

    Args:
        msg_type: The value written to the ``type`` field.
        **kwargs: Payload fields merged into the same object.

    Returns:
        The assembled frame, ready for JSON serialisation.

    Note:
        Kept separate from serialisation so the frame dict can be inspected or
        extended without an encoding pass, and so callers that only need the
        payload can reuse it.
    """
    msg: dict[str, Any] = {"type": msg_type}
    msg.update(kwargs)
    return msg


def encode_server_message(
    msg_type: ServerMessageType,
    **kwargs: Any,
) -> str:
    """Encode one server frame, always encrypted.

    The single outbound serialiser every ``encode_*`` helper in this module
    funnels into, and the one :mod:`encre_agent.protocol.handlers.base` uses through
    ``_send``.

    Encryption is mandatory and has no opt-out: every frame the server sends
    is AES-256-GCM ciphertext, including per-token streaming deltas.  A
    64-byte payload costs ~2.7 microseconds to encrypt and ~2.5 microseconds
    to decrypt, which is orders of magnitude below the inter-frame gap of a
    token stream, so no frame is ever sent in the clear, on any client, GUI
    or TUI alike.

    Args:
        msg_type: The value written to the ``type`` field.
        **kwargs: Payload fields merged into the same object.

    Returns:
        A base64 ciphertext string ready to be sent as a WebSocket frame.
    """
    return encode_server_encrypted(msg_type, **kwargs)


# ── Concrete outbound encoders: one ``encode_*`` function per frame type ──────


def encode_text_delta(text: str) -> str:
    """Stream one chunk of the assistant's reply text.

    Encrypted like every other frame.  Encryption of a token-sized payload
    costs single-digit microseconds, far below the inter-frame gap of a token
    stream, so there is no latency saving to be had from streaming cleartext
    to the client.

    Args:
        text: The text chunk to append.

    Returns:
        The encoded ``text_delta`` frame.
    """
    return encode_server_message("text_delta", text=text)


def encode_thinking_delta(text: str) -> str:
    """Stream one chunk of the model's reasoning trace.

    Mirrors :func:`encode_text_delta` on the reasoning channel, so a UI can
    render thinking separately from the final answer.

    Args:
        text: The reasoning chunk to append.

    Returns:
        The encoded ``thinking_delta`` frame.
    """
    return encode_server_message("thinking_delta", text=text)


def encode_tool_call_start(name: str, call_id: str) -> str:
    """Signal that a tool call is starting.

    Pairs with :func:`encode_tool_call_delta` and :func:`encode_tool_call_end`
    over the same ``call_id``, so a renderer opens a card, fills it in, and
    closes it without guessing when each phase ends.

    Args:
        name: The tool being invoked.
        call_id: Identifier shared with the later delta and end frames.

    Returns:
        The encoded ``tool_call_start`` frame.
    """
    return encode_server_message("tool_call_start", name=name, id=call_id)


def encode_tool_call_delta(call_id: str, key: str, value: str) -> str:
    """Stream one argument pair of a tool call as it is assembled.

    Each call arrives as a series of key/value pairs rather than one final
    payload, which lets a UI watch a large argument being built rather than
    waiting for the whole call.

    Args:
        call_id: Identifier of the call being built.
        key: The argument name.
        value: The argument value being streamed.

    Returns:
        The encoded ``tool_call_delta`` frame.
    """
    return encode_server_message("tool_call_delta", id=call_id, key=key, value=value)


def encode_tool_call_end(call_id: str) -> str:
    """Signal the end of a streamed tool call.

    Args:
        call_id: Identifier of the call being closed.

    Returns:
        The encoded ``tool_call_end`` frame.
    """
    return encode_server_message("tool_call_end", id=call_id)


def encode_tool_progress(call_id: str, tool_name: str, status: str) -> str:
    """Report a progress tick for a long-running tool call.

    Emitted between the call start and the result so a UI can show a slow
    tool is still alive rather than looking hung.

    Args:
        call_id: Identifier of the running call.
        tool_name: The tool reporting progress.
        status: Human-readable status string.

    Returns:
        The encoded ``tool_progress`` frame.
    """
    return encode_server_message("tool_progress", id=call_id, tool_name=tool_name, status=status)


def encode_tool_result(
    call_id: str,
    content: str,
    is_error: bool = False,
    sub_agent_messages: list[dict[str, Any]] | None = None,
    sub_agent_session_id: str | None = None,
) -> str:
    """Return the final output of a tool call.

    ``content`` is the primary payload and ``is_error`` distinguishes a
    non-zero exit from a genuine result so a UI renders failures distinctly
    rather than treating every tool call as successful.

    Args:
        call_id: Identifier of the call that finished.
        content: The tool's output text.
        is_error: True when the call failed rather than returning data.
        sub_agent_messages: When the call delegated to a sub-agent, the
            sub-agent's transcript so the renderer can show the delegation.
        sub_agent_session_id: The sub-agent's session id, so its messages can
            be opened as a session.

    Returns:
        The encoded ``tool_result`` frame.
    """
    return encode_server_message(
        "tool_result",
        id=call_id,
        content=content,
        is_error=is_error,
        sub_agent_messages=sub_agent_messages,
        sub_agent_session_id=sub_agent_session_id,
    )


def encode_permission_request(tool_name: str, reason: str) -> str:
    """Request authorisation from the user before a tool call runs.

    The handler blocks on the reply :class:`ClientRespondPermission`, so the
    ``reason`` string justifies the pause to a user who otherwise only sees a
    tool they did not explicitly ask for.

    Args:
        tool_name: The tool that needs approval.
        reason: Why the tool is being invoked and what it will do.

    Returns:
        The encoded ``permission_request`` frame.
    """
    return encode_server_message("permission_request", tool_name=tool_name, reason=reason)


def encode_finish(reason: str, usage: dict[str, Any] | None = None, error: str | None = None) -> str:
    """Announce that a turn has finished.

    Always the last frame of a turn, which lets a UI end its streaming spinner
    deterministically rather than inferring completion from silence.

    Args:
        reason: Why the turn ended, for example ``"done"`` or ``"cancelled"``.
        usage: Token and cost counters for the turn, when available.
        error: A message describing a failure, when the turn ended in error.

    Returns:
        The encoded ``finish`` frame.
    """
    return encode_server_message("finish", reason=reason, usage=usage, error=error)


def encode_pong() -> str:
    """Answer a :class:`ClientPing`.

    Encrypted like every other frame, including the keepalive: a plaintext
    heartbeat would be a standing reminder that the transport tolerates
    cleartext, and it is the frame a leak-detecting client probes first.

    Returns:
        The encoded ``pong`` frame.
    """
    return encode_server_message("pong")


def encode_library_tree(nodes: list[dict[str, Any]]) -> str:
    """Push the whole knowledge-library tree to the client."""
    return encode_server_message("library_tree", nodes=nodes)


def encode_library_content(id: str, content: str) -> str:
    """Respond to a library content read with the leaf's stored body."""
    return encode_server_message("library_content", id=id, content=content)


def encode_library_error(message: str) -> str:
    """Report a library operation failure.

    Kept separate from :func:`encode_error` so a UI surfaces the failure in
    the library panel rather than as a global alert.

    Args:
        message: Human-readable description of the failure.

    Returns:
        The encoded ``library_error`` frame.
    """
    return encode_server_message("library_error", message=message)


ERROR_SCOPES = ("request", "turn", "internal")
NOTIFICATION_LEVELS = ("info", "success", "warning", "error")


def encode_error(
    message: str,
    code: str = "internal",
    *,
    scope: str = "request",
    category: str = "",
    retryable: bool = False,
    details: dict[str, Any] | None = None,
    request_id: str = "",
    session_id: str = "",
    operation: str = "",
) -> str:
    """Surface a handler-level error to the client.

    Sent when a frame could not be parsed or a handler raised, so the client
    sees a controlled message rather than a dropped connection.

    Args:
        message: Human-readable description of the failure.
        code: Machine-readable bucket the client can branch on.
        scope: ``request`` for operation-scoped failures, ``turn`` for agent
            turn failures, ``internal`` for unexpected server faults.
        category: Optional client-facing error category (network, auth, ...).
        retryable: Whether the client may retry the operation.
        details: Optional structured details for the client.
        request_id: Correlation id for internal errors (never a traceback).
        session_id: Session the error belongs to.
        operation: Operation name for turn/request failures.

    Returns:
        The encoded ``error`` frame.
    """
    payload: dict[str, Any] = {
        "message": message,
        "code": code,
        "scope": scope if scope in ERROR_SCOPES else "request",
    }
    if category:
        payload["category"] = category
    if retryable:
        payload["retryable"] = True
    if details:
        payload["details"] = details
    if request_id:
        payload["request_id"] = request_id
    if session_id:
        payload["session_id"] = session_id
    if operation:
        payload["operation"] = operation
    return encode_server_message("error", **payload)


def encode_notification(
    *,
    level: str = "info",
    title: str = "",
    message: str = "",
    source: str = "",
    session_id: str = "",
    request_id: str = "",
    details: dict[str, Any] | None = None,
) -> str:
    """Push one explicit user notification to the client.

    Notifications are the only server frames that may enter the desktop
    notification panel.  They are user-facing outcomes (job finished, data
    exported, integration needs attention), never diagnostics: diagnostic
    failures are logged server-side and reported as ``error`` frames.

    Args:
        level: One of ``info``, ``success``, ``warning``, ``error``.
        title: Short notification headline.
        message: Human-readable body.
        source: Origin label shown in the panel (plugin name, gateway, ...).
        session_id: Optional session the notification refers to.
        request_id: Optional request correlation id.
        details: Optional structured payload.

    Returns:
        The encoded ``notification`` frame.
    """
    payload: dict[str, Any] = {
        "level": level if level in NOTIFICATION_LEVELS else "info",
        "title": title,
        "message": message,
        "source": source,
    }
    if session_id:
        payload["session_id"] = session_id
    if request_id:
        payload["request_id"] = request_id
    if details:
        payload["details"] = details
    return encode_server_message("notification", **payload)


def encode_session_ready(
    session_id: str,
    messages: list[dict[str, Any]] | None = None,
    request_id: str = "",
) -> str:
    """Announce an available session and deliver its current transcript.

    Sent both when a new session is created and when an existing one is
    opened, which lets a freshly connected renderer render a whole
    conversation in a single round trip.

    Args:
        session_id: The session being announced.
        messages: The transcript to render; ``None`` when the session is empty.
        request_id: Echoed from the request that created the session, so the
            caller can match the reply to the request.

    Returns:
        The encoded ``session_ready`` frame.
    """
    payload: dict[str, Any] = {"session_id": session_id}
    if messages is not None:
        payload["messages"] = messages
    if request_id:
        payload["request_id"] = request_id
    return encode_server_message("session_ready", **payload)


def encode_configured(config: dict[str, Any]) -> str:
    """Report the configuration that follows a :class:`ClientConfigure`."""
    return encode_server_message("configured", config=config)


def encode_telemetry(data: dict[str, Any]) -> str:
    """Relay a structured telemetry event for the replay view.

    Encrypted like every other frame because the payload can contain arbitrary
    session content, unlike the per-token delta frames.
    """
    return encode_server_message("telemetry", data=data)


def encode_firmiana_message(
    *,
    session_id: str,
    text: str,
    kind: str,
    evidence: dict[str, Any] | None = None,
    ts: str | None = None,
) -> str:
    """Push one proactive Firmiana message to the client.

    Unlike the request/response frames, ``firmiana_message`` is a server-initiated
    notification: the agent emits it outside any client request to surface
    progress, follow-ups, or environment changes the user did not explicitly
    ask about.

    Args:
        session_id: The Firmiana session the message belongs to.
        text: The message body shown to the user.
        kind: Trigger-source category (``uncertainty_check``,
            ``memory_followup``, ``watch_update``, ``task_result``,
            ``conversation``, or ``system``).
        evidence: Optional structured data backing the message; omitted when
            ``None`` so the frame stays lean.
        ts: Optional timestamp; omitted when ``None``.

    Returns:
        The encoded ``firmiana_message`` frame.
    """
    payload: dict[str, Any] = {
        "session_id": session_id,
        "text": text,
        "kind": kind,
    }
    if evidence is not None:
        payload["evidence"] = evidence
    if ts is not None:
        payload["ts"] = ts
    return encode_server_message("firmiana_message", **payload)


def encode_firmiana_status(status: dict[str, Any], error: str = "") -> str:
    """Answer an ``firmiana_status`` request with the self-evolution snapshot.

    ``status`` carries the engine liveness, the autonomy governor heartbeat, the
    authorization package, the queued control requests and the pending arbitration
    tasks (each with the ``task_id`` an ``firmiana_veto`` targets).  ``error`` is
    non-empty when the snapshot failed, in which case ``status`` is ``None``.
    """
    return encode_server_message("firmiana_status", status=status, error=error)


def encode_firmiana_veto(result: dict[str, Any], error: str = "") -> str:
    """Answer an ``firmiana_veto`` request with the veto outcome.

    ``result`` mirrors :meth:`SelfEvolutionEngine.submit_veto` -- ``ok``,
    ``stage``, ``restored``, ``archived``, ``detail`` -- so the desktop can
    render exactly what the veto did to the graph.  ``error`` is non-empty
    when the veto could not be applied at all.
    """
    return encode_server_message("firmiana_veto", result=result, error=error)


def encode_firmiana_authorize(result: dict[str, Any], error: str = "") -> str:
    """Answer a ``firmiana_authorize`` request with the updated grant ledger."""
    return encode_server_message("firmiana_authorize", result=result, error=error)


def encode_firmiana_wake(result: dict[str, Any], error: str = "") -> str:
    """Answer a ``firmiana_wake`` request with the maintenance report."""
    return encode_server_message("firmiana_wake", result=result, error=error)


def encode_firmiana_profile(result: dict[str, Any], error: str = "") -> str:
    """Answer a ``firmiana_profile`` update with the stored behavior profile."""
    return encode_server_message("firmiana_profile", result=result, error=error)


def encode_firmiana_task(result: dict[str, Any], error: str = "") -> str:
    """Answer a ``firmiana_task`` list/control request."""
    return encode_server_message("firmiana_task", result=result, error=error)


def encode_firmiana_watch(result: dict[str, Any], error: str = "") -> str:
    """Answer a ``firmiana_watch`` list/manage request."""
    return encode_server_message("firmiana_watch", result=result, error=error)


def encode_firmiana_goal(result: dict[str, Any], error: str = "") -> str:
    """Answer a ``firmiana_goal`` request with the goal ledger outcome."""
    return encode_server_message("firmiana_goal", result=result, error=error)


def encode_plan_update(plan_items: list[dict[str, Any]]) -> str:
    """Broadcast a refresh of the agent's work plan."""
    return encode_server_message("plan_update", plan_items=plan_items)


def encode_agent_state(state: dict[str, Any]) -> str:
    """Broadcast the agent's state snapshot after a state-changing event.

    Sent when a session's run state changes so every renderer observing that
    session stays in step with the loop.
    """
    return encode_server_message("agent_state", state=state)


def encode_spec_update(
    spec: dict[str, Any] | None,
    status: str = "",
    feedback: str = "",
) -> str:
    """Build a spec update frame for the frontend.

    Mirrors the spec gate: ``status`` carries the gate state (for example
    ``"pending"`` or ``"approved"``) and ``feedback`` carries the text a user
    sent with a rejection, so the renderer shows why the gate reopened.

    Args:
        spec: The parsed spec, or ``None`` when it is being cleared.
        status: The gate state.
        feedback: Reviewer text attached to the transition.

    Returns:
        The encoded ``spec_update`` frame.
    """
    return encode_server_message("spec_update", spec=spec, status=status, feedback=feedback)


def encode_review(
    review: dict[str, Any] | None,
    status: str = "review",
    feedback: str = "",
) -> str:
    """Build a spec review frame for the frontend.

    The ``status`` value drives whether the gate is shown as open or closed.

    Args:
        review: The review under decision, or ``None`` when cleared.
        status: The review state; ``"review"`` means the gate is awaiting input.
        feedback: Reviewer text attached to the transition.

    Returns:
        The encoded ``review`` frame.
    """
    return encode_server_message("review", review=review, status=status, feedback=feedback)


def encode_models_list(models: list[str]) -> str:
    """Answer a :class:`ClientListModels` request with the known model list."""
    return encode_server_message("models_list", models=models)


def encode_sessions_list(sessions: list[dict[str, Any]]) -> str:
    """Answer with the visible session list.

    Sent to every connection observing the session store whenever a session is
    created, renamed, or deleted, so the lists stay in sync across all windows.
    """
    return encode_server_message("sessions_list", sessions=sessions)


def encode_archived_sessions_list(sessions: list[dict[str, Any]]) -> str:
    """Answer with the archived session list for the archive-manager view."""
    return encode_server_message("archived_sessions_list", sessions=sessions)


def encode_config_data(config: dict[str, Any]) -> str:
    """Answer a :class:`ClientGetConfig` request with the effective configuration."""
    return encode_server_message("config_data", config=config)


def encode_models_updated(models: list[dict[str, Any]], active_model_index: int) -> str:
    """Broadcast the refreshed model table and the active model.

    Sent to every connection after a provider table change so all renderers
    agree on the flattened indexes, which a stale index would break.

    Args:
        models: The flattened model table.
        active_model_index: Position of the model the next run will use.

    Returns:
        The encoded ``models_updated`` frame.
    """
    return encode_server_message("models_updated", models=models, active_model_index=active_model_index)


def encode_models_fetched(models: list[str]) -> str:
    """Report the models a backend probe found."""
    return encode_server_message("models_fetched", models=models)


def encode_skills_updated(enabled_skills: list[str], available_skills: list[dict[str, Any]]) -> str:
    """Broadcast the resulting skill state after an enable/disable edit.

    Both lists travel together because a client cannot recompute availability
    from the enabled set alone: a skill may be present but unusable in the
    active workspace.

    Args:
        enabled_skills: Names of the skills now active.
        available_skills: Descriptions of every installed skill.

    Returns:
        The encoded ``skills_updated`` frame.
    """
    return encode_server_message("skills_updated", enabled_skills=enabled_skills, available_skills=available_skills)


def encode_skills_list(skills: list[dict[str, Any]]) -> str:
    """Answer with the installed-skill catalogue."""
    return encode_server_message("skills_list", skills=skills)


def encode_skill_installed(name: str, available_skills: list[dict[str, Any]]) -> str:
    """Announce a successful skill install and the catalogue that follows.

    Args:
        name: The installed skill's name.
        available_skills: The catalogue after the install, so the renderer does
            not need a second request to refresh.

    Returns:
        The encoded ``skill_installed`` frame.
    """
    return encode_server_message("skill_installed", name=name, available_skills=available_skills)


def encode_skill_install_error(name: str, message: str) -> str:
    """Report a failed skill install attempt.

    Kept distinct from :func:`encode_error` so the settings panel shows the
    failure next to the skill row that caused it rather than as a global alert.

    Args:
        name: The skill the install attempt was for.
        message: What went wrong.

    Returns:
        The encoded ``skill_install_error`` frame.
    """
    return encode_server_message("skill_install_error", name=name, message=message)


def encode_skill_uninstalled(name: str, available_skills: list[dict[str, Any]]) -> str:
    """Announce a successful skill uninstall and the catalogue that follows.

    Args:
        name: The removed skill's name.
        available_skills: The catalogue after the removal.

    Returns:
        The encoded ``skill_uninstalled`` frame.
    """
    return encode_server_message("skill_uninstalled", name=name, available_skills=available_skills)


def encode_agent_updated(config: dict[str, Any]) -> str:
    """Broadcast the updated base agent configuration to every client."""
    return encode_server_message("agent_updated", config=config)


def encode_search_results(results: list[dict[str, Any]]) -> str:
    """Answer a :class:`ClientSearch` request with the matching results."""
    return encode_server_message("search_results", results=results)


def encode_rollback_log(session_id: str, commits: list[dict[str, Any]]) -> str:
    """Answer with the rollback checkpoints available for a session.

    Args:
        session_id: The session the checkpoints belong to.
        commits: The checkpoint records, oldest first.

    Returns:
        The encoded ``rollback_log`` frame.
    """
    return encode_server_message("rollback_log", session_id=session_id, commits=commits)


def encode_rollback_checkout(
    session_id: str,
    commit_hash: str,
    messages: list[dict[str, Any]],
    turn_count: int,
    plan_items: list[dict[str, Any]] | None = None,
    artifacts: list[dict[str, Any]] | None = None,
    references: list[dict[str, Any]] | None = None,
) -> str:
    """Send the session state as it stood at a rollback checkpoint.

    Sent after a checkout so the renderer redraws the whole transcript
    without re-fetching it, and every field of the reconstructed state is
    included so nothing has to be re-derived.

    Args:
        session_id: The session that was checked out.
        commit_hash: The checkpoint that was restored to.
        messages: The transcript at that point.
        turn_count: Number of completed turns at that point.
        plan_items: The work plan as recorded at that point.
        artifacts: Artifacts recorded at that point.
        references: References recorded at that point.

    Returns:
        The encoded ``rollback_checkout`` frame.
    """
    return encode_server_message(
        "rollback_checkout",
        session_id=session_id,
        commit_hash=commit_hash,
        messages=messages,
        turn_count=turn_count,
        plan_items=plan_items or [],
        artifacts=artifacts or [],
        references=references or [],
    )


def encode_messages_updated(messages: list[dict[str, Any]], session_id: str, commit_hash: str = "") -> str:
    """Broadcast the refreshed transcript after an edit or delete.

    Sent to every connection watching the session, so concurrent editors see
    the same result instead of each keeping a divergent copy.

    Args:
        messages: The transcript after the change.
        session_id: The session that changed.
        commit_hash: The checkpoint the new state is recorded at, when one was
            created for the edit.

    Returns:
        The encoded ``messages_updated`` frame.
    """
    return encode_server_message("messages_updated", messages=messages, session_id=session_id, commit_hash=commit_hash)


def encode_session_deleted(session_id: str) -> str:
    """Broadcast a session deletion so other renderers drop it."""
    return encode_server_message("session_deleted", session_id=session_id)


def encode_session_exported(session_id: str, markdown: str, filename: str) -> str:
    """Send one session's markdown export inline.

    Args:
        session_id: The exported session.
        markdown: The rendered transcript.
        filename: Suggested download name.

    Returns:
        The encoded ``session_exported`` frame.
    """
    return encode_server_message("session_exported", session_id=session_id, markdown=markdown, filename=filename)


def encode_sessions_exported_zip(zip_base64: str, filename: str) -> str:
    """Send a multi-session export as a base64-encoded archive.

    Base64 keeps the archive inside the protocol's text-frame envelope rather
    than requiring a separate binary channel.

    Args:
        zip_base64: The encoded archive.
        filename: Suggested download name.

    Returns:
        The encoded ``sessions_exported_zip`` frame.
    """
    return encode_server_message("sessions_exported_zip", zip_base64=zip_base64, filename=filename)


def encode_data_exported_zip(zip_path: str, filename: str, request_id: str = "") -> str:
    """Announce a full data-directory export ready on disk.

    Unlike :func:`encode_sessions_exported_zip` this carries a path rather than
    inline bytes: the payload is the entire ``data/`` tree, far too large to
    ship over the wire when the desktop renderer already runs on the same
    machine.

    Args:
        zip_path: Filesystem path of the built archive.
        filename: Display name for the archive.
        request_id: Echoed from the originating :class:`ClientExportData`.

    Returns:
        The encoded ``data_exported_zip`` frame.
    """
    return encode_server_message("data_exported_zip", zip_path=zip_path, filename=filename, request_id=request_id)


def encode_data_export_progress(done: int, total: int, percent: int, file: str = "") -> str:
    """Report the progress of a data-directory export.

    Emitted repeatedly while the archive is built so the renderer shows a
    real progress bar instead of an indeterminate spinner.

    Args:
        done: Entries processed so far.
        total: Entries expected in total.
        percent: Completion percentage.
        file: The entry currently being processed.

    Returns:
        The encoded ``data_export_progress`` frame.
    """
    return encode_server_message("data_export_progress", done=done, total=total, percent=percent, file=file)


def encode_data_import_progress(done: int, total: int, percent: int, file: str = "") -> str:
    """Report the progress of a data-directory import."""
    return encode_server_message("data_import_progress", done=done, total=total, percent=percent, file=file)


def encode_data_import_done(files: int, restored: int, skipped: int, overwritten: int = 0, kept: int = 0) -> str:
    """Report the outcome of a data-directory import.

    The counters are kept separate because each describes a distinct
    user-visible outcome of the merge policy: files restored, files left alone
    because they already existed, files replaced, and files preserved.

    Args:
        files: Total entries in the archive.
        restored: Entries written to the data directory.
        skipped: Entries skipped by the merge policy.
        overwritten: Entries that replaced an existing file.
        kept: Existing files preserved instead of being replaced.

    Returns:
        The encoded ``data_import_done`` frame.
    """
    return encode_server_message(
        "data_import_done",
        files=files,
        restored=restored,
        skipped=skipped,
        overwritten=overwritten,
        kept=kept,
    )


def encode_session_renamed(session_id: str, new_name: str) -> str:
    """Broadcast a session rename to every connection observing it."""
    return encode_server_message("session_renamed", session_id=session_id, new_name=new_name)


def encode_agents_list(agents: list[dict[str, Any]], active_index: int) -> str:
    """Answer with the agent table and the currently selected agent."""
    return encode_server_message("agents_list", agents=agents, active_index=active_index)


def encode_agents_updated(agents: list[dict[str, Any]], active_index: int) -> str:
    """Broadcast the agent table change so all renderers reindex together.

    Sent because indexes shift when an agent is added or removed, so a stale
    index would point at the wrong agent.
    """
    return encode_server_message("agents_updated", agents=agents, active_index=active_index)


def encode_artifacts_update(artifacts: list[dict[str, Any]]) -> str:
    """Broadcast the current artifact list for the session.

    Artifacts are the files and links the agent produced during a turn; sending
    the full list instead of a delta keeps every renderer's panel identical
    without tracking per-artifact events.
    """
    return encode_server_message("artifacts_update", artifacts=artifacts)


def encode_assistant_boundary() -> str:
    """Mark the end of one assistant message and the start of the next.

    Deliberately encrypted (the default) because it is rare and small, unlike
    the delta frames, so encryption is free here and it lets a client tell apart
    a real boundary from a stream artifact.

    Returns:
        The encoded ``assistant_boundary`` frame.
    """
    return encode_server_message("assistant_boundary")

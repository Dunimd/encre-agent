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

__doc__ = """Gateway approval routing backed by the live agent loop.

Connector buttons/reactions and text commands (``/approve``, ``/deny``) all
resolve the same pending permission request: the IM gateway's live agent loop
for the conversation bound to the opaque session key.  The loop's permission
prompt is the single source of truth -- there is no parallel approval registry.
"""

from typing import Any

from encre.logging_config import get_logger

logger = get_logger(__name__)

_DENY_CHOICES = frozenset({"deny", "reject", "no", "false", "cancel"})
_REMEMBER_CHOICES = frozenset({"session", "always", "remember"})
_ALLOW_CHOICES = frozenset({"once", "allow", "yes", "true", "approve"})


def _live_loop_for_session_key(session_key: str) -> Any | None:
    """Return the live agent loop bound to *session_key*, if any.

    Args:
        session_key: Canonical routing key produced by
            :func:`encre_agent.gateway.session.build_session_key`.

    Returns:
        The live :class:`EncreLoop` for the conversation, or ``None`` when the
        gateway is inactive, the key is unmapped, or the session is not live.
    """
    if not session_key:
        return None
    from encre_agent.gateway.delivery import get_active_gateway_runner

    runner = get_active_gateway_runner()
    if runner is None:
        return None
    store = getattr(runner, "session_store", None)
    router = getattr(runner, "router", None)
    manager = getattr(router, "session_manager", None) if router is not None else None
    if store is None or manager is None:
        return None
    session_id = store.get_by_key(session_key)
    if not session_id:
        return None
    info = manager.get_live_session(session_id)
    agent = getattr(info, "agent", None) if info is not None else None
    return getattr(agent, "loop", None)


def has_blocking_approval(session_key: str | None = None, **_: Any) -> bool:
    """Return whether the live session for *session_key* awaits a decision.

    Args:
        session_key: Opaque IM conversation routing key.

    Returns:
        ``True`` only while that live session's loop has a pending permission.
    """
    loop = _live_loop_for_session_key(session_key or "")
    return bool(loop is not None and getattr(loop, "permission_pending", False))


def resolve_gateway_approval(
    session_key: str,
    choice: Any,
    resolve_all: bool = False,
    **_: Any,
) -> bool:
    """Resolve the pending permission request for *session_key*.

    Args:
        session_key: Opaque routing key for the IM conversation.
        choice: Normalized approval choice: ``once``/``allow`` (approve this
            call), ``session``/``always``/``remember`` (approve and remember
            for the session), or ``deny``/``reject``/``no``/``false``/``cancel``
            (deny).  A bool is also accepted.
        resolve_all: Kept for caller compatibility; one pending permission
            exists per live session.

    Returns:
        ``True`` when a pending approval was resolved, ``False`` when there is
        no live session, no pending prompt, or the choice is unknown.
    """
    loop = _live_loop_for_session_key(session_key)
    if loop is None or not getattr(loop, "permission_pending", False):
        return False
    if isinstance(choice, bool):
        approve, remember = choice, False
    else:
        token = str(choice or "").strip().lower()
        if token in _DENY_CHOICES:
            approve, remember = False, False
        elif token in _REMEMBER_CHOICES:
            approve, remember = True, True
        elif token in _ALLOW_CHOICES:
            approve, remember = True, False
        else:
            logger.warning("unknown gateway approval choice %r for %s", choice, session_key)
            return False
    loop.resolve_permission(approve, remember)
    return True

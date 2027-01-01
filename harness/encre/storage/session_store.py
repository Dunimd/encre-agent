# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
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

from __future__ import annotations

__doc__ = """Session-scoped logical storage paths with host-provided roots.

The harness owns the default layout (``sessions/<session_id>/...``) but a
host may carve a dedicated namespace for specific sessions (for example a
product's resident personal-agent thread and its self-run records).  Two
generic host hooks provide the routing:

``session.storage_root``
    ``(session_id: str) -> str`` -- logical root namespace for *session_id*.
    An empty result means the default ``sessions`` namespace.
``session.storage_roots``
    ``() -> list[str]`` -- additional logical namespaces that hold session
    trees, used by enumerators and orphan sweeps.

Every helper here degrades to the plain ``sessions`` layout when no host hook
is registered, so harness-only runs and existing installations stay byte-for-
byte on the default paths.
"""

from encre.storage.keys import storage_key

__all__ = [
    "DEFAULT_SESSION_ROOT",
    "iter_session_store_roots",
    "session_storage_key",
    "session_storage_root",
]

#: Logical namespace holding session directories when the host routes nothing.
DEFAULT_SESSION_ROOT = "sessions"


def session_storage_root(session_id: str) -> str:
    """Return the logical root namespace for *session_id*'s session tree.

    Args:
        session_id: Client-visible session id.

    Returns:
        A validated logical root key (``"sessions"`` by default).
    """
    sid = str(session_id or "")
    if not sid:
        return DEFAULT_SESSION_ROOT
    from encre.contracts.host_hooks import call_host_hook

    raw = call_host_hook("session.storage_root", sid, default="")
    text = str(raw or "").strip()
    if not text:
        return DEFAULT_SESSION_ROOT
    try:
        clean = storage_key(text)
    except ValueError:
        return DEFAULT_SESSION_ROOT
    return clean or DEFAULT_SESSION_ROOT


def session_storage_key(session_id: str, *parts: str) -> str:
    """Build a logical key inside *session_id*'s host-routed session tree.

    Args:
        session_id: Session whose storage tree owns the key.
        *parts: Path components below ``<root>/<session_id>/``.

    Returns:
        A logical store key accepted by ``StorePort``.
    """
    return storage_key(session_storage_root(session_id), str(session_id or ""), *parts)


def iter_session_store_roots() -> list[str]:
    """Return every logical root namespace that may contain session trees.

    The default ``sessions`` root is always first; host-declared extra roots
    are appended in declaration order with duplicates removed.

    Returns:
        De-duplicated list of logical root namespaces.
    """
    roots = [DEFAULT_SESSION_ROOT]
    from encre.contracts.host_hooks import call_host_hook

    extra = call_host_hook("session.storage_roots", default=None)
    if isinstance(extra, (list, tuple, set)):
        for raw in extra:
            try:
                clean = storage_key(str(raw or ""))
            except ValueError:
                continue
            if clean and clean not in roots:
                roots.append(clean)
    return roots

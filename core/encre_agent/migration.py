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

__doc__ = """Full data-dir export/import for moving an Encre install between machines.

The product data directory is bundled into a *plaintext* zip (everything
except ``logs``, ``encre.log`` and ``encre.pid``).  Every file that was
AES-256-GCM encrypted with the *source* machine's key is decrypted first, so
the resulting archive contains only readable plaintext.  A ``manifest.json``
inside the archive records which files were encrypted and in which wire format
(``text`` = base64 string, ``raw`` = ``nonce||ct||tag`` bytes), so
:func:`import_all` can re-encrypt exactly the same set with the *target*
machine's own key (see ``encre.crypto.ensure_keyfile``).

Because AES-GCM verification relies on a 16-byte authentication tag, a
successful decrypt is cryptographically conclusive: the file was encrypted by
this machine's key.  A failed decrypt therefore means the file was plaintext
on disk and it is copied verbatim.
"""

import contextlib
import json
import re
import shutil
import time
import zipfile
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any

from encre_agent.paths import get_data_dir
from encre.capabilities.fs import (
    move,
    remove,
    remove_dir,
    remove_tree,
    write_bytes,
    write_text,
)
from encre_agent.crypto import decrypt, decrypt_bytes, decrypt_raw, encrypt_bytes, encrypt_raw, ensure_keyfile
from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = [
    "export_all",
    "import_all",
    "migrate_firmiana_sessions",
    "migrate_legacy_data_layout",
    "migrate_legacy_workspace_layout",
    "migrate_connector_layout",
    "migrate_session_id_renames",
]

# Progress callback type: invoked with ``(done, total, current)`` where
# ``current`` is the archive name of the file being processed.
Progress = Callable[[int, int, str], None]

_MANIFEST_NAME = "manifest.json"
_MANIFEST_VERSION = 1

# Hidden marker stored in the zip *archive comment* (not a file entry) so an
# archive can be authenticated as an Encre backup.  ``import_all`` rejects any
# zip whose comment does not start with this magic, guarding against importing
# arbitrary or corrupt files.
_ZIP_MAGIC = b"ENCRE-ZIP\x01"

# Logs are deliberately excluded from backups.  The keyfile directory is
# excluded as well: a plaintext backup must never carry key material -- not even
# the wrapped master key, because the archive travels between machines;
# import_all re-encrypts against the target machine's own key instead.
# ``config.yaml`` is excluded too: it holds plaintext credentials (API keys, IM
# tokens), so a backup archive must not contain it.
_EXCLUDED_DIRS = frozenset({"logs", "keys"})
_EXCLUDED_FILES = frozenset({"encre.log", "encre.pid", "config.yaml"})
# Backup archives produced earlier must not be re-bundled inside a newer one.
_BACKUP_PREFIX = "encre-backup-"

# Base64 alphabet -- used to cheaply pre-screen "text"-format ciphertext.
_BASE64_RE = re.compile(r"^[A-Za-z0-9+/=]+$")

# Legacy workspace naming.  The data tree used to keep workspaces under
# ``data/iwork`` and tag their sessions with ``channel = "iwork"``; both names
# are spelled ``workspace`` now.  This is the only place that knows the old
# spelling -- everything else reads the current one directly.
_LEGACY_WORKSPACE_DIR = "iwork"
_WORKSPACE_DIR = "workspaces"
_LEGACY_WORKSPACE_CHANNEL = "iwork"
_WORKSPACE_CHANNEL = "workspace"
_NAMING_MARKER = ".workspace-naming-v1"

# Legacy duplicate stores.  A root-level ``evolution/`` tree, a singular
# ``session/`` review tree and two loose JSON files used to sit beside the
# canonical stores (``memory/evolution/``, ``sessions/<id>/reviews/``,
# ``plugins/state/cache.json``, ``telemetry/cumulative.json``).
_LAYOUT_MARKER = ".data-layout-v3"

#: Archived leftovers that no code reads any more (pre-release session tree,
#: gateway router index, dead UI caches).  Everything moves under this hidden
#: directory instead of being deleted, so a user can still recover it.
_LEGACY_DIR_NAME = ".legacy"

#: Root-level files that belong to a dedicated subtree.  Cache/derived data,
#: user preferences and gateway state used to be written beside ``config.yaml``
#: at the data root; the migration below moves each one into the directory that
#: owns it.  ``mcp.json`` belongs to ``config/`` alongside the rest of the
#: config-plane group files.
_ROOT_FILE_MOVES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("ea_manifest_cache.json", ("cache",)),
    ("market_catalog.json", ("cache",)),
    ("market_index_checked.json", ("cache",)),
    ("integrity.json", ("cache",)),
    ("integrity_hash_cache.json", ("cache",)),
    ("keybinds.json", ("config",)),
    ("autostart.json", ("config",)),
    ("gateway_routing.db", ("gateway",)),
    ("gateway_pairing.json", ("gateway",)),
    ("channel_directory.json", ("gateway",)),
    ("runtime.json", ("gateway",)),
    ("automation_history.json", ("runtime",)),
    ("jobs.json", ("runtime",)),
    ("firmiana_runs.json", ("runtime",)),
    ("ui-theme.txt", ("config",)),
    ("ui-locale.txt", ("config",)),
    ("ui-skin.txt", ("config",)),
    ("ui-interface-size.txt", ("config",)),
    ("acl-repair.json", ("config",)),
    ("notifications.enc", ("config",)),
    ("mcp.json", ("config",)),
    ("gpu-state.json", ("cache",)),
)

# Connector-era layout.  Identity, global rules, plugin state, event ledgers,
# audit records and the sandbox scratch tree used to sit in top-level
# directories; they now live in the subtree of the component that owns them.
# Every IM connector also persists under ``gateway/connectors/<name>/`` instead
# of scattering credential files at the data root.
_LAYOUT_V4_MARKER = ".data-layout-v4"

# Top-level domain directories and the owning subtree each one folds into.
_DOMAIN_DIR_MOVES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("soul", ("memory", "soul")),
    ("rules", ("config", "rules")),
    ("plugin_state", ("plugins", "state")),
    ("events", ("telemetry", "events")),
    ("audit", ("telemetry", "audit")),
    ("sandbox", ("cache", "sandbox")),
    ("weixin", ("gateway", "connectors", "weixin")),
)

# Root-level connector credential/state files and the connector subtree that
# owns each one.
_CONNECTOR_FILE_MOVES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("slack_tokens.json", ("gateway", "connectors", "slack")),
    ("slack-manifest.json", ("gateway", "connectors", "slack")),
    ("auth.json", ("gateway", "connectors", "photon")),
    ("google_chat_bot_id.json", ("gateway", "connectors", "google_chat")),
    ("google_chat_user_token.json", ("gateway", "connectors", "google_chat")),
    ("google_chat_user_client_secret.json", ("gateway", "connectors", "google_chat")),
    ("google_chat_user_oauth_pending.json", ("gateway", "connectors", "google_chat")),
    ("discord_command_sync_state.json", ("gateway", "connectors", "discord")),
    ("discord_nonconversational_messages.json", ("gateway", "connectors", "discord")),
    ("discord_message_recovery.db", ("gateway", "connectors", "discord")),
    ("webhook_subscriptions.json", ("gateway", "connectors", "webhook")),
)

# Root-level connector directories and the connector subtree that owns each.
_CONNECTOR_DIR_MOVES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("google_chat_user_tokens", ("gateway", "connectors", "google_chat")),
    ("google_chat_user_oauth_pending", ("gateway", "connectors", "google_chat")),
)


def migrate_legacy_data_layout(data_dir: Path | None = None) -> bool:
    """Fold the legacy duplicate stores into their canonical directories.

    Four stores used to be written outside the directory that owns them:

    1. ``data/evolution/``      -> ``data/memory/evolution/``
    2. ``data/session/<id>/``   -> ``data/sessions/<id>/reviews/``
    3. ``data/plugin_states.json``         -> ``data/plugins/state/cache.json``
    4. ``data/telemetry_cumulative.json``  -> ``data/telemetry/cumulative.json``
    5. every root-level cache, preference and gateway-state file -> the
       ``cache/``, ``config/``, ``gateway/`` or ``runtime/`` subtree that owns
       it (see :data:`_ROOT_FILE_MOVES`)
    6. ``data/audit/`` -> ``data/audit/plugins/`` and
       ``data/delivery_audit/`` -> ``data/audit/delivery/``
    7. dead pre-release leftovers (``data/sessions/``,
       ``dsp_cache.bin``, ``memory_index.json``, ``yimd.log``) are archived under
       ``.legacy/`` after their live sessions are merged into ``sessions/``

    Args:
        data_dir: Data root to migrate; defaults to :func:`encre_agent.paths.get_data_dir`.

    Returns:
        ``True`` when this call ran the migration, ``False`` when the marker
        file shows it already ran.

    Note:
        Merging never overwrites: an entry already present in the canonical
        location wins and the legacy copy is left behind untouched until the
        marker is written, so a crash mid-way is safe to retry.
    """
    root = Path(data_dir) if data_dir is not None else Path(get_data_dir())
    marker = root / _LAYOUT_MARKER
    if marker.exists():
        return False

    _merge_dir(root / "evolution", root / "memory" / "evolution")
    _fold_review_tree(root / "session", root / "sessions")
    _move_path(root / "plugin_states.json", root / "plugins" / "state" / "cache.json")
    _move_path(root / "telemetry_cumulative.json", root / "telemetry" / "cumulative.json")
    _fold_root_files(root)
    _fold_audit_tree(root)
    _fold_legacy_dirs(root)

    try:
        write_text(marker, "1", encoding="utf-8")
    except OSError:
        logger.debug("exception suppressed", exc_info=True)
    return True


def _merge_dir(source: Path, target: Path) -> None:
    """Move every entry of *source* into *target* without deleting conflicts.

    A name that already exists in *target* is a conflict: the legacy copy is
    left in place instead of being overwritten *or* deleted.  The caller then
    archives the leftover tree under ``.legacy/``, so the data stays
    recoverable.  An earlier version removed *source* unconditionally, which
    destroyed every conflicting file (for example the legacy
    ``evolution/state.json`` when the target already had one).
    """
    if not source.is_dir():
        return
    target.mkdir(parents=True, exist_ok=True)
    for entry in sorted(source.iterdir()):
        destination = target / entry.name
        if destination.exists():
            continue
        move(str(entry), str(destination))
    try:
        remove_dir(source)
    except OSError:
        logger.warning("kept %s: conflicting entries preserved", source.name)


def _fold_review_tree(source: Path, sessions_root: Path) -> None:
    """Move ``session/<id>/<mode>/`` artifacts under ``sessions/<id>/reviews/``."""
    if not source.is_dir():
        return
    for sid_dir in sorted(source.iterdir()):
        if not sid_dir.is_dir():
            continue
        _merge_dir(sid_dir, sessions_root / sid_dir.name / "reviews")
    try:
        remove_dir(source)
    except OSError:
        logger.warning("kept %s: conflicting entries preserved", source.name)


def _fold_root_files(root: Path) -> None:
    """Move every root-level loose file into the subtree that owns it."""
    for name, parts in _ROOT_FILE_MOVES:
        _move_path(root / name, root.joinpath(*parts) / name)


def _fold_audit_tree(root: Path) -> None:
    """Gather both audit domains under one ``audit/`` tree."""
    audit_root = root / "audit"
    _merge_dir(root / "delivery_audit", audit_root / "delivery")
    if not audit_root.is_dir():
        return
    plugins_audit = audit_root / "plugins"
    for entry in sorted(audit_root.iterdir()):
        if entry.name in ("plugins", "delivery"):
            continue
        plugins_audit.mkdir(parents=True, exist_ok=True)
        destination = plugins_audit / entry.name
        if destination.exists():
            continue
        try:
            move(str(entry), str(destination))
        except OSError:
            logger.debug("exception suppressed", exc_info=True)


def _fold_legacy_dirs(root: Path) -> None:
    """Merge the live part of the old session tree, archive the rest."""
    archive = root / _LEGACY_DIR_NAME
    _merge_dir(root / "data" / "sessions", root / "sessions")
    _move_path(root / "data", archive / "data")
    for name in ("dsp_cache.bin", "memory_index.json", "yimd.log"):
        _move_path(root / name, archive / name)


def _move_path(source: Path, target: Path) -> None:
    """Archive a leftover file or directory when the target is free."""
    if not source.exists() or target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        move(str(source), str(target))
    except OSError:
        logger.debug("exception suppressed", exc_info=True)


def migrate_connector_layout(data_dir: Path | None = None) -> bool:
    """Fold connector-era data into per-component subtrees (layout v4).

    Seven domains used to sit in top-level directories beside ``config.yaml``:

    1. ``data/soul/``          -> ``data/memory/soul/``
    2. ``data/rules/``         -> ``data/config/rules/``
    3. ``data/plugin_state/``  -> ``data/plugins/state/``
    4. ``data/events/``        -> ``data/telemetry/events/``
    5. ``data/audit/``         -> ``data/telemetry/audit/``
    6. ``data/sandbox/``       -> ``data/cache/sandbox/``
    7. ``data/weixin/``        -> ``data/gateway/connectors/weixin/``

    Root-level connector credential/state files (Slack, Google Chat, Discord,
    Photon, Webhook) move under ``data/gateway/connectors/<name>/``, and the
    legacy nested Matrix E2EE store folds into
    ``data/gateway/connectors/matrix/store/`` with its empty skeleton archived
    under ``.legacy/``.

    Args:
        data_dir: Data root to migrate; defaults to :func:`encre_agent.paths.get_data_dir`.

    Returns:
        ``True`` when this call ran the migration, ``False`` when the marker
        file shows it already ran.

    Note:
        Merging never overwrites: an entry already present in the canonical
        location wins and the legacy copy is left behind untouched until the
        marker is written, so a crash mid-way is safe to retry.
    """
    root = Path(data_dir) if data_dir is not None else Path(get_data_dir())
    marker = root / _LAYOUT_V4_MARKER
    if marker.exists():
        return False

    for name, parts in _DOMAIN_DIR_MOVES:
        _merge_dir(root / name, root.joinpath(*parts))
    for name, parts in _CONNECTOR_FILE_MOVES:
        _move_path(root / name, root.joinpath(*parts) / name)
    for name, parts in _CONNECTOR_DIR_MOVES:
        _merge_dir(root / name, root.joinpath(*parts))
    # Legacy nested Matrix E2EE store -> the canonical connectors store.
    _merge_dir(
        root / "platforms" / "matrix" / "store" / "matrix" / "store",
        root / "gateway" / "connectors" / "matrix" / "store",
    )
    _move_path(root / "platforms", root / _LEGACY_DIR_NAME / "platforms")

    try:
        write_text(marker, "1", encoding="utf-8")
    except OSError:
        logger.debug("exception suppressed", exc_info=True)
    return True


# Session-id renames.  The dedicated Firmiana (formerly Eok) session used to live
# under the id ``eok-main`` inside a workspace sessions directory; the product
# rename moved the surface to the ``firmiana-main`` id in the global sessions
# directory.  The check is self-guarding: it only fires when a directory with
# the old id still exists, so it needs no layout marker.
_RENAMED_SESSIONS: tuple[tuple[str, str], ...] = (("eok-main", "firmiana-main"),)


def migrate_session_id_renames(data_dir: Path | None = None) -> bool:
    """Move sessions whose id was renamed into their canonical location.

    For every ``(old_id, new_id)`` pair in :data:`_RENAMED_SESSIONS`, each
    sessions directory of the data root (the global one plus one per
    workspace) is scanned for a directory named *old_id*.  Its files are moved
    into the global sessions directory under *new_id* (existing target files
    are never overwritten), the persisted meta is retagged to the new id with
    the Firmiana identity, and the stale index row in the source directory is
    dropped.  The check is self-guarding and costs one ``is_dir`` probe per
    sessions directory per start.

    Args:
        data_dir: Data root to migrate; defaults to :func:`encre_agent.paths.get_data_dir`.

    Returns:
        ``True`` when at least one session directory was relocated.
    """
    root = Path(data_dir) if data_dir is not None else Path(get_data_dir())
    from encre_agent.firmiana.constants import FIRMIANA_SESSION_ID, FIRMIANA_STORE_NAME

    moved = False
    for old_id, new_id in _RENAMED_SESSIONS:
        for sessions_dir in _iter_sessions_dirs(root):
            source = sessions_dir / old_id
            if not source.is_dir():
                continue
            target = root / (FIRMIANA_STORE_NAME if new_id == FIRMIANA_SESSION_ID else "sessions") / new_id
            target.mkdir(parents=True, exist_ok=True)
            for entry in sorted(source.iterdir()):
                destination = target / entry.name
                if destination.exists():
                    continue
                try:
                    move(str(entry), str(destination))
                except OSError:
                    logger.debug("exception suppressed", exc_info=True)
            _retag_renamed_session_meta(target, new_id)
            _drop_session_index_row(sessions_dir, old_id)
            try:
                remove_dir(source)
            except OSError:
                logger.warning("kept %s: non-empty source", source)
            logger.info("relocated session %s -> %s", old_id, target)
            moved = True
    return moved


def _copy_tree_merge(source: Path, target: Path) -> int:
    """Copy files from *source* into *target*, updating only missing/older ones.

    Preserves newer files already present below *target* (for example writes
    made by a newer build while the legacy tree is kept as a backup) and skips
    a file whose size and mtime already match.  Returns the number of copied
    files; I/O errors are logged per file and never abort the pass.
    """
    copied = 0
    if not source.is_dir():
        return 0
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError:
        logger.debug("exception suppressed", exc_info=True)
        return 0
    for entry in sorted(source.rglob("*")):
        relative = entry.relative_to(source)
        destination = target / relative
        if entry.is_dir():
            try:
                destination.mkdir(parents=True, exist_ok=True)
            except OSError:
                logger.debug("exception suppressed", exc_info=True)
            continue
        if not entry.is_file() or entry.is_symlink():
            continue
        try:
            if destination.exists():
                src_stat = entry.stat()
                dst_stat = destination.stat()
                # A newer target copy always wins; equal stamps only skip
                # when the size matches too (an interrupted copy must heal).
                if dst_stat.st_mtime_ns > src_stat.st_mtime_ns:
                    continue
                if (
                    dst_stat.st_mtime_ns == src_stat.st_mtime_ns
                    and dst_stat.st_size == src_stat.st_size
                ):
                    continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(str(entry), str(destination))
            copied += 1
        except OSError:
            logger.debug("failed to copy %s -> %s", entry, destination, exc_info=True)
    return copied


def migrate_firmiana_sessions(data_dir: Path | None = None) -> bool:
    """Copy existing Firmiana session trees into ``<data>/firmiana/``.

    Legacy locations are ``<data>/sessions/firmiana-main`` and the unattended
    self-run records ``<data>/sessions/autonomy-*`` /
    ``<data>/sub_agents/autonomy-*``.  The copy is additive and resumable:
    newer files already in ``<data>/firmiana/`` are kept, the legacy trees
    stay untouched as a backup, and a subsequent start only copies files that
    changed in the legacy tree.  Firmiana's own JSON state files in the same
    directory are never touched.

    Args:
        data_dir: Data root to migrate; defaults to
            :func:`encre_agent.paths.get_data_dir`.

    Returns:
        ``True`` when at least one file was copied into the Firmiana namespace.
    """
    root = Path(data_dir) if data_dir is not None else Path(get_data_dir())
    from encre_agent.firmiana.constants import (
        AUTONOMY_SESSION_PREFIX,
        FIRMIANA_SESSION_ID,
        FIRMIANA_STORE_NAME,
    )

    target_root = root / FIRMIANA_STORE_NAME
    sources: list[Path] = []
    main_source = root / "sessions" / FIRMIANA_SESSION_ID
    if main_source.is_dir():
        sources.append(main_source)
    for base in (root / "sessions", root / "sub_agents"):
        if not base.is_dir():
            continue
        for child in sorted(base.iterdir()):
            if child.is_dir() and child.name.startswith(AUTONOMY_SESSION_PREFIX):
                sources.append(child)
    copied = False
    for source in sources:
        count = _copy_tree_merge(source, target_root / source.name)
        if count:
            copied = True
            logger.info("copied %d file(s) from %s -> %s", count, source, target_root / source.name)
    return copied


def _retag_renamed_session_meta(session_dir: Path, new_id: str) -> None:
    """Rewrite the persisted meta of a renamed session to its new identity.

    Sets the ``id`` field and stamps ``origin``/``channel`` from the new id's
    prefix (``firmiana-main`` -> ``firmiana``), so the renamed session carries the
    identity its surface expects instead of the pre-rename labels.

    Args:
        session_dir: Directory holding the relocated session's ``meta.json``.
        new_id: The canonical session id the directory now lives under.
    """
    from encre_agent.secure_io import read_text
    from encre.storage.io import get_store

    meta_path = session_dir / "meta.json"
    if not meta_path.is_file():
        return
    try:
        meta = json.loads(read_text(str(meta_path), default="") or "{}")
    except Exception:
        return
    if not isinstance(meta, dict):
        return
    meta["id"] = new_id
    metadata = meta.get("metadata", {}) or {}
    identity = new_id.split("-", 1)[0]
    metadata["origin"] = identity
    metadata["channel"] = identity
    meta["metadata"] = metadata
    try:
        get_store().write(
            str(meta_path),
            json.dumps(meta, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
        )
    except Exception:
        logger.debug("exception suppressed", exc_info=True)


def _drop_session_index_row(sessions_dir: Path, old_id: str) -> None:
    """Remove one stale index row after a session id rename.

    Best-effort: the target directory's index is rebuilt by the session loader
    on first open, so a failure here only leaves a harmless dead row behind.

    Args:
        sessions_dir: Sessions directory whose ``index.json`` holds the row.
        old_id: The renamed-away session id to drop.
    """
    from encre_agent.secure_io import read_text
    from encre.storage.io import get_store

    index_path = sessions_dir / "index.json"
    if not index_path.is_file():
        return
    try:
        index = json.loads(read_text(str(index_path), default="") or "{}")
    except Exception:
        return
    if isinstance(index, dict) and old_id in index:
        index.pop(old_id)
        try:
            get_store().write(
                str(index_path),
                json.dumps(index, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
            )
        except Exception:
            logger.debug("exception suppressed", exc_info=True)


def migrate_legacy_workspace_layout(data_dir: Path | None = None) -> bool:
    """Rename the legacy workspace layout in place, once per data root.

    Three artefacts carry the old spelling:

    1. the workspace tree ``data/iwork/`` -> ``data/workspaces/``, merged entry
       by entry so an install that already has the new tree keeps both;
    2. ``channel = "iwork"`` inside every session ``index.json`` and
       ``meta.json`` -> ``"workspace"``;
    3. ``startup_session_mode = "iwork"`` in ``settings.json`` -> ``"workspace"``.

    Args:
        data_dir: Data root to migrate; defaults to :func:`encre_agent.paths.get_data_dir`.

    Returns:
        ``True`` when this call ran the migration, ``False`` when the marker
        file shows it already ran.

    Note:
        The marker file caps the cost at one startup: the walk itself is
        idempotent, but re-reading every session index on each launch is pure
        overhead.  A failure before the marker is written makes the next start
        retry the whole migration.
    """
    root = Path(data_dir) if data_dir is not None else Path(get_data_dir())
    marker = root / _NAMING_MARKER
    if marker.exists():
        return False

    legacy_dir = root / _LEGACY_WORKSPACE_DIR
    target_dir = root / _WORKSPACE_DIR
    if legacy_dir.is_dir():
        target_dir.mkdir(parents=True, exist_ok=True)
        for entry in sorted(legacy_dir.iterdir()):
            destination = target_dir / entry.name
            if destination.exists():
                continue
            move(str(entry), str(destination))
        remove_tree(legacy_dir, ignore_errors=True)
        logger.info("moved %s -> %s", legacy_dir.name, target_dir.name)

    _retag_session_channels(root)
    _retag_startup_session_mode()

    try:
        write_text(marker, "1", encoding="utf-8")
    except OSError:
        logger.debug("exception suppressed", exc_info=True)
    return True


def _retag_session_channels(root: Path) -> None:
    """Rewrite legacy workspace channel tags in every sessions directory."""
    from encre import EncreSession, get_store

    for sessions_dir in _iter_sessions_dirs(root):
        index_path = sessions_dir / "index.json"
        _retag_index_file(index_path, get_store())
        for child in sessions_dir.iterdir():
            if not child.is_dir():
                continue
            try:
                meta = EncreSession.read_meta(str(child))
            except Exception:
                meta = None
            if not isinstance(meta, dict) or not _retag_node(meta):
                continue
            payload = json.dumps(meta, ensure_ascii=False, separators=(",", ":"))
            # Fail closed: the store encrypts before persisting metadata.
            with contextlib.suppress(Exception):
                get_store().write(str(child / "meta.json"), payload.encode("utf-8"))


def _iter_sessions_dirs(root: Path) -> list[Path]:
    """List the global sessions directory plus one per workspace."""
    candidates = [root / "sessions"]
    workspace_root = root / _WORKSPACE_DIR
    try:
        candidates.extend(
            ws_dir / "sessions" for ws_dir in workspace_root.iterdir() if ws_dir.is_dir()
        )
    except OSError:
        logger.debug("exception suppressed", exc_info=True)
    return [path for path in candidates if path.is_dir()]


def _retag_index_file(path: Path, store: Any) -> None:
    """Rewrite the legacy channel tag inside one encrypted session index."""
    if not path.exists():
        return
    try:
        raw = path.read_text(encoding="utf-8").strip()
        if raw and not raw.startswith("{"):
            with contextlib.suppress(Exception):
                raw = decrypt(raw)
        index = json.loads(raw)
    except Exception:
        return
    if not isinstance(index, dict) or not _retag_node(index):
        return
    payload = json.dumps(index, separators=(",", ":"))
    with contextlib.suppress(Exception):
        store.write(str(path), payload.encode("utf-8"))


def _retag_node(node: Any) -> bool:
    """Rewrite ``channel`` values in a decoded JSON tree; report any change."""
    changed = False
    if isinstance(node, dict):
        if node.get("channel") == _LEGACY_WORKSPACE_CHANNEL:
            node["channel"] = _WORKSPACE_CHANNEL
            changed = True
        for value in node.values():
            changed = _retag_node(value) or changed
    elif isinstance(node, list):
        for value in node:
            changed = _retag_node(value) or changed
    return changed


def _retag_startup_session_mode() -> None:
    """Rewrite the persisted startup mode from the legacy value."""
    with contextlib.suppress(Exception):
        from encre_agent.settings_manager import load_settings, save_settings

        settings = load_settings()
        if settings.get("startup_session_mode") != _LEGACY_WORKSPACE_CHANNEL:
            return
        settings["startup_session_mode"] = _WORKSPACE_CHANNEL
        save_settings(settings)


def _fix_session_workspace(data: bytes) -> bytes:
    """Blank an absolute workspace path that cannot exist on the target machine.

    Session metadata is re-serialised with an empty ``metadata.workspace`` when
    the recorded path is absolute and does not exist locally; anything else is
    returned unchanged.
    """
    try:
        obj = json.loads(data.decode("utf-8"))
        ws = obj.get("metadata", {}).get("workspace")
        if isinstance(ws, str) and ws and Path(ws).is_absolute() and not Path(ws).exists():
            obj["metadata"]["workspace"] = ""
            return json.dumps(obj, ensure_ascii=False).encode("utf-8")
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    return data


def _is_excluded(rel: Path) -> bool:
    """Return True when the relative path names a log artefact to skip.

    Matches log files, anything under an excluded top-level directory, and
    archived backup zips, so those are never written into a new archive.
    """
    if rel.name in _EXCLUDED_FILES:
        return True
    if rel.parts and rel.parts[0] in _EXCLUDED_DIRS:
        return True
    if rel.name.startswith(_BACKUP_PREFIX) and rel.name.endswith(".zip"):
        return True
    return False


def _decrypt_or_copy(data: bytes) -> tuple[str | None, bytes]:
    """Classify one on-disk file and return its plaintext.

    The base64 ``"text"`` encoding is probed before the binary ``"raw"``
    encoding, since text documents are the common case; both probes are
    attempted because AES-GCM authenticates its own tag, so a wrong guess
    simply raises instead of returning bad data.

    Returns:
        ``(None, data)`` for plaintext input, otherwise ``(format, decrypted)``
        with ``format`` being ``"text"`` or ``"raw"``.
    """
    # Try the base64 "text" format first (settings.json, model/config.toml,
    # memory/*.md, keybinds.json, ...).  The blob must look like base64.
    try:
        text = data.decode("utf-8").strip()
        if text and _BASE64_RE.fullmatch(text):
            return "text", decrypt_bytes(text)
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    # Then try the raw binary format.
    try:
        return "raw", decrypt_raw(data)
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    return None, data


def export_all(zip_path: str | Path | None = None, progress: Progress | None = None) -> Path:
    """Decrypt every file under the data dir and bundle it into a plaintext zip.

    Args:
        zip_path: Destination archive path.  When omitted, a timestamped
            ``encre-backup-<YYYYmmdd-HHMMSS>.zip`` name is used inside the data
            dir.
        progress: Optional callback invoked as ``progress(done, total, current)``
            per file so callers can render a progress bar and show which file is
            being handled.

    Returns:
        The path of the archive that was written.
    """
    data_dir = get_data_dir()
    if zip_path is None:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        zip_path = data_dir / f"encre-backup-{stamp}.zip"
    zip_path = Path(zip_path)
    zip_path.parent.mkdir(parents=True, exist_ok=True)

    files = [
        fpath
        for fpath in sorted(data_dir.rglob("*"))
        if fpath.is_file()
        and not _is_excluded(fpath.relative_to(data_dir))
        and fpath.relative_to(data_dir).as_posix() != _MANIFEST_NAME
    ]
    total = len(files)
    manifest: dict[str, Any] = {
        "version": _MANIFEST_VERSION,
        "encrypted": {},
    }
    done = 0
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for fpath in files:
            rel = fpath.relative_to(data_dir)
            arc = rel.as_posix()
            if progress:
                progress(done, total, arc)
            try:
                data = fpath.read_bytes()
            except OSError:
                done += 1
                continue
            fmt, plain = _decrypt_or_copy(data)
            if fmt is not None:
                manifest["encrypted"][arc] = fmt
            zf.writestr(arc, plain)
            done += 1
        zf.writestr(_MANIFEST_NAME, json.dumps(manifest, ensure_ascii=False, indent=2))
        # Record the hidden validation marker in the archive comment.
        zf.comment = _ZIP_MAGIC
    return zip_path


def import_all(
    zip_path: str | Path,
    mode: str = "overwrite",
    progress: Progress | None = None,
) -> dict[str, int]:
    """Restore a plaintext backup zip into the current machine's data dir.

    Files recorded as encrypted in the manifest are re-encrypted with the key
    this machine owns (obtained via :func:`ensure_keyfile`) before being
    written, keeping their original wire format.  Plaintext files are copied
    as-is.  ``progress``, when given, is called as ``progress(done, total,
    current)`` per file processed.

    ``mode`` decides how imported files interact with data already on this
    machine:

    * ``"overwrite"`` (default) -- every backup file is written; a local file
      at the same path is overwritten, while local-only files are kept.  This
      merges the backup into the existing data.
    * ``"replace"`` -- the data dir is emptied first, then the backup is
      restored exactly, producing a faithful clone of the source machine.
    * ``"skip"`` -- a file is only written when nothing exists at that path
      yet; existing files are never touched.

    Returns:
        A dict reporting ``files`` (entries in the archive), ``restored``
        (files written), ``overwritten`` (restored files that replaced an
        existing local file), ``kept`` (existing files left untouched by
        ``"skip"``) and ``skipped`` (entries rejected, e.g. path traversal).

    Raises:
        ValueError: If *mode* is not one of the three supported values, or if
            the archive comment does not carry the Encre backup marker.
    """
    if mode not in ("overwrite", "replace", "skip"):
        raise ValueError(f"unknown import mode: {mode!r}")
    # Authenticate the archive BEFORE any destructive step (such as the
    # "replace" wipe).  Only archives this module produced carry the marker.
    with zipfile.ZipFile(Path(zip_path), "r") as zf:
        if not zf.comment.startswith(_ZIP_MAGIC):
            raise ValueError("not a valid Encre backup archive")
    # Obtain the target machine's key BEFORE re-encrypting so every restored
    # secret is bound to this machine rather than the source one.
    ensure_keyfile()
    data_dir = get_data_dir()

    if mode == "replace" and data_dir.exists():
        # Empty the data dir entirely for a clean, faithful restore.  Callers
        # must have confirmed this -- it is destructive by design.
        for child in list(data_dir.iterdir()):
            if child.is_dir():
                remove_tree(child)
            else:
                remove(child)

    data_dir.mkdir(parents=True, exist_ok=True)

    encrypted_map: dict[str, str] = {}
    total = 0
    restored = 0
    skipped = 0
    overwritten = 0
    kept = 0
    with zipfile.ZipFile(Path(zip_path), "r") as zf:
        names = zf.namelist()
        if _MANIFEST_NAME in names:
            try:
                mf = json.loads(zf.read(_MANIFEST_NAME))
                encrypted_map = mf.get("encrypted", {}) or {}
            except (json.JSONDecodeError, KeyError, TypeError):
                encrypted_map = {}
        files = [n for n in names if n != _MANIFEST_NAME and not n.endswith("/")]
        total = len(files)
        done = 0
        for name in files:
            if progress:
                progress(done, total, name)
            # Reject archive entries that would escape the data dir.
            pure = PurePosixPath(name)
            if pure.is_absolute() or ".." in pure.parts:
                skipped += 1
                done += 1
                continue
            data = zf.read(name)
            if name.startswith("sessions/") and name.endswith("/meta.json"):
                data = _fix_session_workspace(data)
            fmt = encrypted_map.get(name)
            if fmt == "text":
                content = encrypt_bytes(data).encode("utf-8")
            elif fmt == "raw":
                content = encrypt_raw(data)
            else:
                content = data
            target = data_dir.joinpath(*pure.parts)
            if mode == "skip" and target.exists():
                kept += 1
                done += 1
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            if mode == "overwrite" and target.exists():
                overwritten += 1
            write_bytes(target, content)
            restored += 1
            done += 1
    return {
        "files": total,
        "restored": restored,
        "overwritten": overwritten,
        "kept": kept,
        "skipped": skipped,
    }

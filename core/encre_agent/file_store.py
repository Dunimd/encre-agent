#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

__doc__ = """Product storage assembly.

The durable :class:`FileStore` and :class:`CryptoSecretCodec` implementations
live in :mod:`encre.storage.file_store` so the harness owns the storage seam.
This module wires the product's AES-256-GCM cipher (:mod:`encre_agent.crypto`)
and per-session SQLite summary database (:class:`encre_agent.session_db.SessionDB`)
into that implementation.

Product entry points (gateway and desktop server) call :func:`install_storage`
once, before any session is loaded, so the harness in-memory default is never
the store that persists anything.
"""

from typing import Any

from encre.storage.file_store import (
    CryptoSecretCodec,
    FileStore,
    _configure_storage_backend,
    install_storage as _install_base_storage,
)
from encre_agent import crypto as _crypto
from encre_agent.paths import get_data_dir

__all__ = ["CryptoSecretCodec", "FileStore", "install_storage"]


def _make_session_db(session_dir: Any) -> Any:
    from encre_agent.session_db import SessionDB

    return SessionDB(session_dir=session_dir)


def install_storage() -> None:
    """Install the product FileStore with the product-owned data root.

    The harness keeps logical keys only; the root callback resolves them
    dynamically against the product data directory so tests and portable
    installs can redirect the tree through ``ENCRE_DATA_DIR`` or
    :func:`encre_agent.paths.set_data_root`.
    """
    _install_base_storage(root=lambda: get_data_dir(ensure=False))
    from encre import set_user_commands_dirs_provider

    set_user_commands_dirs_provider(
        lambda: [get_data_dir(ensure=False) / "commands"]
    )


_configure_storage_backend(cipher=_crypto, session_db_factory=_make_session_db)

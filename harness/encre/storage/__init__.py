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

__doc__ = """Base storage implementations.

The harness owns no data root and persists nothing by default: the store
registered here keeps everything in process memory, so a bare embedding
leaves no files behind.  A host replaces it once at startup through
:func:`encre.kernel.services.set_store` or :func:`install_storage`.
"""

from encre.storage.file_store import (
    CryptoSecretCodec,
    FileStore,
    install_storage,
    storage_is_durable,
)
from encre.storage.memory import MemoryStore

__all__ = [
    "CryptoSecretCodec",
    "FileStore",
    "MemoryStore",
    "install_storage",
    "storage_is_durable",
]

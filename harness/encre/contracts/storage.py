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

__doc__ = """Storage contract: the shape of one listed store entry.

Kept dependency-free so :mod:`encre.contracts.ports` can describe
:class:`~encre.contracts.ports.StorePort` without importing a feature package.
"""


from dataclasses import dataclass

__all__ = ["StoreEntry"]


@dataclass(frozen=True)
class StoreEntry:
    """One immediate child of a store directory.

    Attributes:
        key: Opaque key the store uses to address the entry.
        name: The entry's own name (basename), independent of the key format.
        is_dir: Whether the entry is a directory (a prefix that holds keys).
        size: Size in bytes (``0`` for directories).
        mtime: Last modification time in epoch seconds (``0.0`` when unknown).
    """

    key: str
    name: str
    is_dir: bool = False
    size: int = 0
    mtime: float = 0.0

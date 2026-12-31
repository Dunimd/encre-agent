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

__doc__ = """Sandbox-aware filesystem capability SDK facade.

Process-global root mutation (``set_roots``/``add_root``/``remove_root``) is
host-only; plugins scope roots with the context manager ``use_roots``.
"""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'FsDenied': 'encre.capabilities.fs',
    'atomic_write': 'encre.capabilities.fs',
    'compute_diff': 'encre.capabilities.fs',
    'confine': 'encre.capabilities.fs',
    'copy_file': 'encre.capabilities.fs',
    'copy_tree': 'encre.capabilities.fs',
    'ensure_private_dir': 'encre.capabilities.fs',
    'exists': 'encre.capabilities.fs',
    'file_lock': 'encre.capabilities.fs',
    'file_size': 'encre.capabilities.fs',
    'is_dir': 'encre.capabilities.fs',
    'is_file': 'encre.capabilities.fs',
    'is_writable': 'encre.capabilities.fs',
    'iter_bytes': 'encre.capabilities.fs',
    'list_dir': 'encre.capabilities.fs',
    'makedirs': 'encre.capabilities.fs',
    'move': 'encre.capabilities.fs',
    'open_append': 'encre.capabilities.fs',
    'read_bytes': 'encre.capabilities.fs',
    'read_text': 'encre.capabilities.fs',
    'remove': 'encre.capabilities.fs',
    'remove_dir': 'encre.capabilities.fs',
    'remove_tree': 'encre.capabilities.fs',
    'rename': 'encre.capabilities.fs',
    'temp_dir': 'encre.capabilities.fs',
    'temp_file': 'encre.capabilities.fs',
    'use_roots': 'encre.capabilities.fs',
    'writable_roots': 'encre.capabilities.fs',
    'write_bytes': 'encre.capabilities.fs',
    'write_exclusive': 'encre.capabilities.fs',
    'write_text': 'encre.capabilities.fs',
}
__all__ = sorted(_EXPORTS)


install_facade(globals(), _EXPORTS, __all__)

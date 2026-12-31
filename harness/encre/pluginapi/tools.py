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

__doc__ = """Tool definition and policy SDK facade."""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'EncreTool': 'encre.tools.base',
    'PathGuardResult': 'encre.tools.path_guard',
    'build_tool': 'encre.tools.base',
    'dumps': 'encre.tools.base',
    'get_progress_emitter': 'encre.tools.base',
    'guard_tool_path': 'encre.tools.path_guard',
    'resolve_write_target': 'encre.tools.path_guard',
    'tool': 'encre.tools.base',
    'validate_path': 'encre.tools.path_guard',
}
__all__ = sorted(_EXPORTS)


install_facade(globals(), _EXPORTS, __all__)

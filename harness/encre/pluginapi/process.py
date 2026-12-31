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

__doc__ = """Sandbox-aware process capability SDK facade.

Unisolated process spawning (``spawn_plain``) is not exported; use confined
process helpers or the ``_check_exec``-mediated ``create_popen`` seam.
"""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'BackgroundShellManager': 'encre.capabilities.process',
    'CREATE_NEW_PROCESS_GROUP': 'encre.capabilities.process',
    'ConfinedProcess': 'encre.capabilities.process',
    'DEVNULL': 'encre.capabilities.process',
    'OneshotResult': 'encre.capabilities.process',
    'PIPE': 'encre.capabilities.process',
    'STDOUT': 'encre.capabilities.process',
    'TerminalSessionManager': 'encre.capabilities.process',
    'TimeoutExpired': 'encre.capabilities.process',
    'create_popen': 'encre.capabilities.process',
    'create_subprocess_exec': 'encre.capabilities.process',
    'create_subprocess_run': 'encre.capabilities.process',
    'create_subprocess_shell': 'encre.capabilities.process',
    'default_shell_name': 'encre.capabilities.process',
    'default_shell_path': 'encre.capabilities.process',
    'discover_shells': 'encre.capabilities.process',
    'get_sandbox_root': 'encre.capabilities.process',
    'get_session_files_dir': 'encre.capabilities.process',
    'hidden_subprocess_kwargs': 'encre.capabilities.process',
    'kill_process_tree': 'encre.capabilities.process',
    'kill_tree': 'encre.capabilities.process',
    'list_processes': 'encre.capabilities.process',
    'marker_cmd': 'encre.capabilities.process',
    'pid_exists': 'encre.capabilities.process',
    'remap_path': 'encre.capabilities.process',
    'remap_tool_path': 'encre.capabilities.process',
    'resolve_shell': 'encre.capabilities.process',
    'run_oneshot': 'encre.capabilities.process',
    'run_oneshot_text': 'encre.capabilities.process',
    'shell_available': 'encre.capabilities.process',
    'shell_executable': 'encre.capabilities.process',
    'shell_launch_argv': 'encre.capabilities.process',
    'shell_one_shot_argv': 'encre.capabilities.process',
    'spawn_confined': 'encre.capabilities.process',
    'spawn_confined_shell': 'encre.capabilities.process',
    'terminate_process_tree': 'encre.capabilities.process',
}
__all__ = sorted(_EXPORTS)


install_facade(globals(), _EXPORTS, __all__)

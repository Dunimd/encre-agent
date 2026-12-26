"""Sandbox-aware process capability SDK facade.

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
    'SHELL_LAUNCH': 'encre.capabilities.process',
    'STDOUT': 'encre.capabilities.process',
    'TerminalSessionManager': 'encre.capabilities.process',
    'TimeoutExpired': 'encre.capabilities.process',
    'create_popen': 'encre.capabilities.process',
    'create_subprocess_exec': 'encre.capabilities.process',
    'create_subprocess_run': 'encre.capabilities.process',
    'create_subprocess_shell': 'encre.capabilities.process',
    'default_shell_argv': 'encre.capabilities.process',
    'default_shell_name': 'encre.capabilities.process',
    'get_sandbox_root': 'encre.capabilities.process',
    'get_session_files_dir': 'encre.capabilities.process',
    'hidden_subprocess_kwargs': 'encre.capabilities.process',
    'kill_process_tree': 'encre.capabilities.process',
    'kill_tree': 'encre.capabilities.process',
    'marker_cmd': 'encre.capabilities.process',
    'pid_exists': 'encre.capabilities.process',
    'remap_path': 'encre.capabilities.process',
    'remap_tool_path': 'encre.capabilities.process',
    'run_oneshot': 'encre.capabilities.process',
    'run_oneshot_text': 'encre.capabilities.process',
    'spawn_confined': 'encre.capabilities.process',
    'spawn_confined_shell': 'encre.capabilities.process',
}
__all__ = sorted(_EXPORTS)


install_facade(globals(), _EXPORTS, __all__)

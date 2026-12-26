"""Sandbox-aware filesystem capability SDK facade.

Process-global root mutation (``set_roots``/``add_root``/``remove_root``) is
host-only; plugins scope roots with the context manager ``use_roots``.
"""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'FsDenied': 'encre.capabilities.fs',
    'atomic_write': 'encre.capabilities.fs',
    'confine': 'encre.capabilities.fs',
    'copy_file': 'encre.capabilities.fs',
    'copy_tree': 'encre.capabilities.fs',
    'ensure_private_dir': 'encre.capabilities.fs',
    'exists': 'encre.capabilities.fs',
    'file_lock': 'encre.capabilities.fs',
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

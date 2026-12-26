"""Encoding detection and decoding SDK facade."""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'decode_bytes': 'encre.capabilities._encoding',
    'encode_text': 'encre.capabilities._encoding',
    'get_windows_acp': 'encre.capabilities._encoding',
}
__all__ = sorted(_EXPORTS)


install_facade(globals(), _EXPORTS, __all__)

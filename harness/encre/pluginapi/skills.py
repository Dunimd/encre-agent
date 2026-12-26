"""Skill plugin SDK facade."""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'SkillPlugin': 'encre.skills.plugin',
}
__all__ = sorted(_EXPORTS)


install_facade(globals(), _EXPORTS, __all__)

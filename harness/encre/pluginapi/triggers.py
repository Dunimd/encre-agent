"""Trigger SDK facade (explicit export map)."""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'Action': 'encre.triggers',
    'NotifyPolicy': 'encre.triggers',
    'Subscription': 'encre.triggers',
    'SubscriptionRegistry': 'encre.triggers',
    'TriggerSource': 'encre.triggers',
    'get_shared_registry': 'encre.triggers',
    'should_notify': 'encre.triggers',
}
__all__ = sorted(_EXPORTS)


install_facade(globals(), _EXPORTS, __all__)

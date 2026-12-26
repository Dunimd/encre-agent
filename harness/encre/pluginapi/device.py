"""Device capability SDK facade."""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'BatteryInfoProvider': 'encre.device.context.providers.battery',
    'COMPUTER_ACTION_CATEGORIES': 'encre.device.permissions',
    'DEVICE_ACTION_CATEGORIES': 'encre.device.permissions',
    'DEVICE_PERMISSION_CATEGORIES': 'encre.device.permissions',
    'DEVICE_PROVIDER_CATEGORIES': 'encre.device.permissions',
    'DeviceProvider': 'encre.device.context.base',
    'DisplayInfoProvider': 'encre.device.context.providers.display',
    'GPUInfoProvider': 'encre.device.context.providers.gpu',
    'HardwareInfoProvider': 'encre.device.context.providers.hardware',
    'LocationInfoProvider': 'encre.device.context.providers.location',
    'NetworkInfoProvider': 'encre.device.context.providers.network',
    'PlatformInfoProvider': 'encre.device.context.providers.platform_',
    'SensorInfoProvider': 'encre.device.context.providers.sensors',
    'create_subprocess_run': 'encre.device.context.providers.gpu',
    'device_denial_message': 'encre.device.permissions',
    'device_permission_snapshot': 'encre.device.permissions',
    'device_permissions_from_legacy': 'encre.device.permissions',
    'device_provider_category': 'encre.device.permissions',
    'device_tool_denial': 'encre.device.permissions',
    'get_logger': 'encre.device.context.providers.gpu',
    'is_device_permission_allowed': 'encre.device.permissions',
    'is_device_provider_allowed': 'encre.device.permissions',
    'normalize_device_permissions': 'encre.device.permissions',
}
__all__ = sorted(_EXPORTS)


install_facade(globals(), _EXPORTS, __all__)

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

__doc__ = """Device capability SDK facade."""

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
    'get_logger': 'encre.logging_config',
    'is_device_permission_allowed': 'encre.device.permissions',
    'is_device_provider_allowed': 'encre.device.permissions',
    'normalize_device_permissions': 'encre.device.permissions',
}
__all__ = sorted(_EXPORTS)


install_facade(globals(), _EXPORTS, __all__)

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

__doc__ = """Trigger SDK facade (explicit export map)."""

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

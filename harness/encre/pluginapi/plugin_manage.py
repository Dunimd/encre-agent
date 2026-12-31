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

__doc__ = """Plugin management and packaging SDK facade."""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    "InstallResult": "encre.plugins.packaging",
    "KIND_CONTRIBUTES_KEY": "encre.plugins.packaging",
    "PackageSpec": "encre.plugins.packaging",
    "agent_spec": "encre.plugins.packaging",
    "connector_spec": "encre.plugins.packaging",
    "get_shared_plugin_registry": "encre.pluginapi.plugin_manage",
    "install_local_package": "encre.plugins.packaging",
    "install_package": "encre.plugins.packaging",
    "install_uploaded_package": "encre.plugins.packaging",
    "package_name": "encre.plugins.packaging",
    "plugins_root": "encre.plugins.packaging",
    "run_plugin_operation": "encre.plugins.guard",
    "skill_spec": "encre.plugins.packaging",
    "uninstall_package": "encre.plugins.packaging",
    "write_package": "encre.plugins.packaging",
}
__all__ = sorted(_EXPORTS)


def get_shared_plugin_registry() -> object:
    """Return the shared process-wide plugin registry."""
    from encre.plugins.registry import get_shared_plugin_registry as _get

    return _get()


install_facade(globals(), _EXPORTS, __all__)

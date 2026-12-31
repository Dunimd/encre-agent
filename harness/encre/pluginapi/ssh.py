#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

__doc__ = """Sandbox-aware SSH/SFTP capability SDK facade.

The harness owns the asyncssh transport and applies the persisted SSH
settings from ``config_store``; plugins call these high-level operations and
never import a raw SSH/socket library themselves.
"""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    "SSHError": "encre.capabilities.ssh",
    "ssh_config_hosts": "encre.capabilities.ssh",
    "ssh_download": "encre.capabilities.ssh",
    "ssh_exec": "encre.capabilities.ssh",
    "ssh_host_profiles": "encre.capabilities.ssh",
    "ssh_ls": "encre.capabilities.ssh",
    "ssh_mkdir": "encre.capabilities.ssh",
    "ssh_ping": "encre.capabilities.ssh",
    "ssh_remove": "encre.capabilities.ssh",
    "ssh_rename": "encre.capabilities.ssh",
    "ssh_scan": "encre.capabilities.ssh",
    "ssh_script": "encre.capabilities.ssh",
    "ssh_settings": "encre.capabilities.ssh",
    "ssh_stat": "encre.capabilities.ssh",
    "ssh_upload": "encre.capabilities.ssh",
}
__all__ = sorted(_EXPORTS)


install_facade(globals(), _EXPORTS, __all__)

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

__doc__ = """Unified install pipeline: convert anything into a standard EA plugin package.

MCP servers, skills and sub-agents -- whatever their origin (the model's
``manage`` tool, the desktop settings UI, a dropped SKILL.md / zip) -- are
never installed directly.  They are converted into a standard EA Python
plugin package (a directory holding ``pyproject.toml``, an importable
``ea_*`` module with a ``create_plugin()`` factory and the static payload),
and that package then goes through the one install path every plugin uses:

    convert -> write package -> discover -> ledger -> confirm_activation

``confirm_activation`` is where the registry applies its gates (manifest
validation, dependency contract, integrity re-check, transport policy for
the ``user`` tier).

Standard packages are Python packages, not ZIP archives: an uploaded archive
is accepted directly when it already is a Python package (a wheel or an EA
source package carrying ``pyproject.toml`` and an ``ea.plugins`` entry point),
while plain skill zips (``SKILL.md``) and legacy manifest-only archives are
converted into generated standard packages before installation.
"""


import base64 as base64


import hashlib as hashlib


import io as io


import json as json


import pprint as pprint


import re as re


import zipfile as zipfile


from dataclasses import dataclass  # noqa: F401
from dataclasses import field  # noqa: F401


from pathlib import Path  # noqa: F401


from typing import Any  # noqa: F401


from encre.capabilities.fs import copy_file  # noqa: F401
from encre.capabilities.fs import remove_tree  # noqa: F401
from encre.capabilities.fs import rename  # noqa: F401
from encre.capabilities.fs import write_bytes  # noqa: F401
from encre.capabilities.fs import write_text  # noqa: F401


from encre.contracts.version import HARNESS_VERSION  # noqa: F401


from encre.logging_config import get_logger


from encre.plugins.manifest import MANIFEST_FILENAME  # noqa: F401
from encre.plugins.manifest import is_valid_plugin_name  # noqa: F401


from ._packaging_spec_part import KIND_CONTRIBUTES_KEY as KIND_CONTRIBUTES_KEY  # noqa: F401
from ._packaging_spec_part import KIND_PROVIDES_FIELD as KIND_PROVIDES_FIELD  # noqa: F401
from ._packaging_spec_part import _KIND_ICONS as _KIND_ICONS  # noqa: F401
from ._packaging_spec_part import _SAFE_RE as _SAFE_RE  # noqa: F401
from ._packaging_spec_part import _SIG_FILENAME as _SIG_FILENAME  # noqa: F401
from ._packaging_spec_part import _MAX_ZIP_BYTES as _MAX_ZIP_BYTES  # noqa: F401
from ._packaging_spec_part import _MAX_UNPACKED_BYTES as _MAX_UNPACKED_BYTES  # noqa: F401
from ._packaging_spec_part import _EA_PKG_PREFIXES as _EA_PKG_PREFIXES  # noqa: F401
from ._packaging_spec_part import _safe_pkg_name as _safe_pkg_name  # noqa: F401
from ._packaging_spec_part import package_name as package_name  # noqa: F401
from ._packaging_spec_part import PackageSpec as PackageSpec  # noqa: F401
from ._packaging_spec_part import _skill_md as _skill_md  # noqa: F401
from ._packaging_spec_part import skill_spec as skill_spec  # noqa: F401
from ._packaging_spec_part import connector_spec as connector_spec  # noqa: F401
from ._packaging_spec_part import agent_spec as agent_spec  # noqa: F401

from ._packaging_write_part import plugins_root as plugins_root  # noqa: F401
from ._packaging_write_part import _copy_source_tree as _copy_source_tree  # noqa: F401
from ._packaging_write_part import _module_name as _module_name  # noqa: F401
from ._packaging_write_part import _write_relative as _write_relative  # noqa: F401
from ._packaging_write_part import _toml_key as _toml_key  # noqa: F401
from ._packaging_write_part import _toml_value as _toml_value  # noqa: F401
from ._packaging_write_part import _provides_value as _provides_value  # noqa: F401
from ._packaging_write_part import _provides_fields as _provides_fields  # noqa: F401
from ._packaging_write_part import _gen_plugin_py as _gen_plugin_py  # noqa: F401
from ._packaging_write_part import _gen_pyproject_toml as _gen_pyproject_toml  # noqa: F401
from ._packaging_write_part import write_package as write_package  # noqa: F401
from ._packaging_write_part import InstallResult as InstallResult  # noqa: F401
from ._packaging_write_part import install_package as install_package  # noqa: F401
from ._packaging_write_part import install_local_package as install_local_package  # noqa: F401
from ._packaging_write_part import uninstall_package as uninstall_package  # noqa: F401

from ._packaging_zip_part import _ea_names as _ea_names  # noqa: F401
from ._packaging_zip_part import _is_junk_zip_name as _is_junk_zip_name  # noqa: F401
from ._packaging_zip_part import _clean_zip_names as _clean_zip_names  # noqa: F401
from ._packaging_zip_part import _single_top_dir as _single_top_dir  # noqa: F401
from ._packaging_zip_part import _unpack_zip_into as _unpack_zip_into  # noqa: F401
from ._packaging_zip_part import _toml_scalar as _toml_scalar  # noqa: F401
from ._packaging_zip_part import _gen_wheel_pyproject as _gen_wheel_pyproject  # noqa: F401
from ._packaging_zip_part import _staging_dir as _staging_dir  # noqa: F401
from ._packaging_zip_part import _force_user_tier as _force_user_tier  # noqa: F401
from ._packaging_zip_part import _legacy_ident as _legacy_ident  # noqa: F401
from ._packaging_zip_part import _promote_staging as _promote_staging  # noqa: F401
from ._packaging_zip_part import _canonical_ep_section as _canonical_ep_section  # noqa: F401
from ._packaging_zip_part import remove_conflicting_installs as remove_conflicting_installs  # noqa: F401
from ._packaging_zip_part import _install_wheel_package as _install_wheel_package  # noqa: F401
from ._packaging_zip_part import _install_ea_package_zip as _install_ea_package_zip  # noqa: F401
from ._packaging_zip_part import _install_skill_zip as _install_skill_zip  # noqa: F401
from ._packaging_zip_part import _convert_legacy_zip as _convert_legacy_zip  # noqa: F401
from ._packaging_zip_part import install_uploaded_package as install_uploaded_package  # noqa: F401


logger = get_logger("encre.plugins.packaging")


__all__ = [
    "KIND_CONTRIBUTES_KEY",
    "InstallResult",
    "PackageSpec",
    "agent_spec",
    "install_package",
    "install_local_package",
    "install_uploaded_package",
    "connector_spec",
    "package_name",
    "plugins_root",
    "remove_conflicting_installs",
    "skill_spec",
    "uninstall_package",
    "write_package",
]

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

__doc__ = """Version constants for the harness contracts.

This module is intentionally dependency-free: every other module in
``encre.contracts`` and the event backbone may import it without creating a
cycle or paying for a subsystem import.

Versioning rules
================
* **Package version and semver (0.x pre-release phase):** ``encre-harness``
  (distribution version :data:`HARNESS_VERSION`, mirrored as ``encre.__version__``
  and ``version.json``) and ``encre-agent`` (``encre_agent.__version__``) always
  share the exact same version string (currently ``0.5.1``), and ``encre-agent``
  pins ``encre-harness==<HARNESS_VERSION>``.  While major is ``0``, a **minor**
  bump (``0.x`` -> ``0.(x+1)``) MAY contain breaking changes; a **patch** bump
  (``0.x.y`` -> ``0.x.(y+1)``) is strictly backward compatible.  At ``1.0.0`` and
  beyond, standard semver applies: breaking -> major, additive -> minor.
* :data:`API_VERSION` covers ``encre.__all__`` (the curated public contract).
  Mapping to package semver: during 0.x a breaking ``__all__`` change bumps
  ``API_VERSION`` major AND the package minor (or patch only if non-breaking);
  from 1.0.0 ``API_VERSION`` major always equals package major.  Additive-only
  changes bump ``API_VERSION`` minor.
* :data:`PLUGIN_API_VERSION` covers ``encre.pluginapi``.  Plugins declare the
  major they target and the host refuses to load an incompatible major.  It
  tracks ``API_VERSION`` major together with it, independently of minor bumps.
* :data:`EVENT_SCHEMA_VERSION` covers the serialised event envelope and is a
  monotonic integer bumped whenever envelope compatibility is broken (adding
  an optional field with a default is compatible and does not require a bump).
* :data:`TOOL_SPEC_VERSION` covers :class:`encre.contracts.tools.ToolSpec` under
  the same monotonic compatibility rule.

"""

#: Harness distribution version.  Kept in sync with ``harness/pyproject.toml``.
HARNESS_VERSION = "0.5.1"

#: Public API version for ``encre.__all__``.
API_VERSION = (1, 0)

#: Serialised event envelope schema version.
EVENT_SCHEMA_VERSION = 2

#: Frozen plugin API version (``encre.pluginapi``).
PLUGIN_API_VERSION = (1, 0)

#: Tool specification schema version.
TOOL_SPEC_VERSION = 1

__all__ = [
    "API_VERSION",
    "EVENT_SCHEMA_VERSION",
    "HARNESS_VERSION",
    "PLUGIN_API_VERSION",
    "TOOL_SPEC_VERSION",
]

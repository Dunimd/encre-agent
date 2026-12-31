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

__doc__ = """Feature adapter layer.

This package is the **only** place the kernel/turn runner may reach into the
feature packages (``improve``, ``memdir``, ``device``).  It exists so that
``encre.loop`` never imports a feature module at module scope:

* ``loop`` asks :mod:`encre.features.adapters` for a class or function by name.
* The real import happens on first attribute access and is cached.
* ``import encre.loop.wiring`` therefore no longer pulls
  ``encre.improve`` / ``encre.memdir`` / ``encre.device`` into the process.

The layering rule: anything below ``encre.loop`` may not import feature
packages at all; ``encre.features`` is the declared seam, and it is the only
subpackage allowed to do so.  Enforced by ``harness/tests/test_architecture.py``
and ``harness/tools/arch_check.py``.
"""


__all__ = ["adapters"]

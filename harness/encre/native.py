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

"""Deprecated compatibility forwarder to :mod:`encre.native_api`.

Retained so older external callers importing ``encre.native`` keep working.
Internal harness code must import :mod:`encre.native_api` directly (enforced
by ``tools/arch_check.py``).  Deliberately emits no ``DeprecationWarning``
because the test suite treats warnings as errors.
"""

from encre import native_api as _api
from encre.native_api import *  # noqa: F401,F403,E402

_HAS_NATIVE = _api._HAS_NATIVE
__all__ = list(_api.__all__)


def __getattr__(name: str):
    return getattr(_api, name)

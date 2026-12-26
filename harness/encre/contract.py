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

"""Deprecated compatibility alias.

Architecture contract artifacts (``PLAN.md`` / ``ARCHITECTURE.md``) moved to
:mod:`encre.modes.architecture_contract` so top-level ``contract.py`` is not
confused with the ``encre.contracts`` package.  Internal callers import the new
location directly; this module only forwards attribute access lazily.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from encre.modes.architecture_contract import (
        is_contract_role,
        latest_contract_mtime,
        load_architecture_contract,
        save_architecture_contract,
        scrub_contract_mentions,
    )

_MODULE = "encre.modes.architecture_contract"

__all__ = [
    "is_contract_role",
    "latest_contract_mtime",
    "load_architecture_contract",
    "save_architecture_contract",
    "scrub_contract_mentions",
]


def __getattr__(name: str) -> Any:
    import importlib

    if name in __all__ or name.startswith("__"):
        mod = importlib.import_module(_MODULE)
        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

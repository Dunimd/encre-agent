#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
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

"""In-process runtime audit guard (``encre.sandbox.guard``).

OS-level confinement lives in exactly one place: the Rust
``SandboxPolicy`` invoked through :mod:`encre.capabilities.process.sandbox`
(selected by :class:`encre.capabilities.process.sandbox.SandboxPosture`).
This package keeps only the ContextVar-scoped Python audit guard
(``encre.sandbox.guard``) that enforces writable roots and network policy
for code executed inside :meth:`EncreSafetyEngine.runtime_guard_scope`.
"""

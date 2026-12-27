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

"""
Command implementations backing the ARK Trainer Helper CLI.

Each submodule in this package corresponds to one top-level CLI command in
`ark_trainer_helper.py`:

- `job` -- training job management (status, get-model, register-heartbeat)
- `model` -- foundation model listing and version queries
- `endpoint` -- inference endpoint create/list/get/certificate/stop/delete
- `train` -- model evaluation and RFT data collection utilities

`ark_trainer_helper.py` imports the individual command functions from these
submodules rather than the package as a whole, which keeps the dependency
graph explicit and avoids circular imports.
"""
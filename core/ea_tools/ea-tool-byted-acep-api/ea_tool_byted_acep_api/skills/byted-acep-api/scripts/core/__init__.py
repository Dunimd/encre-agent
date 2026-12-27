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

"""Core package for the ByteDance ACEP (Cloud Phone) CLI tooling.

This package supplies the low-level API client, one command module per
resource domain, and the shared helpers that the top-level CLI entry point
(``scripts/vephone_cli.py``) composes into argparse subcommands.

Each sub-module owns a single resource domain (instances, images, tags,
tasks, products, and so on), so new API coverage is added as an extra module
rather than by enlarging one client. ``vephone_client`` is the canonical
transport layer: every other module imports its helpers and then exposes
domain-specific command functions for the CLI to call.
"""

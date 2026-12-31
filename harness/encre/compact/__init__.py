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

__doc__ = """Context compaction package for Encre.

One mechanism: the model-driven :class:`CompactEngine` produces the
structured summary, and :class:`CompactionPipeline` runs the per-turn
decision/cleanup stages that feed it.
"""

from encre.compact.engine import (
    CompactEngine,
    compact_trigger_tokens,
    is_over_compact_threshold,
)
from encre.compact.pipeline import CompactionPipeline, PipelineReport, StageResult, UsageAnchor, offload_old_images

__all__ = [
    "CompactEngine",
    "CompactionPipeline",
    "PipelineReport",
    "StageResult",
    "UsageAnchor",
    "compact_trigger_tokens",
    "is_over_compact_threshold",
    "offload_old_images",
]

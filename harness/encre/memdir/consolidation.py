#!/usr/bin/env python3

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

__doc__ = """Nightly consolidation: the consolidation half of the memory graph.

Biological analogy, mechanically literal: while the user sleeps, the graph
does the deep housework the per-turn curator cannot afford to do in the
turn tail.  Where the curator is *incremental* (one session's candidates),
consolidation is *corpus-wide and slow*:

* **Decay sweep** -- the store's freshness recomputation and archival run on
  a schedule instead of piggybacking on turns, so a machine that sat idle
  for a week still forgets correctly.
* **Weak-link pruning** -- edge gates tighten over time; the periodic pass
  re-runs the curator's pruning over the whole link set.
* **Gray-zone report** -- nodes whose confidence sits in the undecided band
  (math could not settle them, the per-turn judge never saw a reason to
  re-open them) are collected into ``consolidation_report.json``.  This file is the
  hand-off point for model-assisted distillation: a follow-up model pass can
  re-arbitrate exactly these nodes and write its verdicts back through the
  regular supersede/feedback path.  The math decides *what is worth a second
  look*; the model may raise the ceiling on those -- never bypass the graph.
* **Statistics snapshot** -- corpus size, confidence histogram and skill
  candidates are appended to the report, so the evolution surface can draw
  growth over time.

The consolidator is clock-driven by the background driver (default 03:00 local,
configurable via ``evolution.json``'s ``autonomy_quiet_start``) and is fully
exception-isolated: a failing pass is logged and retried the next window,
never propagated.
"""


import re
import time
from datetime import datetime, timedelta
from typing import Any
from encre.logging_config import get_logger
from encre.storage.io import (
    read_json,
    read_jsonl,
    write_json,
)
from encre.time_format import (
    local_day_key,
    local_hour,
    resolve_timezone,
    to_configured_datetime,
)

from ._consolidation_common import (
    GRAY_ZONE_HI as GRAY_ZONE_HI,
    GRAY_ZONE_LO as GRAY_ZONE_LO,
    _BELIEF_FLOW_DAYS as _BELIEF_FLOW_DAYS,
    _CONF_BANDS as _CONF_BANDS,
    _EVOLUTION_DEFAULTS as _EVOLUTION_DEFAULTS,
    _EVOLUTION_TREE_MAX_NODES as _EVOLUTION_TREE_MAX_NODES,
    logger as logger,
)

from ._consolidation_part1 import (
    ConsolidationPass as ConsolidationPass,
    _belief_flow as _belief_flow,
    _config_path as _config_path,
    _local_midnight as _local_midnight,
    _read_state as _read_state,
    load_evolution_config as load_evolution_config,
    resolve_evolution_model as resolve_evolution_model,
    save_evolution_config as save_evolution_config,
)

from ._consolidation_part2 import evolution_snapshot as evolution_snapshot, evolution_tree as evolution_tree

_config_path.__module__ = 'encre.memdir.consolidation'
load_evolution_config.__module__ = 'encre.memdir.consolidation'
save_evolution_config.__module__ = 'encre.memdir.consolidation'
resolve_evolution_model.__module__ = 'encre.memdir.consolidation'
ConsolidationPass.__module__ = 'encre.memdir.consolidation'
_read_state.__module__ = 'encre.memdir.consolidation'
_local_midnight.__module__ = 'encre.memdir.consolidation'
_belief_flow.__module__ = 'encre.memdir.consolidation'
evolution_snapshot.__module__ = 'encre.memdir.consolidation'
evolution_tree.__module__ = 'encre.memdir.consolidation'

__all__ = [
    "GRAY_ZONE_HI",
    "GRAY_ZONE_LO",
    "ConsolidationPass",
    "evolution_snapshot",
    "evolution_tree",
    "load_evolution_config",
    "resolve_evolution_model",
    "save_evolution_config",
]


_REEXPORTED_IMPORTS = (
    Any,
    datetime,
    get_logger,
    local_day_key,
    local_hour,
    re,
    read_json,
    read_jsonl,
    resolve_timezone,
    time,
    timedelta,
    to_configured_datetime,
    write_json,
)

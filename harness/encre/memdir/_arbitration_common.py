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

from encre.logging_config import get_logger
logger = get_logger('encre.memdir.arbitration')


#: Producer kinds -- the six and only six entry doors.
KIND_GRAY_REVIEW = "gray_review"


KIND_REPLAY = "low_density_replay"


KIND_CONTRADICTION = "contradiction_arbiter"


KIND_DISTILL = "distill_hypothesis"


KIND_CURATE = "memory_curate"


KIND_FEEDBACK = "user_feedback"


#: The verdict actions the math gate accepts.  Anything else is dropped.
VERDICT_ACTIONS: tuple[str, ...] = (
    "promote",
    "keep",
    "demote",
    "replace",
    "discard",
)


#: Pending-task budget: the funnel is a *second look*, not a backlog.  When
#: full, new tasks are refused (the producing pass keeps its own local
#: behaviour) instead of growing without bound.
ARBITRATION_MAX_PENDING = 200


#: Target confidence the executor applies for each accepted action when the
#: model did not supply one explicitly -- derived, never invented.
_ACTION_TARGET_DEFAULTS: dict[str, float] = {
    "promote": 0.85,
    "keep": -1.0,  # resolved to the node's current confidence (no move)
    "demote": 0.25,
    "discard": 0.05,
}


#: Replace statements longer than this are truncated before intake.
_MAX_REPLACE_CHARS = 2000


#: Curated clusters must see the verbatim detail of every member and may
#: write a merged statement long enough to preserve every distinct fact.
_CURATE_ENTRY_CHARS = 6000


_MAX_CURATE_STATEMENT_CHARS = 6000


#: Distilled hypotheses start below the solid band no matter how confident the
#: model claims to be: a periodic guess must *earn* belief through verification
#: (outcome feedback), never buy it on admission.  The cap is the ceiling the
#: math gate clamps to; the floor below which the model's answer counts as a
#: veto (the hypothesis is dropped with zero writes).
_DISTILL_CONFIDENCE_CAP = 0.60


_DISTILL_CONFIDENCE_FLOOR = 0.30


#: Cross-check band: a distilled hypothesis the model itself rated below this
#: is a *boundary judgment* -- exactly the band where a single model answer
#: is least trustworthy.  One answer never admits it: the executor makes a
#: second INDEPENDENT call for the same task and only a confirmed verdict
#: (both valid, confidences within the tolerance) proceeds, at the more
#: conservative of the two confidences.  Disagreement or a malformed second
#: answer drops the hypothesis with zero writes (fail-closed).
_DISTILL_CROSSCHECK_HI = 0.55


_DISTILL_CROSSCHECK_TOLERANCE = 0.25


#: Node kinds a distilled hypothesis may enter the graph as.  Entities are the
#: curator's statistical business and episodes are lived events -- neither is
#: ever a periodic inference.
_DISTILL_TYPE_WHITELIST = ("fact", "preference", "decision", "lesson")

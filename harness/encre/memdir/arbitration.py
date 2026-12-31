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

__doc__ = """Model-assisted arbitration: the single second-look funnel.

Three producers across the memory system keep hitting questions the offline
math cannot settle on its own:

* **Gray zone** (:mod:`encre.memdir.consolidation`) -- nodes whose confidence
  sits in the undecided band after every per-turn pass.
* **Edge experiences** (:mod:`encre.memdir.judgment`) -- user statements whose
  significance lands in the band just below the entry threshold: real enough
  to deserve a second look, too thin for the per-turn math to admit.
* **Contradiction pairs** (:mod:`encre.memdir.curator`) -- a newer candidate
  that directly covered an older belief; the per-turn weakening is the safe
  immediate action, but *which side is actually right* is a judgement call.
* **Consolidation hypotheses** (the product-layer insight miner) -- periodic
  distillation mines statistical patterns (entity pairs, recurring themes,
  strategy gaps) the per-turn math can only *count*, never *name*.  The model
  turns each counted pattern into one candidate belief with evidence attached.

All four now flow through **one** funnel, mechanically enforced:

    one queue -> one task shape -> one executor -> one math gate
              -> one write-back path

* :class:`ArbitrationQueue` -- durable, deduplicated, budget-capped task
  list (append-only JSONL at ``<data>/memory/evolution/arbitration.jsonl``).
* :class:`ArbitrationTask` -- the single task shape (``kind`` + ``subject``).
* :class:`ArbitrationExecutor` -- the single executor.  The model call is
  dependency-injected (``submit_fn``); without one the queue simply holds
  and the pure-math write-backs stay available -- graceful degradation,
  never a hard dependency.
* The **math gate** (:meth:`ArbitrationExecutor._validate_verdict`) is
  fail-closed: a verdict that is unparsable, names an unknown action, or
  carries an out-of-range confidence is dropped with **zero writes**.
* The **write-back path** is the graph's existing regular surface -- never a
  second implementation: ``adjust_confidence`` for belief shifts,
  ``store.intake`` for new nodes, ``store.supersede`` for lineage
  replacement.  No producer ever touches the graph directly.

The queue is the audit trail: tasks and verdicts are append-only, so every
model intervention on the graph is traceable after the fact.
"""


import asyncio
import hashlib
import json
import re
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from encre.logging_config import get_logger
from encre.memdir.judgment import REPLAY_SIGNIFICANCE_LO
from encre.memdir.layers import PROVISIONAL_CONFIDENCE
from encre.storage.io import append_jsonl, read_jsonl
from encre.storage.keys import storage_key

from ._arbitration_common import (
    ARBITRATION_MAX_PENDING as ARBITRATION_MAX_PENDING,
    KIND_CONTRADICTION as KIND_CONTRADICTION,
    KIND_CURATE as KIND_CURATE,
    KIND_DISTILL as KIND_DISTILL,
    KIND_FEEDBACK as KIND_FEEDBACK,
    KIND_GRAY_REVIEW as KIND_GRAY_REVIEW,
    KIND_REPLAY as KIND_REPLAY,
    VERDICT_ACTIONS as VERDICT_ACTIONS,
    _ACTION_TARGET_DEFAULTS as _ACTION_TARGET_DEFAULTS,
    _CURATE_ENTRY_CHARS as _CURATE_ENTRY_CHARS,
    _DISTILL_CONFIDENCE_CAP as _DISTILL_CONFIDENCE_CAP,
    _DISTILL_CONFIDENCE_FLOOR as _DISTILL_CONFIDENCE_FLOOR,
    _DISTILL_CROSSCHECK_HI as _DISTILL_CROSSCHECK_HI,
    _DISTILL_CROSSCHECK_TOLERANCE as _DISTILL_CROSSCHECK_TOLERANCE,
    _DISTILL_TYPE_WHITELIST as _DISTILL_TYPE_WHITELIST,
    _MAX_CURATE_STATEMENT_CHARS as _MAX_CURATE_STATEMENT_CHARS,
    _MAX_REPLACE_CHARS as _MAX_REPLACE_CHARS,
    logger as logger,
)

from ._arbitration_part1 import (
    ArbitrationTask as ArbitrationTask,
    _ArbitrationExecutor_Part1 as _ArbitrationExecutor_Part1,
    _ArbitrationQueue_Part1 as _ArbitrationQueue_Part1,
    _arbitration_path as _arbitration_path,
    _has_distill_key as _has_distill_key,
    _subject_fingerprint as _subject_fingerprint,
)

from . import _arbitration_part1 as _arbitration_part1

from ._arbitration_part2 import _ArbitrationExecutor_Part2 as _ArbitrationExecutor_Part2

from ._arbitration_part3 import (
    _ArbitrationExecutor_Part3 as _ArbitrationExecutor_Part3,
    make_arbitration_scorer as make_arbitration_scorer,
)

_has_distill_key.__module__ = 'encre.memdir.arbitration'
_arbitration_path.__module__ = 'encre.memdir.arbitration'
_subject_fingerprint.__module__ = 'encre.memdir.arbitration'
ArbitrationTask.__module__ = 'encre.memdir.arbitration'
make_arbitration_scorer.__module__ = 'encre.memdir.arbitration'

__all__ = [
    "ARBITRATION_MAX_PENDING",
    "KIND_CONTRADICTION",
    "KIND_CURATE",
    "KIND_DISTILL",
    "KIND_FEEDBACK",
    "KIND_GRAY_REVIEW",
    "KIND_REPLAY",
    "VERDICT_ACTIONS",
    "ArbitrationExecutor",
    "ArbitrationQueue",
    "ArbitrationTask",
    "make_arbitration_scorer",
]

class ArbitrationQueue(_ArbitrationQueue_Part1):
    """Durable, deduplicated, budget-capped arbitration task list.

    Append-only JSONL persistence: every enqueue and every completion
    appends a snapshot, so the ledger is also the audit trail.  On load the
    latest snapshot per ``task_id`` wins; tasks whose latest status is
    ``pending`` survive a restart.

    Thread-safe: producers run on turn threads, the periodic consolidator
    thread and bus observers concurrently.

    Args:
        state_path: Optional explicit ledger path (defaults to
            ``<data>/memory/evolution/arbitration.jsonl``).
    """

class ArbitrationExecutor(
    _ArbitrationExecutor_Part1,
    _ArbitrationExecutor_Part2,
    _ArbitrationExecutor_Part3,
):
    """The single executor: drain the queue through the math gate.

    Args:
        store: The memory graph store (all write-backs go through it).
        queue: The :class:`ArbitrationQueue` to drain.
        bus: Optional event backbone; every accepted verdict is announced as
            an ``arbitration_verdict`` audit event when present.
        submit_fn: Optional async callable ``(messages, max_tokens) -> str``
            performing the model call.  Without it the queue simply holds:
            no model, no arbitration, no bypass.
        max_per_run: Upper bound on tasks processed per drain (the second
            look is bounded, never a burst).
    """

    _ARBITER_SYSTEM_PROMPT = (
        "You are the arbitration judge of an agent's persistent memory graph. "
        "You receive one memory question and must answer with EXACTLY ONE JSON "
        "object and nothing else:\n"
        '{"action": "promote|keep|demote|replace|discard", '
        '"confidence": <0.0-1.0 target belief strength>, '
        '"content": "<replacement statement, only for replace>", '
        '"reason": "<short justification>"}\n'
        "Semantics: promote = raise belief; keep = leave as is; demote = lower "
        "belief; discard = effectively forget (strong demote); replace = the "
        "statement is wrong as written and should be replaced by `content`. "
        "No markdown, no commentary, JSON only."
    )

    _DISTILL_SYSTEM_PROMPT = (
        "You are the insight miner of an agent's persistent memory graph. "
        "You receive one statistically mined pattern (counts, co-occurrences, "
        "evidence snippets -- the math already decided it is worth a look) and "
        "must turn it into EXACTLY ONE candidate belief, answering with one "
        "JSON object and nothing else:\n"
        '{"statement": "<one standalone sentence a stranger could read>", '
        '"type": "fact|preference|decision|lesson", '
        '"confidence": <0.0-1.0 how strongly the evidence supports it>, '
        '"reason": "<short justification>"}\n'
        "Rules: state only what the evidence actually supports -- if the counts "
        "admit a mundane explanation, answer confidence below 0.3 and the "
        "hypothesis is dropped. Never invent entities, names or events absent "
        "from the evidence. No markdown, no commentary, JSON only."
    )

    _CURATE_SYSTEM_PROMPT = (
        "You are the periodic curator of an agent's persistent memory graph. "
        "You receive ONE cluster of memory nodes the math flagged as "
        "overlapping or fragmentary (buffered candidates never fully judged, "
        "or near-duplicate beliefs).  Decide whether they say ONE thing, and "
        "answer with EXACTLY ONE JSON object and nothing else:\n"
        '{"action": "merge|keep", '
        '"statement": "<one merged standalone sentence, only for merge>", '
        '"type": "fact|preference|decision|lesson", '
        '"confidence": <0.0-1.0, the merged belief strength>, '
        '"reason": "<short justification>"}\n'
        "Rules: merge only when the nodes genuinely restate one belief "
        "(redundant or fragmentary phrasings of the same fact); keep them "
        "when they are genuinely distinct. The merged statement must preserve "
        "every distinct fact carried by the members -- lose nothing. When a "
        "member carries a detail the others lack, the merge must include it. "
        "If you cannot preserve every detail in one sentence, answer keep. "
        "No markdown, no commentary, JSON only."
    )

    _FEEDBACK_SYSTEM_PROMPT = (
        "You are the self-evolution judge of an agent. A user rated one "
        "assistant reply with thumbs up or thumbs down. Decide what durable "
        "lesson the agent should learn so future replies are better, and "
        "answer with EXACTLY ONE JSON object and nothing else:\n"
        '{"action": "learn|skip", '
        '"statement": "<one standalone durable preference or lesson, only for learn>", '
        '"type": "fact|preference|decision|lesson", '
        '"confidence": <0.0-1.0 how strongly the rating supports it>, '
        '"reason": "<short justification>"}\n'
        "Rules: learn only when the rating points to a reusable preference or "
        "lesson about the user or the agent's own approach; skip task-specific "
        "noise or unclear signals. For thumbs down, state what the agent should "
        "avoid or do instead, grounded in the actual request and reply; never "
        "invent facts. No markdown, no commentary, JSON only."
    )

_arbitration_part1.ArbitrationQueue = ArbitrationQueue


_REEXPORTED_IMPORTS = (
    Any,
    Callable,
    PROVISIONAL_CONFIDENCE,
    REPLAY_SIGNIFICANCE_LO,
    append_jsonl,
    asyncio,
    dataclass,
    deque,
    field,
    get_logger,
    hashlib,
    json,
    re,
    read_jsonl,
    storage_key,
    threading,
    time,
)

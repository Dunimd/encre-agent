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

__doc__ = """Safety subsystem for Encre.

Groups the three formerly top-level ``safety*`` modules into one package:

* :mod:`encre.safety.engine` -- the :class:`EncreSafetyEngine` bash/command
  safety gate (dangerous-command patterns, native-backed analysis);
* :mod:`encre.safety.autosafety` -- the :class:`EncreAutoSafetyClassifier`
  pre-flight auto-safety classifier and its decision records;
* :mod:`encre.safety.policy` -- the :class:`EncreSafetyPolicyReflow` policy
  reflow engine and its :class:`PolicyEntry` configuration model.

``dangerous_commands.txt`` is package data of :mod:`encre.safety.engine` and
sits in this directory.
"""

from encre.safety.autosafety import (
    AutoDecision,
    ClassificationResult,
    EncreAutoSafetyClassifier,
    UserDecisionRecord,
)
from encre.safety.engine import (
    BashAnalysis,
    DangerLevel,
    EncreSafetyEngine,
    analyze_bash_command,
    analyze_shell_command,
    contains_secret,
    host_allowed,
    mask_secrets,
    redact_text,
)
from encre.safety.policy import (
    EncreSafetyPolicyReflow,
    PolicyEntry,
)

__all__ = [
    "AutoDecision",
    "BashAnalysis",
    "ClassificationResult",
    "DangerLevel",
    "EncreAutoSafetyClassifier",
    "EncreSafetyEngine",
    "EncreSafetyPolicyReflow",
    "PolicyEntry",
    "UserDecisionRecord",
    "analyze_bash_command",
    "analyze_shell_command",
    "contains_secret",
    "host_allowed",
    "mask_secrets",
    "redact_text",
]

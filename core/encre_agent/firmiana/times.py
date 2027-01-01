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

from __future__ import annotations

__doc__ = """Timestamp parsing shared by Firmiana's product-layer inputs.

Models naturally pass a due date or reminder time either as a Unix timestamp or
as an ISO 8601 datetime; both front doors (``firmiana_task.fire_at`` and
``firmiana_goal.due_at``) accept either form through this one parser.
"""

from datetime import datetime
from typing import Any

__all__ = ["parse_timestamp"]


def parse_timestamp(value: Any, *, field: str) -> float | None:
    """Parse a Unix timestamp (number or numeric string) or ISO 8601 datetime.

    ``None`` and the empty string mean "not set" and return ``None``. Naive ISO
    datetimes are interpreted in the host's local timezone, matching how users
    read wall-clock times; timezone-aware values (including a ``Z`` suffix) keep
    their offset. Raises ``ValueError`` for anything else or non-positive values.
    """
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError(f"{field} must be a Unix timestamp or ISO 8601 datetime")
    if isinstance(value, (int, float)):
        stamp = float(value)
    else:
        text = str(value).strip()
        if not text:
            return None
        try:
            stamp = float(text)
        except ValueError:
            try:
                parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError(
                    f"{field} must be a Unix timestamp or ISO 8601 datetime"
                ) from exc
            stamp = parsed.timestamp()
    if stamp <= 0:
        raise ValueError(f"{field} must be a positive timestamp")
    return stamp

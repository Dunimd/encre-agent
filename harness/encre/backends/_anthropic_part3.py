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


from typing import Any


def _parse_anthropic_batch(data: dict[str, Any], provider: str):
    """Convert an Anthropic Messages Batch payload into our shape."""
    from encre.utils.types import BatchObject

    counts = data.get("request_counts", {}) or {}
    if not isinstance(counts, dict):
        counts = {}
    return BatchObject(
        id=str(data.get("id", "")),
        object="batch",
        status=str(data.get("processing_status", data.get("status", ""))),
        endpoint="/v1/messages",
        input_file_id=str(data.get("input_file_id", "")),
        output_file_id=str(data.get("output_file_id", "")),
        error_file_id=str(data.get("error_file_id", "")),
        created_at=int(
            data.get("created_at", "").timestamp() if hasattr(data.get("created_at"), "timestamp") else data.get("created_at", 0) or 0
        ),
        expires_at=int(
            data.get("expires_at", "").timestamp() if hasattr(data.get("expires_at"), "timestamp") else data.get("expires_at", 0) or 0
        ),
        completed_at=None,
        failed_at=None,
        request_counts={str(k): int(v) for k, v in counts.items() if isinstance(v, int | float)},
        completion_window="24h",
        provider=provider,
        metadata={
            k: v
            for k, v in data.items()
            if k
            not in {
                "id",
                "processing_status",
                "status",
                "input_file_id",
                "output_file_id",
                "error_file_id",
                "created_at",
                "expires_at",
                "request_counts",
            }
        },
    )

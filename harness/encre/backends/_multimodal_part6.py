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


import asyncio
import time
from typing import Any
from encre.utils.types import BatchObject, FileObject, FineTuneJob, ImageGenerationResponse, ImageResult, RealtimeSession, ResponseObject


class _MultimodalMixin_Part6:
    async def close_realtime_session(
        self,
        session: RealtimeSession,
    ) -> None:
        """Close a previously-opened Realtime session."""
        transport = session.transport
        if transport is None:
            return
        close = getattr(transport, "aclose", None) or getattr(transport, "close", None)
        if close is None:
            return
        result = close()
        if asyncio.iscoroutine(result):
            await result

    def provider_name(self) -> str:
        """Return the provider identifier used for result tagging.

        Backends can override this to return their own name; the default
        derives it from the class name (for example ``OpenAIBackend``).
        """
        return type(self).__name__.replace("Backend", "").lower()


def _parse_image_response(data: Any, provider: str) -> ImageGenerationResponse:
    """Convert a raw OpenAI Images response into our normalised shape."""
    items = data.get("data", []) if isinstance(data, dict) else []
    results: list[ImageResult] = []
    for item in items:
        url = str(item.get("url", "")) if isinstance(item, dict) else ""
        b64 = str(item.get("b64_json", "")) if isinstance(item, dict) else ""
        results.append(
            ImageResult(
                url=url,
                b64_json=b64,
                revised_prompt=str(item.get("revised_prompt", "")) if isinstance(item, dict) else "",
                mime_type="image/png",
                model=str(data.get("model", "")) if isinstance(data, dict) else "",
                provider=provider,
            )
        )
    return ImageGenerationResponse(
        created=int(data.get("created", int(time.time()))) if isinstance(data, dict) else int(time.time()),
        data=results,
        provider=provider,
        model=str(data.get("model", "")) if isinstance(data, dict) else "",
    )


def _parse_file_object(data: Any, provider: str) -> FileObject:
    """Convert a raw OpenAI Files response into our normalised shape."""
    if not isinstance(data, dict):
        return FileObject(provider=provider)
    return FileObject(
        id=str(data.get("id", "")),
        object=str(data.get("object", "file")),
        bytes=int(data.get("bytes", 0)),
        created_at=int(data.get("created_at", 0)),
        filename=str(data.get("filename", "")),
        purpose=str(data.get("purpose", "")),
        status=str(data.get("status", "")),
        mime_type=str(data.get("mime_type", data.get("content_type", ""))),
        provider=provider,
        metadata={k: v for k, v in data.items() if k not in {
            "id", "object", "bytes", "created_at", "filename",
            "purpose", "status", "mime_type", "content_type",
        }},
    )


def _parse_batch_object(data: Any, provider: str) -> BatchObject:
    """Convert a raw OpenAI Batch response into our normalised shape."""
    if not isinstance(data, dict):
        return BatchObject(provider=provider)
    request_counts = data.get("request_counts", {}) or {}
    if not isinstance(request_counts, dict):
        request_counts = {}
    return BatchObject(
        id=str(data.get("id", "")),
        object=str(data.get("object", "batch")),
        status=str(data.get("status", "")),
        endpoint=str(data.get("endpoint", "")),
        input_file_id=str(data.get("input_file_id", "")),
        completion_window=str(data.get("completion_window", "")),
        created_at=int(data.get("created_at", 0)),
        expires_at=int(data.get("expires_at", 0)),
        completed_at=int(data["completed_at"]) if isinstance(data.get("completed_at"), int) else None,
        failed_at=int(data["failed_at"]) if isinstance(data.get("failed_at"), int) else None,
        request_counts={str(k): int(v) for k, v in request_counts.items() if isinstance(v, int | float)},
        output_file_id=str(data.get("output_file_id", "")),
        error_file_id=str(data.get("error_file_id", "")),
        provider=provider,
        metadata={k: v for k, v in data.items() if k not in {
            "id", "object", "status", "endpoint", "input_file_id",
            "completion_window", "created_at", "expires_at",
            "completed_at", "failed_at", "request_counts",
            "output_file_id", "error_file_id",
        }},
    )


def _parse_fine_tune_job(data: Any, provider: str) -> FineTuneJob:
    """Convert a raw OpenAI fine-tuning job response into our normalised shape."""
    if not isinstance(data, dict):
        return FineTuneJob(provider=provider)
    hyper = data.get("hyperparameters", {}) or {}
    if not isinstance(hyper, dict):
        hyper = {}
    error = data.get("error", {}) or {}
    if not isinstance(error, dict):
        error = {}
    trained_tokens = data.get("trained_tokens")
    if not isinstance(trained_tokens, int):
        trained_tokens = None
    finished_at = data.get("finished_at")
    if not isinstance(finished_at, int):
        finished_at = None
    return FineTuneJob(
        id=str(data.get("id", "")),
        object=str(data.get("object", "fine_tuning.job")),
        model=str(data.get("model", "")),
        created_at=int(data.get("created_at", 0)),
        finished_at=finished_at,
        fine_tuned_model=str(data.get("fine_tuned_model", "")),
        status=str(data.get("status", "")),
        training_file=str(data.get("training_file", "")),
        validation_file=str(data.get("validation_file", "")),
        hyperparameters={str(k): v for k, v in hyper.items()},
        trained_tokens=trained_tokens,
        error={str(k): v for k, v in error.items()},
        provider=provider,
    )


def _parse_response_object(data: Any, provider: str) -> ResponseObject:
    """Convert a raw OpenAI Responses API payload into our normalised shape."""
    if not isinstance(data, dict):
        return ResponseObject(provider=provider, raw={"_raw": data})
    output = data.get("output", []) or []
    if not isinstance(output, list):
        output = []
    output_text = ""
    for item in output:
        if isinstance(item, dict):
            for block in item.get("content", []) or []:
                if isinstance(block, dict) and block.get("type") == "output_text":
                    output_text += str(block.get("text", ""))
    usage = data.get("usage", {}) or {}
    if not isinstance(usage, dict):
        usage = {}
    error = data.get("error")
    if error is not None and not isinstance(error, dict):
        error = {"message": str(error)}
    return ResponseObject(
        id=str(data.get("id", "")),
        object=str(data.get("object", "response")),
        created_at=int(data.get("created_at", 0)),
        status=str(data.get("status", "")),
        output=[dict(item) for item in output if isinstance(item, dict)],
        output_text=output_text,
        usage={str(k): v for k, v in usage.items()},
        model=str(data.get("model", "")),
        error=error,
        provider=provider,
        raw=dict(data),
    )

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
from encre.utils.types import BatchObject, DecisionAnswer, DecisionResponse, FileObject, FineTuneJob, ImageGenerationResponse, ImageResult, RealtimeSession, ResponseObject, VideoGenerationResponse, VideoResult


class _MultimodalParsersMixin:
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


_VIDEO_STATUS_MAP = {
    "queued": "queued",
    "pending": "queued",
    "submitted": "queued",
    "in_progress": "in_progress",
    "running": "in_progress",
    "processing": "in_progress",
    "completed": "completed",
    "succeeded": "completed",
    "success": "completed",
    "failed": "failed",
    "error": "failed",
    "cancelled": "cancelled",
    "canceled": "cancelled",
}


def _normalize_video_status(raw: Any, done: bool = False) -> str:
    if done:
        return "completed"
    value = str(raw or "").strip().lower()
    return _VIDEO_STATUS_MAP.get(value, value or "queued")


def _parse_video_object(
    data: dict[str, Any],
    *,
    provider: str,
    default_id: str = "",
) -> VideoGenerationResponse:
    """Normalise an OpenAI Videos object into VideoGenerationResponse."""
    if not isinstance(data, dict):
        return VideoGenerationResponse(
            id=default_id,
            status="failed",
            provider=provider,
            error={"message": "unexpected video response"},
        )
    status = _normalize_video_status(
        data.get("status", data.get("task_status")), bool(data.get("done"))
    )
    progress_raw = data.get("progress")
    progress: int | None = None
    if progress_raw is not None:
        try:
            progress = int(round(float(progress_raw)))
        except (TypeError, ValueError):
            progress = None
    results: list[VideoResult] = []
    raw_items = data.get("data")
    if not isinstance(raw_items, list):
        raw_items = data.get("video_result")
    if isinstance(raw_items, list):
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            results.append(
                VideoResult(
                    url=str(item.get("url", "")),
                    b64_data=str(item.get("b64_json", item.get("b64_data", ""))),
                    mime_type=str(item.get("mime_type", "video/mp4")),
                    model=str(item.get("model", data.get("model", ""))),
                )
            )
    elif isinstance(data.get("video"), dict):
        item = data["video"]
        results.append(
            VideoResult(
                url=str(item.get("url", "")),
                b64_data=str(item.get("b64_json", item.get("b64_data", ""))),
                mime_type=str(item.get("mime_type", "video/mp4")),
                model=str(item.get("model", data.get("model", ""))),
            )
        )
    error = data.get("error")
    if not isinstance(error, dict) and error:
        error = {"message": str(error)}
    metadata = {
        key: value
        for key, value in data.items()
        if key not in {"id", "object", "status", "progress", "data", "error", "model", "created_at", "completed_at"}
    }
    return VideoGenerationResponse(
        id=str(data.get("id") or data.get("name") or data.get("request_id") or default_id),
        status=status,
        progress=progress,
        created=int(data.get("created_at", data.get("created", 0)) or 0),
        completed=int(data.get("completed_at", 0) or 0),
        model=str(data.get("model", "")),
        provider=provider,
        data=results,
        error=error if isinstance(error, dict) else None,
        metadata=metadata,
    )


def _normalize_decisions(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate and normalise tool-level decision questions."""
    if not isinstance(questions, list) or not questions:
        raise ValueError("decisions require at least one question")
    normalized: list[dict[str, Any]] = []
    for idx, raw in enumerate(questions):
        if not isinstance(raw, dict):
            raise ValueError(f"question #{idx} must be an object")
        name = str(raw.get("name", "")).strip()
        if not name:
            raise ValueError(f"question #{idx} requires a name")
        qtype = str(raw.get("type", "")).strip().lower()
        if qtype not in {"predicate", "choice", "score"}:
            raise ValueError(
                f"question '{name}' has unsupported type '{qtype}'; "
                "expected predicate, choice or score"
            )
        instructions = str(
            raw.get("instructions", raw.get("description", raw.get("text", "")))
        ).strip()
        item: dict[str, Any] = {
            "name": name,
            "type": qtype,
            "instructions": instructions,
        }
        if qtype == "choice":
            raw_choices = raw.get("choices", raw.get("options"))
            if isinstance(raw_choices, dict):
                raw_choices = [
                    {"value": key, "description": value}
                    for key, value in raw_choices.items()
                ]
            if not isinstance(raw_choices, list) or len(raw_choices) < 2:
                raise ValueError(f"choice question '{name}' requires at least two choices")
            choices: list[dict[str, str]] = []
            for choice in raw_choices:
                if isinstance(choice, dict):
                    value = str(choice.get("value", choice.get("label", ""))).strip()
                    description = str(choice.get("description", "")).strip()
                else:
                    value = str(choice).strip()
                    description = ""
                if not value:
                    raise ValueError(f"choice question '{name}' has an empty choice value")
                choices.append({"value": value, "description": description})
            item["choices"] = choices
        if qtype == "score":
            raw_levels = raw.get("levels", raw.get("criteria"))
            if isinstance(raw_levels, dict):
                raw_levels = [
                    {"label": key, "description": value}
                    for key, value in raw_levels.items()
                ]
            if not isinstance(raw_levels, list) or len(raw_levels) < 2:
                raise ValueError(f"score question '{name}' requires at least two levels")
            levels: list[dict[str, str]] = []
            for level in raw_levels:
                if isinstance(level, dict):
                    label = str(level.get("label", level.get("value", ""))).strip()
                    description = str(level.get("description", "")).strip()
                else:
                    label = str(level).strip()
                    description = ""
                if not label:
                    raise ValueError(f"score question '{name}' has an empty level label")
                levels.append({"label": label, "description": description})
            item["levels"] = levels
        normalized.append(item)
    return normalized


def _build_openai_decision_payload(
    model: str,
    state: str,
    questions: list[dict[str, Any]],
    *,
    images: list[str] | None = None,
    extra_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload_questions: list[dict[str, Any]] = []
    for item in questions:
        question: dict[str, Any] = {
            "name": item["name"],
            "type": item["type"],
        }
        if item["instructions"]:
            question["instructions"] = item["instructions"]
        if item["type"] == "choice":
            question["choices"] = item["choices"]
        elif item["type"] == "score":
            question["levels"] = item["levels"]
        payload_questions.append(question)
    payload: dict[str, Any] = {
        "model": model,
        "questions": payload_questions,
    }
    if images:
        content: list[dict[str, Any]] = [{"type": "input_text", "text": state}]
        for image in images:
            image_url = image if image.startswith(("data:", "http://", "https://")) else (
                f"data:image/png;base64,{image}"
            )
            content.append({"type": "input_image", "image_url": image_url})
        payload["input"] = [{"role": "user", "content": content}]
    else:
        payload["input"] = state
    if extra_params:
        payload.update(extra_params)
    return payload


def _build_systemone_payload(
    model: str,
    state: str,
    questions: list[dict[str, Any]],
    *,
    images: list[str] | None = None,
    keep_alive: Any = None,
    extra_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload_questions: dict[str, Any] = {}
    for item in questions:
        question: dict[str, Any] = {
            "type": "noul" if item["type"] == "predicate" else item["type"],
            "instructions": item["instructions"],
        }
        if item["type"] == "choice":
            question["criteria"] = {
                choice["value"]: choice["description"] or None
                for choice in item["choices"]
            }
        elif item["type"] == "score":
            question["criteria"] = [
                level["description"] or level["label"] for level in item["levels"]
            ]
        payload_questions[item["name"]] = question
    payload: dict[str, Any] = {
        "model": model,
        "state": state,
        "questions": payload_questions,
    }
    if images:
        payload["images"] = [
            image.split(",", 1)[1] if image.startswith("data:") else image
            for image in images
        ]
    if keep_alive is not None:
        payload["keep_alive"] = keep_alive
    if extra_params:
        payload.update(extra_params)
    return payload


def _decision_answer_from_value(
    name: str,
    qtype: str,
    value: Any,
) -> DecisionAnswer:
    raw = value if isinstance(value, dict) else {}
    raw_type = str(raw.get("type", "")).strip().lower()
    if not qtype and raw_type:
        qtype = "predicate" if raw_type == "noul" else raw_type
    elif raw_type == "noul":
        qtype = "predicate"
    if raw_type == "refusal":
        return DecisionAnswer(name=name, type="refusal", answer=None, confidence=None, raw=raw)
    confidence: float | None = None
    if "noul" in raw and isinstance(raw.get("noul"), (int, float)):
        answer: Any = raw["noul"]
        confidence = float(raw["noul"])
    elif isinstance(value, dict):
        for key in ("confidence",):
            raw_conf = raw.get(key)
            if isinstance(raw_conf, (int, float)):
                confidence = float(raw_conf)
                break
        if "answer" in raw:
            answer = raw["answer"]
        elif "predicate" in raw:
            answer = raw["predicate"]
        elif "probability" in raw:
            answer = raw["probability"]
            if confidence is None:
                confidence = float(raw["probability"])
        elif "choice" in raw:
            answer = raw["choice"]
        elif "value" in raw:
            answer = raw["value"]
        elif "score" in raw:
            answer = raw["score"]
            if confidence is None:
                confidence = float(raw["score"])
        else:
            answer = raw
    else:
        answer = value
    if confidence is None and "probability" in raw and isinstance(raw.get("probability"), (int, float)):
        confidence = float(raw["probability"])
    if confidence is None and qtype == "predicate" and isinstance(answer, bool):
        confidence = 1.0 if answer else 0.0
    return DecisionAnswer(
        name=name,
        type=qtype,
        answer=answer,
        confidence=confidence,
        raw=raw,
    )


def _parse_decision_response(
    data: dict[str, Any],
    *,
    model: str,
    provider: str,
) -> DecisionResponse:
    answers: list[DecisionAnswer] = []
    raw_answers = data.get("answers", {}) if isinstance(data, dict) else {}
    if isinstance(raw_answers, dict):
        for name, value in raw_answers.items():
            qtype = ""
            if isinstance(value, dict):
                qtype = str(value.get("type", ""))
            answers.append(_decision_answer_from_value(str(name), qtype, value))
    elif isinstance(raw_answers, list):
        for item in raw_answers:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", item.get("id", "")))
            qtype = str(item.get("type", ""))
            answers.append(_decision_answer_from_value(name, qtype, item))
    return DecisionResponse(
        model=str(data.get("model", model)) if isinstance(data, dict) else model,
        provider=provider,
        answers=answers,
        usage=data.get("usage", {}) if isinstance(data, dict) else {},
        raw=data if isinstance(data, dict) else {},
    )

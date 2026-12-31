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

"""Platform API tools: Files, Batches, Fine-tuning and decision models.

Each action checks the active backend's declared capability and calls the
matching backend method with the backend's real contract (local files are
resolved to base64 before upload; batch requests are serialised by the
backend's ``create_batch(requests=...)``).
"""

import base64
import json
import mimetypes
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from encre.pluginapi.media import BatchRequest, FineTuneHyperparameters
from encre.pluginapi.tools import build_tool
from encre.pluginapi.web import request as http_request


def _get_backend() -> Any:
    from encre.pluginapi.runtime import resolve_loop

    loop = resolve_loop()
    return getattr(loop, "backend", None) if loop is not None else None


_SUPPORT_CHECKERS = {
    "files": lambda b: getattr(b, "supports_files", None),
    "batch": lambda b: getattr(b, "supports_batch", None),
    "fine_tuning": lambda b: getattr(b, "supports_fine_tuning", None),
    "decisions": lambda b: getattr(b, "supports_decisions", None),
}


def _supports(backend: Any, flag: str) -> bool:
    resolve = _SUPPORT_CHECKERS.get(flag)
    checker = resolve(backend) if resolve is not None else None
    if callable(checker):
        try:
            return bool(checker())
        except Exception:
            return False
    return False


def _serialize(result: Any) -> str:
    if is_dataclass(result):
        return json.dumps(asdict(result), indent=2, ensure_ascii=False, default=str)
    if hasattr(result, "to_dict"):
        return json.dumps(result.to_dict(), indent=2, ensure_ascii=False, default=str)
    if isinstance(result, str):
        return result
    return json.dumps(result, indent=2, ensure_ascii=False, default=str)


async def _download_bytes(url: str) -> tuple[bytes, str]:
    response = await http_request("GET", url, timeout=60)
    fallback = mimetypes.guess_type(url.rsplit("/", 1)[-1])[0] or "application/octet-stream"
    mime = fallback
    for key, value in response.headers.items():
        if key.lower() == "content-type" and value:
            mime = value.split(";", 1)[0].strip() or fallback
            break
    return response.body, mime


async def _resolve_upload(value: str, purpose: str) -> tuple[str, str, str]:
    raw = (value or "").strip()
    if not raw:
        raise ValueError("file is required")
    if raw.startswith("data:"):
        header, _, payload = raw.partition(",")
        mime = header[5:].split(";", 1)[0] or "application/octet-stream"
        return payload.strip(), "upload.bin", mime
    if raw.startswith(("http://", "https://")):
        data, mime = await _download_bytes(raw)
        return base64.b64encode(data).decode("ascii"), raw.rsplit("/", 1)[-1] or "upload.bin", mime
    path = Path(raw)
    if path.is_file():
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return base64.b64encode(path.read_bytes()).decode("ascii"), path.name, mime
    mime = "application/jsonl" if purpose in {"batch", "fine-tune"} else "application/octet-stream"
    return raw, "upload.jsonl" if purpose in {"batch", "fine-tune"} else "upload.bin", mime


async def _file_upload_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "files"):
        return "Error: The active backend does not support the Files API."
    try:
        purpose = str(kwargs.get("purpose", "assistants"))
        content_b64, filename, mime = await _resolve_upload(str(kwargs.get("file", "")), purpose)
        result = await backend.upload_file(
            filename=filename,
            content_b64=content_b64,
            purpose=purpose,
            mime_type=str(kwargs.get("mime_type", mime)),
        )
        return _serialize(result)
    except Exception as exc:
        return f"Error uploading file: {exc}"


async def _file_list_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "files"):
        return "Error: The active backend does not support the Files API."
    try:
        result = await backend.list_files(limit=int(kwargs.get("limit", 100)))
        return _serialize(result)
    except Exception as exc:
        return f"Error listing files: {exc}"


async def _file_retrieve_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "files"):
        return "Error: The active backend does not support the Files API."
    try:
        result = await backend.retrieve_file(file_id=str(kwargs.get("file_id", "")))
        return _serialize(result)
    except Exception as exc:
        return f"Error retrieving file: {exc}"


async def _file_delete_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "files"):
        return "Error: The active backend does not support the Files API."
    try:
        result = await backend.delete_file(file_id=str(kwargs.get("file_id", "")))
        deleted = bool(getattr(result, "deleted", result))
        return json.dumps({"deleted": deleted}, indent=2)
    except Exception as exc:
        return f"Error deleting file: {exc}"


async def _file_download_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "files") or not hasattr(backend, "download_file"):
        return "Error: The active backend does not support file downloads."
    try:
        file_id = str(kwargs.get("file_id", ""))
        result = await backend.download_file(file_id=file_id)
        save_path = kwargs.get("save_path")
        if save_path:
            path = Path(str(save_path)).expanduser()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(base64.b64decode(result.content_b64))
            return json.dumps(
                {
                    "file_id": result.file_id,
                    "saved_to": str(path),
                    "bytes": path.stat().st_size,
                    "mime_type": result.mime_type,
                },
                indent=2,
            )
        return _serialize(result)
    except Exception as exc:
        return f"Error downloading file: {exc}"


async def _file_api_execute(**kwargs: Any) -> str:
    action = str(kwargs.get("action", ""))
    if action == "upload":
        return await _file_upload_execute(**kwargs)
    if action == "list":
        return await _file_list_execute(**kwargs)
    if action == "retrieve":
        return await _file_retrieve_execute(**kwargs)
    if action == "delete":
        return await _file_delete_execute(**kwargs)
    if action == "download":
        return await _file_download_execute(**kwargs)
    return f"Error: Unknown file_api action '{action}'."


def _parse_batch_requests(value: Any) -> list[BatchRequest]:
    items = value
    if isinstance(value, str):
        items = json.loads(value)
    if not isinstance(items, list) or not items:
        raise ValueError("batch create requires a non-empty requests array")
    parsed: list[BatchRequest] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"request #{idx} must be an object")
        parsed.append(
            BatchRequest(
                custom_id=str(item.get("custom_id", f"request-{idx}")),
                method=str(item.get("method", "POST")),
                url=str(item.get("url", "")),
                body=item.get("body", {}),
            )
        )
    return parsed


async def _batch_create_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "batch"):
        return "Error: The active backend does not support the Batch API."
    try:
        requests = _parse_batch_requests(kwargs.get("requests", []))
        result = await backend.create_batch(
            requests=requests,
            endpoint=str(kwargs.get("endpoint", "/v1/chat/completions")),
            completion_window=str(kwargs.get("completion_window", "24h")),
            metadata=kwargs.get("metadata") or None,
        )
        return _serialize(result)
    except Exception as exc:
        return f"Error creating batch: {exc}"


async def _batch_retrieve_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "batch"):
        return "Error: The active backend does not support the Batch API."
    try:
        result = await backend.retrieve_batch(batch_id=str(kwargs.get("batch_id", "")))
        return _serialize(result)
    except Exception as exc:
        return f"Error retrieving batch: {exc}"


async def _batch_list_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "batch"):
        return "Error: The active backend does not support the Batch API."
    try:
        result = await backend.list_batches(limit=int(kwargs.get("limit", 20)))
        return _serialize(result)
    except Exception as exc:
        return f"Error listing batches: {exc}"


async def _batch_cancel_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "batch"):
        return "Error: The active backend does not support the Batch API."
    try:
        result = await backend.cancel_batch(batch_id=str(kwargs.get("batch_id", "")))
        return _serialize(result)
    except Exception as exc:
        return f"Error cancelling batch: {exc}"


async def _batch_api_execute(**kwargs: Any) -> str:
    action = str(kwargs.get("action", ""))
    if action == "create":
        return await _batch_create_execute(**kwargs)
    if action == "retrieve":
        return await _batch_retrieve_execute(**kwargs)
    if action == "list":
        return await _batch_list_execute(**kwargs)
    if action == "cancel":
        return await _batch_cancel_execute(**kwargs)
    return f"Error: Unknown batch_api action '{action}'."


def _parse_hyperparameters(value: Any) -> FineTuneHyperparameters | None:
    if not value:
        return None
    data = json.loads(value) if isinstance(value, str) else value
    if not isinstance(data, dict):
        raise ValueError("hyperparameters must be an object")
    return FineTuneHyperparameters(
        n_epochs=data.get("n_epochs", "auto"),
        batch_size=data.get("batch_size", "auto"),
        learning_rate_multiplier=data.get("learning_rate_multiplier", "auto"),
    )


async def _finetune_create_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "fine_tuning"):
        return "Error: The active backend does not support fine-tuning."
    try:
        result = await backend.create_fine_tuning_job(
            training_file=str(kwargs.get("training_file", "")),
            model=str(kwargs.get("model", "")),
            hyperparameters=_parse_hyperparameters(kwargs.get("hyperparameters")),
            validation_file=kwargs.get("validation_file") or None,
            suffix=kwargs.get("suffix") or None,
        )
        return _serialize(result)
    except Exception as exc:
        return f"Error creating fine-tuning job: {exc}"


async def _finetune_retrieve_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "fine_tuning"):
        return "Error: The active backend does not support fine-tuning."
    try:
        result = await backend.retrieve_fine_tuning_job(job_id=str(kwargs.get("job_id", "")))
        return _serialize(result)
    except Exception as exc:
        return f"Error retrieving fine-tuning job: {exc}"


async def _finetune_list_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "fine_tuning"):
        return "Error: The active backend does not support fine-tuning."
    try:
        result = await backend.list_fine_tuning_jobs(limit=int(kwargs.get("limit", 20)))
        return _serialize(result)
    except Exception as exc:
        return f"Error listing fine-tuning jobs: {exc}"


async def _finetune_cancel_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "fine_tuning"):
        return "Error: The active backend does not support fine-tuning."
    try:
        result = await backend.cancel_fine_tuning_job(job_id=str(kwargs.get("job_id", "")))
        return _serialize(result)
    except Exception as exc:
        return f"Error cancelling fine-tuning job: {exc}"


async def _finetune_events_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "fine_tuning"):
        return "Error: The active backend does not support fine-tuning."
    try:
        result = await backend.list_fine_tuning_events(
            job_id=str(kwargs.get("job_id", "")),
            limit=int(kwargs.get("limit", 20)),
        )
        return _serialize(result)
    except Exception as exc:
        return f"Error listing fine-tuning events: {exc}"


async def _finetune_api_execute(**kwargs: Any) -> str:
    action = str(kwargs.get("action", ""))
    if action == "create":
        return await _finetune_create_execute(**kwargs)
    if action == "retrieve":
        return await _finetune_retrieve_execute(**kwargs)
    if action == "list":
        return await _finetune_list_execute(**kwargs)
    if action == "cancel":
        return await _finetune_cancel_execute(**kwargs)
    if action == "events":
        return await _finetune_events_execute(**kwargs)
    return f"Error: Unknown fine_tuning_api action '{action}'."


def _resolve_decision_images(images: Any) -> list[str] | None:
    if not images:
        return None
    items = images
    if isinstance(images, str):
        stripped = images.strip()
        if stripped.startswith("["):
            items = json.loads(stripped)
        else:
            items = [stripped]
    if not isinstance(items, list):
        raise ValueError("images must be an array of image paths, URLs, data URIs or base64")
    resolved: list[str] = []
    for item in items:
        value = str(item).strip()
        if value.startswith("data:"):
            resolved.append(value)
        elif value.startswith(("http://", "https://")):
            data, mime = _download_bytes(value)
            encoded = base64.b64encode(data).decode("ascii")
            resolved.append(f"data:{mime or 'image/png'};base64,{encoded}")
        else:
            path = Path(value)
            if path.is_file():
                mime = mimetypes.guess_type(path.name)[0] or "image/png"
                encoded = base64.b64encode(path.read_bytes()).decode("ascii")
                resolved.append(f"data:{mime};base64,{encoded}")
            else:
                resolved.append(value)
    return resolved


async def _decide_execute(**kwargs: Any) -> str:
    backend = _get_backend()
    if backend is None or not _supports(backend, "decisions"):
        return "Error: The active backend does not support decision models."
    try:
        questions = kwargs.get("questions", [])
        if isinstance(questions, str):
            questions = json.loads(questions)
        result = await backend.create_decision(
            state=str(kwargs.get("state", "")),
            questions=questions,
            model=kwargs.get("model") or None,
            images=_resolve_decision_images(kwargs.get("images")),
            keep_alive=kwargs.get("keep_alive"),
        )
        return _serialize(result)
    except Exception as exc:
        return f"Error evaluating decisions: {exc}"


file_api_tool = build_tool(
    name="file_api",
    description=(
        "Upload, list, retrieve, download or delete provider files via the "
        "active backend's Files API."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["upload", "list", "retrieve", "delete", "download"]},
            "file": {"type": "string", "description": "Local path, URL, data URI or base64 content for upload."},
            "file_id": {"type": "string", "description": "File id for retrieve/delete/download."},
            "purpose": {"type": "string", "default": "assistants", "description": "Upload purpose (assistants, batch, fine-tune, vision)."},
            "mime_type": {"type": "string", "description": "Optional MIME type override."},
            "limit": {"type": "integer", "default": 100},
            "save_path": {"type": "string", "description": "For download: optional local path to save the decoded file."},
        },
        "required": ["action"],
    },
    execute=_file_api_execute,
    intents=["general", "data"],
    category="data",
    is_concurrency_safe=True,
)

batch_api_tool = build_tool(
    name="batch_api",
    description=(
        "Create, retrieve, list or cancel asynchronous batch jobs. The backend "
        "serialises requests into its own batch format (OpenAI JSONL, Anthropic "
        "Messages Batches, Gemini batchGenerateContent)."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["create", "retrieve", "list", "cancel"]},
            "requests": {
                "type": "array",
                "description": "Batch requests; each item is {custom_id, method, url, body}.",
                "items": {
                    "type": "object",
                    "properties": {
                        "custom_id": {"type": "string"},
                        "method": {"type": "string", "default": "POST"},
                        "url": {"type": "string"},
                        "body": {"type": "object"},
                    },
                },
            },
            "endpoint": {"type": "string", "default": "/v1/chat/completions"},
            "completion_window": {"type": "string", "default": "24h"},
            "metadata": {"type": "object"},
            "batch_id": {"type": "string", "description": "Batch id for retrieve/cancel."},
            "limit": {"type": "integer", "default": 20},
        },
        "required": ["action"],
    },
    execute=_batch_api_execute,
    intents=["general", "data"],
    category="data",
    is_concurrency_safe=True,
)

fine_tune_api_tool = build_tool(
    name="fine_tuning_api",
    description=(
        "Create, retrieve, list, cancel or inspect events for fine-tuning jobs "
        "on backends that support fine-tuning (OpenAI native)."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["create", "retrieve", "list", "cancel", "events"]},
            "training_file": {"type": "string", "description": "Training file id for create."},
            "validation_file": {"type": "string", "description": "Optional validation file id."},
            "model": {"type": "string", "description": "Base model id for create."},
            "suffix": {"type": "string", "description": "Optional suffix for the fine-tuned model name."},
            "hyperparameters": {"type": "object", "description": "Optional {n_epochs, batch_size, learning_rate_multiplier}."},
            "job_id": {"type": "string", "description": "Job id for retrieve/cancel/events."},
            "limit": {"type": "integer", "default": 20},
        },
        "required": ["action"],
    },
    execute=_finetune_api_execute,
    intents=["general", "data"],
    category="data",
    is_concurrency_safe=True,
)

decide_tool = build_tool(
    name="decide",
    description=(
        "Evaluate typed questions against a state string using a decision model. "
        "Question types: predicate (boolean), choice (pick one from choices), score "
        "(rate on ordered levels). Supported by OpenAI Decisions API, Ollama/"
        "llama.cpp System One, and LM Studio."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "state": {"type": "string", "description": "Context text the decisions are evaluated against."},
            "questions": {
                "type": "array",
                "description": "Typed questions to answer.",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "type": {"type": "string", "enum": ["predicate", "choice", "score"]},
                        "instructions": {"type": "string"},
                        "choices": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "value": {"type": "string"},
                                    "description": {"type": "string"},
                                },
                                "required": ["value"],
                            },
                        },
                        "levels": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "label": {"type": "string"},
                                    "description": {"type": "string"},
                                },
                                "required": ["label"],
                            },
                        },
                    },
                    "required": ["name", "type"],
                },
            },
            "model": {"type": "string", "description": "Optional decision model id."},
            "images": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Optional image paths, URLs, data URIs or base64 (System One).",
            },
            "keep_alive": {"type": ["string", "integer", "number"], "description": "Optional model keep_alive (Ollama)."},
        },
        "required": ["state", "questions"],
    },
    execute=_decide_execute,
    intents=["general", "data"],
    category="data",
    is_concurrency_safe=True,
)

__all__ = ["file_api_tool", "batch_api_tool", "fine_tune_api_tool", "decide_tool"]
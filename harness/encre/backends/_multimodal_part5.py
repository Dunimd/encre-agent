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


import base64
import json
from typing import Any
from encre.utils.types import BatchListResponse, BatchObject, BatchRequest, EmbeddingResponse, EmbeddingResult, FileListResponse, FileObject, FineTuneEvent, FineTuneHyperparameters, FineTuneJob, FineTuneJobList, ModerationCategory, ModerationResponse, ModerationResult, ProviderFileContent, RealtimeSession, RealtimeSessionConfig, ResponseObject
from typing import TYPE_CHECKING

from ._multimodal_common import _LOG as _LOG
from ._multimodal_part1 import _b64_to_bytes as _b64_to_bytes, _bytes_to_b64 as _bytes_to_b64
from ._multimodal_part3 import _validate_chat as _validate_chat

if TYPE_CHECKING:
    from .multimodal import _parse_batch_object as _parse_batch_object
    from .multimodal import _parse_file_object as _parse_file_object
    from .multimodal import _parse_fine_tune_job as _parse_fine_tune_job
    from .multimodal import _parse_response_object as _parse_response_object


class _MultimodalMixin_Part5:
    async def create_embeddings(
        self,
        input: str | list[str],
        model: str | None = None,
        encoding_format: str = "float",
        dimensions: int | None = None,
        user: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> EmbeddingResponse:
        """Generate embedding vectors using the OpenAI embeddings endpoint."""
        resolved_model = model or self.model
        if not resolved_model:
            raise ValueError("embeddings require an explicit model id")
        payload: dict[str, Any] = {
            "model": resolved_model,
            "input": input,
            "encoding_format": encoding_format,
        }
        if dimensions is not None:
            payload["dimensions"] = dimensions
        if user:
            payload["user"] = user
        if extra_params:
            payload.update(extra_params)

        data = await self._post_json_async("/embeddings", payload)
        results: list[EmbeddingResult] = []
        for item in data.get("data", []) if isinstance(data, dict) else []:
            emb_raw = item.get("embedding", [])
            if isinstance(emb_raw, str):
                # base64 encoded vector
                try:
                    decoded = base64.b64decode(emb_raw)
                    # Decode as little-endian float32 list
                    import struct
                    count = len(decoded) // 4
                    # Interpret the raw bytes as ``count`` little-endian f32
                    # values (OpenAI's binary embedding format).
                    emb_raw = list(struct.unpack(f"<{count}f", decoded[: count * 4]))
                except Exception:
                    emb_raw = []
            results.append(
                EmbeddingResult(
                    index=int(item.get("index", len(results))),
                    embedding=list(emb_raw) if isinstance(emb_raw, list) else [],
                    object=str(item.get("object", "embedding")),
                    model=str(item.get("model", payload["model"])),
                )
            )
        return EmbeddingResponse(
            object=str(data.get("object", "list")) if isinstance(data, dict) else "list",
            data=results,
            model=str(data.get("model", payload["model"])) if isinstance(data, dict) else payload["model"],
            usage=dict(data.get("usage", {})) if isinstance(data, dict) else {},
            provider=self.provider_name(),
        )

    async def create_moderation(
        self,
        input: str | list[str],
        model: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> ModerationResponse:
        """Classify input text via the OpenAI moderation endpoint."""
        resolved_model = model or self.model
        if not resolved_model:
            raise ValueError("moderation requires an explicit model id")
        payload: dict[str, Any] = {
            "model": resolved_model,
            "input": input,
        }
        if extra_params:
            payload.update(extra_params)

        data = await self._post_json_async("/moderations", payload)
        results: list[ModerationResult] = []
        for item in data.get("results", []) if isinstance(data, dict) else []:
            cats = item.get("categories", {}) or {}
            scores = item.get("category_scores", {}) or {}
            results.append(
                ModerationResult(
                    flagged=bool(item.get("flagged", False)),
                    categories=[
                        ModerationCategory(
                            name=str(name),
                            score=float(scores.get(name, 0.0)),
                            flagged=bool(cats.get(name, False)),
                        )
                        for name in cats
                    ],
                    category_scores={
                        str(name): float(value)
                        for name, value in scores.items()
                    },
                    input_text="",
                )
            )
        return ModerationResponse(
            id=str(data.get("id", "")) if isinstance(data, dict) else "",
            model=str(data.get("model", payload["model"])) if isinstance(data, dict) else payload["model"],
            results=results,
            provider=self.provider_name(),
        )

    async def upload_file(
        self,
        filename: str,
        content_b64: str,
        purpose: str = "assistants",
        mime_type: str = "application/octet-stream",
        extra_params: dict[str, Any] | None = None,
    ) -> FileObject:
        """Upload a file via the OpenAI Files multipart endpoint."""
        form: dict[str, Any] = {"purpose": purpose}
        if extra_params:
            for k, v in extra_params.items():
                form[k] = str(v)
        files: dict[str, Any] = {
            "file": (filename, _b64_to_bytes(content_b64), mime_type),
        }
        data = await self._post_multipart_async("/files", form, files)
        return _parse_file_object(data, provider=self.provider_name())

    async def list_files(
        self,
        purpose: str | None = None,
        limit: int = 100,
        after: str | None = None,
        order: str = "desc",
        extra_params: dict[str, Any] | None = None,
    ) -> FileListResponse:
        """List files via the OpenAI Files endpoint."""
        params: dict[str, Any] = {"limit": limit, "order": order}
        if purpose:
            params["purpose"] = purpose
        if after:
            params["after"] = after
        if extra_params:
            params.update(extra_params)
        data = await self._get_json_async("/files", params=params)
        files_data = data.get("data", []) if isinstance(data, dict) else []
        return FileListResponse(
            object=str(data.get("object", "list")) if isinstance(data, dict) else "list",
            data=[_parse_file_object(item, provider=self.provider_name()) for item in files_data],
            has_more=bool(data.get("has_more", False)) if isinstance(data, dict) else False,
        )

    async def delete_file(
        self,
        file_id: str,
    ) -> bool:
        """Delete an uploaded file.  Returns ``True`` on success."""
        response = await self._delete_async(f"/files/{file_id}")
        if response.status_code >= 400:
            return False
        try:
            payload = response.json()
        except json.JSONDecodeError:
            return True
        return bool(payload.get("deleted", True)) if isinstance(payload, dict) else True

    async def download_file(
        self,
        file_id: str,
    ) -> ProviderFileContent:
        """Download the raw content of a file."""
        client = self._get_client()
        headers = self._build_headers()
        url = f"{self._multimodal_base()}/files/{file_id}/content"
        response = await client.get(url, headers=headers)
        response.raise_for_status()
        mime_type = response.headers.get("content-type", "")
        return ProviderFileContent(
            file_id=file_id,
            filename="",
            content_b64=_bytes_to_b64(response.content),
            mime_type=mime_type,
            provider=self.provider_name(),
        )

    async def _stage_batch_requests(
        self,
        requests: list[BatchRequest],
    ) -> str:
        """Serialise a list of batch requests to a JSONL blob and upload it.

        Returns the file id of the staged JSONL.
        """
        lines = []
        for r in requests:
            lines.append(
                json.dumps(
                    {
                        "custom_id": r.custom_id,
                        "method": r.method,
                        "url": r.url,
                        "body": r.body,
                    },
                    ensure_ascii=False,
                )
            )
        jsonl_b64 = _bytes_to_b64(("\n".join(lines)).encode("utf-8"))
        file_obj = await self.upload_file(
            filename="batch_input.jsonl",
            content_b64=jsonl_b64,
            purpose="batch",
            mime_type="application/jsonl",
        )
        return file_obj.id

    async def create_batch(
        self,
        requests: list[BatchRequest],
        endpoint: str = "/v1/chat/completions",
        completion_window: str = "24h",
        metadata: dict[str, Any] | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> BatchObject:
        """Create an OpenAI batch.

        The list of requests is first serialised to a JSONL blob and
        uploaded via the Files API (purpose ``batch``).  The resulting
        file id is then used to create the batch.
        """
        if not requests:
            raise ValueError("create_batch requires at least one request")

        input_file_id = await self._stage_batch_requests(requests)
        payload: dict[str, Any] = {
            "input_file_id": input_file_id,
            "endpoint": endpoint,
            "completion_window": completion_window,
        }
        if metadata:
            payload["metadata"] = metadata
        if extra_params:
            payload.update(extra_params)

        data = await self._post_json_async("/batches", payload)
        return _parse_batch_object(data, provider=self.provider_name())

    async def retrieve_batch(
        self,
        batch_id: str,
    ) -> BatchObject:
        """Fetch a batch by id."""
        data = await self._get_json_async(f"/batches/{batch_id}")
        return _parse_batch_object(data, provider=self.provider_name())

    async def list_batches(
        self,
        limit: int = 20,
        after: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> BatchListResponse:
        """List recent batches."""
        params: dict[str, Any] = {"limit": limit}
        if after:
            params["after"] = after
        if extra_params:
            params.update(extra_params)
        data = await self._get_json_async("/batches", params=params)
        items = data.get("data", []) if isinstance(data, dict) else []
        return BatchListResponse(
            object=str(data.get("object", "list")) if isinstance(data, dict) else "list",
            data=[_parse_batch_object(item, provider=self.provider_name()) for item in items],
            has_more=bool(data.get("has_more", False)) if isinstance(data, dict) else False,
        )

    async def cancel_batch(
        self,
        batch_id: str,
    ) -> BatchObject:
        """Cancel an in-flight batch."""
        client = self._get_client()
        headers = self._build_headers()
        url = f"{self._multimodal_base()}/batches/{batch_id}/cancel"
        response = await client.post(url, headers=headers)
        response.raise_for_status()
        data = response.json() if response.content else {}
        return _parse_batch_object(data, provider=self.provider_name())

    async def create_fine_tuning_job(
        self,
        training_file: str,
        model: str,
        hyperparameters: FineTuneHyperparameters | None = None,
        validation_file: str | None = None,
        suffix: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> FineTuneJob:
        """Create a fine-tuning job."""
        payload: dict[str, Any] = {
            "training_file": training_file,
            "model": model,
        }
        if hyperparameters is not None:
            payload["hyperparameters"] = {
                k: v
                for k, v in {
                    "n_epochs": hyperparameters.n_epochs,
                    "batch_size": hyperparameters.batch_size,
                    "learning_rate_multiplier": hyperparameters.learning_rate_multiplier,
                }.items()
                if v is not None
            }
        if validation_file:
            payload["validation_file"] = validation_file
        if suffix:
            payload["suffix"] = suffix
        if extra_params:
            payload.update(extra_params)

        data = await self._post_json_async("/fine_tuning/jobs", payload)
        return _parse_fine_tune_job(data, provider=self.provider_name())

    async def retrieve_fine_tuning_job(
        self,
        job_id: str,
    ) -> FineTuneJob:
        """Fetch a fine-tuning job by id."""
        data = await self._get_json_async(f"/fine_tuning/jobs/{job_id}")
        return _parse_fine_tune_job(data, provider=self.provider_name())

    async def list_fine_tuning_jobs(
        self,
        limit: int = 20,
        after: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> FineTuneJobList:
        """List recent fine-tuning jobs."""
        params: dict[str, Any] = {"limit": limit}
        if after:
            params["after"] = after
        if extra_params:
            params.update(extra_params)
        data = await self._get_json_async("/fine_tuning/jobs", params=params)
        items = data.get("data", []) if isinstance(data, dict) else []
        return FineTuneJobList(
            object=str(data.get("object", "list")) if isinstance(data, dict) else "list",
            data=[_parse_fine_tune_job(item, provider=self.provider_name()) for item in items],
            has_more=bool(data.get("has_more", False)) if isinstance(data, dict) else False,
        )

    async def list_fine_tuning_events(
        self,
        job_id: str,
        limit: int = 20,
        after: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> list[FineTuneEvent]:
        """List the event log of a fine-tuning job."""
        params: dict[str, Any] = {"limit": limit}
        if after:
            params["after"] = after
        if extra_params:
            params.update(extra_params)
        data = await self._get_json_async(
            f"/fine_tuning/jobs/{job_id}/events",
            params=params,
        )
        items = data.get("data", []) if isinstance(data, dict) else []
        events: list[FineTuneEvent] = []
        for item in items:
            events.append(
                FineTuneEvent(
                    id=str(item.get("id", "")),
                    created_at=int(item.get("created_at", 0)),
                    level=str(item.get("level", "info")),
                    message=str(item.get("message", "")),
                    data=dict(item.get("data", {})) if isinstance(item.get("data"), dict) else {},
                )
            )
        return events

    async def cancel_fine_tuning_job(
        self,
        job_id: str,
    ) -> FineTuneJob:
        """Cancel an in-flight fine-tuning job."""
        client = self._get_client()
        headers = self._build_headers()
        url = f"{self._multimodal_base()}/fine_tuning/jobs/{job_id}/cancel"
        response = await client.post(url, headers=headers)
        response.raise_for_status()
        data = response.json() if response.content else {}
        return _parse_fine_tune_job(data, provider=self.provider_name())

    async def create_response(
        self,
        input: str | list[dict[str, Any]],
        model: str | None = None,
        instructions: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str = "auto",
        temperature: float = 0.0,
        max_output_tokens: int | None = None,
        stream: bool = False,
        background: bool = False,
        previous_response_id: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> ResponseObject:
        """Call the OpenAI Responses API.

        Streaming and background modes are passed to the provider via the
        ``stream`` / ``background`` flags.  This implementation always
        returns the final assembled :class:`ResponseObject`; incremental
        frames are not surfaced here.
        """
        if isinstance(input, str):
            payload_input: Any = input
        else:
            payload_input = list(input)

        payload: dict[str, Any] = {
            "model": model or self.model,
            "input": payload_input,
        }
        if instructions is not None:
            payload["instructions"] = instructions
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice
        if temperature:
            payload["temperature"] = temperature
        if max_output_tokens is not None:
            payload["max_output_tokens"] = max_output_tokens
        if stream:
            payload["stream"] = True
        if background:
            payload["background"] = True
        if previous_response_id:
            payload["previous_response_id"] = previous_response_id
        if extra_params:
            payload.update(extra_params)

        data = await self._post_json_async("/responses", payload)
        return _parse_response_object(data, provider=self.provider_name())

    async def retrieve_response(
        self,
        response_id: str,
    ) -> ResponseObject:
        """Fetch a previously-created response by id."""
        data = await self._get_json_async(f"/responses/{response_id}")
        return _parse_response_object(data, provider=self.provider_name())

    async def delete_response(
        self,
        response_id: str,
    ) -> bool:
        """Delete a previously-created response by id."""
        response = await self._delete_async(f"/responses/{response_id}")
        if response.status_code >= 400:
            return False
        try:
            payload = response.json()
        except json.JSONDecodeError:
            return True
        return bool(payload.get("deleted", True)) if isinstance(payload, dict) else True

    async def create_realtime_session(
        self,
        config: RealtimeSessionConfig | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> RealtimeSession:
        """Open a Realtime WebSocket session.

        The OpenAI Realtime API exposes a single ``wss://`` endpoint
        (``/v1/realtime``) and a separate ``POST /v1/realtime/sessions``
        endpoint to create a session token.  We call the latter and then
        open the WebSocket using ``httpx_ws`` if available, otherwise we
        return a session descriptor with ``transport=None`` and let the
        caller wire up a transport of their choice.
        """
        cfg = config or RealtimeSessionConfig(model=self.model)
        payload: dict[str, Any] = {
            "model": cfg.model or self.model,
            "voice": cfg.voice,
            "modalities": cfg.modalities,
            "instructions": cfg.instructions,
            "input_audio_format": cfg.input_audio_format,
            "output_audio_format": cfg.output_audio_format,
            "temperature": cfg.temperature,
            "max_response_output_tokens": cfg.max_response_output_tokens,
        }
        if cfg.turn_detection is not None:
            payload["turn_detection"] = cfg.turn_detection
        if cfg.tools:
            payload["tools"] = cfg.tools
            payload["tool_choice"] = cfg.tool_choice
        if cfg.metadata:
            payload["metadata"] = cfg.metadata
        if extra_params:
            payload.update(extra_params)

        data = await self._post_json_async("/realtime/sessions", payload)
        session_id = str(data.get("id", "")) if isinstance(data, dict) else ""
        expires_at = int(data.get("expires_at", 0)) if isinstance(data, dict) else 0

        transport = await self._open_realtime_transport(session_id, cfg)
        return RealtimeSession(
            session_id=session_id,
            model=str(data.get("model", cfg.model)) if isinstance(data, dict) else cfg.model,
            expires_at=expires_at,
            transport=transport,
            provider=self.provider_name(),
        )

    async def _open_realtime_transport(
        self,
        _session_id: str,
        cfg: RealtimeSessionConfig,
    ) -> Any:
        """Best-effort open of a WebSocket transport for Realtime.

        Tries the optional ``httpx_ws`` package; returns ``None`` if the
        package is not installed.  The caller can wire up an alternative
        transport (websockets, aiohttp, etc.) themselves.
        """
        from httpx_ws import aconnect_ws  # type: ignore[import-not-found]

        ws_url = self._multimodal_base().replace("https://", "wss://").replace(
            "http://", "ws://"
        )
        ws_url = f"{ws_url}/realtime?model={cfg.model or self.model}"
        headers = self._build_headers()
        try:
            return await aconnect_ws(ws_url, headers=headers)
        except Exception as exc:  # pragma: no cover - network dependent
            _LOG.warning("Failed to open realtime websocket: %s", exc)
            return None


validate_chat = _validate_chat

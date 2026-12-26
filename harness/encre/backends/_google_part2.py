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
from collections.abc import AsyncGenerator
from typing import Any
from encre.backends.base import normalize_usage
from encre.utils.tokens import estimate_tokens
from encre.utils.types import BackendEvent, create_backend_error, create_backend_finish, create_backend_text, create_backend_thinking, create_backend_tool_call, create_backend_tool_call_delta

from ._google_common import logger as logger


class _GoogleBackend_Part2:
    async def _do_non_stream(self, url: str, body: dict[str, Any]) -> AsyncGenerator[BackendEvent]:
        """Execute a single non-streaming request to Gemini API."""
        resp = await self._client.post(url, json=body)
        resp.raise_for_status()

        data = resp.json()
        candidates = data.get("candidates", [])
        if not candidates:
            prompt_feedback = data.get("promptFeedback", {})
            block_reason = prompt_feedback.get("blockReason", "unknown")
            yield create_backend_error(f"Gemini blocked: {block_reason}")
            return

        candidate = candidates[0]
        finish_reason = candidate.get("finishReason", "STOP")
        mapped_reason = self._map_finish_reason(finish_reason)

        content = candidate.get("content", {})
        parts = content.get("parts", [])

        tool_call_buffers: dict[int, dict[str, Any]] = {}
        current_idx = 0

        for part in parts:
            # Gemini 2.5 emits {"thought": "..."} or
            # {"text": "...", "thought": true}; Gemini 3.0 uses
            # {"reasoning_text": "..."} or thought-flagged text parts.
            if part.get("thought") is True and isinstance(part.get("text"), str):
                yield create_backend_thinking(part["text"])
            elif isinstance(part.get("thought"), str) and part["thought"]:
                yield create_backend_thinking(part["thought"])
            elif isinstance(part.get("reasoning_text"), str) and part["reasoning_text"]:
                yield create_backend_thinking(part["reasoning_text"])
            elif "text" in part:
                yield create_backend_text(part["text"])
            elif "functionCall" in part:
                fc = part["functionCall"]
                buf_idx = current_idx
                current_idx += 1
                name = fc.get("name", "")
                args = fc.get("args", {})
                args_str = json.dumps(args) if isinstance(args, dict) else str(args)
                tool_call_buffers[buf_idx] = {
                    "id": f"call_{buf_idx}",
                    "name": name,
                    "arguments": args_str,
                }
                yield create_backend_tool_call_delta(buf_idx, "name", name)
                yield create_backend_tool_call_delta(buf_idx, "arguments", args_str)

        for idx in sorted(tool_call_buffers.keys()):
            buf = tool_call_buffers[idx]
            yield create_backend_tool_call(
                id=buf["id"],
                name=buf["name"],
                arguments=buf["arguments"],
            )

        usage_meta = data.get("usageMetadata", {})
        _usage = None
        if usage_meta:
            # Gemini implicit caching: cachedContentTokenCount is the
            # portion of promptTokenCount served from cache.
            _usage = normalize_usage({
                "input_tokens": usage_meta.get("promptTokenCount", 0),
                "output_tokens": usage_meta.get("candidatesTokenCount", 0),
                "cachedContentTokenCount": usage_meta.get("cachedContentTokenCount", 0) or 0,
            })
        yield create_backend_finish(mapped_reason, usage=_usage)

    def _map_finish_reason(self, reason: str) -> str:
        """Map Google finish reasons to unified finish reasons.

        Google uses uppercase finish reasons (STOP, MAX_TOKENS, SAFETY, etc.)
        which are mapped to the unified format used by the agent loop.

        Args:
            reason: Google's finish reason string.

        Returns:
            A unified finish reason string (``"stop"``, ``"max_tokens"``, ``"error"``).
        """
        mapping = {
            "STOP": "stop",
            "MAX_TOKENS": "max_tokens",
            "SAFETY": "error",
            "RECITATION": "error",
            "MALFORMED_FUNCTION_CALL": "error",
            "OTHER": "stop",
        }
        return mapping.get(reason, "stop")

    def context_window_size(self) -> int:
        """Return the context window from the user's model registry.

        No built-in model table or model-name heuristic is consulted.  When
        the registry has no entry the protocol default is used; an explicit
        per-model value is applied by the factory when configured.
        """
        try:
            from encre.backends.registry import resolve_model_info

            info = resolve_model_info(self.model, provider="google")
            if info is not None and getattr(info, "context_window", 0):
                return int(info.context_window)
        except Exception as exc:
            logger.debug("context_window lookup failed for google backend: %s", exc)
        return super().context_window_size()

    def count_tokens(self, text: str) -> int:
        """Count tokens through the shared estimator (encre.utils.tokens).

        One implementation serves every backend: native Rust tokenizer
        first, tiktoken fallback, char/4 last.  For exact Gemini counts,
        use the Cloud AI API ``countTokens`` endpoint.
        """
        if not text:
            return 0
        return estimate_tokens(text, model=self.model)

    async def list_models(self) -> list[str]:
        """Fetch available models from Google's models endpoint.

        Returns a list of model names available to the API key.
        Results are cached for 5 minutes.
        """
        import time

        now = time.time()
        cache_key = f"google:{self.api_key[:8] if self.api_key else 'noauth'}"
        if (
            hasattr(self, "_models_cache")
            and hasattr(self, "_models_cache_ts")
            and cache_key == getattr(self, "_models_cache_key", "")
            and now - self._models_cache_ts < 300
        ):
            return self._models_cache  # type: ignore[attr-defined]

        try:
            url = f"{self.base_url}/models?key={self.api_key}"
            resp = await self._client.get(url)
            resp.raise_for_status()
            data = resp.json()
            models: list[str] = []
            for item in data.get("models", []):
                name = item.get("name", "")
                if name:
                    name = name.replace("models/", "")
                    models.append(name)
            models.sort()
        except Exception:
            models = []

        self._models_cache = models
        self._models_cache_ts = now
        self._models_cache_key = cache_key
        return models

    def supports_thinking(self) -> bool:
        """Gemini 2.5 models support thinking/reasoning tokens."""
        return True

    def supports_embeddings(self) -> bool:
        return True

    def supports_files(self) -> bool:
        return True

    def supports_batch(self) -> bool:
        return True

    def supports_fine_tuning(self) -> bool:
        return True

    def supports_realtime(self) -> bool:
        return True

    def supports_vision_input(self) -> bool:
        return True

    async def create_embeddings(
        self,
        input: str | list[str],
        model: str | None = None,
        _encoding_format: str = "float",
        dimensions: int | None = None,
        _user: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ):
        """Generate embedding vectors via ``models/{model}:batchEmbedContents``."""
        from encre.utils.types import EmbeddingResponse, EmbeddingResult

        if isinstance(input, str):
            inputs = [{"content": {"parts": [{"text": input}]}}]
        else:
            inputs = [{"content": {"parts": [{"text": x}]}} for x in input]

        if dimensions is not None:
            for item in inputs:
                item["outputDimensionality"] = dimensions  # type: ignore[assignment]

        payload: dict[str, Any] = {"requests": inputs}
        if extra_params:
            payload.update(extra_params)

        model_name = model or self.model
        if not model_name:
            raise ValueError("embeddings require an explicit model id")
        url = f"{self.base_url}/models/{model_name}:batchEmbedContents"
        response = await self._client.post(url, params={"key": self.api_key}, json=payload)
        response.raise_for_status()
        data = response.json() if response.content else {}
        embeddings_raw = data.get("embeddings", []) or []

        results: list[EmbeddingResult] = []
        for idx, item in enumerate(embeddings_raw):
            values = item.get("values", []) if isinstance(item, dict) else []
            stats = item.get("statistics", {}) if isinstance(item, dict) else {}
            results.append(
                EmbeddingResult(
                    index=int(item.get("index", idx)) if isinstance(item, dict) else idx,
                    embedding=list(values),
                    object="embedding",
                    model=model_name,
                )
            )
            _ = stats  # currently unused; reserved for future use

        return EmbeddingResponse(
            object="list",
            data=results,
            model=model_name,
            provider="google",
            usage={},
        )

    async def upload_file(
        self,
        filename: str,
        content_b64: str,
        purpose: str = "",
        mime_type: str = "application/octet-stream",
        extra_params: dict[str, Any] | None = None,
    ):
        """Upload a file via the Gemini Files API (resumable upload)."""
        from encre.utils.types import FileObject

        content = base64.b64decode(content_b64)
        num_bytes = len(content)

        # Step 1: initiate resumable upload.
        start_url = f"{self.base_url}/upload/v1beta/files"
        start_headers = {
            "X-Goog-Upload-Protocol": "resumable",
            "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(num_bytes),
            "X-Goog-Upload-Header-Content-Type": mime_type,
            "Content-Type": "application/json",
        }
        start_body: dict[str, Any] = {"file": {"display_name": filename}}
        if extra_params:
            start_body["file"].update(extra_params)

        resp = await self._client.post(
            start_url,
            params={"key": self.api_key},
            headers=start_headers,
            json=start_body,
        )
        resp.raise_for_status()
        upload_url = resp.headers.get("X-Goog-Upload-URL")
        if not upload_url:
            raise RuntimeError("Google Files API did not return an X-Goog-Upload-URL header")

        # Step 2: upload the bytes.
        upload_headers = {
            "Content-Length": str(num_bytes),
            "X-Goog-Upload-Offset": "0",
            "X-Goog-Upload-Command": "upload, finalize",
        }
        resp = await self._client.post(upload_url, headers=upload_headers, content=content)
        resp.raise_for_status()
        payload = resp.json() if resp.content else {}
        file_obj = payload.get("file", payload) if isinstance(payload, dict) else {}

        return FileObject(
            id=str(file_obj.get("name", "")),
            object="file",
            bytes=int(file_obj.get("size_bytes", num_bytes)),
            created_at=0,
            filename=str(file_obj.get("display_name", filename)),
            purpose=purpose,
            mime_type=mime_type,
            provider="google",
            metadata={
                k: v
                for k, v in file_obj.items()
                if k
                not in {
                    "name",
                    "size_bytes",
                    "display_name",
                    "mime_type",
                }
            }
            if isinstance(file_obj, dict)
            else {},
        )

    async def list_files(
        self,
        _purpose: str | None = None,
        limit: int = 100,
        _after: str | None = None,
        _order: str = "desc",
        extra_params: dict[str, Any] | None = None,
    ):
        """List files via the Gemini Files API."""
        from encre.utils.types import FileListResponse, FileObject

        params: dict[str, Any] = {"pageSize": min(int(limit), 100)}
        if extra_params:
            params.update(extra_params)
        url = f"{self.base_url}/files"
        response = await self._client.get(url, params={"key": self.api_key, **params})
        response.raise_for_status()
        data = response.json() if response.content else {}
        items = data.get("files", []) or []
        files: list[FileObject] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            files.append(
                FileObject(
                    id=str(item.get("name", "")),
                    object="file",
                    bytes=int(item.get("size_bytes", 0)),
                    created_at=0,
                    filename=str(item.get("display_name", "")),
                    mime_type=str(item.get("mime_type", "")),
                    provider="google",
                    metadata={
                        k: v
                        for k, v in item.items()
                        if k
                        not in {
                            "name",
                            "size_bytes",
                            "display_name",
                            "mime_type",
                        }
                    },
                )
            )
        return FileListResponse(object="list", data=files, has_more=False)

    async def retrieve_file(
        self,
        file_id: str,
    ):
        """Fetch a file's metadata."""
        from encre.utils.types import FileObject

        url = f"{self.base_url}/{file_id}"
        response = await self._client.get(url, params={"key": self.api_key})
        response.raise_for_status()
        data = response.json() if response.content else {}
        return FileObject(
            id=str(data.get("name", file_id)),
            object="file",
            bytes=int(data.get("size_bytes", 0)),
            created_at=0,
            filename=str(data.get("display_name", "")),
            mime_type=str(data.get("mime_type", "")),
            provider="google",
            metadata={
                k: v
                for k, v in data.items()
                if k
                not in {
                    "name",
                    "size_bytes",
                    "display_name",
                    "mime_type",
                }
            }
            if isinstance(data, dict)
            else {},
        )

    async def delete_file(
        self,
        file_id: str,
    ) -> bool:
        """Delete an uploaded file by id."""
        url = f"{self.base_url}/{file_id}"
        response = await self._client.delete(url, params={"key": self.api_key})
        return not response.status_code >= 400

    async def create_batch(
        self,
        requests,
        endpoint: str = "/v1/models/{model}:generateContent",
        completion_window: str = "24h",
        metadata: dict[str, Any] | None = None,
        extra_params: dict[str, Any] | None = None,
    ):
        """Create a Gemini batch via ``batches`` endpoint."""
        from encre.utils.types import BatchObject

        batch_requests: list[dict[str, Any]] = []
        for r in requests:
            batch_requests.append(
                {
                    "request": r.body,
                    "metadata": {"custom_id": r.custom_id},
                }
            )

        model_name = self.model
        if not model_name:
            raise ValueError("batch jobs require an explicit model id")
        # Resolve a placeholder in the endpoint URL.
        resolved_endpoint = endpoint.format(model=model_name)
        payload: dict[str, Any] = {
            "batch": {
                "display_name": f"batch-{int(__import__('time').time())}",
                "input_config": {
                    "requests": {
                        "requests": batch_requests,
                    },
                },
            }
        }
        if metadata:
            payload["batch"]["metadata"] = metadata
        if extra_params:
            payload["batch"].update(extra_params)

        url = f"{self.base_url}/models/{model_name}:batchGenerateContent"
        response = await self._client.post(url, params={"key": self.api_key}, json=payload)
        response.raise_for_status()
        data = response.json() if response.content else {}
        metadata_block = data.get("metadata", {}) if isinstance(data, dict) else {}
        return BatchObject(
            id=str(metadata_block.get("name", "")),
            object="batch",
            status=str(metadata_block.get("state", "")),
            endpoint=resolved_endpoint,
            input_file_id="",
            completion_window=completion_window,
            created_at=0,
            expires_at=0,
            request_counts={},
            output_file_id="",
            error_file_id="",
            provider="google",
            metadata={
                k: v
                for k, v in metadata_block.items()
                if k
                not in {
                    "name",
                    "state",
                }
            }
            if isinstance(metadata_block, dict)
            else {},
        )

    async def create_fine_tuning_job(
        self,
        training_file: str,
        model: str,
        hyperparameters=None,
        validation_file: str | None = None,
        suffix: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ):
        """Create a Gemini supervised fine-tuning job."""
        from encre.utils.types import FineTuneJob

        tuned_model_name = f"tunedModels/{suffix or 'encre-tuned'}-{int(__import__('time').time())}"
        payload: dict[str, Any] = {
            "baseModel": f"models/{model}",
            "tunedModelDisplayName": suffix or "encre-tuned-model",
            "trainingDataUri": training_file,
            "tuningSpec": {
                "hyperparameters": {},
            },
        }
        if hyperparameters is not None:
            hparams: dict[str, Any] = {}
            if hyperparameters.n_epochs not in (None, "auto"):
                hparams["epochCount"] = int(hyperparameters.n_epochs)
            if hyperparameters.batch_size not in (None, "auto"):
                hparams["batchSize"] = int(hyperparameters.batch_size)
            if hyperparameters.learning_rate_multiplier not in (None, "auto"):
                hparams["learningRate"] = float(hyperparameters.learning_rate_multiplier)
            payload["tuningSpec"]["hyperparameters"] = hparams  # type: ignore[assignment]
        if validation_file:
            payload["validationDataUri"] = validation_file
        if extra_params:
            payload.update(extra_params)

        url = f"{self.base_url}/tunedModels"
        response = await self._client.post(url, params={"key": self.api_key}, json=payload)
        response.raise_for_status()
        data = response.json() if response.content else {}
        return FineTuneJob(
            id=str(data.get("name", tuned_model_name)),
            object="fine_tuning.job",
            model=str(data.get("baseModel", model)),
            created_at=0,
            fine_tuned_model=str(data.get("name", tuned_model_name)),
            status=str(data.get("state", "")),
            training_file=training_file,
            validation_file=validation_file or "",
            hyperparameters={},
            trained_tokens=None,
            error={},
            provider="google",
        )

    async def _open_gemini_live_transport(self, _model_name, _cfg, _extra_params):
        ws_url = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
        from httpx_ws import aconnect_ws  # type: ignore[import-not-found]

        try:
            return await aconnect_ws(
                ws_url,
                params={"key": self.api_key},
                headers={"Content-Type": "application/json"},
            )
        except Exception:
            return None

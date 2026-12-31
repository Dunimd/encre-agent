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

    async def _fetch_model_entries(self) -> list[dict[str, Any]]:
        """Fetch and cache Google's raw /models entries (5-minute TTL)."""
        import time

        now = time.time()
        cache_key = f"google:{self.api_key[:8] if self.api_key else 'noauth'}"
        if (
            hasattr(self, "_model_entries_cache")
            and hasattr(self, "_model_entries_cache_ts")
            and cache_key == getattr(self, "_model_entries_cache_key", "")
            and now - self._model_entries_cache_ts < 300
        ):
            return self._model_entries_cache  # type: ignore[attr-defined]

        entries: list[dict[str, Any]] = []
        try:
            url = f"{self.base_url}/models?key={self.api_key}"
            resp = await self._client.get(url)
            resp.raise_for_status()
            raw = resp.json().get("models", [])
            entries = [item for item in raw if isinstance(item, dict)]
        except Exception:
            entries = []

        self._model_entries_cache = entries
        self._model_entries_cache_ts = now
        self._model_entries_cache_key = cache_key
        return entries

    async def list_models(self) -> list[str]:
        """Return available model names from Google's models endpoint."""
        entries = await self._fetch_model_entries()
        return sorted(
            name for e in entries
            if (name := str(e.get("name", "")).replace("models/", ""))
        )

    async def probe_context_window(self) -> int:
        """Read the model's input token limit from Google's models metadata.

        Reuses the cached model list first, then falls back to the single-model
        endpoint; uses the shared metadata parser and finally
        :meth:`context_window_size`.
        """
        try:
            entries = await self._fetch_model_entries()
            item = next(
                (e for e in entries
                 if str(e.get("name", "")).replace("models/", "") == self.model),
                None,
            )
            value = self._extract_context_window(item)
            if value > 0:
                return value
            from urllib.parse import quote

            resp = await self._client.get(
                f"{self.base_url}/models/{quote(self.model, safe='')}?key={self.api_key}"
            )
            if resp.status_code < 400:
                value = self._extract_context_window(resp.json())
                if value > 0:
                    return value
        except Exception:
            logger.debug("context window metadata probe failed", exc_info=True)
        return self.context_window_size()

    def supports_thinking(self) -> bool:
        """Gemini 2.5 models support thinking/reasoning tokens."""
        return True

    def supports_embeddings(self) -> bool:
        return True

    def supports_image_generation(self) -> bool:
        return True

    def supports_image_edit(self) -> bool:
        return True

    def supports_text_to_speech(self) -> bool:
        return True

    def supports_video_generation(self) -> bool:
        return True

    def supports_files(self) -> bool:
        return True

    def supports_batch(self) -> bool:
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
        model_id = model_name.removeprefix("models/")
        # Gemini's batchEmbedContents requires the model id on every request
        # item as well as on the URL (official REST contract).
        for item in inputs:
            item.setdefault("model", f"models/{model_id}")
        url = f"{self.base_url}/models/{model_id}:batchEmbedContents"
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
        api_root = self.base_url
        for suffix in ("/v1beta", "/v1"):
            if api_root.endswith(suffix):
                api_root = api_root[: -len(suffix)]
                break
        start_url = f"{api_root}/upload/v1beta/files"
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

    async def download_file(
        self,
        file_id: str,
    ):
        """Download a Gemini file's raw bytes via ``alt=media``."""
        from encre.utils.types import ProviderFileContent

        params = {"key": self.api_key, "alt": "media"}
        url = f"{self.base_url}/{file_id}"
        response = await self._client.get(url, params=params)
        if response.status_code >= 400:
            alt_url = f"{self.base_url}/{file_id}:download"
            response = await self._client.get(alt_url, params=params)
        response.raise_for_status()
        mime = response.headers.get("content-type", "application/octet-stream").split(";")[0]
        return ProviderFileContent(
            file_id=file_id,
            filename=file_id.split("/")[-1],
            content_b64=base64.b64encode(response.content).decode("ascii"),
            mime_type=mime,
            provider="google",
        )

    async def _google_interaction(self, payload: dict[str, Any]) -> dict[str, Any]:
        """POST an Interactions API request and return the decoded body."""
        response = await self._client.post(
            f"{self.base_url}/interactions",
            params={"key": self.api_key},
            json=payload,
        )
        response.raise_for_status()
        return response.json() if response.content else {}

    async def _google_get_interaction(self, interaction_id: str) -> dict[str, Any]:
        """GET an Interactions API object by id."""
        response = await self._client.get(
            f"{self.base_url}/interactions/{interaction_id}",
            params={"key": self.api_key},
        )
        response.raise_for_status()
        return response.json() if response.content else {}

    @staticmethod
    def _google_aspect_ratio(size: str | None) -> str | None:
        if not size:
            return None
        if ":" in size:
            return size
        dims = size.lower().split("x")
        if len(dims) != 2:
            return None
        try:
            width, height = int(dims[0]), int(dims[1])
        except ValueError:
            return None
        return "16:9" if width >= height else "9:16"

    @staticmethod
    def _google_interaction_media(data: dict[str, Any], kind: str) -> list[dict[str, Any]]:
        """Collect ``image``/``audio``/``video`` content blocks from an Interaction."""
        blocks: list[dict[str, Any]] = []
        top = data.get(f"output_{kind}")
        if isinstance(top, dict):
            blocks.append(top)
        for step in data.get("steps", []) or []:
            if not isinstance(step, dict) or step.get("type") != "model_output":
                continue
            for block in step.get("content", []) or []:
                if isinstance(block, dict) and block.get("type") == kind:
                    blocks.append(block)
        return blocks

    @staticmethod
    def _google_default_media_model(
        explicit: str | None,
        current: str,
        keywords: tuple[str, ...],
        fallback: str,
    ) -> str:
        if explicit:
            return explicit
        if current and any(keyword in current.lower() for keyword in keywords):
            return current
        return fallback

    async def _gemini_image(
        self,
        prompt: str,
        model: str | None,
        *,
        image_b64: str | None = None,
        image_mime_type: str = "image/png",
        n: int = 1,
        size: str = "1024x1024",
        extra_params: dict[str, Any] | None = None,
    ):
        """Generate/edit images through the Gemini Interactions API."""
        from encre.utils.types import ImageGenerationResponse, ImageResult

        model_name = self._google_default_media_model(
            model,
            self.model,
            ("image", "banana"),
            "gemini-nano-banana-2.1",
        )
        if image_b64:
            input_value: Any = [
                {"type": "image", "mime_type": image_mime_type, "data": image_b64},
                {"type": "text", "text": prompt},
            ]
        else:
            input_value = prompt
        response_format: dict[str, Any] = {"type": "image", "mime_type": "image/png"}
        aspect = self._google_aspect_ratio(size)
        if aspect:
            response_format["aspect_ratio"] = aspect
        results: list[ImageResult] = []
        text_hint = ""
        for _ in range(max(1, int(n or 1))):
            payload: dict[str, Any] = {
                "model": model_name,
                "input": input_value,
                "response_format": dict(response_format),
            }
            if extra_params:
                payload.update(extra_params)
            data = await self._google_interaction(payload)
            for step in data.get("steps", []) or []:
                if not isinstance(step, dict) or step.get("type") != "model_output":
                    continue
                for block in step.get("content", []) or []:
                    if (
                        not text_hint
                        and isinstance(block, dict)
                        and block.get("type") == "text"
                        and block.get("text")
                    ):
                        text_hint = str(block["text"])
            for block in self._google_interaction_media(data, "image"):
                b64 = block.get("data") or block.get("b64_json")
                if b64:
                    results.append(
                        ImageResult(
                            b64_json=str(b64),
                            mime_type=str(block.get("mime_type", block.get("mimeType", "image/png"))),
                            model=model_name,
                        )
                    )
        if not results:
            raise RuntimeError(
                "Google image response contained no image data"
                + (f": {text_hint[:300]}" if text_hint else "")
            )
        return ImageGenerationResponse(
            data=results,
            provider="google",
            model=model_name,
        )

    async def generate_image(
        self,
        prompt: str,
        model: str | None = None,
        n: int = 1,
        size: str = "1024x1024",
        quality: str = "standard",
        response_format: str = "b64_json",
        style: str | None = None,
        user: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ):
        """Generate images via a Gemini image model."""
        _ = (quality, response_format, style, user)
        return await self._gemini_image(
            prompt,
            model,
            n=n,
            size=size,
            extra_params=extra_params,
        )

    async def edit_image(
        self,
        prompt: str,
        image_b64: str,
        mask_b64: str | None = None,
        model: str | None = None,
        n: int = 1,
        size: str = "1024x1024",
        response_format: str = "b64_json",
        extra_params: dict[str, Any] | None = None,
    ):
        """Edit an image via a Gemini image model."""
        _ = (mask_b64, response_format)
        return await self._gemini_image(
            prompt,
            model,
            image_b64=image_b64,
            n=n,
            size=size,
            extra_params=extra_params,
        )

    async def create_speech(
        self,
        input: str,
        model: str | None = None,
        voice: str = "Kore",
        response_format: str = "pcm",
        speed: float = 1.0,
        instructions: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ):
        """Synthesise speech through the Gemini Interactions TTS API."""
        from encre.utils.types import AudioResult

        model_name = self._google_default_media_model(
            model,
            self.model,
            ("tts",),
            "gemini-3.8-flash-tts",
        )
        resolved_voice = voice or "Kore"
        text_block: dict[str, Any] = {"type": "text", "text": input}
        if instructions:
            text_block["annotations"] = [
                {
                    "type": "speech_metadata",
                    "style": instructions,
                }
            ]
        requested_format = (response_format or "wav").lower()
        if requested_format == "pcm":
            audio_format = "pcm"
            audio_mime = "audio/l16"
        elif requested_format in {"mp3", "ogg", "opus", "flac"}:
            audio_format = "wav"
            audio_mime = "audio/wav"
        else:
            audio_format = "wav"
            audio_mime = "audio/wav"
        payload: dict[str, Any] = {
            "model": model_name,
            "input": [
                {
                    "type": "user_input",
                    "content": [text_block],
                }
            ],
            "response_format": {
                "type": "audio",
                "mime_type": audio_mime,
                "sample_rate": 24000,
            },
            "generation_config": {
                "speech_config": [{"voice": resolved_voice}],
            },
        }
        if extra_params:
            payload.update(extra_params)
        data = await self._google_interaction(payload)
        for block in self._google_interaction_media(data, "audio"):
            encoded = block.get("data")
            if not encoded:
                continue
            mime = str(block.get("mime_type", block.get("mimeType", audio_mime)))
            fmt = "pcm" if ("L16" in mime or "pcm" in mime.lower()) else audio_format
            return AudioResult(
                audio_b64=str(encoded),
                audio_format=fmt,
                model=model_name,
                metadata={"mime_type": mime, "voice": resolved_voice, "speed": speed},
            )
        raise RuntimeError("Google TTS response contained no audio data")

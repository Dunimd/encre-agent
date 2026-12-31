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
from typing import Any


class _GoogleBackend_Part3:
    async def create_realtime_session(
        self,
        config=None,
        extra_params: dict[str, Any] | None = None,
    ):
        """Open a Gemini Live realtime session.

        Gemini Live uses a WebSocket protocol at
        ``wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent``.
        This implementation returns a session descriptor whose ``transport``
        is the websocket if ``websockets`` (or ``httpx_ws``) is installed;
        otherwise the caller must open the websocket themselves.
        """
        from encre.utils.types import RealtimeSession

        cfg = config
        if cfg is None:
            from encre.utils.types import RealtimeSessionConfig

            cfg = RealtimeSessionConfig(model=self.model)

        model_name = cfg.model or self.model
        if not model_name:
            raise ValueError("realtime sessions require an explicit model id")
        transport = await self._open_gemini_live_transport(model_name, cfg, extra_params)
        return RealtimeSession(
            session_id="",
            model=model_name,
            expires_at=0,
            transport=transport,
            provider="google",
        )

    async def close_realtime_session(
        self,
        session,
    ) -> None:
        transport = session.transport
        if transport is None:
            return
        close = getattr(transport, "aclose", None) or getattr(transport, "close", None)
        if close is None:
            return
        result = close()
        if hasattr(result, "__await__"):
            await result

    def supports_grounding(self) -> bool:
        """Gemini models support Google Search grounding."""
        return True

    async def generate_video(
        self,
        prompt: str,
        model: str | None = None,
        image_b64: str | None = None,
        image_mime_type: str = "image/png",
        size: str | None = None,
        seconds: int | None = None,
        extra_params: dict[str, Any] | None = None,
    ):
        """Start a Gemini Omni video generation through the Interactions API."""

        model_name = self._google_default_media_model(
            model,
            self.model,
            ("omni",),
            "gemini-omni-1.1-flash",
        )
        _ = seconds
        if image_b64:
            input_value: Any = [
                {"type": "image", "data": image_b64, "mime_type": image_mime_type},
                {"type": "text", "text": prompt},
            ]
        else:
            input_value = prompt
        response_format: dict[str, Any] = {"type": "video"}
        aspect = self._google_aspect_ratio(size)
        if aspect:
            response_format["aspect_ratio"] = aspect
        payload: dict[str, Any] = {
            "model": model_name,
            "input": input_value,
            "response_format": response_format,
        }
        if extra_params:
            payload.update(extra_params)
        if image_b64:
            generation_config = payload.setdefault("generation_config", {})
            if isinstance(generation_config, dict):
                video_config = generation_config.setdefault("video_config", {})
                if isinstance(video_config, dict):
                    video_config.setdefault("task", "image_to_video")
        data = await self._google_interaction(payload)
        result = self._parse_google_interaction_video(data, model=model_name)
        if result.status == "in_progress" and result.id:
            result.status = "queued"
        return result

    async def retrieve_video(
        self,
        video_id: str,
        model: str | None = None,
        download: bool = True,
        extra_params: dict[str, Any] | None = None,
    ):
        """Poll a Gemini Interactions video job and attach inline data when needed."""
        interaction_id = video_id.removeprefix("interactions/")
        data = await self._google_get_interaction(interaction_id)
        result = self._parse_google_interaction_video(data, model=model or self.model)
        if result.status == "completed" and download:
            for item in result.data:
                if item.b64_data or not item.url:
                    continue
                if item.url.startswith("http"):
                    dl = await self._client.get(
                        item.url,
                        params={"key": self.api_key} if "generativelanguage.googleapis.com" in item.url else None,
                        follow_redirects=True,
                    )
                    if dl.status_code < 400 and dl.content:
                        item.b64_data = base64.b64encode(dl.content).decode("ascii")
                        item.mime_type = dl.headers.get("content-type", "video/mp4").split(";")[0]
        if extra_params and not result.metadata:
            result.metadata = dict(extra_params)
        return result

    def _parse_google_interaction_video(self, data: dict[str, Any], *, model: str):
        """Convert an Interactions API video response into our normalised shape."""
        from encre.utils.types import VideoGenerationResponse, VideoResult

        if not isinstance(data, dict):
            return VideoGenerationResponse(
                status="failed",
                model=model,
                provider="google",
                error={"message": "unexpected Interactions API response"},
            )
        results: list[VideoResult] = []
        for block in self._google_interaction_media(data, "video"):
            b64 = block.get("data")
            uri = block.get("uri") or block.get("url")
            mime = str(block.get("mime_type", block.get("mimeType", "video/mp4")))
            if b64:
                results.append(
                    VideoResult(
                        b64_data=str(b64),
                        mime_type=mime,
                        model=model,
                    )
                )
            elif uri:
                results.append(VideoResult(url=str(uri), model=model))
        raw_status = str(data.get("status", "")).lower()
        status_map = {
            "completed": "completed",
            "failed": "failed",
            "cancelled": "failed",
            "canceled": "failed",
            "in_progress": "in_progress",
            "queued": "queued",
            "pending": "queued",
            "requires_action": "processing",
        }
        status = status_map.get(raw_status, "completed" if results else "in_progress")
        error = data.get("error")
        if error or status == "failed":
            return VideoGenerationResponse(
                id=str(data.get("id", "")),
                status="failed",
                model=model,
                provider="google",
                error=error if isinstance(error, dict) else {"message": str(error or "video generation failed")},
                metadata={"interaction": data},
            )
        return VideoGenerationResponse(
            id=str(data.get("id", "")),
            status=status,
            model=str(data.get("model") or model),
            provider="google",
            data=results if status == "completed" else [],
            metadata={"interaction": data},
        )

    async def retrieve_batch(self, batch_id: str):
        """Fetch a Gemini batch operation."""
        name = batch_id if batch_id.startswith("batches/") else f"batches/{batch_id}"
        response = await self._client.get(
            f"{self.base_url}/{name}",
            params={"key": self.api_key},
        )
        response.raise_for_status()
        data = response.json() if response.content else {}
        return self._parse_google_batch(data)

    async def list_batches(
        self,
        limit: int = 100,
        after: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ):
        """List Gemini batch operations."""
        from encre.utils.types import BatchListResponse

        params: dict[str, Any] = {"key": self.api_key, "pageSize": min(int(limit), 100)}
        if after:
            params["pageToken"] = after
        if extra_params:
            params.update(extra_params)
        response = await self._client.get(f"{self.base_url}/batches", params=params)
        response.raise_for_status()
        data = response.json() if response.content else {}
        items = data.get("batches") or data.get("operations") or []
        return BatchListResponse(
            object="list",
            data=[self._parse_google_batch(item) for item in items if isinstance(item, dict)],
            has_more=bool(data.get("nextPageToken")),
        )

    async def cancel_batch(self, batch_id: str):
        """Cancel a Gemini batch operation and return its latest state."""
        name = batch_id if batch_id.startswith("batches/") else f"batches/{batch_id}"
        response = await self._client.post(
            f"{self.base_url}/{name}:cancel",
            params={"key": self.api_key},
        )
        response.raise_for_status()
        latest = await self._client.get(
            f"{self.base_url}/{name}",
            params={"key": self.api_key},
        )
        if latest.status_code < 400 and latest.content:
            return self._parse_google_batch(latest.json())
        data = response.json() if response.content else {}
        return self._parse_google_batch(data)

    def _parse_google_batch(self, data: dict[str, Any]):
        from encre.utils.types import BatchObject

        metadata_block = data.get("metadata", {}) if isinstance(data.get("metadata"), dict) else {}
        stats = data.get("batchStats") or metadata_block.get("batchStats") or {}
        request_counts: dict[str, int] = {}
        if isinstance(stats, dict):
            mapping = {
                "requestCount": "total",
                "successfulRequestCount": "completed",
                "failedRequestCount": "failed",
                "pendingRequestCount": "pending",
            }
            for src, dst in mapping.items():
                try:
                    request_counts[dst] = int(stats.get(src, 0) or 0)
                except (TypeError, ValueError):
                    request_counts[dst] = 0
        state = str(
            data.get("state")
            or metadata_block.get("state")
            or ("completed" if data.get("done") else "running")
        )
        state = state.removeprefix("BATCH_STATE_").lower()
        return BatchObject(
            id=str(data.get("name") or metadata_block.get("name", "")),
            object="batch",
            status=state,
            endpoint="",
            input_file_id="",
            completion_window="",
            created_at=0,
            expires_at=0,
            request_counts=request_counts,
            provider="google",
            metadata={
                k: v
                for k, v in data.items()
                if k not in {"name", "state", "metadata", "batchStats"}
            },
        )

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

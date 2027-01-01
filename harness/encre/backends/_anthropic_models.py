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
from encre.backends.base import (
    NATIVE_COMPACTION_PROTOCOL_ANTHROPIC,
    find_native_compaction,
)
from encre.backends.multimodal import extract_image_source, extract_image_url, extract_media_source
from typing import TYPE_CHECKING

from ._anthropic_common import parse_anthropic_timestamp as _parse_anthropic_timestamp
from encre.logging_config import get_logger

if TYPE_CHECKING:
    from .anthropic import _parse_anthropic_batch as _parse_anthropic_batch


class _AnthropicModelsMixin:
    async def _fetch_model_entries(self) -> list[dict[str, Any]]:
        """Fetch and cache Anthropic's raw /models entries (5-minute TTL)."""
        import time

        now = time.time()
        cache_key = f"anthropic:{self.api_key[:8] if self.api_key else 'noauth'}"
        if (
            hasattr(self, "_model_entries_cache")
            and hasattr(self, "_model_entries_cache_ts")
            and cache_key == getattr(self, "_model_entries_cache_key", "")
            and now - self._model_entries_cache_ts < 300
        ):
            return self._model_entries_cache  # type: ignore[attr-defined]

        entries: list[dict[str, Any]] = []
        try:
            client = self._client
            if client is not None:
                resp = await client.get("/models")
                resp.raise_for_status()
                raw = resp.json().get("data", [])
                entries = [item for item in raw if isinstance(item, dict)]
        except Exception:
            entries = []

        self._model_entries_cache = entries
        self._model_entries_cache_ts = now
        self._model_entries_cache_key = cache_key
        return entries

    async def list_models(self) -> list[str]:
        """Return available model IDs from Anthropic's models endpoint."""
        entries = await self._fetch_model_entries()
        return sorted(str(e.get("id")) for e in entries if e.get("id"))

    async def probe_context_window(self) -> int:
        """Read the model's context window from Anthropic's Models API.

        Reuses the cached model list first, then falls back to the single-model
        endpoint (relays may expose only one of the two); uses the shared
        metadata parser and finally :meth:`context_window_size`.
        """
        try:
            entries = await self._fetch_model_entries()
            item = next((e for e in entries if e.get("id") == self.model), None)
            value = self._extract_context_window(item)
            if value > 0:
                return value
            client = self._client
            if client is not None:
                from urllib.parse import quote

                resp = await client.get(f"/models/{quote(self.model, safe='')}")
                if resp.status_code < 400:
                    value = self._extract_context_window(resp.json())
                    if value > 0:
                        return value
        except Exception:

            get_logger(__name__).debug("context window metadata probe failed", exc_info=True)
        return self.context_window_size()

    @staticmethod
    def _project_messages(
        messages: list[dict[str, Any]],
        *,
        native_scope: str = "",
        omit_thinking: bool = False,
    ) -> list[dict[str, Any]]:
        """Project the harness's OpenAI-format history into Anthropic blocks.

        The Messages API has no ``tool_calls`` / ``role: "tool"`` message
        shapes: assistant tool invocations must arrive as ``tool_use``
        content blocks and tool results as ``tool_result`` blocks inside a
        ``user`` message directly after them.  Thinking blocks are replayed
        with the server-issued signatures stored in ``reasoning_blocks`` --
        replaying thinking text alone (or with a stale signature) is a hard
        400, so a block without a usable signature is omitted.

        A provider-native compaction checkpoint owned by *native_scope* is
        replayed verbatim as the leading assistant message's single signed
        ``compaction`` block (the on-demand compaction API contract).
        Foreign checkpoints degrade to their readable summary content.

        Consecutive ``tool`` results are merged into one ``user`` turn and
        flushed before any following message, matching the API's strict
        block ordering.  ``image_url`` blocks pass through untouched for
        :meth:`_normalize_media_blocks` to convert afterwards.
        """
        out: list[dict[str, Any]] = []
        pending_tool_results: list[dict[str, Any]] = []

        def _flush_tool_results() -> None:
            if pending_tool_results:
                out.append({"role": "user", "content": list(pending_tool_results)})
                pending_tool_results.clear()

        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")

            record = find_native_compaction(
                msg,
                protocol=NATIVE_COMPACTION_PROTOCOL_ANTHROPIC,
                scope=native_scope,
            )
            block = record.get("block") if record is not None else None
            if (
                isinstance(block, dict)
                and block.get("type") == "compaction"
                and isinstance(block.get("content"), str)
                and block.get("content", "").strip()
                and isinstance(block.get("signature"), str)
                and block.get("signature", "").strip()
            ):
                _flush_tool_results()
                out.append({"role": "assistant", "content": [dict(block)]})
                continue

            if role == "tool":
                result_content = (
                    content
                    if isinstance(content, str)
                    else json.dumps(content or "", ensure_ascii=False)
                )
                # An empty tool_use_id is a hard 400 on the Messages API;
                # tombstone/recovery paths can synthesize tool results
                # before a real id exists, so placeholder ids keep the
                # request sendable (and the pair visibly broken instead
                # of crashing the whole turn).
                result_block: dict[str, Any] = {
                    "type": "tool_result",
                    "tool_use_id": msg.get("tool_call_id") or "toolu_missing_id",
                    "content": result_content,
                }
                if msg.get("is_error"):
                    result_block["is_error"] = True
                pending_tool_results.append(result_block)
                continue

            # A tool_result must directly follow its tool_use inside a user
            # turn -- flush before any other message shape lands.
            _flush_tool_results()

            if role == "assistant":
                blocks: list[dict[str, Any]] = []
                reasoning_blocks = [] if omit_thinking else msg.get("reasoning_blocks")
                if not reasoning_blocks and not omit_thinking:
                    reasoning_text = msg.get("reasoning_content", "")
                    reasoning_blocks = (
                        [{"text": reasoning_text, "signature": ""}] if reasoning_text else []
                    )
                for rb in reasoning_blocks:
                    if not isinstance(rb, dict):
                        continue
                    sig = rb.get("signature") or ""
                    if sig:
                        blocks.append(
                            {
                                "type": "thinking",
                                "thinking": rb.get("text") or "",
                                "signature": sig,
                            }
                        )
                text = (
                    content
                    if isinstance(content, str)
                    else "".join(
                        item.get("text", "")
                        for item in content
                        if isinstance(item, dict) and item.get("type") == "text"
                    )
                )
                if text:
                    blocks.append({"type": "text", "text": text})
                for tc in msg.get("tool_calls") or []:
                    func = tc.get("function") or {}
                    args = func.get("arguments", "")
                    if isinstance(args, str):
                        try:
                            args_obj: Any = json.loads(args) if args else {}
                        except ValueError:
                            args_obj = {"_raw": args}
                    else:
                        args_obj = args or {}
                    blocks.append(
                        {
                            "type": "tool_use",
                            "id": tc.get("id") or f"toolu_missing_{len(blocks)}",
                            "name": func.get("name", ""),
                            "input": args_obj,
                        }
                    )
                if blocks:
                    out.append({"role": "assistant", "content": blocks})
                continue

            # user (and any other role): normalize the content into blocks.
            if isinstance(content, str):
                norm: list[dict[str, Any]] = [{"type": "text", "text": content}] if content else []
            elif isinstance(content, list):
                norm = [item if isinstance(item, dict) else {"type": "text", "text": str(item)} for item in content]
            else:
                norm = [{"type": "text", "text": json.dumps(content) if content else ""}]
            if norm:
                out.append({"role": "user", "content": norm})

        _flush_tool_results()
        return out

    def _normalize_media_blocks(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Convert harness media blocks into native Anthropic blocks.

        The Messages API expects ``{"type": "image", "source": {...}}`` for
        images and ``{"type": "document", "source": {...}}`` for PDFs, while
        the harness lingua franca is the OpenAI-style ``image_url`` block plus
        a provider-agnostic ``media`` block.  Kinds missing from
        :attr:`multimodal_input_kinds` (audio/video for Claude) degrade to a
        text note instead of a 400.

        Non-mutating: messages without media blocks are returned as-is.
        """
        changed = False
        out: list[dict[str, Any]] = []
        for msg in messages:
            content = msg.get("content")
            if not (
                isinstance(content, list)
                and any(
                    isinstance(b, dict)
                    and b.get("type") in ("image_url", "media")
                    for b in content
                )
            ):
                out.append(msg)
                continue
            blocks: list[dict[str, Any]] = []
            for block in content:
                if isinstance(block, dict) and block.get("type") == "media":
                    media = extract_media_source(block)
                    if media is None:
                        blocks.append(
                            {"type": "text", "text": "[Attached media could not be decoded]"}
                        )
                        continue
                    media_type, payload = media
                    if (
                        media_type == "application/pdf"
                        and "pdf" in self.multimodal_input_kinds
                    ):
                        blocks.append({
                            "type": "document",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": base64.b64encode(payload).decode("ascii"),
                            },
                        })
                    else:
                        name = str(block.get("name") or "attachment")
                        blocks.append({
                            "type": "text",
                            "text": (
                                f"[Attached {name} ({media_type}) — this Claude model "
                                "accepts images and PDF documents, not audio or video. "
                                "If you need to inspect the file, use the available "
                                "file tools.]"
                            ),
                        })
                    continue
                if not (isinstance(block, dict) and block.get("type") == "image_url"):
                    blocks.append(block)
                    continue
                inline = extract_image_source(block)
                if inline is not None:
                    media_type, payload = inline
                    blocks.append({
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": media_type,
                            "data": base64.b64encode(payload).decode("ascii"),
                        },
                    })
                    continue
                remote = extract_image_url(block)
                if remote is not None:
                    blocks.append({
                        "type": "image",
                        "source": {"type": "url", "url": remote},
                    })
                    continue
                blocks.append(block)
            new_msg = dict(msg)
            new_msg["content"] = blocks
            out.append(new_msg)
            changed = True
        return out if changed else messages

    @staticmethod
    def _apply_prompt_caching(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Inject ``cache_control`` breakpoints for Anthropic prompt caching.

        Caches system messages and the last user message.  ``cache_control`` is
        only valid on ``text`` and ``tool_result`` content blocks -- images and
        other block types must be skipped.  This method walks content blocks in
        reverse to find the *last textual* block rather than blindly marking
        whatever happens to appear last in the list.

        Args:
            messages: The conversation history to annotate with cache breakpoints.

        Returns:
            A new message list with ``cache_control`` annotations added to
            system messages and the last user message's final text block.
        """
        # Valid block types for cache_control per Anthropic API docs.
        _cacheable_block_types = frozenset({"text", "tool_result"})

        result: list[dict[str, Any]] = []
        system_indices: list[int] = []
        last_user_idx: int | None = None

        for i, msg in enumerate(messages):
            if msg.get("role") == "system":
                system_indices.append(i)
            elif msg.get("role") == "user":
                last_user_idx = i

        for i, msg in enumerate(messages):
            msg_copy = dict(msg)
            should_cache = i in system_indices or i == last_user_idx

            if should_cache:
                content = msg_copy.get("content")
                if isinstance(content, str):
                    msg_copy["content"] = [{"type": "text", "text": content, "cache_control": {"type": "ephemeral"}}]
                elif isinstance(content, list):
                    blocks: list[dict[str, Any]] = []
                    cacheable_last_idx: int | None = None
                    for rev_j in range(len(content) - 1, -1, -1):
                        block_type = content[rev_j].get("type", "")
                        if block_type in _cacheable_block_types:
                            cacheable_last_idx = rev_j
                            break

                    for j, block in enumerate(content):
                        block_copy = dict(block)
                        if j == cacheable_last_idx:
                            block_copy["cache_control"] = {"type": "ephemeral"}
                        blocks.append(block_copy)
                    msg_copy["content"] = blocks

            result.append(msg_copy)

        return result

    async def upload_file(
        self,
        filename: str,
        content_b64: str,
        purpose: str = "",
        mime_type: str = "application/octet-stream",
        extra_params: dict[str, Any] | None = None,
    ):
        """Upload a file to Anthropic via the ``/v1/files`` endpoint.

        Anthropic files are purpose-agnostic; the shared ``purpose`` argument
        is accepted for backend-contract compatibility and is not sent.
        Large document/image inputs can reference the returned file id instead
        of inlining base64.
        """
        from encre.utils.types import FileObject

        content = base64.b64decode(content_b64)
        files = {"file": (filename, content, mime_type)}
        data: dict[str, Any] = {}
        if extra_params:
            data.update(extra_params)
        response = await self._client.post("/files", files=files, data=data)
        response.raise_for_status()
        payload = response.json() if response.content else {}
        return FileObject(
            id=str(payload.get("id", "")),
            object=str(payload.get("type", "file")),
            bytes=int(payload.get("size_bytes", 0)),
            created_at=_parse_anthropic_timestamp(payload.get("created_at")),
            filename=str(payload.get("filename", filename)),
            mime_type=str(payload.get("mime_type", mime_type)),
            provider="anthropic",
            metadata={
                k: v
                for k, v in payload.items()
                if k
                not in {
                    "id",
                    "type",
                    "size_bytes",
                    "created_at",
                    "filename",
                    "mime_type",
                }
            },
        )

    async def list_files(
        self,
        purpose: str | None = None,
        limit: int = 100,
        after: str | None = None,
        order: str = "desc",
        extra_params: dict[str, Any] | None = None,
    ):
        """List files via the Anthropic ``/v1/files`` endpoint.

        Anthropic uses ``page`` / ``next_page`` pagination; ``purpose`` and
        ``order`` are accepted for contract compatibility and not sent.
        """
        from encre.utils.types import FileListResponse, FileObject

        _ = (purpose, order)
        params: dict[str, Any] = {"limit": min(int(limit), 1000)}
        if after:
            params["page"] = after
        if extra_params:
            params.update(extra_params)
        response = await self._client.get("/files", params=params)
        response.raise_for_status()
        payload = response.json() if response.content else {}
        items = payload.get("data", []) or []
        files: list[FileObject] = []
        for item in items:
            files.append(
                FileObject(
                    id=str(item.get("id", "")),
                    object=str(item.get("type", "file")),
                    bytes=int(item.get("size_bytes", 0)),
                    created_at=_parse_anthropic_timestamp(item.get("created_at")),
                    filename=str(item.get("filename", "")),
                    mime_type=str(item.get("mime_type", "")),
                    provider="anthropic",
                    metadata={
                        k: v
                        for k, v in item.items()
                        if k
                        not in {
                            "id",
                            "type",
                            "size_bytes",
                            "created_at",
                            "filename",
                            "mime_type",
                        }
                    },
                )
            )
        has_more = bool(payload.get("next_page"))
        return FileListResponse(
            object="list",
            data=files,
            has_more=has_more,
        )

    async def retrieve_file(
        self,
        file_id: str,
    ):
        """Fetch metadata for a single uploaded file."""
        from encre.utils.types import FileObject

        response = await self._client.get(f"/files/{file_id}")
        response.raise_for_status()
        payload = response.json() if response.content else {}
        return FileObject(
            id=str(payload.get("id", file_id)),
            object=str(payload.get("type", "file")),
            bytes=int(payload.get("size_bytes", 0)),
            created_at=_parse_anthropic_timestamp(payload.get("created_at")),
            filename=str(payload.get("filename", "")),
            mime_type=str(payload.get("mime_type", "")),
            provider="anthropic",
            metadata={
                k: v
                for k, v in payload.items()
                if k
                not in {
                    "id",
                    "type",
                    "size_bytes",
                    "created_at",
                    "filename",
                    "mime_type",
                }
            },
        )

    async def delete_file(
        self,
        file_id: str,
    ) -> bool:
        """Delete an uploaded Anthropic file."""
        response = await self._client.delete(f"/files/{file_id}")
        return response.status_code < 400

    async def download_file(
        self,
        file_id: str,
    ):
        """Download the raw content of an Anthropic file."""
        from encre.utils.types import ProviderFileContent

        response = await self._client.get(f"/files/{file_id}/content")
        response.raise_for_status()
        content_b64 = base64.b64encode(response.content).decode("ascii")
        return ProviderFileContent(
            file_id=file_id,
            filename="",
            content_b64=content_b64,
            mime_type=response.headers.get("content-type", ""),
            provider="anthropic",
        )

    async def create_batch(
        self,
        requests,
        _endpoint: str = "/v1/messages",
        _completion_window: str = "24h",
        metadata: dict[str, Any] | None = None,
        extra_params: dict[str, Any] | None = None,
    ):
        """Create an Anthropic Messages Batch.

        The list of ``BatchRequest`` items is serialised to a JSONL blob
        and uploaded via the Files API; the resulting file id is then
        submitted to ``/v1/messages/batches``.
        """
        import json as _json

        if not requests:
            raise ValueError("create_batch requires at least one request")

        # Stage the JSONL payload.
        lines = []
        for r in requests:
            lines.append(
                _json.dumps(
                    {
                        "custom_id": r.custom_id,
                        "params": r.body,
                    },
                    ensure_ascii=False,
                )
            )
        jsonl_b64 = base64.b64encode(("\n".join(lines)).encode("utf-8")).decode("ascii")
        file_obj = await self.upload_file(
            filename="batch_input.jsonl",
            content_b64=jsonl_b64,
            mime_type="application/jsonl",
        )

        payload: dict[str, Any] = {"input_file_id": file_obj.id}
        if metadata:
            payload["metadata"] = metadata
        if extra_params:
            payload.update(extra_params)

        response = await self._client.post("/messages/batches", json=payload)
        response.raise_for_status()
        data = response.json() if response.content else {}
        return _parse_anthropic_batch(data, provider="anthropic")

    async def list_batches(
        self,
        limit: int = 20,
        after: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ):
        """List recent Anthropic Messages Batches."""
        from encre.utils.types import BatchListResponse

        params: dict[str, Any] = {"limit": min(int(limit), 1000)}
        if after:
            params["after_id"] = after
        if extra_params:
            params.update(extra_params)
        response = await self._client.get("/messages/batches", params=params)
        response.raise_for_status()
        data = response.json() if response.content else {}
        items = data.get("data", []) or []
        batches = [_parse_anthropic_batch(item, provider="anthropic") for item in items]
        return BatchListResponse(
            object="list",
            data=batches,
            has_more=bool(data.get("has_more", data.get("last_id"))),
        )

    async def retrieve_batch(
        self,
        batch_id: str,
    ):
        """Fetch a single Anthropic Messages Batch by id."""
        response = await self._client.get(f"/messages/batches/{batch_id}")
        response.raise_for_status()
        data = response.json() if response.content else {}
        return _parse_anthropic_batch(data, provider="anthropic")

    async def cancel_batch(
        self,
        batch_id: str,
    ):
        """Cancel an in-flight Anthropic Messages Batch."""
        response = await self._client.post(f"/messages/batches/{batch_id}/cancel")
        response.raise_for_status()
        data = response.json() if response.content else {}
        return _parse_anthropic_batch(data, provider="anthropic")

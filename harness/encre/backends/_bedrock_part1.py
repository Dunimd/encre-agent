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


import json
from typing import Any
from encre import extract_image_source, extract_media_source

from ._bedrock_common import logger as logger


class _BedrockBackend_Part1:
    def __init__(
        self,
        model: str = "",
        aws_access_key_id: str = "",
        aws_secret_access_key: str = "",
        region_name: str = "us-east-1",
        thinking_mode: str = "disabled",
        thinking_budget_tokens: int = 16000,
        thinking_effort: str = "",
        **_kwargs: Any,
    ) -> None:
        """Store the credential and extended-thinking configuration.

        The boto3 client is not created here; it is built lazily on the first
        request by :meth:`_ensure_client`.

        Args:
            model: Bedrock model ID supplied by the caller. Empty by default;
                no built-in model is assumed.
            aws_access_key_id: Optional AWS access key ID.
            aws_secret_access_key: Optional AWS secret access key.
            region_name: AWS region. Defaults to ``us-east-1``.
            thinking_mode: One of ``"enabled"`` (explicit budget),
                ``"adaptive"`` (Claude Opus 4.6+ / Sonnet 4.6+ only), or
                ``"disabled"``. Only applies to Anthropic Claude models.
            thinking_budget_tokens: Token budget for extended thinking on
                Claude models. Ignored when ``thinking_mode`` is
                ``"disabled"`` or ``"adaptive"``.
            thinking_effort: Optional effort level for ``"adaptive"`` mode.
                One of ``"low"``, ``"medium"``, ``"high"``. Empty string
                leaves the choice to the model. Only applies to Anthropic
                Claude models.
            **_kwargs: Additional arguments (currently unused).
        """
        self.model = model
        self.aws_access_key_id = aws_access_key_id
        self.aws_secret_access_key = aws_secret_access_key
        self.region_name = region_name
        self.thinking_mode = thinking_mode
        self.thinking_budget_tokens = thinking_budget_tokens
        self.thinking_effort = thinking_effort
        self._client = None

    async def _ensure_client(self) -> None:
        """Create the Bedrock Runtime client once, off the event loop.

        Builds a ``boto3`` Bedrock Runtime client with the configured
        credentials. If no credentials are provided, the default AWS
        credential chain is used. The result is cached on ``self._client``.

        The synchronous boto3 session creation is run in a thread pool
        executor to avoid blocking the async event loop.

        Raises:
            ImportError: If ``boto3`` is not installed.
        """
        if self._client is not None:
            return
        import asyncio

        def _create_client():
            try:
                import boto3

                session_kwargs: dict[str, Any] = {"region_name": self.region_name}
                if self.aws_access_key_id and self.aws_secret_access_key:
                    session_kwargs["aws_access_key_id"] = self.aws_access_key_id
                    session_kwargs["aws_secret_access_key"] = self.aws_secret_access_key
                session = boto3.Session(**session_kwargs)
                return session.client("bedrock-runtime")
            except ImportError as e:
                raise ImportError("boto3 not installed. Install with: pip install boto3") from e

        loop = asyncio.get_running_loop()
        self._client = await loop.run_in_executor(None, _create_client)

    def _convert_messages(self, messages: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        """Convert OpenAI-format messages to Bedrock Converse API format.

        Maps roles (``system`` -> system prompt, ``assistant`` -> assistant,
        ``user`` -> user, ``tool`` -> user with ``toolResult`` content
        blocks). Multiple system messages are merged into one system prompt;
        assistant tool-call turns replay reasoning content for
        extended-thinking models.

        Args:
            messages: OpenAI-format message list.

        Returns:
            A tuple of (converted_messages, system_prompt) where
            ``system_prompt`` is the merged system prompt (or None).
        """
        converted: list[dict[str, Any]] = []
        system_texts: list[str] = []

        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")

            if role == "system":
                # Gather all system messages so they can be merged into one
                # prompt instead of being silently dropped.
                if isinstance(content, str):
                    if content:
                        system_texts.append(content)
                elif isinstance(content, list):
                    text = "\n".join(
                        item.get("text", "")
                        for item in content
                        if isinstance(item, dict) and item.get("type") == "text"
                    )
                    if text:
                        system_texts.append(text)
                elif content:
                    system_texts.append(json.dumps(content))
                continue

            if role == "assistant":
                tool_calls = msg.get("tool_calls")
                if tool_calls:
                    content_blocks: list[dict[str, Any]] = []
                    # On tool-call turns, extended-thinking models require the
                    # assistant's ``reasoningContent`` (including its signature)
                    # to be replayed; plain text alone is rejected, so a block
                    # lacking a signature is dropped.
                    reasoning_blocks = msg.get("reasoning_blocks")
                    if not reasoning_blocks:
                        reasoning_text = msg.get("reasoning_content", "")
                        reasoning_blocks = (
                            [{"text": reasoning_text, "signature": ""}] if reasoning_text else []
                        )
                    for rb in reasoning_blocks:
                        if not isinstance(rb, dict):
                            continue
                        if rb.get("signature"):
                            content_blocks.append(
                                {
                                    "reasoningContent": {
                                        "text": rb.get("text") or "",
                                        "signature": rb["signature"],
                                    }
                                }
                            )
                    for tc in tool_calls:
                        func = tc.get("function", {})
                        func_args = func.get("arguments", "{}")
                        content_blocks.append(
                            {
                                "toolUse": {
                                    "toolUseId": tc.get("id", f"tooluse_{hash(str(tc))}"),
                                    "name": func.get("name", ""),
                                    "input": (json.loads(func_args) if func_args else {}),
                                }
                            }
                        )
                    converted.append({"role": "assistant", "content": content_blocks})
                else:
                    converted.append({"role": "assistant", "content": [{"text": content}]})
                continue

            if role == "tool":
                tool_use_id = msg.get("tool_call_id", f"tooluse_{hash(str(msg))}")
                converted.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "toolResult": {
                                    "toolUseId": tool_use_id,
                                    "content": [
                                        {
                                            "text": (content if isinstance(content, str) else json.dumps(content)),
                                        }
                                    ],
                                }
                            }
                        ],
                    }
                )
                continue

            if isinstance(content, str):
                converted.append({"role": "user", "content": [{"text": content}]})
            elif isinstance(content, list):
                blocks = []
                for item in content:
                    if item.get("type") == "text":
                        blocks.append({"text": item.get("text", "")})
                    elif item.get("type") in ("image_url", "image", "input_image"):
                        image_block = self._convert_image_block(item)
                        if image_block is not None:
                            blocks.append(image_block)
                    elif item.get("type") == "media":
                        media_block = self._convert_media_block(item)
                        if media_block is not None:
                            blocks.append(media_block)
                converted.append({"role": "user", "content": blocks})

        system_message: str | None = "\n\n".join(system_texts) if system_texts else None
        return converted, system_message

    def _convert_media_block(self, item: dict[str, Any]) -> dict[str, Any]:
        """Convert a ``media`` part to a Bedrock document block.

        Converse accepts PDF as a document; kinds missing from
        :attr:`multimodal_input_kinds` (audio/video) degrade to a text note
        instead of producing a 400.

        Args:
            item: A provider-agnostic ``media`` content part.

        Returns:
            A Bedrock document block, or a text block describing the payload
            when the media cannot be decoded or is not an accepted kind.
        """
        media = extract_media_source(item)
        if media is None:
            return {
                "text": "[Attached media could not be decoded]",
            }
        media_type, payload = media
        name = str(item.get("name") or "attachment")
        safe_name = "".join(
            ch if ch.isalnum() or ch in "-_" else "_" for ch in name
        )[:64] or "attachment"
        if media_type == "application/pdf" and "pdf" in self.multimodal_input_kinds:
            return {
                "document": {
                    "format": "pdf",
                    "name": safe_name,
                    "source": {"bytes": payload},
                }
            }
        return {
            "text": (
                f"[Attached {name} ({media_type}) — this Bedrock model accepts "
                "images and PDF documents, not audio or video. If you need to "
                "inspect the file, use the available file tools.]"
            )
        }

    @staticmethod
    def _convert_image_block(item: dict[str, Any]) -> dict[str, Any] | None:
        """Convert an OpenAI-format image block to Bedrock image format.

        Converse only accepts raw bytes, so a ``data:`` URL is decoded and an
        Anthropic-style ``source`` block is unwrapped. Remote URLs are
        rejected (returning ``None``) because Converse has no way to fetch
        them and forwarding the URL text as image bytes yields a corrupt
        payload that Bedrock rejects as an invalid image.

        Args:
            item: A content block carrying ``image_url`` or ``source``.

        Returns:
            A Bedrock-format image block, or ``None`` when the payload is not
            a decodable image or uses a format Converse does not accept.
        """
        inline = extract_image_source(item)
        if inline is None:
            return None
        mime_type, image_bytes = inline
        fmt = mime_type.split("/")[-1].lower() if "/" in mime_type else "jpeg"
        if fmt == "jpg":
            fmt = "jpeg"
        if fmt not in ("png", "jpeg", "gif", "webp"):
            return None
        return {
            "image": {
                "format": fmt,
                "source": {"bytes": image_bytes},
            }
        }

    def _convert_tools(self, tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Convert OpenAI-format tools to Bedrock Converse tool format.

        Each ``function`` tool becomes a ``toolSpec`` carrying the function
        name, description, and JSON input schema (when parameters are
        present). Non-function tools are skipped.

        Args:
            tools: OpenAI-format tool list.

        Returns:
            A list of Bedrock-format tool specifications.
        """
        converted: list[dict[str, Any]] = []
        for tool in tools:
            if tool.get("type") == "function":
                func = tool.get("function", {})
                tool_spec: dict[str, Any] = {
                    "toolSpec": {
                        "name": func.get("name", ""),
                        "description": func.get("description", ""),
                    }
                }
                if func.get("parameters"):
                    tool_spec["toolSpec"]["inputSchema"] = {"json": func["parameters"]}
                converted.append(tool_spec)
        return converted

    def supports_tool_calling(self) -> bool:
        """Return whether the Converse API supports tool calling for this model.

        Bedrock exposes tool calling through Converse for Claude and Llama
        models, so this always returns True.
        """
        return True

    def context_window_size(self) -> int:
        """Return the context window from the user's model registry.

        No built-in model table or model-name heuristic is consulted; an
        explicit per-model value is applied by the factory when configured.
        """
        try:
            from encre import resolve_model_info

            info = resolve_model_info(self.model, provider="bedrock")
            if info is not None and getattr(info, "context_window", 0):
                return int(info.context_window)
        except Exception as exc:
            logger.debug("context_window lookup failed for bedrock backend: %s", exc)
        return super().context_window_size()

    async def aclose(self) -> None:
        """Close the Bedrock client if it was initialised.

        The synchronous boto3 client close runs off-thread; any failure is
        logged and suppressed. The cached client reference is cleared either
        way.
        """
        if self._client is not None:
            try:
                import asyncio

                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, self._client.close)
            except Exception:
                logger.debug("exception suppressed", exc_info=True)
        self._client = None

    def supports_thinking(self) -> bool:
        """Return whether the backend supports extended thinking.

        Bedrock exposes extended thinking for Claude Opus and Sonnet models,
        so this always returns True.
        """
        return True

    def supports_image_generation(self) -> bool:
        return True

    def supports_image_edit(self) -> bool:
        return True

    def supports_embeddings(self) -> bool:
        return True

    def supports_vision_input(self) -> bool:
        return True

    async def _invoke_model(self, model_id: str, body: dict[str, Any], content_type: str = "application/json"):
        """Invoke a Bedrock model synchronously (in an executor).

        Sends an ``InvokeModel`` request with the given JSON body and returns
        the parsed JSON response.

        Args:
            model_id: Bedrock model ID to invoke.
            body: Request payload to encode as JSON.
            content_type: MIME type for the request body.

        Returns:
            The parsed JSON response from Bedrock.
        """
        import asyncio

        await self._ensure_client()
        loop = asyncio.get_running_loop()

        def _call():
            return self._client.invoke_model(
                modelId=model_id,
                contentType=content_type,
                accept="application/json",
                body=json.dumps(body).encode("utf-8"),
            )

        response = await loop.run_in_executor(None, _call)
        body_bytes = response.get("body").read()
        return json.loads(body_bytes)

    async def generate_image(
        self,
        prompt: str,
        model: str | None = None,
        n: int = 1,
        size: str = "1024x1024",
        quality: str = "standard",
        _response_format: str = "b64_json",
        _style: str | None = None,
        _user: str | None = None,
        extra_params: dict[str, Any] | None = None,
    ):
        """Generate an image via Bedrock.

        The image model must be supplied explicitly (or configured as the
        backend model); no built-in model is assumed. Stability models use
        an aspect-ratio body; other models use pixel dimensions and a count
        cap of five.

        Args:
            prompt: Text prompt describing the image to generate.
            model: Bedrock image model ID. Defaults to the backend model.
            n: Number of images to generate (capped at 5 for non-Stability
                models).
            size: Output size as ``"WxH"``.
            quality: Quality level for non-Stability models.
            _response_format: Unused (Bedrock always returns base64 PNG).
            _style: Unused.
            _user: Unused.
            extra_params: Extra request fields merged into the body.

        Returns:
            An :class:`ImageGenerationResponse` with the generated images.
        """
        from encre import ImageGenerationResponse, ImageResult

        width, height = self._parse_size(size)
        model_id = model or self.model
        if not model_id:
            raise ValueError(
                "Bedrock image generation requires an explicit model id"
            )
        body: dict[str, Any] = {
            "prompt": prompt,
            "seed": 0,
            "output_format": "png",
        }
        if extra_params:
            body.update(extra_params)
        # Stability models use an aspect-ratio field; others use width/height.
        if model_id.startswith("stability."):
            body["aspect_ratio"] = self._to_stability_aspect(width, height)
        else:
            body["width"] = width
            body["height"] = height
            body["numberOfImages"] = max(1, min(int(n), 5))
            body["quality"] = quality or "standard"

        payload = await self._invoke_model(model_id, body)
        images: list[ImageResult] = []
        if model_id.startswith("stability."):
            for item in payload.get("images", []) or []:
                if isinstance(item, str):
                    images.append(
                        ImageResult(
                            b64_json=item,
                            mime_type="image/png",
                            model=model_id,
                            provider="bedrock",
                            width=width,
                            height=height,
                        )
                    )
                elif isinstance(item, dict):
                    images.append(
                        ImageResult(
                            b64_json=item.get("b64", ""),
                            mime_type=item.get("mime", "image/png"),
                            model=model_id,
                            provider="bedrock",
                            width=width,
                            height=height,
                        )
                    )
        else:
            for item in payload.get("images", []) or []:
                b64_value = item.get("b64", "") if isinstance(item, dict) else ""
                images.append(
                    ImageResult(
                        b64_json=b64_value,
                        mime_type="image/png",
                        model=model_id,
                        provider="bedrock",
                        width=width,
                        height=height,
                    )
                )
        return ImageGenerationResponse(
            created=0,
            data=images,
            provider="bedrock",
            model=model_id,
        )

    @staticmethod
    def _parse_size(size: str) -> tuple[int, int]:
        """Parse ``"WxH"`` into integer (width, height) dimensions.

        Falls back to ``1024x1024`` when the string does not contain a
        valid ``"WxH"`` pair.

        Args:
            size: A size string such as ``"1024x1024"``.

        Returns:
            A ``(width, height)`` tuple of integers.
        """
        try:
            w, h = size.lower().split("x", 1)
            return int(w), int(h)
        except Exception:
            return 1024, 1024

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

__doc__ = """Local backend -- Hugging Face Transformers (CPU/GPU inference).

This backend runs models locally using the Hugging Face ``transformers``
library. It supports any causal language model available on the Hugging
Face Hub.

Key characteristics:
- Fully offline, no API calls
- Supports CPU and GPU inference
- True token-by-token streaming via ``TextIteratorStreamer``
- Tool calling via text parsing (model-dependent)
- Context window determined by model configuration
- No built-in prompt caching or thinking support
- Requires significant local compute resources

The model is always supplied by the caller's configuration; no built-in
model is assumed.
"""

import json
from collections.abc import AsyncGenerator
from concurrent.futures import ThreadPoolExecutor
from threading import Thread
from typing import Any

from encre import BaseBackend
from encre.logging_config import get_logger
from encre import iter_json_objects
from encre import BackendEvent
from encre import create_backend_error, create_backend_finish, create_backend_text, create_backend_tool_call, create_backend_tool_call_delta

logger = get_logger(__name__)


class LocalBackend(BaseBackend):
    """Local backend using Hugging Face Transformers.

    Loads and runs any Hugging Face causal language model locally. The
    model is loaded lazily on the first ``chat()`` call to avoid blocking
    initialisation.

    Args:
        model_name: Hugging Face model ID supplied by the caller.
        model: Alias accepted from the factory (``create_backend`` passes
            ``model``); used when ``model_name`` is empty.
        device: Device to run inference on (``"cpu"``, ``"cuda"``, ``"auto"``).
        **kwargs: Additional arguments passed to ``transformers.pipeline``.
    """

    def __init__(
        self,
        model_name: str = "",
        model: str = "",
        device: str = "cpu",
        **kwargs: Any,
    ) -> None:
        self.model_name = model_name or model
        self.device = device
        # The factory forwards protocol-level kwargs that are not valid
        # ``transformers.pipeline`` arguments; discard them before storing.
        for key in (
            "api_key",
            "base_url",
            "context_window",
            "thinking_enabled",
            "reasoning_effort",
            "thinking_budget",
            "extra_headers",
            "retry_config",
        ):
            kwargs.pop(key, None)
        self._pipeline_kwargs = kwargs
        self._model = None
        self._tokenizer = None
        self._pipe = None
        self._executor = ThreadPoolExecutor(max_workers=1)
        self._tool_support: bool | None = None

    async def _ensure_model(self) -> None:
        """Lazy-load the model and tokenizer on first use.

        Builds a ``text-generation`` pipeline with the configured model and
        device, then caches the model, tokenizer, and tool-support detection
        result. No-op when the pipeline is already loaded.
        """
        if self._pipe is not None:
            return
        from transformers import pipeline

        self._pipe = pipeline(
            "text-generation",
            model=self.model_name,
            device=self.device,
            **self._pipeline_kwargs,
        )
        self._model = self._pipe.model
        self._tokenizer = self._pipe.tokenizer
        self._detect_tool_support()

    def _detect_tool_support(self) -> None:
        """Detect whether the loaded model supports tool calling.

        Inspects the tokenizer's chat template for tool-calling markers
        (``tool_calls``, ``"function"``, ``"tools"``). Sets
        ``self._tool_support`` accordingly; a missing template disables tool
        calling.
        """
        if self._tokenizer is None:
            self._tool_support = False
            return
        template = getattr(self._tokenizer, "chat_template", None)
        if template is None:
            self._tool_support = False
            return
        if isinstance(template, str):
            template_lower = template.lower()
            self._tool_support = any(
                marker in template_lower
                for marker in ("tool_calls", '"function"', '"tools"')
            )
        elif isinstance(template, list):
            template_str = json.dumps(template).lower()
            self._tool_support = any(
                marker in template_str
                for marker in ("tool_calls", '"function"', '"tools"')
            )
        else:
            self._tool_support = False

    def _parse_tool_calls_from_text(self, text: str) -> list[dict[str, Any]]:
        """Parse tool calls from generated text using balanced-brace extraction.

        Scans the text for JSON objects; each object with a ``name`` or
        ``function`` key becomes a tool call. Argument values come from the
        ``arguments`` (or ``parameters``) field.

        Args:
            text: Generated model output.

        Returns:
            A list of tool-call dicts with ``id``, ``name``, and
            ``arguments`` keys.
        """
        tool_calls: list[dict[str, Any]] = []
        for candidate in iter_json_objects(text):
            try:
                parsed = json.loads(candidate)
            except json.JSONDecodeError:
                logger.debug("exception suppressed", exc_info=True)
                continue
            if isinstance(parsed, dict) and "name" in parsed:
                tool_args = (
                    parsed.get("arguments")
                    or parsed.get("parameters", {})
                )
                tool_calls.append({
                    "id": f"call_{len(tool_calls)}",
                    "name": parsed.get("name", ""),
                    "arguments": json.dumps(tool_args),
                })
            elif isinstance(parsed, dict) and "function" in parsed:
                func = parsed["function"]
                tool_calls.append({
                    "id": f"call_{len(tool_calls)}",
                    "name": func.get("name", ""),
                    "arguments": json.dumps(func.get("arguments", {})),
                })
        return tool_calls

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        _tool_choice: str = "auto",
        temperature: float = 0.0,
        max_tokens: int = 4096,
        stream: bool = True,
        enable_caching: bool = False,
        cache_edits_state: Any = None,
    ) -> AsyncGenerator[BackendEvent]:
        """Send a chat completion request and stream back events.

        Loads the model if needed, formats the conversation into a prompt,
        and streams generation through :meth:`_stream_generate` (or runs a
        single blocking generation call when streaming is disabled). Any
        tool calls parsed from the final output are yielded as events.

        Args:
            messages: Conversation history in OpenAI message format.
            tools: Optional tool definitions (used to format the prompt).
            _tool_choice: Accepted for protocol compatibility; local
                generation does not select among tools.
            temperature: Sampling temperature.
            max_tokens: Maximum tokens to generate.
            stream: If True (default), streams tokens as they are produced.
            enable_caching: Not supported locally (ignored).
            cache_edits_state: Not supported locally (ignored).

        Yields:
            :class:`BackendText`, :class:`BackendToolCallDelta`,
            :class:`BackendToolCall`, :class:`BackendFinish`, or
            :class:`BackendError`.
        """
        await self._ensure_model()

        import asyncio

        prompt = self._format_messages(messages, tools)

        try:
            if stream:
                self._last_full_output = ""
                async for event in self._stream_generate(
                    prompt, max_tokens, temperature,
                ):
                    yield event
                full_output = self._last_full_output
            else:
                loop = asyncio.get_running_loop()
                outputs = await loop.run_in_executor(
                    self._executor,
                    lambda: self._pipe(
                        prompt,
                        max_new_tokens=max_tokens,
                        temperature=temperature,
                        do_sample=temperature > 0,
                        return_full_text=False,
                    ),
                )
                text = outputs[0]["generated_text"]
                yield create_backend_text(text)
                full_output = text
                yield create_backend_finish("stop")
                return

            tool_calls = self._parse_tool_calls_from_text(full_output)
            if tool_calls:
                for i, tc in enumerate(tool_calls):
                    yield create_backend_tool_call_delta(i, "name", tc["name"])
                    yield create_backend_tool_call_delta(i, "arguments", tc["arguments"])
                    yield create_backend_tool_call(
                        id=tc["id"],
                        name=tc["name"],
                        arguments=tc["arguments"],
                    )
                yield create_backend_finish("tool_calls")

        except Exception as e:
            yield create_backend_error(str(e))

    async def _stream_generate(
        self,
        prompt: str,
        max_tokens: int,
        temperature: float,
    ) -> AsyncGenerator[BackendEvent]:
        """Generate tokens one at a time using ``TextIteratorStreamer``.

        Runs ``model.generate`` in a dedicated thread and feeds streamed
        tokens through an ``asyncio.Queue`` so the event loop stays free.
        The complete generated text is stored on ``self._last_full_output``
        before a finish event is yielded.

        Args:
            prompt: Formatted prompt string.
            max_tokens: Maximum new tokens to generate.
            temperature: Sampling temperature.

        Yields:
            :class:`BackendText` per token, then :class:`BackendFinish`.
        """
        import asyncio

        from transformers import TextIteratorStreamer

        inputs = self._tokenizer(prompt, return_tensors="pt")
        device = getattr(self._model, "device", None)
        if device is not None:
            inputs = {k: v.to(device) for k, v in inputs.items()}

        streamer = TextIteratorStreamer(
            self._tokenizer,
            skip_prompt=True,
            skip_special_tokens=True,
        )

        generation_kwargs = {
            **inputs,
            "max_new_tokens": max_tokens,
            "temperature": temperature,
            "do_sample": temperature > 0,
            "streamer": streamer,
        }

        gen_thread = Thread(target=self._model.generate, kwargs=generation_kwargs)
        gen_thread.start()

        queue: asyncio.Queue[str | None] = asyncio.Queue()
        loop = asyncio.get_running_loop()

        def _feed_queue() -> None:
            try:
                for text in streamer:
                    loop.call_soon_threadsafe(queue.put_nowait, text)
            except Exception:
                logger.debug("exception suppressed", exc_info=True)
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, None)

        # Drain the synchronous streamer in a worker via an asyncio task
        # instead of spawning a raw Thread just to feed the asyncio queue.
        feed_task = asyncio.create_task(asyncio.to_thread(_feed_queue))

        full_output = ""
        while True:
            text = await queue.get()
            if text is None:
                break
            full_output += text
            yield create_backend_text(text)

        # Never block the event loop on Thread.join: offload the join to a
        # worker thread and await the streamer feeder task (both producers
        # have finished once the sentinel ``None`` has been emitted).
        await feed_task
        await asyncio.to_thread(gen_thread.join)
        self._last_full_output = full_output
        yield create_backend_finish("stop")

    def _format_messages(
        self,
        messages: list[dict[str, Any]],
        _tools: list[dict[str, Any]] | None = None,
    ) -> str:
        """Format messages into a prompt string for the local model.

        Uses the tokenizer's chat template when available; otherwise falls
        back to a simple ``<|role|>`` delimiter format and appends an
        assistant generation marker.

        Args:
            messages: Conversation history in OpenAI message format.
            _tools: Accepted for protocol compatibility; local prompt
                formatting does not embed tool definitions.

        Returns:
            The formatted prompt string.
        """
        if self._tokenizer and hasattr(self._tokenizer, "apply_chat_template"):
            try:
                return self._tokenizer.apply_chat_template(
                    messages, tokenize=False, add_generation_prompt=True
                )
            except Exception:
                logger.debug("exception suppressed", exc_info=True)

        formatted = ""
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if isinstance(content, list):
                text_parts = [c.get("text", "") for c in content if c.get("type") == "text"]
                content = " ".join(text_parts)
            formatted += f"<|{role}|>\n{content}\n"
        formatted += "<|assistant|>\n"
        return formatted

    def supports_tool_calling(self) -> bool:
        """Return whether the loaded model supports tool calling.

        The result comes from :meth:`_detect_tool_support`; before the model
        is loaded, tool calling is reported as unsupported.

        Returns:
            True when the loaded model's chat template advertises tools.
        """
        if self._tool_support is not None:
            return self._tool_support
        return False

    def context_window_size(self) -> int:
        """Return the model's context window size from its configuration.

        Reads ``max_position_embeddings`` from the loaded model config, or
        falls back to 4096 when the model is not loaded or lacks the field.

        Returns:
            The context window size in tokens.
        """
        if self._model is not None and hasattr(self._model, "config"):
            config = self._model.config
            if hasattr(config, "max_position_embeddings"):
                return config.max_position_embeddings
        return 4096

    async def aclose(self) -> None:
        """Release model resources and GPU memory.

        Shuts down the single-worker executor, moves the model back to CPU,
        clears cached references, and frees any CUDA memory. Failures are
        logged and suppressed.
        """
        import asyncio
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, self._executor.shutdown, True)
        if self._model is not None:
            try:
                import torch
                self._model = self._model.to("cpu")
                del self._model
                del self._tokenizer
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                logger.debug("exception suppressed", exc_info=True)
        self._model = None
        self._tokenizer = None

    def supports_thinking(self) -> bool:
        """Return whether the backend supports extended thinking.

        Local Transformers models do not expose thinking tokens through this
        backend, so this always returns False.

        Returns:
            False.
        """
        return False


__all__ = ["LocalBackend"]

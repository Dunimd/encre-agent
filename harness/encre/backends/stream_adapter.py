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

__doc__ = """
Unified SSE (Server-Sent Events) stream adapter shared by LLM backends.

Every provider backend used to hand-roll its own streaming loop: iterate
``response.aiter_lines()``, strip the ``data: `` prefix, detect the
``[DONE]`` sentinel, parse each JSON frame, and only emit the final
:class:`~encre.utils.types.BackendFinish` after the stream has ended so a
late usage frame is still captured.  That machinery is identical across
providers; only the frame-to-event mapping differs.  This module extracts
the common driver so each backend ships only its provider-specific
mapping.

The adapter owns:

- Line iteration over ``response.aiter_lines()`` and the response
  lifecycle (``aclose`` in a ``finally`` block, even on early consumer
  exit or mid-stream failure).
- ``data: `` prefix stripping and the optional ``[DONE]`` end-of-stream
  sentinel.
- Tolerant JSON frame parsing (malformed frames are skipped) or strict
  parsing (malformed frames raise, e.g. the Anthropic protocol), per
  provider.
- ``event:``/``data:`` paired-line protocols (Anthropic-style) via
  ``paired_events=True``.
- The deferred Finish emission pattern: the ``on_stream_end`` hook runs
  only after the frame loop has ended, so usage captured from the final
  frames is included in the Finish event the hook builds.

The provider owns:

- ``map_frame(event_type, chunk)``: convert one parsed JSON frame into a
  list of :class:`~encre.utils.types.BackendEvent` objects (text /
  thinking deltas, tool call argument buffering, usage capture).
- ``on_stream_end()``: build the end-of-stream events (leftover tool call
  flush plus the deferred :class:`~encre.utils.types.BackendFinish`).
- Raising :class:`StopStream` from ``map_frame`` to end consumption
  immediately after delivering optional events (e.g. an in-band error
  frame that replaces the normal Finish emission).
"""


import json
from collections.abc import AsyncGenerator, Callable
from typing import Any

import httpx

from encre.utils.types import BackendEvent

#: Maps one parsed SSE frame to backend events.  ``event_type`` carries the
#: ``event: `` line value for paired-line protocols (empty string otherwise).
FrameMapper = Callable[[str, dict[str, Any]], list[BackendEvent]]

#: Builds the end-of-stream events (tool call flush + deferred Finish).
StreamEndHook = Callable[[], list[BackendEvent]]


class StopStream(Exception):
    """Control-flow signal: stop consuming the SSE stream immediately.

    Raised by a frame mapper when the stream must end right after the
    events carried by the exception are delivered -- e.g. an in-band error
    frame replaces the normal end-of-stream events, so ``on_stream_end``
    must not run.  The response is still closed.
    """

    def __init__(self, events: list[BackendEvent] | None = None) -> None:
        """Store the events to deliver before stopping.

        Args:
            events: Backend events to yield before the stream ends
                (typically a single :class:`~encre.utils.types.BackendError`).
        """
        super().__init__("stop sse stream")
        self.events: list[BackendEvent] = list(events or [])


class SSEStreamAdapter:
    """Reusable SSE frame driver parameterised by a provider frame mapper.

    See the module docstring for the ownership split between this driver
    and the per-provider callbacks.  Typical usage inside a backend::

        adapter = SSEStreamAdapter(response, map_frame, on_stream_end)
        async for event in adapter.events():
            yield event

    The response is closed exactly once when the event stream ends, is
    abandoned by the consumer, or fails mid-stream.
    """

    DATA_PREFIX = "data: "
    EVENT_PREFIX = "event: "
    DONE_SENTINEL = "[DONE]"

    def __init__(
        self,
        response: httpx.Response,
        map_frame: FrameMapper,
        on_stream_end: StreamEndHook,
        *,
        on_first_line: Callable[[], None] | None = None,
        paired_events: bool = False,
        strict_json: bool = False,
        done_sentinel: str | None = DONE_SENTINEL,
    ) -> None:
        """Wire the driver to a streaming response.

        Args:
            response: The in-flight streaming ``httpx.Response``.  Closed
                by the adapter when consumption ends.
            map_frame: Provider callback converting one parsed JSON frame
                into backend events.  May raise :class:`StopStream` to end
                the stream after delivering its events.
            on_stream_end: Provider callback building the end-of-stream
                events (deferred Finish emission).  Not invoked when the
                stream stops via :class:`StopStream`.
            on_first_line: Optional callback fired once when the first SSE
                line of any kind arrives (first-byte instrumentation).
            paired_events: True for Anthropic-style protocols that emit an
                ``event: <type>`` line immediately followed by a ``data:
                <json>`` line; the ``event_type`` argument of ``map_frame``
                then carries the event name.  Unpaired ``data:`` lines are
                skipped, matching the strict pairing contract.
            strict_json: When True, a malformed JSON frame raises
                ``json.JSONDecodeError`` instead of being skipped.
            done_sentinel: Payload value that ends the stream (``[DONE]``).
                Pass ``None`` for protocols that simply end the stream
                without a sentinel.
        """
        self._response = response
        self._map_frame = map_frame
        self._on_stream_end = on_stream_end
        self._on_first_line = on_first_line
        self._paired_events = paired_events
        self._strict_json = strict_json
        self._done_sentinel = done_sentinel

    async def _iter_frames(self) -> AsyncGenerator[tuple[str, dict[str, Any]]]:
        """Yield ``(event_type, frame)`` pairs parsed from the SSE stream.

        Implements the shared line mechanics: ``data: `` prefix stripping,
        the optional ``[DONE]`` sentinel, empty-payload skipping, and
        tolerant (or strict) JSON parsing.
        """
        lines = self._response.aiter_lines()
        on_first_line = self._on_first_line
        async for line in lines:
            if on_first_line is not None:
                on_first_line()
                on_first_line = None
            if self._paired_events:
                if not line.startswith(self.EVENT_PREFIX):
                    continue
                event_type = line[len(self.EVENT_PREFIX):].strip()
                # The paired protocol places the data line immediately after
                # the event line; read it from the same iterator (a stream
                # truncated between the two lines surfaces as an error).
                try:
                    data_line = await lines.__anext__()
                except StopAsyncIteration as exc:
                    raise RuntimeError("SSE stream truncated after event line") from exc
            else:
                event_type = ""
                data_line = line
            if not data_line.startswith(self.DATA_PREFIX):
                continue
            payload = data_line[len(self.DATA_PREFIX):].strip()
            if self._done_sentinel is not None and payload == self._done_sentinel:
                # End-of-stream sentinel: stop so the end-of-stream hook
                # runs once, with any late usage frame already mapped.
                break
            if not payload:
                continue
            try:
                frame = json.loads(payload)
            except json.JSONDecodeError:
                if self._strict_json:
                    raise
                continue
            if not isinstance(frame, dict):
                continue
            yield event_type, frame

    async def events(self) -> AsyncGenerator[BackendEvent]:
        """Consume the SSE stream and yield the mapped backend events.

        Delegates each frame to ``map_frame`` and runs ``on_stream_end``
        after the frame loop ends (deferred Finish emission).  The
        response is closed in a ``finally`` block, so early consumer exit
        and mid-stream failures still release the connection.
        """
        try:
            async for event_type, frame in self._iter_frames():
                try:
                    events = self._map_frame(event_type, frame)
                except StopStream as stop:
                    for event in stop.events:
                        yield event
                    return
                for event in events:
                    yield event
            for event in self._on_stream_end():
                yield event
        finally:
            await self._response.aclose()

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

__doc__ = """Incremental Server-Sent Events (SSE) block decoder for Streamable HTTP.

Implements the SSE field rules: ``data:`` lines accumulate (joined by ``\\n`` on
event dispatch at a blank line), ``id:`` updates ``last_event_id`` (when non-empty
and free of NUL), ``event:``/``retry:`` fields and ``:`` comments are recognized,
and ``data:foo`` as well as ``data: foo`` forms are accepted.
"""



class MCPSSEDecoder:
    """Stateful SSE event decoder; feed lines and collect completed data payloads."""

    def __init__(self, last_event_id: str | None = None) -> None:
        self.last_event_id = last_event_id
        self.last_event_type = ""
        self._data_lines: list[str] = []

    def feed_line(self, raw_line: str) -> list[str]:
        """Feed one line (without line ending); return dispatched event data strings."""
        line = raw_line.rstrip("\r\n")
        if line == "":
            return self._dispatch()
        if line.startswith(":"):
            return []
        field, sep, value = line.partition(":")
        if sep and value.startswith(" "):
            value = value[1:]
        if field == "data":
            self._data_lines.append(value)
        elif field == "id":
            if value and "\x00" not in value:
                self.last_event_id = value
        elif field == "event":
            self.last_event_type = value
        return []

    def flush(self) -> list[str]:
        """Flush any unterminated trailing event at end of stream."""
        return self._dispatch()

    def _dispatch(self) -> list[str]:
        if not self._data_lines:
            self.last_event_type = ""
            return []
        payload = "\n".join(self._data_lines)
        self._data_lines.clear()
        self.last_event_type = ""
        return [payload]

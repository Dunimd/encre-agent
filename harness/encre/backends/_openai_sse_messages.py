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
import httpx

from ._multimodal_media import media_kind_of as _media_kind_of
from ._openai_sse_common import (
    _OPENAI_MSG_FIELDS as _OPENAI_MSG_FIELDS,
    _OPENAI_PROTOCOLS as _OPENAI_PROTOCOLS,
    _OPENAI_TOOL_CALL_FIELDS as _OPENAI_TOOL_CALL_FIELDS,
    _REASONING_FIELD_NAMES as _REASONING_FIELD_NAMES,
)
from encre.backends.base import (
    NATIVE_COMPACTION_PROTOCOL_OPENAI_RESPONSES,
    find_native_compaction,
)


def _extract_reasoning_text(obj: Any) -> str:
    """Return the first non-empty reasoning text found in ``obj``.

    Walks :data:`_REASONING_FIELD_NAMES` in order and returns the first
    value that is a non-empty string.  Returns ``""`` when nothing matches
    or when ``obj`` is not a dict.
    """
    if not isinstance(obj, dict):
        return ""
    for key in _REASONING_FIELD_NAMES:
        value = obj.get(key)
        if isinstance(value, str) and value:
            return value
        # Some providers nest the text under a sub-dict, e.g.
        # ``{"reasoning": {"text": "..."}}`` or
        # ``{"thinking": {"text": "..."}}``.
        if isinstance(value, dict):
            inner = value.get("text") or value.get("content")
            if isinstance(inner, str) and inner:
                return inner
    return ""


def _coerce_openai_content(content: Any) -> Any:
    """Return a string or list content block; replace ``None`` with ``""``.

    ``None`` content is accepted by OpenAI but rejected by several
    OpenAI-compatible providers on assistant messages that carry
    ``tool_calls``.
    """
    if content is None:
        return ""
    if isinstance(content, list):
        return content
    if isinstance(content, str):
        return content
    return str(content)


def project_openai_media(
    messages: list[dict[str, Any]],
    *,
    allow_audio: bool = False,
    allow_file: bool = False,
    allow_video: bool = False,
) -> list[dict[str, Any]]:
    """Project provider-agnostic ``media`` parts onto the OpenAI wire format.

    Only the official OpenAI surface documents PDF (``file``) and audio
    (``input_audio``) inputs; most compatible endpoints reject unknown content
    types outright, so each capability is opt-in through the backend's
    ``multimodal_input_kinds`` declaration and everything else degrades to a
    text note instead of a 400.  ``video_url`` is the non-standard chat part
    some providers document for video understanding; it is only emitted for
    backends that declare the ``video`` kind.

    Args:
        messages: OpenAI-format messages.
        allow_audio: Whether this backend accepts ``input_audio`` parts.
        allow_file: Whether this backend accepts ``file`` (PDF) parts.
        allow_video: Whether this backend accepts ``video_url`` parts.

    Returns:
        The original list when nothing changed, otherwise a projected copy.
    """
    if not messages:
        return messages
    changed = False
    out: list[dict[str, Any]] = []
    for msg in messages:
        if not isinstance(msg, dict):
            out.append(msg)
            continue
        content = msg.get("content")
        if not (
            isinstance(content, list)
            and any(
                isinstance(part, dict) and part.get("type") == "media"
                for part in content
            )
        ):
            out.append(msg)
            continue
        parts: list[Any] = []
        for part in content:
            if not (isinstance(part, dict) and part.get("type") == "media"):
                parts.append(part)
                continue
            media_type = str(part.get("media_type") or "")
            data = part.get("data")
            name = str(part.get("name") or "attachment")
            if not (isinstance(data, str) and data):
                parts.append(
                    {"type": "text", "text": f"[Attached {name} could not be decoded]"}
                )
                continue
            if media_type.startswith("audio/"):
                fmt = media_type.split("/")[-1].lower()
                fmt = {
                    "mpeg": "mp3",
                    "x-wav": "wav",
                    "wave": "wav",
                    "x-m4a": "m4a",
                }.get(fmt, fmt)
                if allow_audio and fmt in ("wav", "mp3"):
                    parts.append(
                        {
                            "type": "input_audio",
                            "input_audio": {"data": data, "format": fmt},
                        }
                    )
                else:
                    parts.append(
                        {
                            "type": "text",
                            "text": (
                                f"[Attached {name} ({media_type}) was not inlined: "
                                "audio input is sent as wav or mp3 and only to "
                                "models that accept it. Use the available file "
                                "tools if you need to inspect it.]"
                            ),
                        }
                    )
                continue
            if media_type.startswith("video/") and allow_video:
                parts.append(
                    {
                        "type": "video_url",
                        "video_url": {
                            "url": f"data:{media_type};base64,{data}",
                        },
                    }
                )
                continue
            if media_type == "application/pdf" and allow_file:
                parts.append(
                    {
                        "type": "file",
                        "file": {
                            "file_data": f"data:{media_type};base64,{data}",
                            "filename": name,
                        },
                    }
                )
                continue
            parts.append(
                {
                    "type": "text",
                    "text": (
                        f"[Attached {name} ({media_type}) — this OpenAI-compatible "
                        "endpoint does not accept this media type inline. If you "
                        "need to inspect the file, use the available file tools.]"
                    ),
                }
            )
        clone = dict(msg)
        clone["content"] = parts
        out.append(clone)
        changed = True
    return out if changed else messages


def sanitize_openai_messages(
    messages: list[dict[str, Any]],
    keep_reasoning: bool = True,
) -> tuple[list[dict[str, Any]], bool]:
    """Project Encre history onto the strict OpenAI wire format.

    The single choke point shared by every OpenAI-protocol backend.  For
    each message it keeps only the
    protocol fields of its role, coerces ``None`` content to ``""``,
    and rebuilds ``tool_calls`` items down to ``id`` / ``type`` /
    ``function`` (with string arguments, ``"{}"`` when missing).

    ``keep_reasoning`` controls whether the assistant ``reasoning_content``
    field is forwarded.  It must be True whenever the request enables
    thinking: some providers require the reasoning of tool-call assistants
    to be passed back in ALL subsequent requests and return HTTP 400
    otherwise.  Non-thinking requests keep it stripped because legacy
    reasoning endpoints reject the field.

    Returns ``(projected_messages, effective_keep_reasoning)``.  The
    effective flag widens to True when the history itself carries
    reasoning: reasoning in the stored session proves the conversation
    has been running server-side thinking (possibly on a previous
    backend -- model switches keep the session, so the flag must
    survive backend changes), and stripping it then would 400 the very
    endpoints that require the replay.

    Internal-only fields (``reasoning_blocks``, ``segments``,
    ``branch_id``, ``usage``, ``_client_id``, ...) never pass through:
    only whitelisted role fields survive, so a session written by a
    native-protocol backend (Anthropic ``reasoning_blocks``) can be
    replayed on any OpenAI-protocol backend without leaking foreign
    shapes.

    The input list is never mutated; unknown-role dicts pass through
    unchanged so exotic message shapes are not silently destroyed.
    """
    if not keep_reasoning:
        keep_reasoning = any(
            isinstance(m, dict)
            and m.get("role") == "assistant"
            and (m.get("reasoning_content") or m.get("reasoning_blocks"))
            for m in messages
        )
    out: list[dict[str, Any]] = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role", ""))
        allowed = _OPENAI_MSG_FIELDS.get(role)
        if allowed is None:
            out.append(msg)
            continue
        clean: dict[str, Any] = {k: v for k, v in msg.items() if k in allowed}
        clean["role"] = role
        clean["content"] = _coerce_openai_content(msg.get("content"))
        if role == "assistant":
            tool_calls = msg.get("tool_calls")
            if tool_calls:
                clean_calls: list[dict[str, Any]] = []
                for tc in tool_calls:
                    if not isinstance(tc, dict):
                        continue
                    clean_tc = {k: v for k, v in tc.items() if k in _OPENAI_TOOL_CALL_FIELDS}
                    func = tc.get("function")
                    if isinstance(func, dict):
                        args = func.get("arguments")
                        if args is None:
                            args = "{}"
                        elif not isinstance(args, str):
                            args = str(args)
                        clean_tc["function"] = {
                            "name": str(func.get("name", "")),
                            "arguments": args,
                        }
                    clean_calls.append(clean_tc)
                clean["tool_calls"] = clean_calls
            else:
                # Drop empty/absent tool_calls: several providers reject an
                # assistant message carrying an empty ``tool_calls: []``.
                clean.pop("tool_calls", None)
            reasoning = msg.get("reasoning_content")
            if keep_reasoning and isinstance(reasoning, str) and reasoning:
                clean["reasoning_content"] = reasoning
        out.append(clean)
    return out, keep_reasoning


def responses_tools(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Convert chat-completions tool definitions to the Responses shape.

    Chat nests the definition under ``function``; Responses expects a flat
    ``{"type": "function", "name", "description", "parameters"}`` item.
    Already-flat definitions pass through unchanged.
    """
    out: list[dict[str, Any]] = []
    for tool in tools or []:
        if not isinstance(tool, dict):
            continue
        func = tool.get("function")
        if not isinstance(func, dict):
            if tool.get("type") == "function" and tool.get("name"):
                out.append(dict(tool))
            continue
        name = str(func.get("name", ""))
        if not name:
            continue
        item: dict[str, Any] = {"type": "function", "name": name}
        description = func.get("description")
        if isinstance(description, str) and description:
            item["description"] = description
        params = func.get("parameters")
        item["parameters"] = (
            params if isinstance(params, dict)
            else {"type": "object", "properties": {}}
        )
        out.append(item)
    return out


def responses_tool_choice(tool_choice: Any) -> Any:
    """Map a chat ``tool_choice`` value onto the Responses vocabulary."""
    if isinstance(tool_choice, dict):
        func = tool_choice.get("function")
        source = func if isinstance(func, dict) else tool_choice
        name = source.get("name") if isinstance(source, dict) else ""
        if name:
            return {"type": "function", "name": str(name)}
        return "auto"
    value = str(tool_choice or "auto").strip().lower()
    if value in ("any", "required"):
        return "required"
    if value == "none":
        return "none"
    return "auto"


def _responses_content_parts(
    content: Any,
    role: str,
    allowed_media: frozenset[str] | None = None,
) -> list[dict[str, Any]]:
    """Project one chat-format message body onto Responses content parts.

    ``allowed_media`` gates every media block by the active model's accepted
    input kinds; an unsupported kind becomes an ``input_text`` note instead
    of a provider-native part the endpoint would reject.
    """
    text_type = "output_text" if role == "assistant" else "input_text"
    if isinstance(content, str):
        return [{"type": text_type, "text": content}] if content else []
    if not isinstance(content, list):
        return (
            [{"type": text_type, "text": str(content)}]
            if content is not None and str(content) else []
        )
    parts: list[dict[str, Any]] = []
    for part in content:
        if not isinstance(part, dict):
            if part:
                parts.append({"type": text_type, "text": str(part)})
            continue
        ptype = part.get("type")
        if ptype in ("text", "input_text", "output_text"):
            text = str(part.get("text", ""))
            if text:
                parts.append({"type": text_type, "text": text})
        elif ptype in ("image_url", "input_image"):
            image = part.get("image_url")
            url = image.get("url") if isinstance(image, dict) else image
            if allowed_media is not None and "image" not in allowed_media:
                parts.append({
                    "type": "input_text",
                    "text": "[Attached image omitted: the active model does not accept image input.]",
                })
            elif isinstance(url, str) and url:
                parts.append({"type": "input_image", "image_url": url})
            else:
                parts.append({"type": "input_text", "text": "[image]"})
        elif ptype in ("file", "input_file"):
            file_info = part.get("file")
            info = file_info if isinstance(file_info, dict) else {}
            file_data = (
                info.get("file_data") or part.get("file_data") or ""
            )
            filename = (
                info.get("filename") or part.get("filename") or "attachment"
            )
            if allowed_media is not None and "pdf" not in allowed_media:
                parts.append({
                    "type": "input_text",
                    "text": f"[Attached {filename} omitted: the active model does not accept PDF input.]",
                })
            elif isinstance(file_data, str) and file_data:
                parts.append({
                    "type": "input_file",
                    "file_data": file_data,
                    "filename": str(filename),
                })
            else:
                parts.append({
                    "type": "input_text",
                    "text": f"[Attached {filename} could not be decoded]",
                })
        elif ptype in ("video_url", "input_video"):
            video = part.get("video_url")
            url = video.get("url") if isinstance(video, dict) else video
            if allowed_media is not None and "video" not in allowed_media:
                parts.append({
                    "type": "input_text",
                    "text": "[Attached video omitted: the active model does not accept video input.]",
                })
            elif isinstance(url, str) and url:
                parts.append({"type": "input_video", "video_url": url})
            else:
                parts.append({"type": "input_text", "text": "[video]"})
        elif ptype == "media":
            media_type = str(part.get("media_type") or "")
            data = part.get("data")
            name = str(part.get("name") or "attachment")
            kind = _media_kind_of(media_type)
            if allowed_media is not None and kind is not None and kind not in allowed_media:
                parts.append({
                    "type": "input_text",
                    "text": (
                        f"[Attached {name} ({media_type}) omitted: the active "
                        f"model does not accept {kind} input.]"
                    ),
                })
            elif media_type.startswith("image/") and isinstance(data, str) and data:
                parts.append({
                    "type": "input_image",
                    "image_url": f"data:{media_type};base64,{data}",
                })
            elif media_type.startswith("video/") and isinstance(data, str) and data:
                parts.append({
                    "type": "input_video",
                    "video_url": f"data:{media_type};base64,{data}",
                })
            elif (
                media_type == "application/pdf"
                and isinstance(data, str) and data
            ):
                parts.append({
                    "type": "input_file",
                    "file_data": f"data:{media_type};base64,{data}",
                    "filename": name,
                })
            else:
                parts.append({
                    "type": "input_text",
                    "text": (
                        f"[Attached {name} ({media_type}) is not supported by "
                        "the Responses protocol; use the file tools to inspect it.]"
                    ),
                })
        elif ptype == "input_audio":
            parts.append({
                "type": "input_text",
                "text": (
                    f"[{ptype} input is not supported by the Responses protocol]"
                ),
            })
        else:
            parts.append({"type": "input_text", "text": str(part)[:400]})
    return parts


def responses_input_items(
    messages: list[dict[str, Any]],
    allowed_media: frozenset[str] | None = None,
    *,
    raw_messages: list[dict[str, Any]] | None = None,
    native_scope: str = "",
) -> tuple[str, list[dict[str, Any]]]:
    """Split chat-format messages into Responses ``instructions`` + ``input``.

    System/developer messages become the ``instructions`` string (the
    Responses equivalent of the system prompt); assistant tool calls become
    ``function_call`` items; tool results become ``function_call_output``
    items referenceable by ``call_id``.  The original ordering is preserved.

    A provider-native compaction checkpoint owned by *native_scope* is
    expanded into its stored ``output_items`` (the exact encrypted
    checkpoint + preserved items returned by ``/responses/compact``), which
    Responses accepts directly as input on the next turn.  *raw_messages*
    lets the caller pass the pre-sanitization messages in the same order so
    that the internal ``native_compaction`` field is available here while
    all other messages still use the sanitized copies.
    """
    instructions: list[str] = []
    items: list[dict[str, Any]] = []
    raw_list = raw_messages if raw_messages is not None else messages
    for index, msg in enumerate(messages):
        if not isinstance(msg, dict):
            continue
        raw_msg = raw_list[index] if index < len(raw_list) else msg
        record = find_native_compaction(
            raw_msg,
            protocol=NATIVE_COMPACTION_PROTOCOL_OPENAI_RESPONSES,
            scope=native_scope,
        )
        output_items = record.get("output_items") if record is not None else None
        if (
            isinstance(output_items, list)
            and output_items
            and all(isinstance(item, dict) for item in output_items)
        ):
            items.extend(dict(item) for item in output_items)
            continue
        role = str(msg.get("role", ""))
        content = msg.get("content")
        if role in ("system", "developer"):
            if isinstance(content, str):
                text = content
            elif isinstance(content, list):
                text = " ".join(
                    str(part.get("text", ""))
                    for part in content
                    if isinstance(part, dict)
                )
            else:
                text = str(content or "")
            if text.strip():
                instructions.append(text.strip())
            continue
        if role == "tool":
            if isinstance(content, str):
                output = content
            elif isinstance(content, list):
                # Responses expects a plain string output; keep the text of
                # every text block and note non-text blocks.
                output = "\n".join(
                    str(part.get("text", ""))
                    if isinstance(part, dict) and part.get("type") == "text"
                    else "[non-text tool output]"
                    for part in content
                )
            else:
                output = json.dumps(content, ensure_ascii=False, default=str)
            items.append({
                "type": "function_call_output",
                "call_id": str(msg.get("tool_call_id", "")),
                "output": output,
            })
            continue
        parts = _responses_content_parts(content, role, allowed_media)
        if role == "assistant":
            if parts:
                items.append({
                    "type": "message",
                    "role": "assistant",
                    "content": parts,
                })
            for call in msg.get("tool_calls") or []:
                if not isinstance(call, dict):
                    continue
                func = call.get("function")
                fn = func if isinstance(func, dict) else {}
                items.append({
                    "type": "function_call",
                    "call_id": str(call.get("id", "")),
                    "name": str(fn.get("name", "")),
                    "arguments": str(fn.get("arguments") or "{}"),
                })
            continue
        items.append({
            "type": "message",
            "role": role or "user",
            "content": parts or [{"type": "input_text", "text": ""}],
        })
    return "\n\n".join(instructions), items


class _OpenAISSEMessagesMixin:
    def set_protocol(self, protocol: str) -> None:
        """Select the OpenAI wire protocol for this backend.

        Args:
            protocol: ``openai-responses`` or ``openai-chat``.

        Raises:
            ValueError: When *protocol* is not one of the two supported
                protocols.  No implicit fallback exists: a configuration
                asking for an unknown protocol is a configuration error, not
                a reason to silently switch to Chat Completions.
        """
        value = str(protocol or "").strip().lower()
        if value not in _OPENAI_PROTOCOLS:
            raise ValueError(
                f"Unsupported OpenAI protocol {protocol!r}; expected one of "
                f"{sorted(_OPENAI_PROTOCOLS)}"
            )
        self.protocol = value

    def _get_client(self) -> httpx.AsyncClient:
        """Return (or create) the shared HTTP client.

        Uses a lazy initialisation pattern so that the client is only created
        when the first request is made.  The client is configured with:
        - A default timeout of ``self.http_timeout`` seconds.
        - ``trust_env=True`` so the standard proxy variables that
          :func:`encre.proxy_env.apply_network_proxy` mirrors from the user's
          General -> Network setting (``HTTP_PROXY`` / ``HTTPS_PROXY`` /
          ``ALL_PROXY`` / ``NO_PROXY``) actually reach the provider.  Without
          it the network-proxy setting was silently ignored by every
          OpenAI-compatible backend.
        """
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(
                    connect=30.0,   # 30s for cold-start APIs
                    read=self.http_timeout,
                    write=30.0,
                    pool=30.0,
                ),
                trust_env=True,
            )
        return self._client

    async def aclose(self) -> None:
        """Close the HTTP client and release all connections."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def supports_tool_calling(self) -> bool:
        """All OpenAI-protocol backends support tool calling by default."""
        return True

    def context_window_size(self) -> int:
        """Return the default context window size (128K tokens).

        Subclasses should override this to return the actual model's context
        window resolved from configuration.
        """
        return 128000

    @property
    def _keep_reasoning_content(self) -> bool:
        """Whether assistant ``reasoning_content`` is forwarded upstream.

        Driven purely by runtime facts, never by model-name heuristics:

        * the user's thinking toggle is on, or
        * a previous response from this provider actually carried thinking
          content (:attr:`_server_thinking_observed`) -- providers whose
          server-side thinking cannot be disabled (or ignore the toggle)
          are covered by this observation automatically, whatever the
          model is named in the user's config.

        When both are false the request runs non-thinking, and legacy
        reasoning endpoints reject the ``reasoning_content`` field, so it
        stays stripped.
        """
        return bool(getattr(self, "thinking_enabled", False)) or bool(
            getattr(self, "_server_thinking_observed", False)
        )

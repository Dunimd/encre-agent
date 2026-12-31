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

__doc__ = """AWS Bedrock backend driving the Converse API for chat, images, and embeddings.

Bedrock is a managed service exposing foundation models from Anthropic, Meta,
Mistral, Amazon, AI21, and Cohere behind one unified request shape, so the
caller never needs to know the vendor-specific wire format. This backend uses
the Converse API for chat and the ``InvokeModel`` API for image generation and
text embeddings.

Key characteristics:

- Authentication uses AWS credentials (access key, secret key, region). When
  they are not supplied the default AWS credential chain is used (environment
  variables, ``~/.aws/credentials``).
- All calls run through ``boto3``; the synchronous client and the synchronous
  EventStream are always driven from worker threads so the async event loop
  stays free.
- Streaming uses the Converse Stream API, whose synchronous EventStream is
  pumped from a worker thread into an ``asyncio.Queue``.
- Tool calling is enabled for the models that expose it through Converse.
- The context window is taken from the caller's model registry; no built-in
  model table or name heuristic is consulted.
- Extended thinking is supported for Anthropic Claude models via
  provider-specific request fields.

The chat model and the image/embedding model are always supplied by the
caller's configuration; no built-in model is assumed.
"""

import json
from collections.abc import AsyncGenerator
from typing import Any
from encre import BaseBackend
from encre import extract_image_source, extract_media_source
from encre.logging_config import get_logger
from encre import BackendEvent
from encre import create_backend_error, create_backend_finish, create_backend_text, create_backend_thinking, create_backend_tool_call, create_backend_tool_call_delta

from ._bedrock_common import logger as logger

from ._bedrock_part1 import _BedrockBackend_Part1 as _BedrockBackend_Part1

from ._bedrock_part2 import _BedrockBackend_Part2 as _BedrockBackend_Part2

class BedrockBackend(_BedrockBackend_Part1, _BedrockBackend_Part2, BaseBackend):
    """AWS Bedrock backend built on the unified Converse API.

    Presents a single request shape for foundation models from Anthropic,
    Meta, Mistral, Amazon, AI21, and Cohere, so callers do not need to know
    the vendor-specific request format.

    Authentication uses AWS credentials (``aws_access_key_id``,
    ``aws_secret_access_key``, ``region_name``). When credentials are not
    provided, the default AWS credential chain is used (environment
    variables, ``~/.aws/credentials``).

    Args:
        model: Bedrock model ID supplied by the caller. Empty by default;
            no built-in model is assumed.
        aws_access_key_id: Optional AWS access key ID.
        aws_secret_access_key: Optional AWS secret access key.
        region_name: AWS region name (e.g., ``"us-west-2"``). Defaults to
            ``"us-east-1"``.
        **kwargs: Additional arguments (currently unused).
    """

    multimodal_input_kinds = frozenset({"image", "pdf"})


_REEXPORTED_IMPORTS = (
    Any,
    AsyncGenerator,
    BackendEvent,
    create_backend_error,
    create_backend_finish,
    create_backend_text,
    create_backend_thinking,
    create_backend_tool_call,
    create_backend_tool_call_delta,
    extract_image_source,
    extract_media_source,
    get_logger,
    json,
)

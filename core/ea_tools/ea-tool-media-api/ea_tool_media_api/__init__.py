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

"""Package entry point for the ``ea-tool-media-api`` plugin.

Re-exports the six media-API tool instances plus the ``create_plugin`` factory
used by the plugin loader: ``transcribe_audio``, ``translate_audio``,
``create_speech``, ``create_embeddings``, ``create_moderation``, and
``rerank``.
"""

from ea_tool_media_api.plugin import create_plugin
from ea_tool_media_api.tool import (
    create_embeddings_tool,
    create_moderation_tool,
    create_speech_tool,
    rerank_tool,
    transcribe_audio_tool,
    translate_audio_tool,
)

__all__ = [
    "create_embeddings_tool",
    "create_moderation_tool",
    "create_plugin",
    "create_speech_tool",
    "rerank_tool",
    "transcribe_audio_tool",
    "translate_audio_tool",
]
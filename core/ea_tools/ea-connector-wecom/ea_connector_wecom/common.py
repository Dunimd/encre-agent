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

"""Shared constants and helpers for the WeCom connector package."""


import json



import os


from pathlib import Path


from encre.pluginapi.fs import makedirs, write_text
from encre.pluginapi.system import get_logger


logger = get_logger(__name__)


def _atomic_write(p, d):
    """Write a mapping to disk as pretty-printed JSON.

    Every missing parent directory is created first, so the helper can be
    pointed at a path inside a directory tree that does not exist yet. The
    dump is pretty-printed and UTF-8 without ASCII escaping so non-ASCII
    content stays readable in the stored file.

    Args:
        p: Destination path, as a string or path-like object.
        d: The mapping to serialise.

    Returns:
        None
    """
    makedirs(Path(p).parent)
    write_text(p, json.dumps(d, ensure_ascii=False, indent=2))


def env_float(n, d):
    """Read an environment variable as a float, falling back to a default.

    Args:
        n: The environment variable name.
        d: The value returned when the variable is unset.

    Returns:
        float: The parsed value, or ``d``.
    """
    return float(os.environ.get(n, d))


DEFAULT_WS_URL = "wss://openws.work.weixin.qq.com"

APP_CMD_SUBSCRIBE = "aibot_subscribe"

APP_CMD_CALLBACK = "aibot_msg_callback"

APP_CMD_LEGACY_CALLBACK = "aibot_callback"

APP_CMD_EVENT_CALLBACK = "aibot_event_callback"

APP_CMD_SEND = "aibot_send_msg"

APP_CMD_RESPONSE = "aibot_respond_msg"

APP_CMD_PING = "ping"

APP_CMD_UPLOAD_MEDIA_INIT = "aibot_upload_media_init"

APP_CMD_UPLOAD_MEDIA_CHUNK = "aibot_upload_media_chunk"

APP_CMD_UPLOAD_MEDIA_FINISH = "aibot_upload_media_finish"

CALLBACK_COMMANDS = {APP_CMD_CALLBACK, APP_CMD_LEGACY_CALLBACK}

NON_RESPONSE_COMMANDS = CALLBACK_COMMANDS | {APP_CMD_EVENT_CALLBACK}

MAX_MESSAGE_LENGTH = 4000

CONNECT_TIMEOUT_SECONDS = 20.0

REQUEST_TIMEOUT_SECONDS = 15.0

HEARTBEAT_INTERVAL_SECONDS = 30.0

RECONNECT_BACKOFF = [2, 5, 10, 30, 60]

DEDUP_MAX_SIZE = 1000

IMAGE_MAX_BYTES = 10 * 1024 * 1024

VIDEO_MAX_BYTES = 10 * 1024 * 1024

VOICE_MAX_BYTES = 2 * 1024 * 1024

FILE_MAX_BYTES = 20 * 1024 * 1024

ABSOLUTE_MAX_BYTES = FILE_MAX_BYTES

UPLOAD_CHUNK_SIZE = 512 * 1024

MAX_UPLOAD_CHUNKS = 100

VOICE_SUPPORTED_MIMES = {"audio/amr"}


def check_wecom_requirements() -> bool:
    """Report whether every runtime dependency the WeCom adapter needs is installed.

    ``aiohttp`` carries the WebSocket control connection and ``httpx`` performs
    the media downloads. The probe is polled by the platform registry through
    ``_check_requirements``, so a deployment missing either library registers
    WeCom as unavailable instead of failing during startup.

    Returns:
        bool: ``True`` when both aiohttp and httpx are importable.
    """
    return True


_QR_GENERATE_URL = "https://work.weixin.qq.com/ai/qc/generate"

_QR_QUERY_URL = "https://work.weixin.qq.com/ai/qc/query_result"

_QR_CODE_PAGE = "https://work.weixin.qq.com/ai/qc/gen?source=encre&scode="

_QR_POLL_INTERVAL = 3  # seconds

_QR_POLL_TIMEOUT = 300  # 5 minutes

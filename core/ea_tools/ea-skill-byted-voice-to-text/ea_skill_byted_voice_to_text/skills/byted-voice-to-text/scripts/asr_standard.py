#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

"""Standard (recording-file) ASR via the Volcano Engine BigModel API.

This module implements the asynchronous ``submit`` + ``poll`` flow for
long recordings (up to 5 hours). It mirrors the vendor's
``auc_http_demo.py`` pattern: :func:`submit_task` registers the audio,
then :func:`poll_until_done` repeatedly calls :func:`query_task` until the
status code reports completion. ``--no-poll`` returns the task id for a
later explicit query.

References:
    * Authentication: the new-console API-key flow at
      https://www.volcengine.com/docs/6561/2119699

Usage:
    # URL recognition (most common)
    python3 asr_standard.py --url "https://example.com/audio.mp3"
    # Local file recognition
    python3 asr_standard.py --file "/path/to/long_audio.wav"
    # Submit only (no polling)
    python3 asr_standard.py --url "https://..." --no-poll
    # Query an existing task
    python3 asr_standard.py --query-task-id <TASK_ID> --query-logid <X_TT_LOGID>
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import time
import uuid

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from api_key import get_speech_api_key

# ============================================================
# Endpoint and resource ID configuration
# Configurable via environment variables, with sensible defaults
# ============================================================
ASR_STANDARD_SUBMIT_URL = os.getenv(
    "MODEL_SPEECH_ASR_STANDARD_SUBMIT_URL",
    "https://openspeech.bytedance.com/api/v3/auc/bigmodel/submit",
)
ASR_STANDARD_QUERY_URL = os.getenv(
    "MODEL_SPEECH_ASR_STANDARD_QUERY_URL",
    "https://openspeech.bytedance.com/api/v3/auc/bigmodel/query",
)
ASR_STANDARD_RESOURCE_ID = os.getenv(
    "MODEL_SPEECH_ASR_STANDARD_RESOURCE_ID", "volc.bigasr.auc"
)

# Polling parameters for async task completion
DEFAULT_POLL_INTERVAL = 3       # seconds between polls
DEFAULT_POLL_MAX_TIME = 10800   # 3 hour timeout

# Standard version maximum supported audio duration
STANDARD_MAX_SECONDS = 5 * 60 * 60  # 5 hours in seconds


def log(msg: str) -> None:
    print(f"[byted-asr-standard] {msg}", file=sys.stderr)


def fail_json(error_code: str, message: str, **extra) -> None:
    """Emit a JSON error payload to stdout and exit non-zero.

    Args:
        error_code: Stable machine-readable code (e.g. ``FILE_NOT_FOUND``).
        message: Human-readable description.
        **extra: Additional fields merged into the payload, such as
            ``task_id`` or ``logid`` for contextual debugging.
    """
    payload = {"error": error_code, "message": message}
    payload.update(extra)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    sys.exit(1)


try:
    import requests
except ImportError:
    fail_json("MISSING_DEPENDENCY", "requests 库未安装，请执行 pip install requests")


# ============================================================
# Header
# ============================================================
def _build_headers(appid: str | None = None, token: str | None = None) -> dict:
    """
    Build request headers for standard ASR API.

    Authentication method (consistent with flash version asr_flash.py):
      - New console: X-Api-Key header
      - Legacy console: X-Api-App-Key + X-Api-Access-Key headers
    """
    app_id = appid or os.getenv("MODEL_SPEECH_APP_ID", "").strip()
    api_key = token or get_speech_api_key().strip()

    if not api_key:
        fail_json(
            "CREDENTIALS_NOT_CONFIGURED",
            "MODEL_SPEECH_API_KEY must be configured as an environment variable."
            " See: https://www.volcengine.com/docs/6561/2119699",
            missing_credentials=["MODEL_SPEECH_API_KEY"],
        )

    headers = {
        "X-Api-Resource-Id": ASR_STANDARD_RESOURCE_ID,
        "X-Api-Request-Id": str(uuid.uuid4()),
        "X-Api-Sequence": "-1",
    }

    if app_id:
        headers["X-Api-App-Key"] = app_id
        headers["X-Api-Access-Key"] = api_key
    else:
        headers["X-Api-Key"] = api_key

    return headers


# ============================================================
# File to Base64 encoding
# ============================================================
def file_to_base64(file_path: str) -> str:
    with open(file_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


# ============================================================
# Submit Task
# ============================================================
def submit_task(
    audio_url: str | None = None,
    file_path: str | None = None,
    appid: str | None = None,
    token: str | None = None,
    language: str | None = None,
) -> dict:
    """
    Submit recognition task to Volcano Engine standard ASR.

    Args:
        audio_url: Audio URL (alternative to file_path).
        file_path: Local file path (will be Base64 encoded).
        appid: App ID (optional).
        token: API Key (optional).
        language: Language code (optional).

    Returns:
        {"task_id": str, "x_tt_logid": str}
    """
    headers = _build_headers(appid=appid, token=token)
    task_id = headers["X-Api-Request-Id"]

    audio_payload: dict = {}
    if audio_url:
        audio_payload["url"] = audio_url
    elif file_path:
        if not os.path.isfile(file_path):
            fail_json("FILE_NOT_FOUND", f"音频文件不存在: {file_path}")
        if os.path.getsize(file_path) == 0:
            fail_json("FILE_EMPTY", f"音频文件为空: {file_path}")
        audio_payload["data"] = file_to_base64(file_path)
    else:
        fail_json("NO_INPUT", "必须提供 --url 或 --file")

    if language:
        audio_payload["language"] = language

    request_body = {
        "user": {"uid": headers.get("X-Api-App-Key", "skill_asr_user")},
        "audio": audio_payload,
        "request": {
            "model_name": "bigmodel",
            "enable_itn": True,
            "enable_punc": True,
            "show_utterances": True,
        },
    }

    log(f"正在提交标准版识别任务: task_id={task_id}")
    try:
        resp = requests.post(
            ASR_STANDARD_SUBMIT_URL,
            data=json.dumps(request_body),
            headers=headers,
            timeout=60,
        )
    except requests.RequestException as e:
        fail_json("NETWORK_ERROR", f"提交请求网络异常: {e}")

    resp_status = resp.headers.get("X-Api-Status-Code", "")
    x_tt_logid = resp.headers.get("X-Tt-Logid", "")

    if resp_status != "20000000":
        msg = resp.headers.get("X-Api-Message", "未知错误")
        fail_json(
            "SUBMIT_FAILED",
            f"标准版任务提交失败: code={resp_status}, msg={msg}",
            task_id=task_id,
            logid=x_tt_logid,
        )

    log(f"任务已提交: task_id={task_id}, logid={x_tt_logid}")
    return {"task_id": task_id, "x_tt_logid": x_tt_logid}


# ============================================================
# Query task status
# ============================================================
def query_task(
    task_id: str,
    x_tt_logid: str,
    appid: str | None = None,
    token: str | None = None,
) -> dict:
    """Query the status of a previously submitted standard ASR task.

    The query echoes the original ``task_id`` as ``X-Api-Request-Id`` and
    the submit's log id as ``X-Tt-Logid``, which is what the vendor uses to
    route the poll back to the right task.

    Args:
        task_id: Task id returned by :func:`submit_task`.
        x_tt_logid: Submit-time log id echoed back to the server.
        appid / token: Credentials, forwarded to :func:`_build_headers`.

    Returns:
        A dict with ``status_code``, ``message``, ``logid`` and the decoded
        ``body``. Network failures return a ``NETWORK_ERROR`` status instead
        of raising, so the caller can keep polling.
    """
    headers = _build_headers(appid=appid, token=token)
    headers["X-Api-Request-Id"] = task_id
    headers["X-Tt-Logid"] = x_tt_logid

    try:
        resp = requests.post(
            ASR_STANDARD_QUERY_URL,
            data=json.dumps({}),
            headers=headers,
            timeout=30,
        )
    except requests.RequestException as e:
        return {
            "status_code": "NETWORK_ERROR",
            "message": str(e),
            "logid": "",
            "body": {},
        }

    return {
        "status_code": resp.headers.get("X-Api-Status-Code", ""),
        "message": resp.headers.get("X-Api-Message", ""),
        "logid": resp.headers.get("X-Tt-Logid", ""),
        "body": resp.json() if resp.text.strip() else {},
    }


# ============================================================
# Poll until task completes
# ============================================================
def poll_until_done(
    task_id: str,
    x_tt_logid: str,
    appid: str | None = None,
    token: str | None = None,
    poll_interval: int = DEFAULT_POLL_INTERVAL,
    poll_max_time: int = DEFAULT_POLL_MAX_TIME,
) -> dict:
    """
    Poll standard ASR task until completion or timeout.

    Returns parsed result dict on success, exits on timeout/failure.
    """
    start = time.time()
    while True:
        elapsed = time.time() - start
        if elapsed > poll_max_time:
            fail_json(
                "POLL_TIMEOUT",
                f"标准版识别任务超时: task_id={task_id}, "
                f"已等待 {int(elapsed)} 秒（上限 {poll_max_time} 秒）",
                task_id=task_id,
            )

        qr = query_task(task_id, x_tt_logid, appid=appid, token=token)
        code = qr["status_code"]

        if code == "20000000":
            log(f"识别完成: task_id={task_id}")
            return qr["body"]
        elif code in ("20000001", "20000002"):
            log(
                f"任务进行中: code={code}, "
                f"已等待 {int(elapsed)}s, {poll_interval}s 后重试..."
            )
            time.sleep(poll_interval)
        else:
            fail_json(
                "TASK_FAILED",
                f"标准版识别失败: code={code}, msg={qr['message']}",
                task_id=task_id,
                logid=qr["logid"],
            )


# ============================================================
# Text extraction (unified format for all response types)
# ============================================================
def extract_text(result: dict) -> str:
    """
    Extract plain text from Volcano ASR standard response JSON.

    Compatible with multiple response formats:
      - result.text
      - result.utterances[].text
      - utterances[].text (top-level list)
      - result[] (array format)
    """
    text_parts: list[str] = []

    if "result" in result:
        res = result["result"]
        if isinstance(res, list):
            for item in res:
                if isinstance(item, dict) and "text" in item:
                    text_parts.append(item["text"])
        elif isinstance(res, dict):
            if "text" in res:
                text_parts.append(res["text"])
            elif "utterances" in res:
                for utt in res["utterances"]:
                    if "text" in utt:
                        text_parts.append(utt["text"])

    if not text_parts and "utterances" in result:
        for utt in result["utterances"]:
            if "text" in utt:
                text_parts.append(utt["text"])

    return "".join(text_parts)


# ============================================================
# CLI main entry point
# ============================================================
def main() -> None:
    """
    CLI main entry point for Volcano Engine BigModel ASR Standard.

    Supports URL input, local file upload, and query of existing tasks.
    """
    parser = argparse.ArgumentParser(
        description="火山引擎 BigModel ASR 标准版（录音文件识别，异步 submit+poll）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
示例:
  #  URL recognition

  python3 asr_standard.py --url "https://example.com/audio.mp3"

  #  Local file recognition

  python3 asr_standard.py --file "/path/to/long_audio.wav"

  # 仅提交（不轮询）
  python3 asr_standard.py --url "https://..." --no-poll

  #  Query existing task

  python3 asr_standard.py --query-task-id <ID> --query-logid <LOGID>
        """,
    )

    input_group = parser.add_mutually_exclusive_group()
    input_group.add_argument("--url", help="音频文件的 URL 地址")
    input_group.add_argument("--file", help="本地音频文件路径")

    parser.add_argument(
        "--appid",
        help="火山引擎 ASR App ID (也可通过环境变量 MODEL_SPEECH_APP_ID 设置)",
    )
    parser.add_argument(
        "--token",
        help="火山引擎 ASR API Key (也可通过环境变量 MODEL_SPEECH_API_KEY 设置)",
    )
    parser.add_argument(
        "--language",
        help="语言代码，如 zh-CN, ja-JP, en-US (可选，不传则自动识别)",
    )
    parser.add_argument(
        "--no-poll",
        action="store_true",
        help="仅提交任务，不轮询结果（返回 task_id 供后续查询）"
    )
    parser.add_argument(
        "--poll-interval",
        type=int,
        default=DEFAULT_POLL_INTERVAL,
        help=f"轮询间隔秒数 (默认: {DEFAULT_POLL_INTERVAL})",
    )
    parser.add_argument(
        "--poll-max-time",
        type=int,
        default=DEFAULT_POLL_MAX_TIME,
        help=f"最大轮询时间秒数 (默认: {DEFAULT_POLL_MAX_TIME})",
    )

    # Parameters for querying an existing task
    parser.add_argument(
        "--query-task-id",
        help="查询已有任务的 task_id（与 --query-logid 配合使用）",
    )
    parser.add_argument(
        "--query-logid",
        default="",
        help="查询时传入的 X-Tt-Logid（可选）",
    )

    args = parser.parse_args()

    # Mode 1: Query an existing task

    if args.query_task_id:
        log(f"查询任务: task_id={args.query_task_id}")
        result = poll_until_done(
            task_id=args.query_task_id,
            x_tt_logid=args.query_logid,
            appid=args.appid,
            token=args.token,
            poll_interval=args.poll_interval,
            poll_max_time=args.poll_max_time,
        )
        text = extract_text(result)
        if text:
            print(text)
        else:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    # Mode 2: Submit a new task
    if not args.url and not args.file:
        fail_json("NO_INPUT", "必须提供 --url 或 --file（或 --query-task-id 查询已有任务）")

    submit_result = submit_task(
        audio_url=args.url,
        file_path=args.file,
        appid=args.appid,
        token=args.token,
        language=args.language,
    )

    task_id = submit_result["task_id"]
    x_tt_logid = submit_result["x_tt_logid"]

    if args.no_poll:
        print(json.dumps({
            "task_id": task_id,
            "x_tt_logid": x_tt_logid,
            "status": "submitted",
            "message": "任务已提交，使用以下命令查询结果:",
            "query_command": (
                f"python3 asr_standard.py "
                f"--query-task-id {task_id} --query-logid {x_tt_logid}"
            ),
        }, ensure_ascii=False, indent=2))
        return

    # Poll until the submitted task completes
    result = poll_until_done(
        task_id=task_id,
        x_tt_logid=x_tt_logid,
        appid=args.appid,
        token=args.token,
        poll_interval=args.poll_interval,
        poll_max_time=args.poll_max_time,
    )
    text = extract_text(result)
    if text:
        log(f"识别成功，文本长度: {len(text)} 字符")
        print(text)
    else:
        log("警告: 未提取到文本，输出原始 JSON")
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

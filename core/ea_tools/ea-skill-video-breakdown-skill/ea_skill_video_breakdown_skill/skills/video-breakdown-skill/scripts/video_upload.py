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

"""Upload a local video file to Volcano Engine TOS object storage.

Uploads the given local file to the configured TOS bucket and returns a signed
URL valid for seven days, which downstream steps (such as
``process_video.py``) can use to fetch the media over HTTP.

Usage:
    python scripts/video_upload.py "<file_path>" [bucket_name]

Examples:
    python scripts/video_upload.py "/path/to/video.mp4"
    python scripts/video_upload.py "/path/to/video.mp4" "my-bucket"
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime

import tos
from tos import HttpMethodType

DEFAULT_BUCKET = "video-breakdown-uploads"
DEFAULT_REGION = "cn-beijing"


def video_upload_to_tos(file_path: str, bucket_name: str = None) -> dict:
    """Upload a local video file to TOS and return a signed URL.

    Args:
        file_path: Path to the local video file on disk.
        bucket_name: Optional TOS bucket name; falls back to the configured
            bucket or ``DEFAULT_BUCKET`` when omitted.

    Returns:
        dict: Contains ``video_url`` on success, or ``error`` on failure.
    """
    if bucket_name is None:
        bucket_name = os.getenv("DATABASE_TOS_BUCKET") or os.getenv(
            "TOS_BUCKET", DEFAULT_BUCKET
        )
    region = os.getenv("DATABASE_TOS_REGION") or os.getenv("TOS_REGION", DEFAULT_REGION)

    #  Check file

    if not os.path.exists(file_path):
        return {"error": f"文件不存在: {file_path}"}
    if not os.path.isfile(file_path):
        return {"error": f"路径不是文件: {file_path}"}

    file_size = os.path.getsize(file_path)
    max_size = 2 * 1024 * 1024 * 1024  # 2GB
    if file_size > max_size:
        return {"error": f"File too large ({file_size / 1024 / 1024:.0f}MB), max supported 2GB"}

    #  Get credentials

    access_key = os.getenv("VOLCENGINE_ACCESS_KEY", "")
    secret_key = os.getenv("VOLCENGINE_SECRET_KEY", "")
    session_token = ""

    if not access_key or not secret_key:
        try:
            from veadk.auth.veauth.utils import get_credential_from_vefaas_iam

            cred = get_credential_from_vefaas_iam()
            access_key = cred.access_key_id
            secret_key = cred.secret_access_key
            session_token = cred.session_token
        except Exception:
            pass

    if not access_key or not secret_key:
        return {
            "error": "缺少 TOS 访问凭证，请设置 VOLCENGINE_ACCESS_KEY 和 VOLCENGINE_SECRET_KEY"
        }

    #  Auto-generate object_key

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = os.path.basename(file_path)
    object_key = f"video_breakdown/upload/{timestamp}_{filename}"

    #  Upload

    client = None
    try:
        endpoint = f"tos-{region}.volces.com"
        client = tos.TosClientV2(
            ak=access_key,
            sk=secret_key,
            security_token=session_token,
            endpoint=endpoint,
            region=region,
        )

        #  Check bucket

        try:
            client.head_bucket(bucket_name)
        except tos.exceptions.TosServerError as e:
            if e.status_code == 404:
                return {"error": f"TOS bucket {bucket_name} does not exist"}
            raise

        print(f"上传中: {file_path} -> {bucket_name}/{object_key}", file=sys.stderr)
        client.put_object_from_file(
            bucket=bucket_name, key=object_key, file_path=file_path
        )

        #  Generate signed URL (valid for 7 days)

        signed_url_output = client.pre_signed_url(
            http_method=HttpMethodType.Http_Method_Get,
            bucket=bucket_name,
            key=object_key,
            expires=604800,
        )

        return {
            "video_url": signed_url_output.signed_url,
            "bucket": bucket_name,
            "object_key": object_key,
            "file_size_mb": round(file_size / 1024 / 1024, 2),
            "message": "上传成功！使用 video_url 调用 process_video.py 进行视频分镜分析",
        }

    except tos.exceptions.TosClientError as e:
        return {"error": f"TOS 客户端错误: {e}"}
    except tos.exceptions.TosServerError as e:
        return {"error": f"TOS 服务端错误: {e.message}"}
    except Exception as e:
        return {"error": f"上传失败: {str(e)}"}
    finally:
        if client:
            client.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python video_upload.py <file_path> [bucket_name]")
        sys.exit(1)

    path = sys.argv[1]
    bucket = sys.argv[2] if len(sys.argv) > 2 else None
    result = video_upload_to_tos(path, bucket)
    print(json.dumps(result, ensure_ascii=False, indent=2))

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

"""Foundation-model listing for the ARK trainer CLI.

Two listings are exposed, each using the transport that fits the endpoint:

* `list_foundation_models` — a paged listing of foundation models, filtered
  by name and supported customization type. The catalog endpoint has no
  stable model on the SDK side and its response schema shifts between
  releases, so this one signs its own HTTP requests through
  `_ark_api_request`.
* `list_foundation_model_versions` — a paged listing of the published
  versions of one foundation model. This is a read-only endpoint the ARK
  SDK already models, so it goes through the SDK client instead.
"""

import datetime
import hashlib
import hmac
import json
import os
import traceback
from urllib.parse import quote

import requests
from dotenv import load_dotenv

from ark_sdk.core.client.ark import default_ark_client
from ark_sdk.types.foundation_model.foundation_model import (
    ListFoundationModelVersionsRequest,
)

# Load ``.env`` once at import time so credentials are available to every
# call site, not only to the helpers that invoke ``load_dotenv()`` themselves.
load_dotenv()


# =========================================================================
# ARK API — signing helpers
# =========================================================================


def _ark_api_request(action: str, method: str = "POST", body=None, params=None) -> dict:
    """Issue a signed VolcEngine ``ark`` API request.

    VolcEngine's HMAC-SHA256 scheme signs a canonical request string built
    from the HTTP method, path, query parameters, the selected headers, and
    the SHA-256 of the body. A single header name spelled wrong (case, order,
    missing colon) breaks the signature and the gateway answers 403, so the
    ordering below is deliberate and follows the reference implementation.

    Args:
        action: API action name (e.g. ``ListFoundationModels``).
        method: HTTP method; defaults to ``POST``.
        body: Optional JSON-serializable request body.
        params: Optional URL query parameters.

    Returns:
        Parsed JSON response body.

    Raises:
        ValueError: If required credentials are not present in the
            environment.
        requests.HTTPError: On non-2xx responses.
    """
    # Credentials come from the environment. ARK_SESSION_TOKEN is an
    # optional short-lived token used only for STS-style authentication.
    ak = os.getenv("VOLCENGINE_ACCESS_KEY")
    sk = os.getenv("VOLCENGINE_SECRET_KEY")
    region = os.getenv("ARK_REGION") or os.getenv("REGION") or "cn-beijing"
    session_token = os.getenv("ARK_SESSION_TOKEN") or os.getenv("SESSION_TOKEN")

    if not ak or not sk:
        raise ValueError("??? VOLCENGINE_ACCESS_KEY ? VOLCENGINE_SECRET_KEY ????")

    service = "ark"
    version = "2024-01-01"
    host = f"ark.{region}.volcengineapi.com"
    content_type = "application/json; charset=utf-8"

    # VolcEngine signs the raw request body bytes, so the body is serialized
    # once and that exact string is reused for both signing and the outgoing
    # request. Re-serializing would hash differently when key order changes.
    request_body = json.dumps(body) if body else ""

    # Action and Version must also ride in the query string.
    query_params = params or {}
    query_params.update(
        {
            "Action": action,
            "Version": version,
        }
    )

    now = _utc_now()
    x_date = now.strftime("%Y%m%dT%H%M%SZ")
    short_x_date = x_date[:8]

    x_content_sha256 = _hash_sha256(request_body)
    sign_result = {
        "Host": host,
        "X-Content-Sha256": x_content_sha256,
        "X-Date": x_date,
        "Content-Type": content_type,
    }

    # Session-token signing is rare and only used for STS flows.
    if session_token:
        sign_result["X-Security-Token"] = session_token

    # Signed headers are always lowercased and sorted.
    signed_headers_list = ["content-type", "host", "x-content-sha256", "x-date"]
    if "X-Security-Token" in sign_result:
        signed_headers_list.append("x-security-token")

    signed_headers_str = ";".join(sorted(signed_headers_list))

    # The canonical request lowercases header keys, while the Authorization
    # header that goes on the wire needs the original casing for values.
    header_key_map = {
        "content-type": "Content-Type",
        "host": "Host",
        "x-content-sha256": "X-Content-Sha256",
        "x-date": "X-Date",
        "x-security-token": os.getenv("X-Security-Token", ""),
    }
    header_lines = []
    for header_key in sorted(signed_headers_list):
        header_value = sign_result[header_key_map[header_key]]
        header_lines.append(f"{header_key}:{header_value}")

    canonical_headers_str = "\n".join(header_lines)

    canonical_request_str = "\n".join(
        [
            method.upper(),
            "/",
            _norm_query(query_params),
            canonical_headers_str,
            "",
            signed_headers_str,
            x_content_sha256,
        ]
    )

    hashed_canonical_request = _hash_sha256(canonical_request_str)
    credential_scope = "/".join([short_x_date, region, service, "request"])
    string_to_sign = "\n".join(
        ["HMAC-SHA256", x_date, credential_scope, hashed_canonical_request]
    )

    # Signing key chain follows the standard HMAC-SHA256 ladder:
    # date -> region -> service -> "request".
    k_date = _hmac_sha256(sk.encode("utf-8"), short_x_date)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, service)
    k_signing = _hmac_sha256(k_service, "request")
    signature = _hmac_sha256(k_signing, string_to_sign).hex()

    sign_result["Authorization"] = (
        "HMAC-SHA256 Credential={}, SignedHeaders={}, Signature={}".format(
            ak + "/" + credential_scope,
            signed_headers_str,
            signature,
        )
    )

    response = requests.request(
        method=method,
        url=f"https://{host}/",
        headers=sign_result,
        params=query_params,
        data=request_body,
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def _norm_query(params: dict) -> str:
    """Build a canonical query string in the VolcEngine-required form.

    Rules that differ from the default ``urlencode`` output:

    * keys sorted ascending,
    * values quoted with ``safe="-_.~"`` (VolcEngine's stricter set),
    * trailing ``&`` removed,
    * literal ``+`` re-encoded to ``%20`` because the gateway treats
      ``+`` as a space character.

    Args:
        params: Mapping of query keys to values; a value may also be a
            list, in which case the key is repeated once per item.

    Returns:
        The canonicalized, ampersand-terminated-then-trimmed query string.
    """
    query = ""
    for key in sorted(params.keys()):
        if isinstance(params[key], list):
            for k in params[key]:
                query = (
                    query + quote(key, safe="-_.~") + "=" + quote(k, safe="-_.~") + "&"
                )
        else:
            query = (
                query
                + quote(key, safe="-_.~")
                + "="
                + quote(params[key], safe="-_.~")
                + "&"
            )
    query = query[:-1]
    return query.replace("+", "%20")


def _hmac_sha256(key: bytes, content: str) -> bytes:
    return hmac.new(key, content.encode("utf-8"), hashlib.sha256).digest()


def _hash_sha256(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _utc_now() -> datetime.datetime:
    """Return a timezone-aware UTC timestamp.

    Kept as a tiny helper so the caller can rely on the return value
    being timezone-aware even in environments where ``datetime.timezone``
    is not yet available.

    Returns:
        The current UTC time, aware in either case.
    """
    try:
        from datetime import timezone

        return datetime.datetime.now(timezone.utc)
    except ImportError:

        class UTC(datetime.tzinfo):
            def utcoffset(self, dt):
                return datetime.timedelta(0)

            def tzname(self, dt):
                return "UTC"

            def dst(self, dt):
                return datetime.timedelta(0)

        return datetime.datetime.now(UTC())


def list_foundation_models(args):
    """List foundation models matching the caller's filters.

    The ``FoundationModelTag.Domains = ["LLM"]`` filter is hard-coded
    because non-LLM foundation models (embeddings, multimodal) are
    listed through a different endpoint and mixing them here would
    confuse downstream callers.

    Results are rendered as an aligned table and the raw item dictionaries
    are returned to the caller.

    Args:
        args: ``argparse.Namespace`` with ``name``,
            ``supported_customization_type``, ``page_size`` and
            ``page_number``.

    Returns:
        The list of item dictionaries returned by the API, or ``None``
        on error.
    """
    print("\n=== Query foundation model list ===")
    try:
        # Foundation-model queries are always scoped to LLM models.
        filter_params = {"FoundationModelTag": {"Domains": ["LLM"]}}

        # Optional: fuzzy filter on the model name.
        if args.name:
            filter_params["Name"] = args.name

        # Optional: filter on the supported customization type.
        if args.supported_customization_type:
            filter_params["SupportedCustomizationTypes"] = [
                args.supported_customization_type
            ]

        request_body = {
            "Filter": filter_params,
            "PageNumber": args.page_number,
            "PageSize": args.page_size,
            "SortBy": "CreateTime",
            "SortOrder": "Desc",
        }

        resp_data = _ark_api_request(
            action="ListFoundationModels", method="POST", body=request_body
        )

        result = resp_data.get("Result", {})
        items = result.get("Items", [])
        total_count = result.get("TotalCount", len(items))
        print(f"Found {total_count} foundation models (this page: {len(items)}):")
        print("-" * 150)
        print(f"{'Model Name':<30} {'Version':<15} {'Description'}")
        print("-" * 150)

        for item in items:
            model_name = item.get("Name", "unknown")
            primary_version = item.get("PrimaryVersion", "unknown")
            description = item.get("Description", item.get("DisplayDescription", ""))

            # Clip long descriptions so the printed table stays readable.
            if len(description) > 200:
                description = description[:197] + "..."

            print(f"{model_name:<30} {primary_version:<15} {description}")

        return items
    except requests.exceptions.RequestException as e:
        print(f"Query failed: HTTP request error - {str(e)}")
        if hasattr(e, "response") and e.response is not None:
            print(f"Response body: {e.response.text}")
        return None
    except Exception as e:
        print(f"Query failed: {str(e)}")
        traceback.print_exc()
        return None


def list_foundation_model_versions(args):
    """List all published versions of a foundation model.

    Args:
        args: ``argparse.Namespace`` with ``model_name``, ``page_size``
            and ``page_number``.

    Returns:
        The list of version items from the SDK response, or ``None``
        on error.
    """
    print(f"\n=== Query foundation model versions ({args.model_name}) ===")
    try:
        # ARK's canonical model names use dashes; callers sometimes pass
        # dotted names, so normalize here instead of trusting the SDK.
        model_name = args.model_name.replace(".", "-")

        req = ListFoundationModelVersionsRequest(
            FoundationModelName=model_name,
            PageSize=args.page_size,
            PageNumber=args.page_number,
        )
        ark_client = default_ark_client()
        resp = ark_client.list_foundation_model_versions(req)

        print(f"Foundation model: {args.model_name}")
        # Accept both pydantic v1 (`.dict()`) and v2 (`.model_dump()`)
        # item shapes when serializing the entries below.
        items = getattr(resp, "Items", getattr(resp, "items", []))
        total = len(items)
        print(f"Total versions: {total}")
        print("-" * 100)
        print(f"{'Version':<25} {'Status':<10} {'Created':<25} {'Description'}")
        print("-" * 100)

        for item in items:
            item_dict = (
                item.model_dump()
                if hasattr(item, "model_dump")
                else item.dict()
                if hasattr(item, "dict")
                else dict(item)
            )
            # Field spelling depends on how the SDK wrapped the response:
            # CamelCase for the raw API, snake_case for the SDK model, so
            # both spellings are tried.
            model_version = item_dict.get(
                "ModelVersion", item_dict.get("model_version", "unknown")
            )
            status = item_dict.get("Status", item_dict.get("status", "unknown"))
            create_time = item_dict.get(
                "CreateTime", item_dict.get("create_time", "unknown")
            )
            description = item_dict.get("Description", item_dict.get("description", ""))
            print(
                f"{model_version:<25} {status:<10} {create_time:<25} {description or ''}"
            )

        return resp.Items
    except Exception as e:
        print(f"Query failed: {str(e)}")
        return None
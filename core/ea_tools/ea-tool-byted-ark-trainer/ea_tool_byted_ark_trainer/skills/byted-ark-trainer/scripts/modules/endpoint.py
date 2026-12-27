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

"""
Inference endpoint management for the ARK Trainer Helper CLI.

Wraps the ``volcenginesdkark`` SDK so that every endpoint operation is a
plain function taking a parsed argparse namespace, and owns the credential
loading from environment variables. Each endpoint serves one custom
fine-tuned model over HTTPS.

Function names line up one-to-one with the ``endpoint`` subcommands
declared in `ark_trainer_helper.py`: create, list, get, certificate,
stop, and delete.
"""

import os
from dotenv import load_dotenv
from volcenginesdkark.api.ark_api import ARKApi
from volcenginesdkark.models.create_endpoint_request import CreateEndpointRequest
from volcenginesdkark.models.model_reference_for_create_endpoint_input import (
    ModelReferenceForCreateEndpointInput,
)
from volcenginesdkark.models.list_endpoints_request import ListEndpointsRequest
from volcenginesdkark.models.get_endpoint_request import GetEndpointRequest
from volcenginesdkark.models.get_endpoint_certificate_request import (
    GetEndpointCertificateRequest,
)
from volcenginesdkark.models.stop_endpoint_request import StopEndpointRequest
from volcenginesdkark.models.delete_endpoint_request import DeleteEndpointRequest
from volcenginesdkcore.configuration import Configuration


def init_api_client():
    """
    Build a configured ARK API client, or ``None`` when unauthenticated.

    Credentials come from ``VOLCENGINE_ACCESS_KEY`` and
    ``VOLCENGINE_SECRET_KEY``, read directly or via ``python-dotenv`` from a
    ``.env`` file. The client is pinned to the ``cn-beijing`` region and
    installed as the process-wide SDK default.

    Returns:
        An ``ARKApi`` instance ready for endpoint operations, or ``None``
        when either credential is missing (an error hint is printed then).
    """
    load_dotenv()
    access_key = os.getenv("VOLCENGINE_ACCESS_KEY")
    secret_key = os.getenv("VOLCENGINE_SECRET_KEY")

    if not access_key or not secret_key:
        print("Error: Authentication credentials are required")
        print("Set the environment variables VOLCENGINE_ACCESS_KEY and VOLCENGINE_SECRET_KEY")
        return None

    # SDK client configuration: credentials plus the fixed target region.
    config = Configuration()
    config.ak = access_key
    config.sk = secret_key
    config.region = "cn-beijing"
    config.endpoint = "ark.cn-beijing.volces.com"

    # Install as the process default so SDK calls that take no explicit
    # configuration pick these settings up automatically.
    Configuration.set_default(config)

    # The no-argument constructor reads the default configuration above.
    return ARKApi()


def create_endpoint(api, args):
    """
    Deploy a custom model as a new inference endpoint.

    The model to deploy is the ``--custom-model-id`` argument; without it
    there is nothing to serve, so the function aborts early.

    Args:
        api: An initialized ``ARKApi`` client.
        args: Parsed CLI arguments providing ``name``, ``description``,
              ``custom_model_id``, and ``project_name``.

    Returns:
        The new endpoint ID on success, ``None`` on failure or when the
        required model ID is absent.
    """
    print("=== Create Endpoint ===")

    # The model reference carries which model the endpoint should serve.
    model_reference = ModelReferenceForCreateEndpointInput()

    # Only custom model IDs are supported here; foundation models need a
    # different request shape that this helper does not cover.
    if args.custom_model_id:
        model_reference.custom_model_id = args.custom_model_id
        print(f"Using custom model: {args.custom_model_id}")
    else:
        print("Error: --custom-model-id argument is required")
        return None

    # Assemble the creation request from the user-supplied fields.
    request = CreateEndpointRequest(
        name=args.name,
        description=args.description,
        model_reference=model_reference,
        project_name=args.project_name,
    )

    try:
        response = api.create_endpoint(request)
        print(f"Created successfully! Endpoint ID: {response.id}")
        return response.id
    except Exception as e:
        print(f"Creation failed: {str(e)}")
        return None


def list_endpoints(api, args):
    """
    List the inference endpoints of a project with pagination.

    Prints one summary line per endpoint carrying its ID, name, and
    status.

    Args:
        api: An initialized ``ARKApi`` client.
        args: Parsed CLI arguments providing ``page_size``,
              ``page_number``, and ``project_name``.

    Returns:
        The list of endpoint objects on success, an empty list on failure.
    """
    print("\n=== List Endpoints ===")

    # Pagination values are forwarded straight through from the CLI flags.
    request = ListEndpointsRequest(
        page_size=args.page_size,
        page_number=args.page_number,
        project_name=args.project_name,
    )

    try:
        response = api.list_endpoints(request)
        print(f"Found {len(response.items)} endpoints")
        for item in response.items:
            print(f"- ID: {item.id}, Name: {item.name}, Status: {item.status}")
        return response.items
    except Exception as e:
        print(f"List failed: {str(e)}")
        return []


def get_endpoint(api, args):
    """
    Fetch and display the full record of one endpoint.

    Reports name, status, description, creation time, and -- when present --
    the referenced custom model ID.

    Args:
        api: An initialized ``ARKApi`` client.
        args: Parsed CLI arguments providing ``endpoint_id``.

    Returns:
        The endpoint response object on success, ``None`` on failure.
    """
    print(f"\n=== Get Endpoint Details ({args.endpoint_id}) ===")

    # The request is keyed only by the endpoint ID from the CLI.
    request = GetEndpointRequest(id=args.endpoint_id)

    try:
        response = api.get_endpoint(request)
        print(f"Endpoint name: {response.name}")
        print(f"Endpoint status: {response.status}")
        print(f"Endpoint description: {response.description}")
        print(f"Created at: {response.create_time}")
        # model_reference may name either a custom model or a foundation
        # model; only the custom model ID is reported here.
        if response.model_reference:
            if (
                hasattr(response.model_reference, "custom_model_id")
                and response.model_reference.custom_model_id
            ):
                print(f"Custom model ID: {response.model_reference.custom_model_id}")
        return response
    except Exception as e:
        print(f"Fetch failed: {str(e)}")
        return None


def get_endpoint_certificate(api, args):
    """
    Retrieve the TLS certificate associated with an endpoint.

    Shows the validity window and the PCA (private certificate authority)
    name and host, which callers need to trust the endpoint's HTTPS URL.

    Args:
        api: An initialized ``ARKApi`` client.
        args: Parsed CLI arguments providing ``endpoint_id``.

    Returns:
        The certificate response object on success, ``None`` on failure.
    """
    print(f"\n=== Get Endpoint Certificate ({args.endpoint_id}) ===")

    # Certificate lookups are keyed by endpoint ID only.
    request = GetEndpointCertificateRequest(id=args.endpoint_id)

    try:
        response = api.get_endpoint_certificate(request)
        print(f"Certificate valid from: {response.not_before}")
        print(f"Certificate valid until: {response.not_after}")
        print(f"PCA name: {response.pca_name}")
        print(f"PCA host: {response.pca_host}")
        return response
    except Exception as e:
        print(f"Fetch failed: {str(e)}")
        return None


def stop_endpoint(api, args):
    """
    Stop a running inference endpoint.

    The stop is processed gracefully: the endpoint stops accepting new
    requests once it completes, and it remains eligible to be restarted.

    Args:
        api: An initialized ``ARKApi`` client.
        args: Parsed CLI arguments providing ``endpoint_id``.

    Returns:
        The stop response object on success, ``None`` on failure.
    """
    print(f"\n=== Stop Endpoint ({args.endpoint_id}) ===")

    # Stop requests are keyed by endpoint ID only.
    request = StopEndpointRequest(id=args.endpoint_id)

    try:
        response = api.stop_endpoint(request)
        print("Stop request submitted successfully")
        return response
    except Exception as e:
        print(f"Stop failed: {str(e)}")
        return None


def delete_endpoint(api, args):
    """
    Permanently delete an inference endpoint.

    The deletion is irreversible: once the request is processed the
    endpoint and its serving configuration cannot be recovered.

    Args:
        api: An initialized ``ARKApi`` client.
        args: Parsed CLI arguments providing ``endpoint_id``.

    Returns:
        The delete response object on success, ``None`` on failure.
    """
    print(f"\n=== Delete Endpoint ({args.endpoint_id}) ===")

    # Deletion is keyed by endpoint ID only.
    request = DeleteEndpointRequest(id=args.endpoint_id)

    try:
        response = api.delete_endpoint(request)
        print("Delete request submitted successfully")
        return response
    except Exception as e:
        print(f"Delete failed: {str(e)}")
        return None
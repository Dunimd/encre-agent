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

__doc__ = """Module: ea_tool_cloud_storage.plugin

Plugin manifest and factory for the ``ea-tool-cloud-storage`` system-default
plugin.

The harness discovers plugins by finding a ``create_plugin`` callable inside
each packaged plugin directory. This module registers the multi-provider
``cloud_storage`` tool as a bundled, system-default plugin so it is always
available; providers themselves are resolved lazily inside the tool so
missing optional SDKs (boto3 / google-cloud-storage / azure-storage-blob)
never break tool discovery.
"""


from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource
from ea_tool_cloud_storage.tool import cloud_storage_tool


def create_plugin() -> EncrePlugin:
    """Build and return a fresh :class:`EncrePlugin` instance.

    We construct a new :class:`_CloudStoragePlugin` on each call (rather
    than caching a module-level singleton) so concurrent test runs and any
    harness that reloads the plugin package never share mutable state.
    The manifest is a read-only class attribute and is safe to share.
    """
    return _CloudStoragePlugin()


class _CloudStoragePlugin(EncrePlugin):
    """Concrete plugin class for the ``cloud_storage`` multi-provider tool.

    The :attr:`manifest` class attribute is a static :class:`PluginManifest`
    describing identity, packaging metadata, and the tools/skills this plugin
    contributes. The harness reads this manifest when building the plugin
    registry and does not re-instantiate it. All mutating behaviour lives in
    the overridden :meth:`get_tools`, which is what the runtime consults when
    a session asks for available tools.
    """

    manifest = PluginManifest(
        # Stable internal identifier used by the marketplace index and
        # enable/disable toggles.
        name="ea-tool-cloud-storage",
        # Human-friendly label shown in UI plugin pickers.
        display_name="Cloud Storage",
        # Icon name resolved against the frontend's icon font.
        icon="hard-drive",
        version="0.5.1",
        description=(
            "List, read, upload, and download objects across Amazon S3, "
            "Google Cloud Storage, and Azure Blob Storage, including "
            "China-region endpoints."
        ),
        author="Dunimd Team <dunimd@outlook.com>",
        license="Apache-2.0",
        homepage="https://github.com/mf2023/Encre",
        # BUNDLED marks this plugin as shipped inside the runtime distribution
        # rather than installed by the user, so the market UI hides it from
        # install/uninstall flows while still listing it in the active set.
        source=PluginSource.BUNDLED,
        tier="system-default",
        dependencies=[],
        engines={"encre": ">=0.5"},
        tags=[
            "system-default",
            "tool",
            "cloud",
            "storage",
            "s3",
            "gcs",
            "azure-blob",
            "object-storage",
            "upload",
            "download",
        ],
        provides_tools=["cloud_storage"],
        provides_skills=["tool-cloud-storage", "s3", "cloud"],
        activation_events=[],
        # Credentials are consumed from the environment by design; we
        # do not request a persistent filesystem permission here because
        # the tool also handles pure read/list operations that never
        # touch the local disk.
        # Surface token: this package contributes tools through ``get_tools()``,
        # which the host gates on ``tools:register``.
        # Credentials fall back to these variables when the caller does not
        # pass them, and uploads read local files while downloads write the
        # destination path.
        permissions=["tools:register", "skills:register"],
        # Resource grants enforced by the engine (``context.resources``);
        # anything not listed here is denied for this plugin.
        resources={
            "network": [
                "*.amazonaws.com",
                "*.amazonaws.com.cn",
                "storage.googleapis.com",
                "*.googleapis.com",
                "*.blob.core.windows.net",
                "*.blob.core.chinacloudapi.cn",
            ],
            "environment": [
                "AWS_ACCESS_KEY_ID",
                "AWS_SECRET_ACCESS_KEY",
                "AWS_SESSION_TOKEN",
                "AWS_REGION",
                "AWS_DEFAULT_REGION",
                "AWS_PROFILE",
                "AWS_ENDPOINT_URL",
                "GOOGLE_APPLICATION_CREDENTIALS",
                "GOOGLE_CLOUD_PROJECT",
                "AZURE_STORAGE_CONNECTION_STRING",
                "AZURE_STORAGE_ACCOUNT",
                "AZURE_STORAGE_KEY",
            ],
            "file_read": ["**"],
            "file_write": ["**"],
        },
    )

    def get_tools(self) -> list:
        """Return the list of tool objects this plugin contributes.

        The harness merges tools from every loaded plugin into a single
        registry keyed by name. We deliberately return a fresh list each
        call (rather than a cached tuple) so callers cannot mutate a
        shared reference and accidentally hide the tool from future lookups.
        """
        return [cloud_storage_tool]

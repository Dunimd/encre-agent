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

from __future__ import annotations

"""Plugin registration for the ea-tool-aws-infra tool.

Defines the ``_SkillPlugin`` class, which extends ``SkillPlugin`` to declare
the skill's manifest metadata (identity, dependencies, capabilities, safety
tier) and the ``provides_skills`` declaration that marks this package as the
provider of the ``aws-infra`` skill surface.

The skill drives the official AWS CLI, so the manifest declares ``aws`` in
``requires_bins`` and ships platform bootstrap steps that install it when the
binary is missing on first activation.  It also declares the shared CLI auth
contract (official ``aws login`` browser authorization and ``aws logout``, IAM
access-key fields mapped to the official AWS CLI environment variables, shared
``~/.aws`` profile detection, and ``aws sts get-caller-identity`` probing) plus
the real sandbox resource grants for ``aws``.

``create_plugin`` is the loader entry point: it returns a fully configured
plugin instance without exposing the internal ``_SkillPlugin`` class.
"""

from typing import Any

from encre.pluginapi import SkillPlugin

#: Platform-specific install steps for the official AWS CLI (v2). Each step is
#: filtered by host platform and only runs when ``aws`` is not already on PATH.
_BOOTSTRAP: list[dict[str, Any]] = [
    {
        "when": "bin_missing:aws",
        "platforms": ["win32"],
        "command": [
            "winget",
            "install",
            "--id",
            "Amazon.AWSCLI",
            "--exact",
            "--silent",
            "--accept-package-agreements",
            "--accept-source-agreements",
        ],
        "timeout": 900,
    },
    {
        "when": "bin_missing:aws",
        "platforms": ["darwin"],
        "command": ["brew", "install", "awscli"],
        "timeout": 600,
    },
    {
        "when": "bin_missing:aws",
        "platforms": ["linux"],
        "command": [
            "sh",
            "-c",
            (
                "if command -v apt-get >/dev/null 2>&1; then "
                "sudo apt-get update -y && sudo apt-get install -y awscli; "
                "elif command -v dnf >/dev/null 2>&1; then sudo dnf install -y awscli; "
                "elif command -v pacman >/dev/null 2>&1; then sudo pacman -S --noconfirm aws-cli; "
                "else echo 'no supported package manager for awscli' >&2; exit 1; fi"
            ),
        ],
        "timeout": 900,
    },
]


def create_plugin() -> SkillPlugin:
    """Build and return the skill plugin instance."""
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for ea-tool-aws-infra."""

    name = 'ea-tool-aws-infra'
    author = "Amazon Web Services"
    co_authors = ["Dunimd Team <dunimd@outlook.com>"]
    display_name = 'AWS Infra'
    category = 'cloud'
    version = '0.5.1'
    description = (
        "AWS CLI (aws): inspect and audit AWS infrastructure across EC2, S3, "
        "IAM, Lambda, ECS, EKS, RDS and CloudWatch; health triage, cost and "
        "security checks, and guarded CLI changes. Read-only by default."
    )
    tags = [
        "system-default",
        "tool",
        "cloud",
        "aws",
        "aws-cli",
        "cli",
        "ec2",
        "s3",
        "iam",
        "cloudwatch",
        "infrastructure",
        "devops",
    ]
    docs = "https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html"
    homepage = "https://aws.amazon.com/cli/"
    env = {"AWS_PAGER": ""}
    #: In-Encre login contract shared by every CLI plugin: either finish the
    #: official ``aws login`` browser authorization (temporary console
    #: credentials cached by AWS CLI) or store an IAM access key (plus optional
    #: STS session token and default Region) as encrypted auth values and inject
    #: the official AWS CLI environment variables into sandboxed runs.  Existing
    #: ``aws configure`` / SSO profiles are detected from the official shared
    #: files or ``aws sts get-caller-identity``.
    auth = {
        "kind": "cli",
        "title": "AWS",
        "methods": [
            {
                "id": "browser",
                "kind": "device",
                "label": "Sign in with a browser",
                "label_key": "pluginAuth.browserLogin",
                "command": [
                    "aws",
                    "login",
                    "--profile",
                    "{profile}",
                    "--region",
                    "{region}",
                    "--no-cli-pager",
                ],
                "timeout": 300,
                "options": [
                    {
                        "key": "profile",
                        "label": "Profile",
                        "label_key": "pluginAuth.awsProfileLabel",
                        "type": "text",
                        "required": True,
                        "default": "default",
                        "placeholder": "default",
                    },
                    {
                        "key": "region",
                        "label": "Default region",
                        "label_key": "pluginAuth.awsRegionLabel",
                        "type": "text",
                        "required": True,
                        "placeholder": "us-east-1",
                    },
                ],
            },
            {
                "id": "access_key",
                "kind": "fields",
                "label": "Access key",
                "label_key": "pluginAuth.awsAccessKeyLogin",
                "fields": [
                    {
                        "key": "access_key_id",
                        "label": "Access key ID",
                        "label_key": "pluginAuth.awsAccessKeyIdLabel",
                        "type": "text",
                        "required": True,
                        "secret": False,
                        "env": "AWS_ACCESS_KEY_ID",
                        "placeholder": "AKIA...",
                    },
                    {
                        "key": "secret_access_key",
                        "label": "Secret access key",
                        "label_key": "pluginAuth.awsSecretAccessKeyLabel",
                        "type": "password",
                        "required": True,
                        "secret": True,
                        "env": "AWS_SECRET_ACCESS_KEY",
                        "placeholder": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
                    },
                    {
                        "key": "session_token",
                        "label": "Session token (optional)",
                        "label_key": "pluginAuth.awsSessionTokenLabel",
                        "type": "password",
                        "required": False,
                        "secret": True,
                        "env": "AWS_SESSION_TOKEN",
                        "placeholder_key": "pluginAuth.awsSessionTokenPlaceholder",
                    },
                    {
                        "key": "region",
                        "label": "Default region",
                        "label_key": "pluginAuth.awsRegionLabel",
                        "type": "text",
                        "required": True,
                        "secret": False,
                        "env": "AWS_DEFAULT_REGION",
                        "placeholder": "us-east-1",
                    },
                ],
            },
        ],
        "env": {"AWS_REGION": "{region}", "AWS_PROFILE": "{profile}"},
        "status": {
            "command": ["aws", "sts", "get-caller-identity", "--query", "Arn", "--output", "text"],
            "timeout": 10,
            "ok_codes": [0],
            "account_pattern": r"(arn:[^\s]+)",
            # STS needs a reachable endpoint; the official shared credentials
            # and config files prove a local profile is configured even
            # offline.  Match only an actual ``aws_access_key_id`` entry and
            # expose its last four characters instead of the full key.
            "local_files": [
                "~/.aws/credentials",
                "~/.aws/config",
                r"%USERPROFILE%\.aws\credentials",
                r"%USERPROFILE%\.aws\config",
                "$AWS_SHARED_CREDENTIALS_FILE",
                "$AWS_CONFIG_FILE",
            ],
            "local_account_pattern": r"^\s*aws_access_key_id\s*=\s*\S*(\S{4})\s*$",
        },
        "logout": [
            {
                "command": ["aws", "logout", "--profile", "{profile}", "--no-cli-pager"],
                "timeout": 60,
            },
        ],
    }
    #: Real capabilities of the AWS CLI, enforced by the OS sandbox when the
    #: terminal runs ``aws``: official regional, dual-stack and China endpoints,
    #: the shared ``~/.aws`` config/credential/cache tree, ``aws`` itself, and
    #: the documented environment variables (auth values are filtered through
    #: this allow-list before spawn).
    resources = {
        "network": [
            "*.amazonaws.com",
            "*.amazonaws.com.cn",
            "*.api.aws",
            "*.api.amazonwebservices.com.cn",
        ],
        "network_listen": ["127.0.0.1:*"],
        "file_read": ["~/.aws/**"],
        "file_write": ["~/.aws/**"],
        "process_spawn": ["aws"],
        "environment": [
            "AWS_ACCESS_KEY_ID",
            "AWS_SECRET_ACCESS_KEY",
            "AWS_SESSION_TOKEN",
            "AWS_DEFAULT_REGION",
            "AWS_REGION",
            "AWS_PROFILE",
            "AWS_CONFIG_FILE",
            "AWS_SHARED_CREDENTIALS_FILE",
            "AWS_PAGER",
            "PATH",
            "HOME",
            "USERPROFILE",
        ],
    }
    requires_bins = ['aws']
    bootstrap = _BOOTSTRAP

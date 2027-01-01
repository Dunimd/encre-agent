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

__doc__ = """Plugin manifest and factory for the ``ea-tool-kubectl`` CLI tool.

The package ships the ``kubectl`` skill and drives the official Kubernetes CLI
(``kubectl``) for cluster inspection, workload deployment, logs, exec,
troubleshooting and node maintenance. Activation bootstraps ``kubectl`` from
the platform's official distribution channel when the binary is missing.

Kubernetes authentication is carried by a kubeconfig file rather than a
vendor-specific browser login: the declarative ``auth`` contract records an
optional ``KUBECONFIG`` path (default ``~/.kube/config``) and probes the
active context with ``kubectl config current-context``.
"""


from typing import Any

from encre.pluginapi import SkillPlugin

__all__ = ["create_plugin"]

#: Platform-specific install steps for the official Kubernetes CLI. Each step
#: is filtered by host platform and only runs when ``kubectl`` is missing from
#: PATH. Commands follow the official install pages:
#: https://kubernetes.io/docs/tasks/tools/install-kubectl-windows/
#: https://kubernetes.io/docs/tasks/tools/install-kubectl-macos/
#: https://kubernetes.io/docs/tasks/tools/install-kubectl-linux/
_BOOTSTRAP: list[dict[str, Any]] = [
    {
        "when": "bin_missing:kubectl",
        "platforms": ["win32"],
        "command": [
            "winget",
            "install",
            "-e",
            "--id",
            "Kubernetes.kubectl",
            "--silent",
            "--accept-package-agreements",
            "--accept-source-agreements",
        ],
        "timeout": 600,
    },
    {
        "when": "bin_missing:kubectl",
        "platforms": ["darwin"],
        "command": ["brew", "install", "kubectl"],
        "timeout": 600,
    },
    {
        "when": "bin_missing:kubectl",
        "platforms": ["linux"],
        "command": [
            "sh",
            "-c",
            (
                "set -eu; "
                'case "$(uname -m)" in '
                "x86_64|amd64) arch=amd64 ;; "
                "arm64|aarch64) arch=arm64 ;; "
                "*) echo 'unsupported architecture for kubectl' >&2; exit 1 ;; "
                "esac; "
                'version="$(curl -fsSL https://dl.k8s.io/release/stable.txt)"; '
                'tmp="$(mktemp)"; '
                'curl -fsSL "https://dl.k8s.io/release/${version}/bin/linux/${arch}/kubectl" -o "$tmp"; '
                'chmod 0755 "$tmp"; '
                'if [ "$(id -u)" -eq 0 ]; then '
                'install -m 0755 "$tmp" /usr/local/bin/kubectl; '
                'else sudo install -m 0755 "$tmp" /usr/local/bin/kubectl; fi; '
                'rm -f "$tmp"'
            ),
        ],
        "timeout": 900,
    },
]


def create_plugin() -> SkillPlugin:
    """Build and return the kubectl plugin instance."""
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for the Kubernetes CLI (``kubectl``)."""

    name = "ea-tool-kubectl"
    display_name = "Kubectl"
    icon = "assets/icon.svg"
    category = "cloud"
    version = "0.5.1"
    description = (
        "Kubernetes CLI (kubectl): inspect and manage clusters, pods, deployments, "
        "services, nodes, namespaces, contexts and events; view logs, exec into "
        "containers, apply manifests, monitor rollouts and troubleshoot workloads."
    )
    author = "Kubernetes"
    co_authors = ["Dunimd Team <dunimd@outlook.com>"]
    homepage = "https://kubernetes.io/docs/tasks/tools/"
    docs = "https://kubernetes.io/docs/reference/kubectl/"
    tags = [
        "system-default",
        "tool",
        "cloud",
        "kubectl",
        "kubectl-cli",
        "k8s",
        "kubernetes",
        "cli",
        "cluster",
        "containers",
        "pods",
        "deployments",
        "devops",
        "infrastructure",
    ]
    requires_bins = ["kubectl"]
    bootstrap = _BOOTSTRAP
    bin_probes = {
        "kubectl": {
            "command": ["kubectl", "version", "--client"],
            "pattern": r"Client Version:\s*(\S+)",
        },
    }
    skill_name = "kubectl"
    provides_skills = ["kubectl"]
    #: Kubernetes has no vendor account login: kubectl authenticates with the
    #: cluster/user/context selected from kubeconfig. The fields method lets a
    #: user point KUBECONFIG at a custom kubeconfig while leaving the default
    #: ``~/.kube/config`` untouched; status proves an active context is loaded
    #: by reading the local kubeconfig only (no cluster network round-trip).
    auth = {
        "kind": "cli",
        "title": "Kubernetes",
        "description": "Point kubectl at an existing kubeconfig file so it can access your cluster.",
        "methods": [
            {
                "id": "kubeconfig",
                "kind": "fields",
                "label": "Kubeconfig",
                "description": "Optional path to a kubeconfig file. Leave blank to use kubectl's default ~/.kube/config.",
                "fields": [
                    {
                        "key": "kubeconfig",
                        "label": "Kubeconfig file",
                        "type": "text",
                        "required": False,
                        "secret": False,
                        "env": "KUBECONFIG",
                        "placeholder": "~/.kube/config",
                        "description": "Path to the kubeconfig file used by KUBECONFIG.",
                    },
                ],
            },
        ],
        "env": {"KUBECONFIG": "{kubeconfig}"},
        "status": {
            "command": ["kubectl", "config", "current-context"],
            "timeout": 10,
            "ok_codes": [0],
            "account_pattern": r"^(\S[^\r\n]*)",
        },
    }
    #: Real capabilities of kubectl, enforced by the OS sandbox when the
    #: terminal runs it: any Kubernetes API endpoint from the user's kubeconfig,
    #: local port-forward/proxy listeners, the official ~/.kube config/cache
    #: tree (plus ~/.minikube for local clusters), kubectl and its client
    #: plugins, and the documented environment variables it reads.
    resources = {
        "network": ["*"],
        "network_listen": ["127.0.0.1:*"],
        "file_read": [
            "~/.kube/**",
            "~/.minikube/**",
        ],
        "file_write": [
            "~/.kube/**",
            "~/.minikube/**",
        ],
        "process_spawn": ["kubectl", "kubectl-*"],
        "environment": [
            "KUBECONFIG",
            "KUBECTL_KUBERC",
            "PATH",
            "HOME",
            "USERPROFILE",
            "APPDATA",
            "LOCALAPPDATA",
            "XDG_CONFIG_HOME",
            "XDG_CACHE_HOME",
            "TEMP",
            "TMP",
            "SYSTEMROOT",
            "COMSPEC",
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "ALL_PROXY",
            "NO_PROXY",
            "SSL_CERT_FILE",
        ],
    }

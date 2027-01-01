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

__doc__ = """EA PubMed EDirect CLI plugin.

Registers the ``pubmed-edirect`` skill and drives the official NCBI EDirect
command-line toolkit (``esearch``, ``efetch``, ``elink``, ``efilter``,
``einfo``, ``esummary``, ``epost``, ``xtract``, ``transmute``, ``rchive`` and
``nquire``) for PubMed/PMC literature and Entrez database search, linking,
retrieval and XML/JSON field extraction. Activation bootstraps the official
NCBI EDirect installer into ``~/edirect`` when any EDirect command is missing.

EDirect runs on Unix shells and Cygwin; on Windows it runs through Git Bash
with per-user ``.cmd`` launchers registered on the user PATH and a small
``curl`` compatibility shim for Git for Windows' Schannel curl (no HTTP/2,
offline certificate revocation). The official toolkit reads ``NCBI_API_KEY``
from the environment for higher E-utilities rate limits; the manifest stores
that key as an encrypted auth field and injects it into sandboxed command runs.
"""

from pathlib import Path
from typing import Any

from encre.pluginapi import SkillPlugin

__all__ = ["create_plugin"]

_COMMANDS: tuple[str, ...] = (
    "esearch",
    "efetch",
    "elink",
    "efilter",
    "einfo",
    "esummary",
    "epost",
    "xtract",
    "transmute",
    "rchive",
    "nquire",
)

_SCRIPTS = Path(__file__).resolve().parent / "scripts"
_BIN_PROBES = {
    name: {
        "command": ["{bin}", "-version"],
        "pattern": r"(\d+(?:\.\d+)+)",
    }
    for name in _COMMANDS
}
_PROCESS_SPAWN: list[str] = [
    *_COMMANDS,
    "bash",
    "sh",
    "perl",
    "awk",
    "sed",
    "grep",
    "gzip",
    "tar",
    "curl",
    "C:/Program Files/Git/bin/bash.exe",
    "C:/Program Files/Git/usr/bin/bash.exe",
    "C:/Program Files/Git/mingw64/bin/curl.exe",
]
_ENVIRONMENT: list[str] = [
    "NCBI_API_KEY",
    "PATH",
    "HOME",
    "USERPROFILE",
    "APPDATA",
    "LOCALAPPDATA",
    "TEMP",
    "TMP",
    "TMPDIR",
    "SYSTEMROOT",
    "COMSPEC",
    "WINDIR",
    "PATHEXT",
    "SHELL",
    "TERM",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "MSYSTEM",
    "MSYS_NO_PATHCONV",
    "MSYS2_ARG_CONV_EXCL",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "NO_PROXY",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "CURL_CA_BUNDLE",
]


def _bootstrap_steps() -> list[dict[str, Any]]:
    """Build platform bootstrap steps for every required EDirect command."""
    steps: list[dict[str, Any]] = []
    for name in _COMMANDS:
        steps.append(
            {
                "when": f"bin_missing:{name}",
                "platforms": ["win32"],
                "command": [
                    "powershell",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(_SCRIPTS / "bootstrap_windows.ps1"),
                ],
                "timeout": 1200,
            }
        )
        steps.append(
            {
                "when": f"bin_missing:{name}",
                "platforms": ["linux", "darwin"],
                "command": ["bash", str(_SCRIPTS / "bootstrap.sh")],
                "timeout": 1200,
            }
        )
    return steps


_BOOTSTRAP: list[dict[str, Any]] = _bootstrap_steps()


def create_plugin() -> SkillPlugin:
    """Build and return the PubMed EDirect plugin instance."""
    return _SkillPlugin()


class _SkillPlugin(SkillPlugin):
    """SkillPlugin registration for the official NCBI EDirect toolkit."""

    name = "ea-tool-pubmed-edirect"
    display_name = "PubMed EDirect"
    icon = "assets/icon.svg"
    category = "research"
    version = "0.5.1"
    author = "NCBI / NLM"
    co_authors = ["Dunimd Team <dunimd@outlook.com>"]
    description = (
        "PubMed / NCBI EDirect CLI (esearch, efetch, elink, xtract): search "
        "and retrieve biomedical literature from PubMed and PMC, plus "
        "nucleotide/protein sequences, gene, taxonomy, PubChem and other "
        "Entrez databases; extract XML/JSON fields, citation links and batch "
        "records from the terminal."
    )
    homepage = "https://www.ncbi.nlm.nih.gov/books/NBK179288/"
    docs = "https://www.ncbi.nlm.nih.gov/books/NBK179288/"
    tags = [
        "system-default",
        "tool",
        "research",
        "pubmed",
        "pubmed-edirect",
        "edirect",
        "ncbi",
        "entrez",
        "eutils",
        "e-utilities",
        "literature",
        "biomedical",
        "pmid",
        "pmc",
        "gene",
        "nuccore",
        "protein",
        "pubchem",
        "taxonomy",
        "clinical-trials",
        "citation",
        "search",
        "cli",
    ]
    requires_bins = list(_COMMANDS)
    bin_probes = _BIN_PROBES
    bootstrap = _BOOTSTRAP
    skill_name = "pubmed-edirect"
    provides_skills = ["pubmed-edirect"]
    #: Official NCBI E-utilities support an API key for 10 requests/second
    #: (3/second without it). EDirect reads NCBI_API_KEY from the environment
    #: and keeps no credential store; the host stores the key as an encrypted
    #: auth field and injects it into sandboxed runs.
    auth = {
        "kind": "cli",
        "title": "NCBI E-utilities",
        "description": "Paste an NCBI API key so EDirect can query Entrez at 10 requests per second.",
        "methods": [
            {
                "id": "api_key",
                "kind": "fields",
                "label": "API key",
                "fields": [
                    {
                        "key": "api_key",
                        "label": "NCBI API key",
                        "type": "password",
                        "required": True,
                        "secret": True,
                        "env": "NCBI_API_KEY",
                        "placeholder": "API key from NCBI Account Settings",
                    },
                ],
            },
        ],
        "env": {"NCBI_API_KEY": "{api_key}"},
    }
    #: Official EDirect tools are shell/Perl frontends around the precompiled
    #: xtract/transmute/rchive binaries. Runtime resources cover the EDirect
    #: install and launch wrappers, NCBI endpoints, the Git Bash/MSYS runtime
    #: on Windows and the environment needed by the shell, Perl and curl.
    resources = {
        "network": [
            "eutils.ncbi.nlm.nih.gov",
            "www.ncbi.nlm.nih.gov",
            "pubmed.ncbi.nlm.nih.gov",
            "pubchem.ncbi.nlm.nih.gov",
            "api.ncbi.nlm.nih.gov",
            "ftp.ncbi.nlm.nih.gov",
            "icite.od.nih.gov",
            "mygene.info",
        ],
        "network_listen": [],
        "process_spawn": _PROCESS_SPAWN,
        "file_read": [
            "~/edirect/**",
            "~/AppData/Local/Programs/edirect/**",
            "~/.local/bin/**",
            "C:/Program Files/Git/**",
        ],
        "file_write": [
            "~/AppData/Local/Temp/**",
            "/tmp/**",
        ],
        "environment": _ENVIRONMENT,
    }

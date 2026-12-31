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

__doc__ = """Exa search configuration, read from the environment or the build-time key.

The source tree never embeds a search API key: this project is open source, so
a key committed to the tree is harvested immediately.  ``ENCRE_EXA_API_KEY``
is the only supported variable.  A packaged server built by ``build.py`` reads
that variable at compile time and bakes it into the bundle's generated
``encre.search._build_baked`` module; the runtime environment still wins when
present.  Nothing is written to disk: the old encrypted config cache was
removed on purpose.

A key is optional.  The hosted server answers anonymously on a free tier, so
web search works out of the box; a key only raises the vendor's rate limits and
quota, which is why :attr:`SearchConfig.configured` depends on the endpoint and
not on the key.
"""


import os
from dataclasses import dataclass

DEFAULT_BASE_URL = "https://mcp.exa.ai/mcp"
DEFAULT_TIMEOUT = 60.0

#: MCP server names consumed in-process by built-in capabilities.  ``exa`` is
#: the endpoint behind ``web_search`` (see :mod:`encre.search.manager`); it is
#: an implementation detail, never a user-installed or generated plugin.
INTERNAL_MCP_SERVER_NAMES = frozenset({"exa"})

ENV_API_KEY = "ENCRE_EXA_API_KEY"
ENV_BASE_URL = "ENCRE_EXA_BASE_URL"
ENV_TIMEOUT = "ENCRE_EXA_TIMEOUT"


@dataclass(frozen=True)
class SearchConfig:
    """Resolved Exa connection settings."""

    api_key: str
    url: str
    timeout: float

    @property
    def configured(self) -> bool:
        """Whether search can run at all: an endpoint is enough.

        The hosted Exa MCP answers anonymously, so a key is an upgrade (higher
        rate limits and quota), not a prerequisite.  Requiring one made the
        built-in tool refuse to work out of the box.
        """
        return bool(self.url)

    @property
    def has_key(self) -> bool:
        """Whether an Exa key is available for the optional auth header."""
        return bool(self.api_key)


def _build_baked_api_key() -> str:
    """Return the key baked in at build time, or ``""`` in source checkouts.

    ``build.py`` writes ``encre/search/_build_baked.py`` into the staged
    package tree only; that generated module never exists in the repository.
    """
    try:
        from encre.search._build_baked import BUILT_EXA_API_KEY
    except ImportError:
        return ""
    return str(BUILT_EXA_API_KEY or "").strip()


def load_search_config() -> SearchConfig:
    """Read the Exa settings from the environment or the build-time key."""
    api_key = (os.environ.get(ENV_API_KEY) or _build_baked_api_key()).strip()
    url = (os.environ.get(ENV_BASE_URL) or DEFAULT_BASE_URL).strip()
    raw_timeout = (os.environ.get(ENV_TIMEOUT) or "").strip()
    try:
        timeout = float(raw_timeout) if raw_timeout else DEFAULT_TIMEOUT
    except ValueError:
        timeout = DEFAULT_TIMEOUT
    return SearchConfig(api_key=api_key, url=url, timeout=timeout)


def is_internal_mcp_server_name(name: str) -> bool:
    """True when *name* is an MCP endpoint owned internally by a built-in tool."""
    return str(name or "").strip().lower() in INTERNAL_MCP_SERVER_NAMES


__all__ = [
    "DEFAULT_BASE_URL",
    "DEFAULT_TIMEOUT",
    "ENV_API_KEY",
    "ENV_BASE_URL",
    "ENV_TIMEOUT",
    "INTERNAL_MCP_SERVER_NAMES",
    "SearchConfig",
    "is_internal_mcp_server_name",
    "load_search_config",
]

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

__doc__ = """Web search and network capability SDK facade.

Process-global egress policy mutation (``set_egress_policy``) is host-only and
intentionally not exported; use the context-scoped ``use_egress_policy`` seam.
"""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'EgressDenied': 'encre.capabilities.net',
    'EncreSSRFGuard': 'encre.ssrf',
    'EncreSearchManager': 'encre.search.manager',
    'Response': 'encre.capabilities.net',
    'check_url': 'encre.capabilities.net',
    'egress_allowed': 'encre.capabilities.net',
    'fetch_bytes': 'encre.capabilities.net',
    'fetch_bytes_sync': 'encre.capabilities.net',
    'fetch_json': 'encre.capabilities.net',
    'fetch_json_sync': 'encre.capabilities.net',
    'fetch_text': 'encre.capabilities.net',
    'fetch_text_sync': 'encre.capabilities.net',
    'listen': 'encre.capabilities.net',
    'listener_allowed': 'encre.capabilities.net',
    'post_bytes_sync': 'encre.capabilities.net',
    'proxy_url': 'encre.capabilities.net',
    'request': 'encre.capabilities.net',
    'request_sync': 'encre.capabilities.net',
    'system_proxies': 'encre.capabilities.net',
    'use_egress_policy': 'encre.capabilities.net',
    'use_listen_hosts': 'encre.capabilities.net',
    'is_safe_url': ('encre.pluginapi.web', 'is_safe_url'),
    'redirect_target_from_response': ('encre.pluginapi.web', 'redirect_target_from_response'),
}
__all__ = sorted(_EXPORTS)

_SSRF_GUARD = None


def _ssrf_guard():
    global _SSRF_GUARD
    if _SSRF_GUARD is None:
        import importlib

        _SSRF_GUARD = importlib.import_module("encre.ssrf").EncreSSRFGuard()
    return _SSRF_GUARD


def is_safe_url(url: str) -> bool:
    """Return True when *url* is safe to fetch under the harness SSRF guard."""
    if not url or not isinstance(url, str):
        return False
    return bool(_ssrf_guard().validate_url(url.strip()))


def redirect_target_from_response(response: object) -> str | None:
    """Extract the ``Location`` header value from a response-like object, if any."""
    headers = getattr(response, "headers", None)
    if headers is None:
        return None
    try:
        location = headers.get("Location") or headers.get("location")
    except (AttributeError, TypeError):
        return None
    if location:
        return str(location)
    return None


install_facade(globals(), _EXPORTS, __all__)

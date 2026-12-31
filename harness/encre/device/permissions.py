#!/usr/bin/env python3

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

__doc__ = """Application-wide device permission authority.

The General settings panel exposes one master switch
(``device_context_enabled``) plus a per-category map
(``device_permissions``).  This module is the single source of truth for
turning those persisted preferences into enforcement decisions shared by:

* the harness device-context providers and :class:`DeviceContextManager`
  (catalog + prompt data),
* the plugin API and plugin context helpers,
* the bundled ``device`` / ``computer`` tools,
* the safety engine (hard-floor denial that survives every permission mode),
* and the desktop in-app browser permission bridge.

Categories map onto the existing device providers::

    system    -> platform_info
    hardware  -> hardware_info
    gpu       -> gpu_info
    display   -> display_info (+ screenshots / desktop capture)
    network   -> network_info
    location  -> location_info (+ browser geolocation)
    sensors   -> sensor_info
    battery   -> battery_info
    input     -> desktop input / clipboard automation
"""


import json
from typing import Any

__all__ = [
    "COMPUTER_ACTION_CATEGORIES",
    "DEVICE_ACTION_CATEGORIES",
    "DEVICE_PERMISSION_CATEGORIES",
    "DEVICE_PROVIDER_CATEGORIES",
    "device_denial_message",
    "device_permission_snapshot",
    "device_permissions_from_legacy",
    "device_provider_category",
    "device_tool_denial",
    "is_device_permission_allowed",
    "is_device_provider_allowed",
    "normalize_device_permissions",
]

DEVICE_PERMISSION_CATEGORIES: tuple[str, ...] = (
    "system",
    "hardware",
    "gpu",
    "display",
    "network",
    "location",
    "sensors",
    "battery",
    "input",
)

#: Provider class ``name`` -> device permission category.
DEVICE_PROVIDER_CATEGORIES: dict[str, str] = {
    "platform_info": "system",
    "hardware_info": "hardware",
    "gpu_info": "gpu",
    "display_info": "display",
    "network_info": "network",
    "location_info": "location",
    "sensor_info": "sensors",
    "battery_info": "battery",
}

#: ``device`` tool action -> categories it needs (all denied => deny call).
DEVICE_ACTION_CATEGORIES: dict[str, tuple[str, ...]] = {
    "info": ("system", "hardware", "gpu"),
    "battery": ("battery",),
    "location": ("location",),
    "network": ("network",),
    "sensor": ("sensors",),
}

#: ``computer`` tool category buckets.
_COMPUTER_SYSTEM_ACTIONS = frozenset(
    {
        "observe",
        "find",
        "get",
        "is",
        "wait",
        "status",
        "version",
        "engine",
        "list_apps",
        "list_windows",
        "notifications",
        "dismiss_notification",
    }
)
_COMPUTER_DISPLAY_ACTIONS = frozenset({"screenshot"})
_COMPUTER_INPUT_ACTIONS = frozenset(
    {
        "click",
        "double_click",
        "triple_click",
        "right_click",
        "type",
        "set_value",
        "clear",
        "focus",
        "select",
        "toggle",
        "check",
        "uncheck",
        "expand",
        "collapse",
        "scroll",
        "scroll_to",
        "press",
        "hover",
        "drag",
        "mouse_move",
        "mouse_click",
        "mouse_wheel",
        "launch",
        "close_app",
        "focus_window",
        "resize_window",
        "move_window",
        "minimize",
        "maximize",
        "restore",
        "clipboard_get",
        "clipboard_set",
        "clipboard_clear",
    }
)

#: ``computer`` tool action -> device permission category.
COMPUTER_ACTION_CATEGORIES: dict[str, str] = {
    **{action: "system" for action in _COMPUTER_SYSTEM_ACTIONS},
    **{action: "display" for action in _COMPUTER_DISPLAY_ACTIONS},
    **{action: "input" for action in _COMPUTER_INPUT_ACTIONS},
}

_MASTER_KEY = "device_context_enabled"
_PERMISSIONS_KEY = "device_permissions"
_LEGACY_PROVIDERS_KEY = "device_context_providers"


def _to_bool(value: Any, default: bool = True) -> bool:
    """Coerce a persisted/JSON value to bool, falling back to *default*."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("1", "true", "yes", "on"):
            return True
        if text in ("0", "false", "no", "off"):
            return False
        return default
    return bool(value)


def normalize_device_permissions(value: Any) -> dict[str, bool]:
    """Validate and canonicalize a ``device_permissions`` mapping.

    Accepts a dict, a JSON object string, or ``None``.  Unknown category
    keys are dropped; every known category is present in the result with
    omitted entries defaulting to ``True``.  Raises :class:`ValueError` for
    non-mapping input so the settings handler can reject the patch cleanly.
    """
    if value is None:
        raw: dict[str, Any] = {}
    elif isinstance(value, dict):
        raw = value
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            raw = {}
        else:
            try:
                decoded = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValueError("device_permissions must be a JSON object") from exc
            if not isinstance(decoded, dict):
                raise ValueError("device_permissions must be an object")
            raw = decoded
    else:
        raise ValueError("device_permissions must be an object")
    return {
        category: _to_bool(raw.get(category), True)
        for category in DEVICE_PERMISSION_CATEGORIES
    }


def device_permissions_from_legacy(providers: Any) -> dict[str, bool]:
    """Convert the retired provider whitelist into the category map.

    An empty/absent whitelist means "all allowed" in the old model; a
    non-empty list enabled only the categories that own a listed provider.
    Categories without a provider (``input``) stay allowed.
    """
    if isinstance(providers, str):
        try:
            decoded = json.loads(providers)
        except json.JSONDecodeError:
            decoded = [p.strip() for p in providers.split(",") if p.strip()]
        providers = decoded
    listed = {str(item) for item in (providers or []) if str(item)}
    if not listed:
        return {category: True for category in DEVICE_PERMISSION_CATEGORIES}
    allowed_categories = {
        DEVICE_PROVIDER_CATEGORIES[p]
        for p in listed
        if p in DEVICE_PROVIDER_CATEGORIES
    }
    return {
        category: (category not in DEVICE_PROVIDER_CATEGORIES.values())
        or category in allowed_categories
        for category in DEVICE_PERMISSION_CATEGORIES
    }


def _live_settings(config: Any = None) -> tuple[bool, Any]:
    """Return ``(master_enabled, raw_permissions)`` for *config* or disk."""
    if config is not None:
        return (
            _to_bool(getattr(config, _MASTER_KEY, True), True),
            getattr(config, _PERMISSIONS_KEY, {}) or {},
        )
    try:
        from encre import config_store

        settings = config_store.load_settings_file()
    except Exception:
        settings = {}
    master = _to_bool(settings.get(_MASTER_KEY, True), True)
    raw = settings.get(_PERMISSIONS_KEY)
    if raw is None and _LEGACY_PROVIDERS_KEY in settings:
        raw = device_permissions_from_legacy(settings.get(_LEGACY_PROVIDERS_KEY))
    return master, raw


def device_permission_snapshot(config: Any = None) -> dict[str, Any]:
    """Return ``{"enabled": bool, "permissions": {category: bool}}``.

    Effective allowed state is the master switch AND the category entry.
    """
    master, raw = _live_settings(config)
    try:
        permissions = normalize_device_permissions(raw)
    except ValueError:
        permissions = normalize_device_permissions(None)
    return {"enabled": master, "permissions": permissions}


def is_device_permission_allowed(category: str, config: Any = None) -> bool:
    """True when *category* is enabled and the master switch is on."""
    key = str(category or "").strip().lower()
    if key in DEVICE_PROVIDER_CATEGORIES:
        key = DEVICE_PROVIDER_CATEGORIES[key]
    if key not in DEVICE_PERMISSION_CATEGORIES:
        return False
    snapshot = device_permission_snapshot(config)
    return bool(snapshot["enabled"]) and bool(snapshot["permissions"].get(key, True))


def device_provider_category(provider_name: str) -> str:
    """Return the permission category for a provider name (or ``""``)."""
    return DEVICE_PROVIDER_CATEGORIES.get(str(provider_name or ""), "")


def is_device_provider_allowed(provider_name: str, config: Any = None) -> bool:
    """True when the device permission for *provider_name* is allowed."""
    category = device_provider_category(provider_name)
    if not category:
        return False
    return is_device_permission_allowed(category, config)


def device_denial_message(category: str) -> str:
    """User/model-facing message for a refused device category."""
    return (
        f"Device permission '{category}' is disabled. "
        "Enable it in Settings > Device Permissions."
    )


def device_tool_denial(
    tool_name: str,
    tool_input: dict[str, Any] | None,
    config: Any = None,
) -> str:
    """Return a denial reason when a tool call violates device permissions.

    Empty string means allowed.  Used as a hard floor by the safety engine
    and mirrored by the bundled tools for direct invocation.  When *config*
    is supplied its live values are used; otherwise the persisted UI store
    is read.
    """
    name = str(tool_name or "").strip().lower().rsplit(".", 1)[-1]
    params = tool_input if isinstance(tool_input, dict) else {}
    if name == "device":
        action = str(params.get("action") or "").strip().lower()
        needed = DEVICE_ACTION_CATEGORIES.get(action)
        if not needed:
            return ""
        if any(is_device_permission_allowed(cat, config) for cat in needed):
            return ""
        labels = ", ".join(needed)
        return (
            f"Device permission denied for action '{action}': "
            f"all of [{labels}] are disabled. Enable them in Settings > Device Permissions."
        )
    if name == "computer":
        action = str(params.get("action") or "").strip().lower()
        category = COMPUTER_ACTION_CATEGORIES.get(action)
        if category and not is_device_permission_allowed(category, config):
            return (
                f"Device permission denied for computer action '{action}': "
                + device_denial_message(category)
            )
    return ""

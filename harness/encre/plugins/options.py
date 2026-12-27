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

"""Per-plugin capability allow/disallow switches, persisted on disk.

The plugin detail page flips one row at a time (surface / resource / ui /
connector / mcp / agent / rule / hook / backend / context / memory / tool)
through the ``plugin_configure`` frame.  This module is the single store the
backend consults: the CLI sandbox resolver filters a plugin's declared
resource grants through these switches, and surface gating checks the
``surface`` kind before exposing a contribution.

Layout on disk: ``<data_dir>/plugins/state/options.json``::

    {"<plugin>": {"<kind>": {"<key>": false}}}

Absent means allowed (the manifest default).  Only explicit ``false`` entries
are persisted, so re-enabling drops the row and an untouched plugin keeps a
tiny file.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from encre.paths import get_data_dir

_OPTIONS_LOCK = threading.RLock()
_CACHE: dict[str, Any] = {"path": "", "mtime_ns": -1, "data": {}}

#: Kinds the plugin detail page can toggle.  Anything else is rejected so a
#: stray frame cannot invent arbitrary state.
OPTION_KINDS = frozenset(
    {
        "surface",
        "resource",
        "ui",
        "tool",
        "connector",
        "mcp",
        "agent",
        "rule",
        "hook",
        "backend",
        "context",
        "memory",
    }
)


def options_path() -> Path:
    """Return the persisted options document path."""
    return get_data_dir("plugins", "state", "options.json", ensure=False)


def _load() -> dict[str, Any]:
    path = options_path()
    try:
        mtime = path.stat().st_mtime_ns
    except OSError:
        mtime = -1
    empty = not path.exists()
    if _CACHE["path"] == str(path) and _CACHE["mtime_ns"] == mtime and (empty or _CACHE["data"]):
        return _CACHE["data"]
    data: dict[str, Any] = {}
    if not empty:
        try:
            import json

            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data = raw
        except Exception:
            data = {}
    _CACHE.update(path=str(path), mtime_ns=mtime, data=data)
    return data


def _save(data: dict[str, Any]) -> None:
    import json

    path = options_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    try:
        mtime = path.stat().st_mtime_ns
    except OSError:
        mtime = -1
    _CACHE.update(path=str(path), mtime_ns=mtime, data=data)


def _clean(value: Any) -> str:
    return str(value or "").strip()


def option_enabled(plugin: str, kind: str, key: str) -> bool:
    """Whether one plugin capability is allowed (default ``True``)."""
    plugin, kind, key = _clean(plugin), _clean(kind), _clean(key)
    if not plugin or not kind or not key:
        return True
    with _OPTIONS_LOCK:
        data = _load()
        per_kind = data.get(plugin)
        if not isinstance(per_kind, dict):
            return True
        rows = per_kind.get(kind)
        if not isinstance(rows, dict):
            return True
        return rows.get(key, True) is not False


def set_option_enabled(plugin: str, kind: str, key: str, enabled: bool) -> bool:
    """Persist one plugin capability switch; returns the stored value."""
    plugin, kind, key = _clean(plugin), _clean(kind), _clean(key)
    if not plugin or kind not in OPTION_KINDS or not key:
        raise ValueError(f"invalid plugin option: {plugin!r}/{kind!r}/{key!r}")
    value = bool(enabled)
    with _OPTIONS_LOCK:
        data = _load()
        per_kind = data.setdefault(plugin, {})
        if not isinstance(per_kind, dict):
            per_kind = {}
            data[plugin] = per_kind
        rows = per_kind.setdefault(kind, {})
        if not isinstance(rows, dict):
            rows = {}
            per_kind[kind] = rows
        changed = (rows.get(key, True) is not False) != value
        if value:
            rows.pop(key, None)
        else:
            rows[key] = False
        if not rows:
            per_kind.pop(kind, None)
        if not per_kind:
            data.pop(plugin, None)
        _save(data)
    return changed


def plugin_options(plugin: str) -> dict[str, dict[str, bool]]:
    """Return ``{kind: {key: enabled}}`` for the snapshot (only *false* rows)."""
    plugin = _clean(plugin)
    if not plugin:
        return {}
    with _OPTIONS_LOCK:
        per_kind = _load().get(plugin)
        if not isinstance(per_kind, dict):
            return {}
        out: dict[str, dict[str, bool]] = {}
        for kind, rows in per_kind.items():
            if isinstance(rows, dict) and rows:
                out[str(kind)] = {str(k): v is not False for k, v in rows.items()}
        return out


def filter_resource_grants(plugin: str, resources: dict[str, Any] | None) -> dict[str, Any]:
    """Drop resource grants the user switched off for *plugin*."""
    if not isinstance(resources, dict):
        return {}
    return {
        key: value
        for key, value in resources.items()
        if option_enabled(plugin, "resource", str(key))
    }


def manifest_with_resource_options(manifest: Any) -> Any:
    """Return *manifest* with user-disabled resource grants removed.

    Single canonical view used by activation (engine push), process transport
    (worker grants) and CLI resolution so every path sees the same effective
    resource set.  Returns the original manifest when nothing changed.
    """
    name = str(getattr(manifest, "name", "") or "")
    declared = dict(getattr(manifest, "resources", None) or {})
    filtered = filter_resource_grants(name, declared)
    if filtered == declared:
        return manifest
    import copy
    import dataclasses

    if dataclasses.is_dataclass(manifest) and not isinstance(manifest, type):
        return dataclasses.replace(manifest, resources=filtered)
    clone = copy.copy(manifest)
    setattr(clone, "resources", filtered)
    return clone
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

"""Declarative plugin authentication and credential storage.

A plugin that needs the user to log in declares ``manifest.auth``:

.. code-block:: python

    auth = {
        "kind": "cli",
        "title": "GitHub",
        "description": "Sign in so the gh CLI can access your account.",
        "fields": [
            {
                "key": "token",
                "label": "Personal Access Token",
                "type": "password",
                "required": True,
                "env": "GH_TOKEN",
            },
        ],
        "status": {
            "command": ["gh", "auth", "status"],
            "account_pattern": r"Logged in to .* account (\\S+)",
        },
        "apply": [
            {"command": ["gh", "auth", "login", "--with-token"], "input": "{token}\\n"},
        ],
        "logout": [
            {"command": ["gh", "auth", "logout", "--hostname", "github.com"]},
        ],
    }

The host saves every submitted field in the encrypted ``plugin_config`` group
(``plugin_config/<plugin>/auth``) so the user can later edit and overwrite the
same secret, then runs the declared ``apply`` steps to materialise it into the
CLI's own config file/profile.  ``apply``/``logout`` commands run only for
trusted plugin tiers; user-tier plugins still get encrypted storage and
declared environment injection.  A connector-backed plugin instead declares
``connector = {"kind": "mcp", "name": "..."}`` and leaves authentication to
that connector's own configuration surface (``authenticated`` stays ``None``).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
from typing import Any

from encre import config_store
from encre.capabilities.process import TimeoutExpired, create_subprocess_run
from encre.logging_config import get_logger
from encre.plugins.bootstrap import step_command, step_platform_ok

logger = get_logger("encre.plugins.auth")

AUTH_FIELD = "auth"
AUTH_CONFIG_KEY = "auth"
_TRUSTED_TIERS = frozenset({"mandatory", "system-default"})
_STATUS_CACHE_TTL_S = 60.0
_STATUS_CACHE_MAX = 64
_DEFAULT_PROBE_TIMEOUT_S = 5.0
_DEFAULT_APPLY_TIMEOUT_S = 60.0
_MAX_FIELD_VALUE_LEN = 8192
_TEMPLATE_RE = re.compile(r"\{([A-Za-z0-9_]+)\}")

_GROUP_CACHE_LOCK = threading.RLock()
_GROUP_CACHE: dict[str, Any] = {"path": "", "mtime_ns": -1, "data": {}}
_STATUS_CACHE_LOCK = threading.RLock()
_STATUS_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


# --------------------------------------------------------------------------
# Manifest declaration normalisation
# --------------------------------------------------------------------------


def auth_declaration(manifest: Any) -> dict[str, Any]:
    """Return the plugin's declared ``auth`` object (empty when absent)."""
    raw = getattr(manifest, "auth", None)
    return dict(raw) if isinstance(raw, dict) else {}


def auth_fields(decl: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalise the declared credential fields into render-ready descriptors."""
    fields: list[dict[str, Any]] = []
    seen: set[str] = set()
    raw_fields = decl.get("fields")
    if not isinstance(raw_fields, list):
        return fields
    for raw in raw_fields:
        if not isinstance(raw, dict):
            continue
        key = str(raw.get("key") or "").strip()
        if not key or key in seen:
            continue
        seen.add(key)
        field_type = str(raw.get("type") or "text").strip().lower() or "text"
        secret = raw.get("secret")
        if not isinstance(secret, bool):
            secret = field_type == "password"
        env = raw.get("env")
        env_name = str(env).strip() if isinstance(env, str) and env.strip() else ""
        fields.append(
            {
                "key": key,
                "label": str(raw.get("label") or key),
                "type": field_type,
                "required": bool(raw.get("required", False)),
                "secret": secret,
                "placeholder": str(raw.get("placeholder") or ""),
                "description": str(raw.get("description") or ""),
                "env": env_name,
            }
        )
    return fields


def _auth_kind(decl: dict[str, Any]) -> str:
    kind = str(decl.get("kind") or "").strip().lower()
    if kind in {"cli", "token", "connector", "mcp"}:
        return kind
    if isinstance(decl.get("connector"), dict):
        return "connector"
    if decl.get("fields") or decl.get("status") or decl.get("apply") or decl.get("logout"):
        return "cli"
    return ""


def has_auth_declaration(manifest: Any) -> bool:
    """True when the manifest declares a usable authentication surface."""
    decl = auth_declaration(manifest)
    if not decl:
        return False
    if _auth_kind(decl):
        return True
    return bool(decl.get("fields") or decl.get("status"))


def _connector_ref(decl: dict[str, Any]) -> dict[str, str] | None:
    raw = decl.get("connector")
    if not isinstance(raw, dict):
        return None
    kind = str(raw.get("kind") or "").strip().lower()
    name = str(raw.get("name") or "").strip()
    if not kind and not name:
        return None
    return {"kind": kind, "name": name}


def _is_trusted(manifest: Any) -> bool:
    tier = getattr(manifest, "tier", "user")
    tier = str(getattr(tier, "value", tier) or "user").strip().lower()
    return tier in _TRUSTED_TIERS


# --------------------------------------------------------------------------
# Encrypted credential storage
# --------------------------------------------------------------------------


def _record_key(plugin: str) -> str:
    return f"plugin_config/{plugin}/{AUTH_CONFIG_KEY}"


def _plugin_config_group() -> dict[str, Any]:
    """Read the plugin-config group with an mtime-validated in-process cache."""
    try:
        path = config_store.group_path("plugin_config", ensure=False)
        mtime_ns = path.stat().st_mtime_ns if path.exists() else -1
    except OSError:
        path = None  # type: ignore[assignment]
        mtime_ns = -1
    path_text = str(path) if path is not None else ""
    with _GROUP_CACHE_LOCK:
        if _GROUP_CACHE["path"] == path_text and _GROUP_CACHE["mtime_ns"] == mtime_ns:
            return dict(_GROUP_CACHE["data"])
        try:
            data = config_store.load_group("plugin_config")
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not read plugin_config group for auth lookup: %s", exc)
            data = {}
        _GROUP_CACHE.update({"path": path_text, "mtime_ns": mtime_ns, "data": dict(data)})
        return dict(data)


def _invalidate_group_cache() -> None:
    with _GROUP_CACHE_LOCK:
        _GROUP_CACHE.update({"path": "", "mtime_ns": -1, "data": {}})


def _as_text_values(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    values: dict[str, str] = {}
    for key, value in raw.items():
        if isinstance(value, (str, int, float, bool)):
            values[str(key)] = str(value)
    return values


def _get_record(plugin: str) -> dict[str, Any]:
    raw = _plugin_config_group().get(_record_key(plugin))
    if not isinstance(raw, dict):
        return {}
    return {
        "kind": str(raw.get("kind") or ""),
        "values": _as_text_values(raw.get("values")),
        "updated_at": str(raw.get("updated_at") or ""),
    }


def stored_auth_values(plugin: str) -> dict[str, str]:
    """Return the saved credential fields for *plugin* (plaintext, host-only)."""
    return dict(_get_record(plugin).get("values") or {})


def _save_record(plugin: str, values: dict[str, str], kind: str) -> None:
    record = {
        "kind": kind,
        "values": dict(values),
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    config_store.set_plugin_config(_record_key(plugin), record)
    _invalidate_group_cache()


def _delete_record(plugin: str) -> bool:
    removed = config_store.delete_plugin_config(_record_key(plugin))
    if removed:
        _invalidate_group_cache()
    return removed


# --------------------------------------------------------------------------
# Environment derivation
# --------------------------------------------------------------------------


def _render_template(template: Any, values: dict[str, str]) -> str:
    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        return str(values.get(key) or "")

    return _TEMPLATE_RE.sub(_replace, str(template))


def declared_auth_env(decl: dict[str, Any], values: dict[str, str]) -> dict[str, str]:
    """Resolve the declared env mapping (``auth.env`` + field-level ``env``)."""
    env: dict[str, str] = {}
    raw_env = decl.get("env")
    if isinstance(raw_env, dict):
        for env_key, template in raw_env.items():
            name = str(env_key or "").strip()
            if not name:
                continue
            resolved = _render_template(template, values)
            if resolved:
                env[name] = resolved
    for field in auth_fields(decl):
        env_name = field["env"]
        if not env_name:
            continue
        value = values.get(field["key"], "")
        if value:
            env[env_name] = value
    return env


def auth_env(manifest: Any, *, allowed_keys: set[str] | None = None) -> dict[str, str]:
    """Return auth-derived environment variables for *manifest*.

    When *allowed_keys* is provided, only variables named there are returned
    (``"*"`` allows every declared variable).  This mirrors the plugin's
    effective ``environment`` resource grant so a disabled/undeclared variable
    never reaches a spawned CLI process.
    """
    decl = auth_declaration(manifest)
    if not decl:
        return {}
    values = stored_auth_values(str(getattr(manifest, "name", "") or ""))
    if not values:
        return {}
    env = declared_auth_env(decl, values)
    if allowed_keys is not None and "*" not in allowed_keys:
        env = {key: value for key, value in env.items() if key in allowed_keys}
    return env


# --------------------------------------------------------------------------
# Status probe
# --------------------------------------------------------------------------


def _clear_status_cache(plugin: str | None = None) -> None:
    with _STATUS_CACHE_LOCK:
        if plugin is None:
            _STATUS_CACHE.clear()
            return
        for key in [k for k in _STATUS_CACHE if k.startswith(f"{plugin}\x00")]:
            _STATUS_CACHE.pop(key, None)


def clear_auth_status_cache(plugin: str | None = None) -> None:
    """Drop cached auth probe results (all plugins when *plugin* is omitted)."""
    _clear_status_cache(plugin)


def _manifest_env_for_host(manifest: Any) -> dict[str, str]:
    if not _is_trusted(manifest):
        return {}
    raw = getattr(manifest, "env", None)
    if not isinstance(raw, dict):
        return {}
    return {str(k): str(v) for k, v in raw.items() if str(k).strip() and v is not None}


def _status_spec(raw: Any) -> dict[str, Any]:
    if isinstance(raw, str):
        return {"command": raw}
    if isinstance(raw, list):
        return {"command": raw}
    if isinstance(raw, dict):
        return dict(raw)
    return {}


def _resolve_executable(executable: str) -> str:
    found = shutil.which(executable)
    return found or ""


def _run_probe_command(command: Any, env: dict[str, str], timeout: float) -> tuple[int, str, str]:
    """Run one probe command; returns ``(returncode, combined_output, error)``."""
    is_shell = isinstance(command, str)
    if is_shell:
        cwd_exec = command.strip().split()[0] if command.strip() else ""
        executable_ok = bool(cwd_exec and _resolve_executable(cwd_exec))
        if not executable_ok and not os.path.isabs(cwd_exec):
            return (-1, "", f"auth status command unavailable: '{cwd_exec}' not found on PATH")
        run_command: Any = command
    else:
        parts = [str(part) for part in command if str(part).strip()]
        if not parts:
            return (-1, "", "auth status command is empty")
        resolved = _resolve_executable(parts[0])
        if not resolved:
            return (-1, "", f"auth status command unavailable: '{parts[0]}' not found on PATH")
        if os.name == "nt" and resolved.lower().endswith((".cmd", ".bat")):
            parts = ["cmd", "/c", *parts]
        run_command = parts
    try:
        completed = create_subprocess_run(
            run_command,
            timeout=timeout,
            shell=is_shell,
            capture_output=True,
            text=True,
            env=env,
            stdin=subprocess.DEVNULL,
        )
    except TimeoutExpired:
        return (-1, "", f"auth status probe timed out after {timeout:.0f}s")
    except OSError as exc:
        return (-1, "", f"auth status probe failed to start: {exc}")
    output = "\n".join(part for part in (completed.stdout or "", completed.stderr or "") if part)
    return (int(completed.returncode), output.strip(), "")


def _probe_auth_state(
    manifest: Any,
    decl: dict[str, Any],
    values: dict[str, str],
) -> tuple[bool | None, str, str]:
    """Run the declared status probe; returns ``(authenticated, account, error)``."""
    spec = _status_spec(decl.get("status"))
    command = spec.get("command") or spec.get("cmd")
    if not command:
        return (None, "", "")
    timeout_raw = spec.get("timeout", _DEFAULT_PROBE_TIMEOUT_S)
    try:
        timeout = max(1.0, min(float(timeout_raw), 30.0))
    except (TypeError, ValueError):
        timeout = _DEFAULT_PROBE_TIMEOUT_S
    ok_codes_raw = spec.get("ok_codes", spec.get("success_codes", [0]))
    if isinstance(ok_codes_raw, int):
        ok_codes = {ok_codes_raw}
    elif isinstance(ok_codes_raw, (list, tuple, set)):
        try:
            ok_codes = {int(code) for code in ok_codes_raw}
        except (TypeError, ValueError):
            ok_codes = {0}
    else:
        ok_codes = {0}
    env = {**os.environ, **_manifest_env_for_host(manifest), **declared_auth_env(decl, values)}
    extra_env = spec.get("env")
    if isinstance(extra_env, dict):
        for key, template in extra_env.items():
            name = str(key or "").strip()
            if name:
                env[name] = _render_template(template, values)
    code, output, start_error = _run_probe_command(command, env, timeout)
    if start_error:
        return (False, "", start_error)
    account = ""
    pattern = spec.get("account_pattern")
    if isinstance(pattern, str) and pattern.strip():
        try:
            match = re.search(pattern, output)
        except re.error:
            match = None
        if match is not None:
            account = str(match.group(1) if match.groups() else match.group(0)).strip()
    if code in ok_codes:
        return (True, account, "")
    detail = ""
    for line in reversed(output.splitlines()):
        if line.strip():
            detail = line.strip()[:200]
            break
    return (False, "", detail or f"auth status probe exited {code}")


def _public_fields(decl: dict[str, Any], values: dict[str, str]) -> list[dict[str, Any]]:
    public: list[dict[str, Any]] = []
    for field in auth_fields(decl):
        item: dict[str, Any] = {
            "key": field["key"],
            "label": field["label"],
            "type": field["type"],
            "required": field["required"],
            "secret": field["secret"],
            "placeholder": field["placeholder"],
            "has_value": bool(values.get(field["key"], "")),
        }
        if field.get("description"):
            item["description"] = field["description"]
        if field["env"]:
            item["env"] = field["env"]
        if not field["secret"] and values.get(field["key"], ""):
            item["value"] = values.get(field["key"], "")
        public.append(item)
    return public


def auth_status(manifest: Any, *, refresh: bool = False) -> dict[str, Any]:
    """Build the masked auth status for *manifest* (never returns secrets).

    The result is safe to broadcast in ``plugin_changed`` / ``plugin_auth_*``
    frames: secret fields only report ``has_value``; non-secret fields carry
    their saved value for form prefill.
    """
    decl = auth_declaration(manifest)
    if not decl or not has_auth_declaration(manifest):
        return {"declared": False}
    plugin = str(getattr(manifest, "name", "") or "")
    record = _get_record(plugin)
    values = dict(record.get("values") or {})
    connector = _connector_ref(decl)
    kind = _auth_kind(decl)
    cache_key = ""
    if not refresh and kind not in {"connector", "mcp"}:
        decl_sig = hashlib.sha256(
            json.dumps(decl, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
        ).hexdigest()[:16]
        cache_key = f"{plugin}\x00{decl_sig}\x00{record.get('updated_at') or ''}"
        with _STATUS_CACHE_LOCK:
            cached = _STATUS_CACHE.get(cache_key)
        if cached is not None and time.monotonic() - cached[0] < _STATUS_CACHE_TTL_S:
            return dict(cached[1])

    authenticated: bool | None = None
    account = ""
    error = ""
    if kind in {"connector", "mcp"}:
        configured = False
    else:
        configured = bool(values)
        authenticated, account, error = _probe_auth_state(manifest, decl, values)
        if authenticated is None:
            # Fields-only auth has no probe: possession of the saved copy is
            # the only truth the host can report without inventing a check.
            authenticated = configured

    status: dict[str, Any] = {
        "declared": True,
        "kind": kind,
        "title": str(decl.get("title") or ""),
        "description": str(decl.get("description") or ""),
        "configured": configured,
        "authenticated": authenticated,
        "account": account,
        "error": error,
        "fields": _public_fields(decl, values),
        "updated_at": str(record.get("updated_at") or ""),
    }
    if connector is not None:
        status["connector"] = connector
    if kind in {"connector", "mcp"} and connector is not None:
        status["delegated"] = True

    if cache_key:
        with _STATUS_CACHE_LOCK:
            if len(_STATUS_CACHE) >= _STATUS_CACHE_MAX:
                oldest = min(_STATUS_CACHE, key=lambda k: _STATUS_CACHE[k][0])
                _STATUS_CACHE.pop(oldest, None)
            _STATUS_CACHE[cache_key] = (time.monotonic(), dict(status))
    return status


# --------------------------------------------------------------------------
# Credential apply / logout commands
# --------------------------------------------------------------------------


def _as_steps(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, dict):
        return [raw]
    if isinstance(raw, list):
        return [item for item in raw if isinstance(item, dict)]
    return []


def _redact(text: str, decl: dict[str, Any], values: dict[str, str]) -> str:
    secret_keys = {field["key"] for field in auth_fields(decl) if field["secret"]}
    result = str(text)
    for key in secret_keys:
        secret = values.get(key, "")
        if len(secret) >= 4:
            result = result.replace(secret, "***")
    return result


def _render_step_command(command: Any, values: dict[str, str]) -> Any:
    if isinstance(command, list):
        return [_render_template(part, values) for part in command]
    return _render_template(command, values)


def _run_auth_steps(
    manifest: Any,
    decl: dict[str, Any],
    raw_steps: Any,
    values: dict[str, str],
    *,
    timeout_default: float,
) -> list[str]:
    steps = _as_steps(raw_steps)
    if not steps or not _is_trusted(manifest):
        return []
    errors: list[str] = []
    base_env = {
        **os.environ,
        **_manifest_env_for_host(manifest),
        **declared_auth_env(decl, values),
    }
    for step in steps:
        if not step_platform_ok(step):
            continue
        command, problem = step_command(step)
        if problem:
            errors.append(problem)
            continue
        command = _render_step_command(command, values)
        exe = command[0] if isinstance(command, list) else command.strip().split()[0]
        resolved = _resolve_executable(exe)
        if not resolved:
            errors.append(f"auth command unavailable: '{exe}' not found on PATH")
            continue
        if isinstance(command, list) and os.name == "nt" and resolved.lower().endswith((".cmd", ".bat")):
            command = ["cmd", "/c", *command]
        try:
            timeout = float(step.get("timeout") or timeout_default)
        except (TypeError, ValueError):
            timeout = timeout_default
        env = dict(base_env)
        raw_env = step.get("env")
        if isinstance(raw_env, dict):
            for key, template in raw_env.items():
                name = str(key or "").strip()
                if name:
                    env[name] = _render_template(template, values)
        input_text = step.get("input")
        kwargs: dict[str, Any] = {
            "capture_output": True,
            "text": True,
            "env": env,
        }
        if isinstance(input_text, str):
            kwargs["input"] = _render_template(input_text, values)
        else:
            kwargs["stdin"] = subprocess.DEVNULL
        try:
            completed = create_subprocess_run(
                command,
                timeout=timeout,
                shell=isinstance(command, str),
                **kwargs,
            )
        except TimeoutExpired:
            errors.append(f"auth command timed out after {timeout:.0f}s: {command}")
            continue
        except OSError as exc:
            errors.append(f"auth command failed to start: {exc}")
            continue
        if completed.returncode != 0:
            detail = _redact((completed.stderr or completed.stdout or "").strip()[-400:], decl, values)
            errors.append(f"auth command exited {completed.returncode}: {detail}")
    return errors


def materialize_stored_auth(manifest: Any) -> list[str]:
    """Re-apply the saved credential copy to the CLI's config after install."""
    decl = auth_declaration(manifest)
    if not decl or not _is_trusted(manifest):
        return []
    plugin = str(getattr(manifest, "name", "") or "")
    values = stored_auth_values(plugin)
    if not values:
        return []
    errors = _run_auth_steps(
        manifest,
        decl,
        decl.get("apply"),
        values,
        timeout_default=_DEFAULT_APPLY_TIMEOUT_S,
    )
    if errors:
        logger.warning("Auth materialisation failed for '%s': %s", plugin, "; ".join(errors))
    return errors


# --------------------------------------------------------------------------
# Save / clear operations
# --------------------------------------------------------------------------


def _merge_auth_values(
    decl: dict[str, Any],
    existing: dict[str, str],
    incoming: dict[str, Any],
) -> dict[str, str]:
    fields = auth_fields(decl)
    if not fields:
        raise ValueError("plugin auth declares no credential fields")
    known = {field["key"]: field for field in fields}
    unknown = sorted(key for key in incoming if key not in known)
    if unknown:
        raise ValueError(f"unknown auth field(s): {', '.join(unknown)}")
    merged: dict[str, str] = {key: existing.get(key, "") for key in known}
    for key, raw in incoming.items():
        if raw is None:
            continue
        value = raw if isinstance(raw, str) else str(raw)
        if len(value) > _MAX_FIELD_VALUE_LEN:
            raise ValueError(f"auth field '{key}' is too long")
        field = known[key]
        if field["secret"] and value == "" and existing.get(key):
            # A blank secret field means "keep the saved value"; clearing is
            # explicit through plugin_auth_clear / logout.
            continue
        merged[key] = value
    for field in fields:
        if field["required"] and not merged.get(field["key"], "").strip():
            raise ValueError(f"missing required auth field: {field['key']}")
    return merged


def set_auth_config(manifest: Any, incoming: dict[str, Any]) -> dict[str, Any]:
    """Validate, persist and materialise plugin credentials.

    The encrypted Encre copy is written only after the declared ``apply``
    commands succeed, so a rejected secret never replaces a working one.
    """
    decl = auth_declaration(manifest)
    if not decl or not has_auth_declaration(manifest):
        raise ValueError("plugin does not declare auth")
    kind = _auth_kind(decl)
    if kind in {"connector", "mcp"} and not auth_fields(decl):
        connector = _connector_ref(decl) or {}
        raise ValueError(
            "auth for this plugin is managed by connector "
            f"'{connector.get('name') or connector.get('kind') or 'unknown'}'"
        )
    if incoming is None:
        incoming = {}
    if not isinstance(incoming, dict):
        raise ValueError("auth values must be an object")
    plugin = str(getattr(manifest, "name", "") or "")
    existing = stored_auth_values(plugin)
    merged = _merge_auth_values(decl, existing, incoming)
    errors = _run_auth_steps(
        manifest,
        decl,
        decl.get("apply"),
        merged,
        timeout_default=_DEFAULT_APPLY_TIMEOUT_S,
    )
    if errors:
        raise ValueError("auth apply failed: " + "; ".join(errors))
    _save_record(plugin, merged, kind)
    _clear_status_cache(plugin)
    return auth_status(manifest, refresh=True)


def clear_auth_config(manifest: Any) -> dict[str, Any]:
    """Best-effort logout, then drop the encrypted Encre credential copy."""
    decl = auth_declaration(manifest)
    if not decl or not has_auth_declaration(manifest):
        raise ValueError("plugin does not declare auth")
    plugin = str(getattr(manifest, "name", "") or "")
    values = stored_auth_values(plugin)
    if values:
        logout_errors = _run_auth_steps(
            manifest,
            decl,
            decl.get("logout"),
            values,
            timeout_default=_DEFAULT_APPLY_TIMEOUT_S,
        )
        if logout_errors:
            logger.warning("Auth logout command failed for '%s': %s", plugin, "; ".join(logout_errors))
    _delete_record(plugin)
    _clear_status_cache(plugin)
    return auth_status(manifest, refresh=True)
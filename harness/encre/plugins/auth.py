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

from __future__ import annotations

__doc__ = """Declarative plugin authentication and credential storage.

A plugin that needs the user to log in declares ``manifest.auth`` with ordered
``methods`` (each a ``fields`` credential form or an interactive ``device``
login such as ``gh auth login --web``), shared ``status``/``logout`` steps and
``env`` templates:

.. code-block:: python

    auth = {
        "kind": "cli",
        "title": "GitHub",
        "description": "Sign in so the gh CLI can access your account.",
        "methods": [
            {
                "id": "browser",
                "kind": "device",
                "label": "Sign in with a browser",
                "command": ["gh", "auth", "login", "--hostname", "{host}", "--web"],
                "code_pattern": r"one-time code:\\s*([A-Z0-9]{4}-[A-Z0-9]{4})",
                "url_pattern": r"(https://github\\.com/login/device)",
                "options": [{"key": "host", "type": "text", "default": "github.com"}],
            },
            {
                "id": "token",
                "kind": "fields",
                "fields": [
                    {
                        "key": "token",
                        "label": "Personal Access Token",
                        "type": "password",
                        "required": True,
                        "env": "GH_TOKEN",
                    },
                ],
                "apply": [
                    {"command": ["gh", "auth", "login", "--hostname", "{host}", "--with-token"], "input": "{token}\\n"},
                ],
            },
        ],
        "status": {
            "command": ["gh", "auth", "status"],
            "account_pattern": r"Logged in to .* account (\\S+)",
        },
        "logout": [
            {"command": ["gh", "auth", "logout", "--hostname", "{host}"]},
        ],
    }

``fields`` methods save submitted fields in the encrypted ``plugin_config``
group (``plugin_config/<plugin>/auth``), then run the declared ``apply`` steps
to materialise them into the CLI's own profile.  ``device`` methods are driven
by session APIs: the host spawns the CLI, parses its one-time code/URL, polls
until completion and persists only non-secret options (the CLI keeps its own
credential).  Interactive/``apply``/``logout`` commands run only for trusted
plugin tiers; user-tier plugins still get encrypted storage and declared env
injection.  A legacy top-level ``fields`` declaration is normalised into one
``fields`` method.  A connector-backed plugin instead declares
``connector = {"kind": "mcp", "name": "..."}`` and leaves authentication to
that connector's own configuration surface (``authenticated`` stays ``None``).

``status`` may declare ``local_files`` (and optional ``local_account_pattern``)
besides its command.  Trusted plugins only: a matching local credential file
is checked first and counts as signed in, so a signed-in CLI never depends on
a network-gated status command (which may fail or hang while offline).
"""


import asyncio
import contextlib
import hashlib
import json
import os
import re
import shutil
import threading
import time
from typing import Any

from encre import config_store
from encre.capabilities.process import (
    DEVNULL,
    PIPE,
    STDOUT,
    TimeoutExpired,
    create_subprocess_exec,
    create_subprocess_run,
    kill_tree,
)
from encre.logging_config import get_logger
from encre.plugins.bootstrap import step_command, step_platform_ok

logger = get_logger("encre.plugins.auth")


def _on_login_task_done(session_id: str, done: asyncio.Task[Any]) -> None:
    """Drop the login task entry and log any unhandled failure."""
    _LOGIN_TASKS.pop(session_id, None)
    if done.cancelled():
        return
    exc = done.exception()
    if exc is not None:
        logger.error(
            "login task failed for %s: %s",
            session_id,
            exc,
            exc_info=(type(exc), exc, exc.__traceback__),
        )

AUTH_FIELD = "auth"
AUTH_CONFIG_KEY = "auth"
_TRUSTED_TIERS = frozenset({"mandatory", "system-default"})
_STATUS_CACHE_TTL_S = 60.0
_STATUS_CACHE_MAX = 64
_DEFAULT_PROBE_TIMEOUT_S = 5.0
_DEFAULT_APPLY_TIMEOUT_S = 60.0
_DEFAULT_LOGIN_TIMEOUT_S = 300.0
_LOGIN_SESSION_TTL_S = 900.0
_LOGIN_SESSION_MAX = 32
_LOGIN_OUTPUT_TAIL = 4096
_MAX_FIELD_VALUE_LEN = 8192
_LOCAL_AUTH_MAX_BYTES = 256 * 1024
_TEMPLATE_RE = re.compile(r"\{([A-Za-z0-9_]+)\}")
_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_URL_RE = re.compile(r"https?://[^\s\"'<>]+")

_GROUP_CACHE_LOCK = threading.RLock()
_GROUP_CACHE: dict[str, Any] = {"path": "", "mtime_ns": -1, "data": {}}
_STATUS_CACHE_LOCK = threading.RLock()
_STATUS_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_LOGIN_SESSIONS: dict[str, dict[str, Any]] = {}
_LOGIN_TASKS: dict[str, asyncio.Task[Any]] = {}


# --------------------------------------------------------------------------
# Manifest declaration normalisation
# --------------------------------------------------------------------------


def auth_declaration(manifest: Any) -> dict[str, Any]:
    """Return the plugin's declared ``auth`` object (empty when absent)."""
    raw = getattr(manifest, "auth", None)
    return dict(raw) if isinstance(raw, dict) else {}


def _normalize_fields(raw_fields: Any) -> list[dict[str, Any]]:
    fields: list[dict[str, Any]] = []
    seen: set[str] = set()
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
                "label_key": str(raw.get("label_key") or ""),
                "type": field_type,
                "required": bool(raw.get("required", False)),
                "secret": secret,
                "default": str(raw.get("default") or ""),
                "placeholder": str(raw.get("placeholder") or ""),
                "placeholder_key": str(raw.get("placeholder_key") or ""),
                "description": str(raw.get("description") or ""),
                "env": env_name,
            }
        )
    return fields


def _normalize_choices(raw_choices: Any) -> list[dict[str, str]]:
    choices: list[dict[str, str]] = []
    if not isinstance(raw_choices, list):
        return choices
    for raw in raw_choices:
        if isinstance(raw, str):
            value, label, label_key = raw, raw, ""
        elif isinstance(raw, dict):
            value = str(raw.get("value") or "").strip()
            label = str(raw.get("label") or value)
            label_key = str(raw.get("label_key") or "")
        else:
            continue
        if value:
            choices.append({"value": value, "label": label, "label_key": label_key})
    return choices


def _normalize_options(raw_options: Any) -> list[dict[str, Any]]:
    options: list[dict[str, Any]] = []
    seen: set[str] = set()
    if not isinstance(raw_options, list):
        return options
    for raw in raw_options:
        if not isinstance(raw, dict):
            continue
        key = str(raw.get("key") or "").strip()
        if not key or key in seen:
            continue
        seen.add(key)
        option_type = str(raw.get("type") or "text").strip().lower() or "text"
        if option_type not in {"text", "password", "select"}:
            option_type = "text"
        choices = _normalize_choices(raw.get("choices"))
        default = str(raw.get("default") or "")
        if option_type == "select" and not default and choices:
            default = choices[0]["value"]
        options.append(
            {
                "key": key,
                "label": str(raw.get("label") or key),
                "label_key": str(raw.get("label_key") or ""),
                "description": str(raw.get("description") or ""),
                "description_key": str(raw.get("description_key") or ""),
                "type": option_type,
                "required": bool(raw.get("required", False)),
                "secret": option_type == "password",
                "default": default,
                "placeholder": str(raw.get("placeholder") or ""),
                "placeholder_key": str(raw.get("placeholder_key") or ""),
                "choices": choices,
            }
        )
    return options


def _normalize_method(raw: dict[str, Any], *, legacy: bool = False) -> dict[str, Any] | None:
    kind = str(raw.get("kind") or "fields").strip().lower()
    if kind not in {"fields", "device"}:
        return None
    method_id = str(raw.get("id") or ("fields" if kind == "fields" else "login")).strip()
    method: dict[str, Any] = {
        "id": method_id or kind,
        "kind": kind,
        "label": str(raw.get("label") or ""),
        "label_key": str(raw.get("label_key") or ""),
        "description": str(raw.get("description") or ""),
        "description_key": str(raw.get("description_key") or ""),
        "fields": _normalize_fields(raw.get("fields")),
        "options": _normalize_options(raw.get("options")),
        "command": raw.get("command"),
        "code_pattern": str(raw.get("code_pattern") or ""),
        "url_pattern": str(raw.get("url_pattern") or ""),
        "timeout": raw.get("timeout"),
        "env": raw.get("env") if isinstance(raw.get("env"), dict) else {},
        "apply": raw.get("apply"),
        "legacy": legacy,
    }
    if kind == "device" and not method["command"]:
        return None
    return method


def auth_methods(decl: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalise declared login methods (fields form or interactive device flow).

    ``methods`` is the canonical list; a legacy declaration with only top-level
    ``fields`` is exposed as one ``fields`` method so the rest of the engine has
    a single method shape to work with.
    """
    raw_methods = decl.get("methods")
    if isinstance(raw_methods, list) and raw_methods:
        methods: list[dict[str, Any]] = []
        seen: set[str] = set()
        for raw in raw_methods:
            if not isinstance(raw, dict):
                continue
            method = _normalize_method(raw)
            if method is None or method["id"] in seen:
                continue
            seen.add(method["id"])
            methods.append(method)
        return methods
    fields = _normalize_fields(decl.get("fields"))
    if not fields:
        return []
    return [
        {
            "id": "fields",
            "kind": "fields",
            "label": "",
            "label_key": "",
            "description": "",
            "description_key": "",
            "fields": fields,
            "options": [],
            "command": None,
            "code_pattern": "",
            "url_pattern": "",
            "timeout": None,
            "env": {},
            "apply": decl.get("apply"),
            "legacy": True,
        }
    ]


def auth_fields(decl: dict[str, Any]) -> list[dict[str, Any]]:
    """All declarable credential field descriptors across auth methods."""
    fields: list[dict[str, Any]] = []
    seen: set[str] = set()
    for method in auth_methods(decl):
        for field in method["fields"]:
            if field["key"] not in seen:
                seen.add(field["key"])
                fields.append(field)
    return fields


def _auth_kind(decl: dict[str, Any]) -> str:
    kind = str(decl.get("kind") or "").strip().lower()
    if kind in {"cli", "token", "connector", "mcp"}:
        return kind
    if isinstance(decl.get("connector"), dict):
        return "connector"
    if decl.get("methods") or decl.get("fields") or decl.get("status") or decl.get("apply") or decl.get("logout"):
        return "cli"
    return ""


def has_auth_declaration(manifest: Any) -> bool:
    """True when the manifest declares a usable authentication surface."""
    decl = auth_declaration(manifest)
    if not decl:
        return False
    if _auth_kind(decl):
        return True
    return bool(auth_methods(decl) or decl.get("fields") or decl.get("status"))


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
    """Read the plugin-config group with a store-mtime-validated in-process cache."""
    path = config_store.group_path("plugin_config", ensure=False)
    try:
        from encre.kernel.services import get_store

        info = get_store().object_info(path)
        mtime_ns = getattr(info, "mtime", -1) if info is not None else -1
    except Exception:
        mtime_ns = -1
    path_text = str(path)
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


def _noop_browser_command() -> str:
    """Return a real executable that ignores a URL argv and exits cleanly.

    CLI device-login commands are spawned with ``BROWSER`` / ``GH_BROWSER``
    pointing here so they never launch the OS default browser themselves.  The
    renderer is the single place that opens the authorization URL, which keeps
    the user's ``default_link_behavior`` (system browser vs. ESD) authoritative
    and prevents one login from opening two surfaces at once.
    """
    if os.name == "nt":
        root = os.environ.get("SystemRoot") or r"C:\Windows"
        for name in ("doskey.exe", "cmdkey.exe"):
            found = shutil.which(name) or os.path.join(root, "System32", name)
            if os.path.isfile(found):
                return found
        return ""
    true_bin = shutil.which("true") or "/usr/bin/true"
    return true_bin if os.path.isfile(true_bin) else ""


def _login_browser_suppression_env() -> dict[str, str]:
    noop = _noop_browser_command()
    if not noop:
        return {}
    # gh parses GH_BROWSER with shell-like escaping, which strips Windows
    # backslashes; forward slashes keep the absolute path intact there while
    # BROWSER keeps the native path for Python/CLI launchers.
    gh_noop = noop.replace("\\", "/") if os.name == "nt" else noop
    return {"BROWSER": noop, "GH_BROWSER": gh_noop}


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
            stdin=DEVNULL,
        )
    except TimeoutExpired:
        return (-1, "", f"auth status probe timed out after {timeout:.0f}s")
    except OSError as exc:
        return (-1, "", f"auth status probe failed to start: {exc}")
    output = "\n".join(part for part in (completed.stdout or "", completed.stderr or "") if part)
    return (int(completed.returncode), output.strip(), "")


def _local_auth_fallback(manifest: Any, spec: dict[str, Any]) -> tuple[bool, str]:
    """Offline evidence from a trusted CLI's declared local credential files.

    Some CLIs (for example ``gh auth status``) validate their token over the
    network, so an offline/VPN-less host reports a locally logged-in CLI as
    failed — or hangs until the probe times out.  Trusted declarations may
    therefore point at the CLI's own local credential file(s).  When
    ``local_account_pattern`` is declared the file must contain a match (an
    active ``user:`` line); without a pattern any non-empty file counts.
    Returns ``(authenticated, account)``.
    """
    if not _is_trusted(manifest):
        return (False, "")
    raw_files = spec.get("local_files")
    if isinstance(raw_files, str):
        raw_files = [raw_files]
    if not isinstance(raw_files, (list, tuple)):
        return (False, "")
    pattern = spec.get("local_account_pattern")
    has_pattern = isinstance(pattern, str) and bool(pattern.strip())
    for raw in raw_files:
        candidate = str(raw or "").strip()
        if not candidate:
            continue
        path = os.path.expandvars(os.path.expanduser(candidate))
        try:
            if not os.path.isfile(path):
                continue
            with open(path, "r", encoding="utf-8", errors="ignore") as fh:
                text = fh.read(_LOCAL_AUTH_MAX_BYTES)
        except OSError:
            continue
        if not text.strip():
            continue
        account = ""
        if has_pattern:
            try:
                match = re.search(pattern, text, re.MULTILINE)
            except re.error:
                match = None
            if match is None:
                # Host config without an active ``user:`` line is not a
                # signed-in credential (for example after logout).
                continue
            account = str(match.group(1) if match.groups() else match.group(0)).strip()
        return (True, account)
    return (False, "")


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
    # Declared local credentials are the primary offline source: reading the
    # CLI's own config file is instant and never blocks on VPN/proxy or a hung
    # network probe.  Only when no local evidence exists do we spawn the
    # (possibly network-gated) status command.
    local_ok, local_account = _local_auth_fallback(manifest, spec)
    if local_ok:
        return (True, local_account, "")
    code, output, start_error = _run_probe_command(command, env, timeout)
    account = ""
    pattern = spec.get("account_pattern")
    if isinstance(pattern, str) and pattern.strip():
        try:
            match = re.search(pattern, output)
        except re.error:
            match = None
        if match is not None:
            account = str(match.group(1) if match.groups() else match.group(0)).strip()
    if not start_error and code in ok_codes:
        return (True, account, "")
    if start_error:
        return (False, "", start_error)
    detail = ""
    for line in reversed(output.splitlines()):
        if line.strip():
            detail = line.strip()[:200]
            break
    return (False, "", detail or f"auth status probe exited {code}")


def _field_value(field: dict[str, Any], values: dict[str, str]) -> str:
    value = values.get(field["key"], "")
    if not value and not field["secret"]:
        value = field.get("default", "")
    return value


def _public_fields_from(fields: list[dict[str, Any]], values: dict[str, str]) -> list[dict[str, Any]]:
    public: list[dict[str, Any]] = []
    for field in fields:
        value = _field_value(field, values)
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
        for key_name in ("label_key", "placeholder_key"):
            if field.get(key_name):
                item[key_name] = field[key_name]
        if field["env"]:
            item["env"] = field["env"]
        if not field["secret"] and value:
            item["value"] = value
        public.append(item)
    return public


def _public_fields(decl: dict[str, Any], values: dict[str, str]) -> list[dict[str, Any]]:
    return _public_fields_from(auth_fields(decl), values)


def _public_options(method: dict[str, Any], values: dict[str, str]) -> list[dict[str, Any]]:
    public: list[dict[str, Any]] = []
    for option in method["options"]:
        value = values.get(option["key"], "") or option.get("default", "")
        item: dict[str, Any] = {
            "key": option["key"],
            "label": option["label"],
            "type": option["type"],
            "required": option["required"],
            "default": option.get("default", ""),
        }
        if not option["secret"] and value:
            item["value"] = value
        for key_name in ("label_key", "description", "description_key", "placeholder", "placeholder_key"):
            if option.get(key_name):
                item[key_name] = option[key_name]
        if option["choices"]:
            item["choices"] = option["choices"]
        public.append(item)
    return public


def _public_methods(decl: dict[str, Any], method_list: list[dict[str, Any]], values: dict[str, str]) -> list[dict[str, Any]]:
    public: list[dict[str, Any]] = []
    for method in method_list:
        item: dict[str, Any] = {
            "id": method["id"],
            "kind": method["kind"],
            "label": method["label"],
        }
        for key_name in ("label_key", "description", "description_key"):
            if method.get(key_name):
                item[key_name] = method[key_name]
        if method["kind"] == "fields":
            item["fields"] = _public_fields_from(method["fields"], values)
        elif method["kind"] == "device":
            item["options"] = _public_options(method, values)
            item["timeout"] = method.get("timeout") or _DEFAULT_LOGIN_TIMEOUT_S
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
        "methods": _public_methods(decl, auth_methods(decl), values),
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
    # ``apply``/``logout`` materialise or remove the CLI's own credentials, so
    # they run with the manifest env only.  Injecting the declared auth env
    # (e.g. GH_TOKEN) here makes CLIs like gh refuse to store from stdin
    # ("environment variable is being used for authentication").  Status
    # probes still read the saved values through declared_auth_env below.
    base_env = {
        **os.environ,
        **_manifest_env_for_host(manifest),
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
            kwargs["stdin"] = DEVNULL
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


def _apply_steps_for_decl(decl: dict[str, Any], method: dict[str, Any] | None = None) -> Any:
    if method is not None and method.get("apply"):
        return method.get("apply")
    for candidate in auth_methods(decl):
        if candidate["kind"] == "fields" and candidate.get("apply"):
            return candidate.get("apply")
    return decl.get("apply")


def _default_values(decl: dict[str, Any]) -> dict[str, str]:
    defaults: dict[str, str] = {}
    for method in auth_methods(decl):
        for option in method["options"]:
            if option.get("default") and not option["secret"]:
                defaults.setdefault(option["key"], str(option["default"]))
        for field in method["fields"]:
            if field.get("default") and not field["secret"]:
                defaults.setdefault(field["key"], str(field["default"]))
    return defaults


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
        _apply_steps_for_decl(decl),
        {**_default_values(decl), **values},
        timeout_default=_DEFAULT_APPLY_TIMEOUT_S,
    )
    if errors:
        logger.warning("Auth materialisation failed for '%s': %s", plugin, "; ".join(errors))
    return errors


# --------------------------------------------------------------------------
# Save / clear operations
# --------------------------------------------------------------------------


def _merge_method_values(
    fields: list[dict[str, Any]],
    existing: dict[str, str],
    incoming: dict[str, Any],
) -> dict[str, str]:
    if not fields:
        raise ValueError("plugin auth declares no credential fields")
    known = {field["key"]: field for field in fields}
    unknown = sorted(key for key in incoming if key not in known)
    if unknown:
        raise ValueError(f"unknown auth field(s): {', '.join(unknown)}")
    merged: dict[str, str] = {}
    for field in fields:
        key = field["key"]
        base = existing.get(key, "")
        if not base and not field["secret"]:
            base = str(field.get("default") or "")
        merged[key] = base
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


def _select_fields_method(
    methods: list[dict[str, Any]],
    method_id: str | None,
) -> dict[str, Any] | None:
    if method_id:
        chosen = next((m for m in methods if m["id"] == method_id), None)
        if chosen is None:
            raise ValueError(f"unknown auth method: {method_id}")
        if chosen["kind"] != "fields":
            raise ValueError(f"auth method '{method_id}' is not a credential form")
        return chosen
    return next((m for m in methods if m["kind"] == "fields" and m["fields"]), None)


def set_auth_config(
    manifest: Any,
    incoming: dict[str, Any],
    *,
    method_id: str | None = None,
) -> dict[str, Any]:
    """Validate, persist and materialise plugin credentials.

    The encrypted Encre copy is written only after the declared ``apply``
    commands succeed, so a rejected secret never replaces a working one.
    """
    decl = auth_declaration(manifest)
    if not decl or not has_auth_declaration(manifest):
        raise ValueError("plugin does not declare auth")
    kind = _auth_kind(decl)
    methods = auth_methods(decl)
    method = _select_fields_method(methods, method_id)
    if method is None:
        if kind in {"connector", "mcp"} and not auth_fields(decl):
            connector = _connector_ref(decl) or {}
            raise ValueError(
                "auth for this plugin is managed by connector "
                f"'{connector.get('name') or connector.get('kind') or 'unknown'}'"
            )
        raise ValueError("plugin auth declares no credential fields")
    if incoming is None:
        incoming = {}
    if not isinstance(incoming, dict):
        raise ValueError("auth values must be an object")
    plugin = str(getattr(manifest, "name", "") or "")
    existing = stored_auth_values(plugin)
    # Already signed in through the CLI's own credential store (e.g. gh was
    # logged in before/outside Encre) and the user left every field blank:
    # saving keeps that live login instead of failing the required check or
    # re-running apply with an empty secret.
    if not any(str(v).strip() for v in incoming.values() if v is not None):
        current = auth_status(manifest, refresh=True)
        if current.get("authenticated") is True:
            return current
    merged = _merge_method_values(method["fields"], existing, incoming)
    errors = _run_auth_steps(
        manifest,
        decl,
        _apply_steps_for_decl(decl, method),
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
    values = {**_default_values(decl), **stored_auth_values(plugin)}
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


# --------------------------------------------------------------------------
# Interactive login sessions (device-code / browser authorization)
# --------------------------------------------------------------------------

_TERMINAL_LOGIN_STATES = frozenset({"success", "failed", "cancelled"})


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _login_timeout(method: dict[str, Any]) -> float:
    try:
        timeout = float(method.get("timeout") or _DEFAULT_LOGIN_TIMEOUT_S)
    except (TypeError, ValueError):
        timeout = _DEFAULT_LOGIN_TIMEOUT_S
    return max(1.0, min(timeout, 3600.0))


def _session_snapshot(session: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in session.items() if not key.startswith("_")}


def _redact_login_text(text: str, decl: dict[str, Any], method: dict[str, Any], values: dict[str, str]) -> str:
    result = _redact(text, decl, values)
    for option in method["options"]:
        if option["secret"]:
            secret = values.get(option["key"], "")
            if len(secret) >= 2:
                result = result.replace(secret, "***")
    return result


def _render_login_options(method: dict[str, Any], incoming: Any) -> dict[str, str]:
    raw = dict(incoming) if isinstance(incoming, dict) else {}
    known = {option["key"]: option for option in method["options"]}
    unknown = sorted(key for key in raw if key not in known)
    if unknown:
        raise ValueError(f"unknown login option(s): {', '.join(unknown)}")
    resolved: dict[str, str] = {}
    for option in method["options"]:
        key = option["key"]
        value = raw.get(key)
        text = str(value) if value is not None else ""
        if text == "":
            text = str(option.get("default") or "")
        if len(text) > _MAX_FIELD_VALUE_LEN:
            raise ValueError(f"login option '{key}' is too long")
        if option["required"] and not text.strip():
            raise ValueError(f"missing required login option: {key}")
        if option["type"] == "select" and option["choices"]:
            allowed = {choice["value"] for choice in option["choices"]}
            if text and text not in allowed:
                raise ValueError(f"invalid login option '{key}': {text}")
        resolved[key] = text
    return resolved


def _extract_login_match(pattern: str, text: str) -> str:
    if not pattern:
        return ""
    try:
        match = re.search(pattern, text)
    except re.error:
        return ""
    if match is None:
        return ""
    return str(match.group(1) if match.groups() else match.group(0)).strip()


def _login_line_text(raw: bytes) -> str:
    return _ANSI_RE.sub("", raw.decode("utf-8", errors="replace")).replace("\r", "").strip()


def _last_nonempty_line(text: str) -> str:
    for line in reversed(str(text).splitlines()):
        if line.strip():
            return line.strip()
    return ""


def _consume_login_line(session: dict[str, Any], method: dict[str, Any], decl: dict[str, Any], values: dict[str, str], raw: bytes) -> None:
    text = _login_line_text(raw)
    if not text:
        return
    tail = str(session.get("_tail") or "") + "\n" + text
    session["_tail"] = tail[-_LOGIN_OUTPUT_TAIL:]
    session["updated_at"] = _now_iso()
    session["message"] = _redact_login_text(text, decl, method, values)[:240]
    if not session.get("code"):
        code = _extract_login_match(method.get("code_pattern", ""), text)
        if code:
            session["code"] = code
    if not session.get("url"):
        url = _extract_login_match(method.get("url_pattern", ""), text)
        if not url and ("http://" in text or "https://" in text):
            match = _URL_RE.search(text)
            if match is not None:
                url = match.group(0).rstrip(".,);]")
        if url:
            session["url"] = url
    if session.get("code") or session.get("url"):
        if session["state"] == "starting":
            session["state"] = "waiting"


async def _consume_login_output(
    session: dict[str, Any],
    proc: Any,
    method: dict[str, Any],
    decl: dict[str, Any],
    values: dict[str, str],
) -> None:
    stdout = proc.stdout
    if stdout is None:
        return
    while True:
        raw = await stdout.readline()
        if not raw:
            break
        _consume_login_line(session, method, decl, values, raw)


async def _kill_login_process(proc: Any) -> None:
    if proc is None or proc.returncode is not None:
        return
    with contextlib.suppress(Exception):
        kill_tree(proc.pid, force=True)
    with contextlib.suppress(Exception):
        await asyncio.wait_for(proc.wait(), timeout=3)


def _finish_login_session(session: dict[str, Any], **updates: Any) -> None:
    if session.get("state") in _TERMINAL_LOGIN_STATES:
        return
    session.update(updates)
    now = _now_iso()
    session["updated_at"] = now
    session["finished_at"] = time.time()


async def _drive_login_session(
    session: dict[str, Any],
    manifest: Any,
    decl: dict[str, Any],
    method: dict[str, Any],
    resolved: dict[str, str],
) -> None:
    proc = session.get("_proc")
    timeout = _login_timeout(method)
    try:
        try:
            await asyncio.wait_for(
                _consume_login_output(session, proc, method, decl, resolved),
                timeout=timeout,
            )
            rc = await asyncio.wait_for(proc.wait(), timeout=5)
        except asyncio.TimeoutError:
            await _kill_login_process(proc)
            _finish_login_session(
                session,
                state="failed",
                error=f"login timed out after {int(timeout)}s",
            )
            return
        if session.get("state") == "cancelled":
            return
        if rc == 0:
            plugin = session["plugin"]
            secret_keys = {option["key"] for option in method["options"] if option["secret"]}
            persisted = {key: value for key, value in resolved.items() if key not in secret_keys}
            _save_record(plugin, persisted, _auth_kind(decl))
            _clear_status_cache(plugin)
            status = await asyncio.to_thread(auth_status, manifest, refresh=True)
            _finish_login_session(session, state="success", message="signed in", status=status)
            return
        detail = _last_nonempty_line(str(session.get("_tail") or "")) or f"login command exited {rc}"
        _finish_login_session(
            session,
            state="failed",
            error=_redact_login_text(detail[:400], decl, method, resolved),
        )
    except asyncio.CancelledError:
        await _kill_login_process(proc)
        _finish_login_session(session, state="cancelled", message="sign-in cancelled")
        raise
    except Exception as exc:  # noqa: BLE001 - report session failure to the caller
        await _kill_login_process(proc)
        _finish_login_session(session, state="failed", error=str(exc))


async def _prune_login_sessions() -> None:
    now = time.time()
    terminal = sorted(
        (
            (float(session.get("finished_at") or 0.0), session_id)
            for session_id, session in _LOGIN_SESSIONS.items()
            if session.get("state") in _TERMINAL_LOGIN_STATES
        )
    )
    for finished_at, session_id in terminal:
        if now - finished_at > _LOGIN_SESSION_TTL_S:
            _LOGIN_SESSIONS.pop(session_id, None)
            _LOGIN_TASKS.pop(session_id, None)
    if len(_LOGIN_SESSIONS) <= _LOGIN_SESSION_MAX:
        return
    terminal = sorted(
        (
            (float(session.get("finished_at") or 0.0), session_id)
            for session_id, session in _LOGIN_SESSIONS.items()
            if session.get("state") in _TERMINAL_LOGIN_STATES
        )
    )
    for _finished_at, session_id in terminal:
        if len(_LOGIN_SESSIONS) <= _LOGIN_SESSION_MAX:
            break
        _LOGIN_SESSIONS.pop(session_id, None)
        _LOGIN_TASKS.pop(session_id, None)


async def start_login_session(
    manifest: Any,
    method_id: str = "",
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Start one declared interactive login method as a background session.

    The CLI command runs with the manifest environment plus the method's own
    ``env`` rendered from resolved options; saved auth env is deliberately not
    injected (the CLI is establishing that credential right now).
    """
    decl = auth_declaration(manifest)
    if not decl or not has_auth_declaration(manifest):
        raise ValueError("plugin does not declare auth")
    if not _is_trusted(manifest):
        raise ValueError("interactive login is only available for trusted plugin tiers")
    methods = auth_methods(decl)
    method = next((m for m in methods if m["id"] == method_id), None)
    if method is None:
        method = next((m for m in methods if m["kind"] == "device"), None)
    if method is None:
        raise ValueError(f"unknown auth method: {method_id}" if method_id else "plugin declares no interactive login method")
    if method["kind"] != "device":
        raise ValueError(f"auth method '{method['id']}' is not an interactive login method")
    resolved = _render_login_options(method, options or {})
    command = _render_step_command(method.get("command"), resolved)
    if not isinstance(command, list) or not command:
        raise ValueError("login command must be a non-empty argument list")
    parts = [str(part) for part in command if str(part).strip()]
    if not parts:
        raise ValueError("login command is empty")
    executable = _resolve_executable(parts[0])
    if not executable:
        raise ValueError(f"login command unavailable: '{parts[0]}' not found on PATH")
    if os.name == "nt" and executable.lower().endswith((".cmd", ".bat")):
        parts = ["cmd", "/c", *parts]
    env = {
        **os.environ,
        **_manifest_env_for_host(manifest),
    }
    for key, template in (method.get("env") or {}).items():
        env_key = str(key or "").strip()
        if env_key:
            env[env_key] = _render_template(template, resolved)
    # The UI link (routed through default_link_behavior) is the only opener;
    # CLI-native auto-open would bypass that setting and open a second surface.
    env.update(_login_browser_suppression_env())
    plugin = str(getattr(manifest, "name", "") or "")
    await _prune_login_sessions()
    for existing_id, existing in list(_LOGIN_SESSIONS.items()):
        if existing.get("plugin") == plugin and existing.get("state") not in _TERMINAL_LOGIN_STATES:
            await cancel_login_session(plugin, existing_id)
    try:
        proc = await create_subprocess_exec(
            *parts,
            stdin=PIPE,
            stdout=PIPE,
            stderr=STDOUT,
            env=env,
        )
    except OSError as exc:
        raise ValueError(f"login command failed to start: {exc}") from exc
    session_id = os.urandom(12).hex()
    now = _now_iso()
    session: dict[str, Any] = {
        "session_id": session_id,
        "plugin": plugin,
        "method_id": method["id"],
        "state": "starting",
        "code": "",
        "url": "",
        "message": "",
        "error": "",
        "started_at": now,
        "updated_at": now,
        "_proc": proc,
        "_tail": "",
    }
    _LOGIN_SESSIONS[session_id] = session
    task = asyncio.create_task(_drive_login_session(session, manifest, decl, method, resolved))
    session["_task"] = task
    _LOGIN_TASKS[session_id] = task
    task.add_done_callback(lambda done, sid=session_id: _on_login_task_done(sid, done))
    return _session_snapshot(session)


def poll_login_session(plugin: str, session_id: str) -> dict[str, Any] | None:
    """Return the current snapshot of one login session owned by *plugin*."""
    session = _LOGIN_SESSIONS.get(str(session_id or ""))
    if session is None or session.get("plugin") != plugin:
        return None
    return _session_snapshot(session)


async def cancel_login_session(plugin: str, session_id: str) -> dict[str, Any] | None:
    """Cancel an active interactive login session and stop its CLI process."""
    session = _LOGIN_SESSIONS.get(str(session_id or ""))
    if session is None or session.get("plugin") != plugin:
        return None
    if session.get("state") in _TERMINAL_LOGIN_STATES:
        return _session_snapshot(session)
    session["state"] = "cancelled"
    session["message"] = "sign-in cancelled"
    session["updated_at"] = _now_iso()
    session["finished_at"] = time.time()
    task = _LOGIN_TASKS.get(str(session_id)) or session.get("_task")
    if task is not None and not task.done():
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await task
    else:
        await _kill_login_process(session.get("_proc"))
    return _session_snapshot(session)


async def cancel_plugin_login_sessions(plugin: str) -> None:
    """Cancel every active interactive login session for *plugin*."""
    ids = [
        session_id
        for session_id, session in list(_LOGIN_SESSIONS.items())
        if session.get("plugin") == plugin and session.get("state") not in _TERMINAL_LOGIN_STATES
    ]
    for session_id in ids:
        await cancel_login_session(plugin, session_id)

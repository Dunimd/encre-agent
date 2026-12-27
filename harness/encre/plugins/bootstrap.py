#!/usr/bin/env python3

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

"""Declarative environment provisioning for plugins.

A plugin declares its runtime environment in three complementary surfaces:
``requires_bins`` / ``binaries`` for external CLIs (resolved from PATH, the
package ``bin/`` directory, or a verified download into the plugin's private
data directory) and ``bootstrap`` for the full set of provisioning steps.
Installing a CLI is one kind of step (``when: "bin_missing:<bin>"``); cloud
or local environment initialisation steps use ``when: "always"`` and run on
activation even when the plugin requires no executable.  ``bin_probes`` lets
a developer customise how a CLI's version is probed for presentation.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from encre.capabilities import net
from encre.capabilities.fs import atomic_write
from encre.capabilities.process import TimeoutExpired, create_subprocess_run
from encre.logging_config import get_logger

logger = get_logger("encre.plugins.bootstrap")

_DOWNLOAD_TIMEOUT_S = 120.0
_DEFAULT_BOOTSTRAP_TIMEOUT_S = 300.0


@dataclass
class RequirementReport:
    """Outcome of one :func:`ensure_plugin_requirements` pass."""

    ok: bool = True
    resolved: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    installed: list[str] = field(default_factory=list)
    ran: list[list[str]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def current_platform_key() -> str:
    """Return the artifact platform key (e.g. ``win32-x64``) for this host."""
    if sys.platform.startswith("win"):
        base = "win32"
    elif sys.platform == "darwin":
        base = "darwin"
    else:
        base = "linux"
    machine = platform.machine().lower()
    arch = "arm64" if machine in ("arm64", "aarch64") else "x64"
    return f"{base}-{arch}"


def _exe_name(name: str) -> str:
    return f"{name}.exe" if os.name == "nt" else name


def find_bin(name: str, *, pkg_dir: str = "", data_dir: Path | None = None) -> str:
    """Locate *name* on PATH or in the plugin's bin directories."""
    candidates: list[Path] = []
    if data_dir is not None:
        candidates.append(data_dir / "bin" / _exe_name(name))
        candidates.append(data_dir / "bin" / name)
    if pkg_dir:
        root = Path(pkg_dir)
        candidates.extend([root / "bin" / _exe_name(name), root / "bin" / name])
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return shutil.which(name) or ""


_BIN_VERSION_CACHE: dict[tuple[str, str], tuple[float, str]] = {}
_BIN_VERSION_CACHE_TTL_S = 60.0
_BIN_VERSION_TIMEOUT_S = 1.5
_BIN_VERSION_RE = re.compile(r"\d+(?:\.\d+)+")
_BIN_VERSION_LOCK = threading.Lock()


def clear_bin_status_cache() -> None:
    """Drop cached CLI version probes (called after a provisioning install)."""
    with _BIN_VERSION_LOCK:
        _BIN_VERSION_CACHE.clear()


def _normalize_probe_spec(spec: Any) -> tuple[list[str], re.Pattern[str] | None]:
    """Normalise a developer-declared version probe spec.

    Accepted shapes: command string, argv list, or
    ``{"command": [...], "pattern": "regex"}``.  ``{bin}`` in any argv token
    resolves to the detected executable path; a leading bare bin name is
    replaced too.
    """
    raw_command: Any = None
    raw_pattern: Any = None
    if isinstance(spec, dict):
        raw_command = spec.get("command", spec.get("cmd"))
        raw_pattern = spec.get("pattern")
    elif isinstance(spec, (list, tuple)):
        raw_command = spec
    elif isinstance(spec, str):
        raw_command = spec
    if isinstance(raw_command, str):
        try:
            parts = shlex.split(raw_command)
        except ValueError:
            parts = raw_command.split()
    elif isinstance(raw_command, (list, tuple)):
        parts = [str(part) for part in raw_command if str(part) != ""]
    else:
        parts = []
    pattern: re.Pattern[str] | None = None
    if isinstance(raw_pattern, str) and raw_pattern:
        try:
            pattern = re.compile(raw_pattern)
        except re.error:
            pattern = None
    return parts, pattern


def _probe_bin_version(
    path: str,
    name: str,
    spec: Any = None,
    env: dict[str, str] | None = None,
) -> str:
    """Run the declared (or default ``--version``) probe and parse a version."""
    template, pattern = _normalize_probe_spec(spec)
    parts = list(template)
    if parts:
        bare = {name.lower(), f"{name.lower()}.exe", f"{name.lower()}.cmd", f"{name.lower()}.bat"}
        first_base = re.split(r"[\\/]", parts[0])[-1].lower()
        if parts[0] == "{bin}" or first_base in bare:
            parts[0] = path
        parts = [path if part == "{bin}" else part for part in parts]
    else:
        parts = [path, "--version"]
    if os.name == "nt" and parts[0].lower().endswith((".cmd", ".bat")):
        parts = ["cmd", "/c", *parts]
    try:
        completed = create_subprocess_run(
            parts,
            timeout=_BIN_VERSION_TIMEOUT_S,
            capture_output=True,
            text=True,
            env={**os.environ, **(env or {})},
        )
    except Exception:  # noqa: BLE001 - status display must never break snapshots
        return ""
    text = "\n".join(
        part.strip()
        for part in (completed.stdout, completed.stderr)
        if part and part.strip()
    )
    if pattern is not None:
        match = pattern.search(text)
        if match:
            value = match.group(1) if pattern.groups else match.group(0)
            return value.strip()
    if not text:
        return ""
    match = _BIN_VERSION_RE.search(text)
    if match:
        return match.group(0)
    if completed.returncode != 0:
        return ""
    return text.splitlines()[0].strip()[:40]


def _bin_probe_spec(manifest: Any, name: str) -> Any:
    probes = getattr(manifest, "bin_probes", None) or {}
    if isinstance(probes, dict) and name in probes:
        return probes[name]
    entry = _binary_entry(manifest, name)
    if entry is not None:
        return entry.get("probe")
    return None


def bin_status(
    name: str,
    *,
    pkg_dir: str = "",
    data_dir: Path | None = None,
    env: dict[str, str] | None = None,
    probe: Any = None,
) -> dict[str, Any]:
    """Live installation status + version for one required CLI binary.

    ``installed`` is backed by the same lookup as environment provisioning
    (PATH, package ``bin/``, plugin data ``bin/``); ``version`` is probed from
    the resolved executable using the plugin's optional ``probe`` command
    (default: ``<resolved> --version``) and cached briefly.
    """
    path = find_bin(name, pkg_dir=pkg_dir, data_dir=data_dir)
    if not path:
        return {"installed": False, "version": ""}
    now = time.monotonic()
    cache_key = (path, json.dumps(probe, sort_keys=True, default=str) if probe is not None else "")
    with _BIN_VERSION_LOCK:
        cached = _BIN_VERSION_CACHE.get(cache_key)
    if cached is not None and now - cached[0] < _BIN_VERSION_CACHE_TTL_S:
        version = cached[1]
    else:
        version = _probe_bin_version(path, name, probe, env)
        with _BIN_VERSION_LOCK:
            _BIN_VERSION_CACHE[cache_key] = (now, version)
    return {"installed": True, "version": version}


def bin_status_map(manifest: Any) -> dict[str, dict[str, Any]]:
    """Status map for every executable in ``manifest.requires_bins``."""
    requires = [
        str(item).strip()
        for item in (getattr(manifest, "requires_bins", None) or [])
        if str(item).strip()
    ]
    if not requires:
        return {}
    name = str(getattr(manifest, "name", "") or "")
    pkg_dir = str(getattr(manifest, "pkg_dir", "") or "")
    data_dir: Path | None = None
    try:
        from encre.plugins.state import plugin_data_dir

        data_dir = plugin_data_dir(name)
    except Exception:  # noqa: BLE001 - fall back to PATH-only lookup
        data_dir = None
    env = {
        str(key): str(value)
        for key, value in (getattr(manifest, "env", None) or {}).items()
        if str(key).strip()
    }
    return {
        bin_name: bin_status(
            bin_name,
            pkg_dir=pkg_dir,
            data_dir=data_dir,
            env=env,
            probe=_bin_probe_spec(manifest, bin_name),
        )
        for bin_name in requires
    }


def _binary_entry(manifest: Any, name: str) -> dict[str, Any] | None:
    entries = getattr(manifest, "binaries", None) or []
    for entry in entries:
        if isinstance(entry, dict) and str(entry.get("name", "")).strip() == name:
            return entry
    return None


def _entry_urls(platform_spec: dict[str, Any]) -> list[str]:
    urls: list[str] = []
    for item in platform_spec.get("urls") or []:
        if isinstance(item, str) and item.strip():
            urls.append(item.strip())
        elif isinstance(item, dict) and str(item.get("url", "")).strip():
            urls.append(str(item["url"]).strip())
    return urls


def _download_binary(entry: dict[str, Any], name: str, dest_dir: Path) -> tuple[str, str]:
    """Download and verify one declared artifact.

    Returns ``(path, error)``; an empty path plus a message means failure.
    """
    platforms = entry.get("platforms")
    if not isinstance(platforms, dict):
        return "", f"binary '{name}' declares no platforms table"
    spec = platforms.get(current_platform_key())
    if not isinstance(spec, dict):
        return "", f"binary '{name}' has no artifact for {current_platform_key()}"
    urls = _entry_urls(spec)
    if not urls:
        return "", f"binary '{name}' artifact has no download URL"
    expected = str(spec.get("sha256", "") or "").strip().lower()
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / _exe_name(name)
    last_error = ""
    for url in urls:
        try:
            data = net.fetch_bytes_sync(
                url, timeout=_DOWNLOAD_TIMEOUT_S, max_bytes=512 * 1024 * 1024
            )
            if expected and hashlib.sha256(data).hexdigest() != expected:
                last_error = f"sha256 mismatch for binary '{name}' from {url}"
                continue
            atomic_write(target, data, root=dest_dir)
            if os.name != "nt":
                target.chmod(target.stat().st_mode | 0o111)
            return str(target), ""
        except Exception as exc:  # noqa: BLE001 - try the next mirror
            last_error = f"download failed for binary '{name}' from {url}: {exc}"
    return "", last_error or f"binary '{name}' download failed"


def step_command(step: dict[str, Any]) -> tuple[Any, str]:
    """Normalise a provisioning/auth step's ``command`` field."""
    command = step.get("command")
    if isinstance(command, list):
        parts = [str(part) for part in command if str(part).strip()]
        return (parts, "" if parts else "bootstrap step has an empty command list")
    if isinstance(command, str) and command.strip():
        return (command.strip(), "")
    return ("", "bootstrap step has no command")


def host_platform() -> str:
    """Return the coarse host platform name (``win32`` / ``darwin`` / ``linux``)."""
    if sys.platform.startswith("win"):
        return "win32"
    if sys.platform == "darwin":
        return "darwin"
    return "linux"


def step_platform_ok(step: dict[str, Any]) -> bool:
    """True when the step's optional ``platforms``/``platform`` filter matches this host."""
    raw = step.get("platforms", step.get("platform"))
    if raw in (None, "", []):
        return True
    if isinstance(raw, str):
        items = [raw]
    elif isinstance(raw, (list, tuple)):
        items = [str(item) for item in raw]
    else:
        return False
    host = host_platform()
    allowed = {host, sys.platform.lower()}
    return any(item.strip().lower() in allowed for item in items if item.strip())


def _refresh_process_path() -> None:
    """Merge the persisted Windows PATH into this process after an install."""
    if os.name != "nt":
        return
    try:
        import winreg
    except ImportError:
        return
    persisted: list[str] = []
    for hive, subkey in (
        (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
        (winreg.HKEY_CURRENT_USER, "Environment"),
    ):
        try:
            with winreg.OpenKey(hive, subkey) as key:
                value, _ = winreg.QueryValueEx(key, "Path")
                persisted.extend(str(value).split(os.pathsep))
        except OSError:
            continue
    current = os.environ.get("PATH", "").split(os.pathsep)
    merged: list[str] = []
    seen: set[str] = set()
    for entry in [*current, *persisted]:
        item = entry.strip().strip('"')
        if not item:
            continue
        lowered = item.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        merged.append(item)
    os.environ["PATH"] = os.pathsep.join(merged)


def _step_matches(step: dict[str, Any], missing: list[str]) -> bool:
    when = str(step.get("when", "") or "").strip()
    if when in ("", "always"):
        return True
    if when.startswith("bin_missing:"):
        return when.split(":", 1)[1].strip() in missing
    return False


def _run_step(step: dict[str, Any], env: dict[str, str], *, timeout: float) -> str:
    """Run one bootstrap command; return an error message or an empty string."""
    command, problem = step_command(step)
    if problem:
        return problem
    executable = command[0] if isinstance(command, list) else command.split()[0]
    resolved = shutil.which(executable)
    if resolved is None:
        return f"bootstrap command unavailable: '{executable}' not found on PATH"
    if isinstance(command, list) and os.name == "nt" and resolved.lower().endswith((".cmd", ".bat")):
        # Batch shims such as ``npm.cmd`` cannot be spawned directly by CreateProcess.
        command = ["cmd", "/c", *command]
    step_timeout = float(step.get("timeout") or timeout)
    try:
        completed = create_subprocess_run(
            command,
            timeout=step_timeout,
            shell=isinstance(command, str),
            capture_output=True,
            text=True,
            env={**os.environ, **env},
        )
    except TimeoutExpired:
        return f"bootstrap command timed out after {step_timeout:.0f}s: {command}"
    except OSError as exc:
        return f"bootstrap command failed to start: {exc}"
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()[-400:]
        return f"bootstrap command exited {completed.returncode}: {detail}"
    return ""


def installable_bins(manifest: Any) -> list[str]:
    """Return the ``requires_bins`` names this plugin can install by itself.

    A bin is self-installable when the manifest ships a downloadable artifact
    for it (``binaries``) or a bootstrap step that targets it
    (``bin_missing:<bin>`` or ``always``).  Presentation surfaces use this to
    tell an auto-installed CLI apart from one the user must install manually.
    """
    required = [
        str(item).strip()
        for item in (getattr(manifest, "requires_bins", None) or [])
        if str(item).strip()
    ]
    if not required:
        return []
    downloadable = {
        str(entry.get("name", "")).strip()
        for entry in (getattr(manifest, "binaries", None) or [])
        if isinstance(entry, dict)
    }
    targeted: set[str] = set()
    always = False
    for step in getattr(manifest, "bootstrap", None) or []:
        if not isinstance(step, dict):
            continue
        when = str(step.get("when", "") or "").strip()
        if when in ("", "always"):
            always = True
        elif when.startswith("bin_missing:"):
            targeted.add(when.split(":", 1)[1].strip())
    return [name for name in required if name in downloadable or name in targeted or always]


def ensure_plugin_requirements(manifest: Any, *, run_commands: bool | None = None) -> RequirementReport:
    """Provision the environment declared by *manifest*.

    This is the general plugin environment-initialisation pass: it resolves
    required executables and runs the declarative ``manifest.bootstrap``
    steps.  CLI installation is one case (``when: "bin_missing:<bin>"``);
    steps with ``when: "always"`` (or no ``when``) run even when the plugin
    declares no ``requires_bins``, so a package can prepare any environment
    it needs.  Detection order per executable: PATH, package ``bin/``, then
    the plugin's private data directory; missing executables are installed
    from ``manifest.binaries`` (sha256-verified download).  Only trusted tiers
    (``mandatory`` / ``system-default``) execute steps; untrusted
    ``tier="user"`` packages never do.
    """
    report = RequirementReport()
    name = str(getattr(manifest, "name", "") or "")
    pkg_dir = str(getattr(manifest, "pkg_dir", "") or "")
    tier = str(getattr(manifest, "tier", "user") or "user")
    requires = [str(item).strip() for item in (getattr(manifest, "requires_bins", None) or []) if str(item).strip()]
    steps = getattr(manifest, "bootstrap", None) or []
    if not requires and not steps:
        return report
    data_dir: Path | None = None
    try:
        from encre.plugins.state import plugin_data_dir

        data_dir = plugin_data_dir(name)
    except Exception:  # noqa: BLE001 - fall back to PATH-only detection
        data_dir = None
    env = {
        str(key): str(value)
        for key, value in (getattr(manifest, "env", None) or {}).items()
        if str(key).strip()
    }

    missing: list[str] = []
    for bin_name in requires:
        if find_bin(bin_name, pkg_dir=pkg_dir, data_dir=data_dir):
            report.resolved.append(bin_name)
        else:
            missing.append(bin_name)

    if missing and data_dir is not None:
        for bin_name in list(missing):
            entry = _binary_entry(manifest, bin_name)
            if entry is None:
                continue
            path, error = _download_binary(entry, bin_name, data_dir / "bin")
            if path:
                report.installed.append(bin_name)
                report.resolved.append(bin_name)
                missing.remove(bin_name)
            else:
                report.errors.append(error)

    allowed = tier in ("mandatory", "system-default") if run_commands is None else run_commands
    if allowed and steps:
        for step in steps:
            if (
                not isinstance(step, dict)
                or not step_platform_ok(step)
                or not _step_matches(step, missing)
            ):
                continue
            command, _ = step_command(step)
            error = _run_step(step, env, timeout=_DEFAULT_BOOTSTRAP_TIMEOUT_S)
            if error:
                report.errors.append(error)
                continue
            report.ran.append(command if isinstance(command, list) else [command])
            _refresh_process_path()
            for bin_name in list(missing):
                if find_bin(bin_name, pkg_dir=pkg_dir, data_dir=data_dir):
                    report.resolved.append(bin_name)
                    missing.remove(bin_name)

    report.missing = missing
    report.ok = not missing and not report.errors
    if not report.ok:
        logger.warning(
            "Plugin '%s' requirements unresolved: missing=%s errors=%s",
            name,
            missing,
            report.errors,
        )
    return report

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

__doc__ = """Automatic third-party dependency installation for plugin packages.

Every EA plugin package is self-contained: its third-party requirements are
declared inside the package itself, never by the host.  This module is the
single implementation that reads those declarations and installs the missing
dependencies when a package is installed or first activated.

Supported ecosystems:

* **Python** — ``[project].dependencies`` in ``pyproject.toml`` plus any
  ``requirements*.txt`` shipped in the package (skill scripts included).
  Host-owned distributions (``encre-harness`` / ``encre-agent`` / ``encre``)
  are provided by the running app and are skipped.
* **Node / TypeScript** — every ``package.json`` with runtime or development
  dependencies; installs with ``npm install --no-package-lock --no-audit
  --no-fund`` into that directory's ``node_modules``.
* **Rust** — every ``Cargo.toml`` declaring dependencies; fetches crates into
  Cargo's cache with ``cargo fetch`` (builds stay the package's own concern).

Installation is mandatory on the explicit plugin install path: a dependency
failure rejects the install instead of leaving a silently broken package.
"""


import importlib.metadata
import json
import os
import re
import shutil
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from encre.capabilities.fs import write_text
from encre.capabilities.process import TimeoutExpired, create_subprocess_run
from encre.logging_config import get_logger

logger = get_logger("encre.plugins.package_deps")

__all__ = [
    "DependencyReport",
    "PackageDependencies",
    "PackageDependencyError",
    "install_package_dependencies",
    "scan_package_dependencies",
]

#: Distributions supplied by the running Encre application itself.  A plugin
#: package may declare them for standalone pip installs, but at runtime the
#: host already provides them and PyPI must never be consulted for them.
HOST_DISTRIBUTIONS = frozenset({
    "encre",
    "encre-harness",
    "encre-agent",
    "ea-plugin-cli",
})

_SKIP_DIRS = frozenset({
    "__pycache__",
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "dist",
    "build",
    "target",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
})

_DEFAULT_TIMEOUT_S = 900.0


class PackageDependencyError(RuntimeError):
    """Raised when a plugin package's declared third-party deps fail to install."""


@dataclass
class PackageDependencies:
    """Declarations discovered inside one plugin package directory."""

    python: list[str] = field(default_factory=list)
    node_dirs: list[Path] = field(default_factory=list)
    rust_manifests: list[Path] = field(default_factory=list)

    def is_empty(self) -> bool:
        return not (self.python or self.node_dirs or self.rust_manifests)


@dataclass
class DependencyReport:
    """Outcome of one :func:`install_package_dependencies` pass."""

    ok: bool = True
    skipped: bool = False
    python: list[str] = field(default_factory=list)
    node: list[str] = field(default_factory=list)
    rust: list[str] = field(default_factory=list)
    fingerprint: str = ""


def _skip_parts(rel_parts: tuple[str, ...]) -> bool:
    return any(part in _SKIP_DIRS or part.endswith(".egg-info") for part in rel_parts)


def _requirement_name(spec: str) -> str:
    """Return the normalized distribution name of a requirement spec."""
    text = str(spec or "").strip()
    if not text or text.startswith(("-", "http://", "https://", "git+", "file:")):
        return ""
    match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)", text)
    if not match:
        return ""
    return match.group(1).lower().replace("_", "-")


def _is_host_requirement(spec: str) -> bool:
    name = _requirement_name(spec)
    return bool(name) and name in HOST_DISTRIBUTIONS


def _clean_requirement_lines(lines: list[str]) -> list[str]:
    out: list[str] = []
    for raw in lines:
        line = str(raw).split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        if _is_host_requirement(line):
            continue
        out.append(line)
    return out


def _pyproject_dependencies(pyproject: Path) -> list[str]:
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, ValueError, tomllib.TOMLDecodeError):
        return []
    project = data.get("project")
    if not isinstance(project, dict):
        return []
    deps = project.get("dependencies")
    if not isinstance(deps, list):
        return []
    return _clean_requirement_lines([str(item) for item in deps])


def _requirements_lines(requirements: Path) -> list[str]:
    try:
        text = requirements.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return _clean_requirement_lines(text.splitlines())


def _node_dependency_data(directory: Path) -> dict[str, Any]:
    try:
        data = json.loads((directory / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _node_has_dependencies(directory: Path) -> bool:
    data = _node_dependency_data(directory)
    return any(
        isinstance(data.get(key), dict) and bool(data[key])
        for key in ("dependencies", "devDependencies", "optionalDependencies")
    )


def _cargo_has_dependencies(data: dict[str, Any]) -> bool:
    for key in ("dependencies", "dev-dependencies", "build-dependencies"):
        value = data.get(key)
        if isinstance(value, dict) and value:
            return True
    workspace = data.get("workspace")
    if isinstance(workspace, dict):
        deps = workspace.get("dependencies")
        if isinstance(deps, dict) and deps:
            return True
    target = data.get("target")
    if isinstance(target, dict):
        for section in target.values():
            if isinstance(section, dict) and _cargo_has_dependencies(section):
                return True
    return False


def _cargo_has_dependencies_file(manifest: Path) -> bool:
    try:
        data = tomllib.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError, tomllib.TOMLDecodeError):
        return False
    return isinstance(data, dict) and _cargo_has_dependencies(data)


def scan_package_dependencies(pkg_dir: str | Path) -> PackageDependencies:
    """Discover third-party dependency declarations inside *pkg_dir*.

    The scan is declarative and filesystem-only; it never imports plugin code.
    Nested ``requirements*.txt`` / ``package.json`` / ``Cargo.toml`` files are
    included (skill scripts and sidecars may carry their own manifests) while
    generated/cache directories are skipped.
    """
    root = Path(pkg_dir)
    specs = PackageDependencies()
    if not root.is_dir():
        return specs

    python: list[str] = []
    seen_python: set[str] = set()

    def add_python(items: list[str]) -> None:
        for item in items:
            key = item.strip()
            if not key or key in seen_python:
                continue
            seen_python.add(key)
            python.append(key)

    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        add_python(_pyproject_dependencies(pyproject))
    try:
        requirements_files = sorted(root.rglob("requirements*.txt"))
    except OSError:
        requirements_files = []
    for requirements in requirements_files:
        rel = requirements.relative_to(root)
        if _skip_parts(rel.parts):
            continue
        add_python(_requirements_lines(requirements))
    specs.python = python

    for pattern, bucket in (("package.json", "node"), ("Cargo.toml", "rust")):
        try:
            files = sorted(root.rglob(pattern))
        except OSError:
            files = []
        for path in files:
            rel = path.relative_to(root)
            if _skip_parts(rel.parts):
                continue
            if bucket == "node":
                if _node_has_dependencies(path.parent):
                    specs.node_dirs.append(path.parent)
            elif _cargo_has_dependencies_file(path):
                specs.rust_manifests.append(path)
    return specs


def _python_spec_satisfied(spec: str) -> bool:
    """True when *spec* is already satisfied in the running Python environment."""
    name = _requirement_name(spec)
    if not name or name in HOST_DISTRIBUTIONS:
        return True
    try:
        dist = importlib.metadata.distribution(name)
    except importlib.metadata.PackageNotFoundError:
        return False
    except Exception:
        return False
    try:
        from packaging.requirements import Requirement

        requirement = Requirement(spec)
        if requirement.marker is not None and not requirement.marker.evaluate():
            return True
        if requirement.specifier and not requirement.specifier.contains(dist.version, prereleases=True):
            return False
    except Exception as exc:
        logger.debug("package_deps: requirement check failed for '%s': %s", spec, exc)
    return True


def _node_missing(directory: Path) -> bool:
    data = _node_dependency_data(directory)
    declared: dict[str, Any] = {}
    for key in ("dependencies", "optionalDependencies", "devDependencies"):
        value = data.get(key)
        if isinstance(value, dict):
            declared.update(value)
    if not declared:
        return False
    node_modules = directory / "node_modules"
    for name in declared:
        target = node_modules.joinpath(*str(name).split("/"))
        if not target.exists():
            return True
    return False


def _spec_fingerprint(root: Path, specs: PackageDependencies) -> str:
    def rel(path: Path) -> str:
        try:
            return path.relative_to(root).as_posix()
        except ValueError:
            return path.as_posix()

    payload = {
        "python": specs.python,
        "node": [rel(path) for path in specs.node_dirs],
        "rust": [rel(path) for path in specs.rust_manifests],
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def _marker_path(plugin_name: str) -> Path | None:
    try:
        from encre.plugins.state import plugin_data_dir

        return plugin_data_dir(plugin_name) / "package_dependencies.json"
    except Exception:
        return None


def _read_marker(plugin_name: str) -> dict[str, Any] | None:
    path = _marker_path(plugin_name)
    if path is None:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write_marker(plugin_name: str, fingerprint: str) -> None:
    path = _marker_path(plugin_name)
    if path is None:
        return
    try:
        write_text(
            path,
            json.dumps({"fingerprint": fingerprint}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        logger.debug("package_deps: marker write failed for '%s': %s", plugin_name, exc)


def _python_executable() -> str:
    if not getattr(sys, "frozen", False):
        return sys.executable
    for candidate in ("python", "python3"):
        found = shutil.which(candidate)
        if found:
            return found
    raise PackageDependencyError(
        "cannot install Python plugin dependencies: no Python interpreter with pip is available"
    )


def _resolve_tool(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    if os.name == "nt":
        for suffix in (".cmd", ".bat", ".exe"):
            found = shutil.which(f"{name}{suffix}") or shutil.which(f"{name}.exe")
            if found:
                return found
    raise PackageDependencyError(f"required package manager '{name}' was not found on PATH")


def _run_install(
    command: list[str],
    *,
    cwd: Path,
    timeout: float,
    what: str,
    env: dict[str, str] | None = None,
) -> None:
    head = command[0]
    if os.name == "nt" and head.lower().endswith((".cmd", ".bat")):
        # Batch shims cannot be spawned directly by CreateProcess on Windows.
        command = ["cmd", "/c", *command]
    try:
        completed = create_subprocess_run(
            command,
            cwd=str(cwd),
            check=False,
            timeout=timeout,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=({**os.environ, **env} if env is not None else None),
        )
    except TimeoutExpired as exc:
        raise PackageDependencyError(
            f"{what} timed out after {timeout:.0f}s in {cwd}"
        ) from exc
    except OSError as exc:
        raise PackageDependencyError(f"{what} failed to start in {cwd}: {exc}") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()[-800:]
        raise PackageDependencyError(
            f"{what} failed (exit {completed.returncode}) in {cwd}: {detail}"
        )


def _install_python(specs: list[str], *, cwd: Path, timeout: float) -> None:
    if not specs:
        return
    python = _python_executable()
    flags = [
        "--disable-pip-version-check",
        "--no-input",
        "--quiet",
    ]
    env: dict[str, str] | None = None
    # A system interpreter's site-packages is often read-only for the desktop
    # user (and user-site import is the standard per-user install location).
    # Virtualenvs must not receive --user; pip rejects it there.  Some launchers
    # disable user-site visibility via PYTHONNOUSERSITE; re-enable it only for
    # the pip child so --user remains valid without changing the host process.
    if getattr(sys, "frozen", False) or sys.prefix == sys.base_prefix:
        flags.append("--user")
        env = {"PYTHONNOUSERSITE": "0"}
        # If the host launcher disabled user-site visibility, make the freshly
        # installed directory importable in this process as well (normal
        # interpreters already include it in sys.path).
        try:
            import site as _site

            user_site = _site.getusersitepackages()
            if user_site and user_site not in sys.path:
                sys.path.append(user_site)
        except Exception as exc:
            logger.debug("package_deps: user-site lookup failed: %s", exc)
    command = [python, "-m", "pip", "install", *flags, *specs]
    _run_install(command, cwd=cwd, timeout=timeout, what="pip dependency installation", env=env)
    importlib.invalidate_caches()


def _install_node(directory: Path, *, timeout: float) -> None:
    npm = _resolve_tool("npm")
    _run_install(
        [npm, "install", "--no-package-lock", "--no-audit", "--no-fund"],
        cwd=directory,
        timeout=timeout,
        what="npm dependency installation",
    )


def _install_rust(manifest: Path, *, timeout: float) -> None:
    cargo = _resolve_tool("cargo")
    lockfile = manifest.parent / "Cargo.lock"
    had_lockfile = lockfile.exists()
    try:
        _run_install(
            [cargo, "fetch", "--manifest-path", str(manifest)],
            cwd=manifest.parent,
            timeout=timeout,
            what="cargo dependency fetch",
        )
    finally:
        if not had_lockfile and lockfile.exists():
            try:
                lockfile.unlink()
            except OSError:
                logger.debug("package_deps: could not remove generated Cargo.lock at %s", lockfile)


def install_package_dependencies(
    pkg_dir: str | Path,
    plugin_name: str = "",
    *,
    timeout: float = _DEFAULT_TIMEOUT_S,
    force: bool = False,
) -> DependencyReport:
    """Install every third-party dependency a plugin package declares.

    Python requirements install into the running interpreter with pip; Node /
    TypeScript packages install into their own ``node_modules`` with npm; Rust
    packages fetch crates with cargo.  Already-satisfied dependencies are left
    alone and a per-plugin marker short-circuits repeated checks.

    Args:
        pkg_dir: The installed plugin package directory.
        plugin_name: Manifest name (defaults to the directory name).
        timeout: Per-package-manager timeout in seconds.
        force: Ignore the success marker and re-check dependencies.

    Returns:
        A :class:`DependencyReport` describing what was installed.

    Raises:
        PackageDependencyError: Missing package manager or non-zero install
            exit.  Callers on the explicit install path reject the install.
    """
    root = Path(pkg_dir)
    specs = scan_package_dependencies(root)
    if specs.is_empty():
        return DependencyReport(fingerprint="")
    name = plugin_name or root.name
    fingerprint = _spec_fingerprint(root, specs)
    if not force:
        marker = _read_marker(name)
        if isinstance(marker, dict) and marker.get("fingerprint") == fingerprint:
            return DependencyReport(skipped=True, fingerprint=fingerprint)

    report = DependencyReport(fingerprint=fingerprint)
    python_missing = [spec for spec in specs.python if force or not _python_spec_satisfied(spec)]
    if python_missing:
        _install_python(python_missing, cwd=root, timeout=timeout)
        report.python = python_missing
    for directory in specs.node_dirs:
        if force or _node_missing(directory):
            _install_node(directory, timeout=timeout)
            report.node.append(str(directory))
    for manifest in specs.rust_manifests:
        _install_rust(manifest, timeout=timeout)
        report.rust.append(str(manifest))

    _write_marker(name, fingerprint)
    if report.python or report.node or report.rust:
        logger.info(
            "Plugin '%s' dependencies installed: python=%s node=%s rust=%s",
            name,
            report.python,
            report.node,
            report.rust,
        )
    return report

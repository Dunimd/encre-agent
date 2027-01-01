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

__doc__ = """Automatic discovery of bundled EA extension packages.

Every EA package is a self-contained pip project whose root directory is
placed under ``ea_tools/``.  Discovery is fully directory-driven: dropping a
new package folder (e.g. ``ea-tool-foo/`` or ``ea-skill-bar/``) is enough to
register it — no hardcoded module lists anywhere.

All packages install into exactly ONE directory: ``<data_root>/plugins``
(relocatable by the host store root; the
application installer's deployment target).  Discovery scans only that
directory — there are no dev-tree or frozen-bundle fallbacks.  The only
tools living outside it are the mandatory system tools hardcoded in the
harness itself.  Packages are loaded explicitly from their verified directory via
:mod:`encre.plugins._ea_loader` without mutating ``sys.path`` (no pip install
step required).

Deployment of the application's shipped packages is driven by the host
product: it registers a locator through :func:`set_bundled_source_provider`
(a frozen app points at its PyInstaller data, a dev checkout at
``<repo>/core/ea_tools``).  The harness itself hardcodes no product path — it
only copies what the host names into the install directory
(:func:`_ensure_deployed`), idempotently (fingerprint stamp), and scans it.

Each package's ``pyproject.toml`` is the single source of truth for metadata
(``name``, ``version``, ``authors``, ``description``) and carries an optional
``[tool.ea]`` table for EA-specific fields — most importantly ``tier``:

* ``mandatory``      — hardcoded core tools, cannot be uninstalled
* ``system-default`` — ships with the app, can be uninstalled/rebuilt
* ``user`` (default) — third-party, installed externally via pip

``[tool.ea] tier`` is only honoured for package directories verified against
the host product's shipped source tree (by exact byte digest, redeployed from
source on host drift) or the HMAC-authenticated host trust ledger under
``<data>/plugin_trust`` when no source provider is registered; every other
directory is treated as ``user`` (third-party, never host-trusted).  Plaintext
files inside ``<data>/plugins`` such as ``.bundled.names`` are never trusted.
"""


import hashlib
import os
import shutil
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from encre.capabilities.fs import copy_tree, remove_tree
from encre.logging_config import get_logger
from encre.plugins import _trust_store
from encre.plugins.types import PLUGIN_PACKAGE_PREFIXES
from encre.storage.io import read_text, write_text

logger = get_logger("encre.plugins.ea_scan")

#: Value of ``[tool.ea] tier`` for each supported plugin tier.
TIER_MANDATORY = "mandatory"
TIER_SYSTEM_DEFAULT = "system-default"
TIER_USER = "user"

#: Directory name that groups all bundled EA packages.
_EA_TOOLS_DIRNAME = "ea_tools"

#: Accepted names for the entry-point group that maps a package to its plugin.
_ENTRY_POINT_GROUP = "ea.plugins"

#: Product-generated packages retired because the capability is implemented
#: in-process (the legacy ``ea-plugin-mcp-exa`` wrapper around built-in web
#: search, which talks to Exa inside :mod:`encre.search.manager`).  Stale copies
#: must never be scanned/registered as a user plugin again.
_RETIRED_INTERNAL_PACKAGE_NAMES = frozenset({"ea-plugin-mcp-exa"})

#: Version tag mixed into the deployment fingerprint.  Bumping it invalidates
#: every existing ``.bundled.stamp`` and forces one redeploy, which is how a
#: change to the deployment contract (e.g. re-baselining integrity on deploy)
#: reaches installs whose shipped tree itself did not change.
_BUNDLED_STAMP_SCHEMA = "v3:"

#: Host-supplied locator for the packages the application ships.  The harness
#: deliberately knows no product directory: only the product can say where its
#: bundled plugin tree lives (dev checkout, frozen bundle, packaged installer).
_BUNDLED_SOURCE_PROVIDER: Callable[[], Path | None] | None = None


def set_bundled_source_provider(provider: Callable[[], Path | None] | None) -> None:
    """Register the host's bundled-plugin locator (product layer).

    Passing ``None`` clears the hook, leaving the harness with no bundled
    packages to deploy -- plugin discovery then only sees the built-in
    plugins, entry points and the user/project directories.
    """
    global _BUNDLED_SOURCE_PROVIDER
    _BUNDLED_SOURCE_PROVIDER = provider


@dataclass(frozen=True)
class EaPackageInfo:
    """Metadata + resolution info for one discovered EA package."""

    name: str
    version: str
    description: str
    author: str
    tier: str
    module_name: str
    factory_target: str
    pkg_dir: Path
    skills_dir: Path | None
    #: Verbatim ``[tool.ea]`` table from pyproject.toml.  Carries the
    #: ``tier`` plus optional ``transport`` / ``endpoint`` /
    #: ``resource_limits`` / ``permissions`` / ``activation_events`` that the
    #: registry mirrors onto the manifest at discovery time.
    tool_ea: dict[str, Any] = field(default_factory=dict)
    #: Raw ``[tool.ea] tier`` before ledger-based normalisation (informational).
    declared_tier: str = ""
    #: Co-creators (second author onwards) from ``project.authors[1:]`` or
    #: ``[tool.ea] co_authors``.
    co_authors: list[str] = field(default_factory=list)


def packaged_skills(pkg: EaPackageInfo) -> list[str]:
    """Skill names a package actually ships, read off its own files.

    ``[tool.ea] provides_skills`` is optional and the official packages leave
    it out, yet each one carries ``<module>/skills/<name>/SKILL.md`` on disk.
    The directory is the evidence, so the registry can state what the plugin
    provides — and the market can show it — without anybody declaring it twice
    or guessing.  Empty when the package has no skills directory.
    """
    if pkg.skills_dir is None:
        return []
    try:
        found = [c.name for c in pkg.skills_dir.iterdir() if c.is_dir() and (c / "SKILL.md").is_file()]
        # Flat skill documents (``skills/<name>.md``) are first-class skills
        # too — the tool packages ship their use-instructions that way, and a
        # package can carry several.  Leaving them out made a multi-skill
        # package look like it had one skill.
        found += [f.stem for f in pkg.skills_dir.iterdir() if f.is_file() and f.suffix.lower() == ".md" and f.name != "MEMORY.md"]
    except OSError:
        return []
    return sorted(set(found))


def packaged_skill_entries(pkg: EaPackageInfo) -> list[dict[str, str]]:
    """Return ``{name, path}`` entries for every skill document *pkg* ships.

    ``path`` is relative to the package root so the plugin manifest can load
    the skill through its own package directory (plugin-owned, activation
    gated) instead of the removed global EA-package skill scan.
    """
    if pkg.skills_dir is None:
        return []
    entries: list[dict[str, str]] = []
    try:
        for child in sorted(pkg.skills_dir.iterdir(), key=lambda p: p.name):
            if child.is_dir():
                skill_md = child / "SKILL.md"
                if skill_md.is_file():
                    entries.append(
                        {
                            "name": child.name,
                            "path": skill_md.relative_to(pkg.pkg_dir).as_posix(),
                        }
                    )
            elif child.is_file() and child.suffix.lower() == ".md" and child.name != "MEMORY.md":
                entries.append(
                    {
                        "name": child.stem,
                        "path": child.relative_to(pkg.pkg_dir).as_posix(),
                    }
                )
    except OSError:
        return []
    return entries


def packaged_rules(pkg: EaPackageInfo) -> list[dict[str, str]]:
    """Return ``{name, path}`` entries for rule documents shipped in ``rules/``.

    Rule packages carry top-level ``<module>/rules/*.md`` files.  Each file
    becomes a rule contributed by this plugin (never a global file scan).
    """
    rules_dir = pkg.pkg_dir / pkg.module_name / "rules"
    if not rules_dir.is_dir():
        return []
    entries: list[dict[str, str]] = []
    try:
        for child in sorted(rules_dir.iterdir(), key=lambda p: p.name):
            if child.is_file() and child.suffix.lower() == ".md":
                entries.append(
                    {
                        "name": child.stem,
                        "path": child.relative_to(pkg.pkg_dir).as_posix(),
                    }
                )
    except OSError:
        return []
    return entries


def _plugin_install_root() -> Path | None:
    """Return the physical plugin install directory exposed by the host store.

    ``<data_root>/plugins`` is the single deployment target, but the harness
    never decides where ``<data_root>`` lives: the active store's host-local
    bridge resolves the logical ``plugins`` namespace.  Non-local stores have
    no physical plugin tree and return ``None``.
    """
    from encre.storage.io import local_path
    from encre.storage.keys import storage_key

    return local_path(storage_key("plugins"))


def _bundled_source() -> Path | None:
    """Ask the host product where its shipped plugin packages live.

    The harness owns deployment *mechanics* (copy, prune, ledger) but not the
    product's layout: a dev checkout, a PyInstaller bundle and an installer
    each place ``ea_tools/`` differently.  The product registers a locator via
    :func:`set_bundled_source_provider`; without one this returns ``None`` and
    discovery falls back to the install directory plus entry points.
    """
    provider = _BUNDLED_SOURCE_PROVIDER
    if provider is None:
        return None
    try:
        source = provider()
    except Exception:  # pragma: no cover - defensive
        logger.debug("Bundled plugin source lookup failed", exc_info=True)
        return None
    if source is None:
        return None
    path = Path(source)
    return path if path.is_dir() else None


def _walk_files(root: Path) -> list[tuple[str, int, int]]:
    """List ``(relpath, mtime_ns, size)`` for the package tree, cheaply.

    ``Path.rglob`` + ``is_file()`` cost ~10x more than one ``scandir`` sweep
    on Windows (pathlib globs re-check every match); this runs before every
    discovery, so the walk itself must not dominate startup.
    """
    found: list[tuple[str, int, int]] = []
    base = str(root)
    stack = [base]
    while stack:
        directory = stack.pop()
        try:
            iterator = os.scandir(directory)
        except OSError:
            continue
        with iterator:
            for entry in iterator:
                try:
                    if entry.is_dir(follow_symlinks=False):
                        if entry.name in ("__pycache__", "dist", "node_modules") or entry.name.endswith(".egg-info"):
                            continue
                        stack.append(entry.path)
                        continue
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                rel = os.path.relpath(entry.path, base).replace(os.sep, "/")
                found.append((rel, st.st_mtime_ns, st.st_size))
    found.sort()
    return found


def _source_fingerprint(source: Path) -> str:
    """Fingerprint the bundled package tree (names + file mtimes/sizes).

    Frozen bundles take a cheap top-level path: the bundle is immutable for
    the process lifetime and an application update recreates the directory
    tree, so the root's own timestamps plus the package-name list detect
    every realistic change without stat-ing every file.  Dev checkouts keep
    the deep scan: in-place file edits do not change directory mtimes and
    dev redeployment must see them.
    """
    if getattr(sys, "frozen", False):
        try:
            st = source.stat()
            names = ",".join(sorted(p.name for p in source.iterdir()))
            return hashlib.sha1(f"frozen:{st.st_mtime_ns}:{st.st_ctime_ns}:{names}".encode()).hexdigest()
        except OSError as exc:
            logger.debug("Frozen plugin scan skipped, falling back to deep scan: %s", exc)
    digest = hashlib.sha1()
    for rel, mtime_ns, size in _walk_files(source):
        digest.update(f"{rel}\0{mtime_ns}\0{size}\n".encode())
    return digest.hexdigest()


#: Per-process guard: the deployment check (fingerprint of the bundled
#: tree) runs once per process.  Discovery calls :func:`ea_tools_root`
#: (and therefore this) several times per startup; the bundled source is
#: immutable while the process is alive — a frozen bundle never changes,
#: and dev-tree edits are only picked up on the next start — so every
#: re-check re-paid the full stat cost for nothing.
_DEPLOY_CHECKED = False


def _safe_pkg_name(name: str) -> bool:
    """Single non-hidden path segment (never ``.``/``..`` or path separators)."""
    return bool(
        isinstance(name, str) and name and name not in (".", "..") and not name.startswith(".") and "/" not in name and "\\" not in name
    )


def _deploy_one_package(pkg: Path, target: Path) -> bool:
    """Mirror shipped package *pkg* into *target* (replace, never merge)."""
    try:
        if target.is_symlink() or (getattr(target, "is_junction", None) and target.is_junction()):
            target.unlink()
        elif target.is_dir():
            remove_tree(target)
        copy_tree(
            pkg,
            target,
            ignore=shutil.ignore_patterns("__pycache__", "*.egg-info", "node_modules"),
        )
        return True
    except Exception as exc:
        logger.debug("Could not deploy %s to %s: %s", pkg.name, target, exc)
        return False


def _ensure_deployed(root: Path) -> None:
    """Materialize bundled plugin packages into the install directory.

    Deployment runs only outside plugin guard scopes and never trusts
    plaintext files inside ``<data>/plugins``.  Pruning is driven exclusively
    by the previous HMAC-verified trust ledger (``_trust_store``), and the
    stamp short-circuit applies only when the HMAC ledger matches ``shipped``
    and every deployed package still matches its shipped byte digest.
    """
    global _DEPLOY_CHECKED
    if _DEPLOY_CHECKED or _trust_store.guard_scope_active():
        return
    source = _bundled_source()
    if source is None:
        return
    try:
        root.mkdir(parents=True, exist_ok=True)
        stamp = root / ".bundled.stamp"
        legacy_ledger = root / ".bundled.names"
        fingerprint = _BUNDLED_STAMP_SCHEMA + _source_fingerprint(source)
        shipped = {p.name for p in source.iterdir() if p.is_dir() and not p.is_symlink() and _safe_pkg_name(p.name)}
        trust = _trust_store.load_trust()
        if legacy_ledger.exists():
            legacy_ledger.unlink()
        # Fast stamp path never trusts mutable metadata for *code* trust:
        # per-package byte digests are re-verified by is_trusted_ea_package
        # before any module import, so tampered bytes are still caught and
        # re-mirrored from source there even when the stamp matches.
        if read_text(stamp, default="") == fingerprint and set(trust["names"]) == shipped:
            _DEPLOY_CHECKED = True
            return
        previous = set(trust["names"])
        deployed: list[str] = []
        digests: dict[str, str] = {}
        for pkg in sorted(source.iterdir(), key=lambda p: p.name):
            if pkg.name not in shipped:
                continue
            target = root / pkg.name
            if _deploy_one_package(pkg, target):
                deployed.append(pkg.name)
                digests[pkg.name] = _trust_store.verified_package_digest(target)
        retired = sorted(name for name in previous if name not in shipped and _safe_pkg_name(name))
        for name in retired:
            stale = root / name
            if stale.is_dir() and not stale.is_symlink():
                remove_tree(stale, ignore_errors=True)
        from encre.plugins.integrity import forget_integrity_many

        forget_integrity_many([*deployed, *retired])
        if not _trust_store.save_trust(deployed, digests):
            logger.warning("Bundled deployment could not persist HMAC trust ledger")
            return
        write_text(stamp, fingerprint)
        _DEPLOY_CHECKED = True
        if retired:
            logger.info(
                "Undeployed %d bundled package(s) no longer shipped: %s",
                len(retired),
                ", ".join(retired[:8]) + (" ..." if len(retired) > 8 else ""),
            )
        else:
            logger.info("Deployed bundled plugin packages to %s", root)
    except Exception as exc:
        logger.debug("Bundled plugin deployment skipped: %s", exc)


def ea_tools_root() -> Path | None:
    """Return the directory containing installed plugin packages.

    The host store owns the physical location; a non-local store returns
    ``None`` (no filesystem plugin tree to scan).  On the way there, packages
    the host registered via :func:`set_bundled_source_provider` are deployed
    into it if needed.  The path is returned even when it does not exist yet;
    the scanner treats a missing directory as "nothing installed".
    """
    root = _plugin_install_root()
    if root is None:
        return None
    _ensure_deployed(root)
    return root


def bundled_deployed_names() -> set[str]:
    """Names of the packages shipped by the current build (never plaintext-ledger derived).

    With a registered host source provider this is the live directory listing
    of the host's own shipped source tree (nothing inside ``<data>/plugins``
    can add a name to it).  Without a source provider (harness-only embedding)
    it returns the names from the HMAC-authenticated ``_trust_store`` ledger,
    which plugins cannot forge or write.
    """
    ea_tools_root()
    source = _bundled_source()
    if source is not None:
        try:
            return {p.name for p in source.iterdir() if p.is_dir() and not p.is_symlink() and _safe_pkg_name(p.name)}
        except OSError as exc:
            logger.debug("Bundled source listing failed: %s", exc)
            return set()
    return set(_trust_store.load_trust()["names"])


def _parse_pyproject(path: Path) -> dict[str, Any]:
    """Parse a ``pyproject.toml`` into a plain dict, or return {} on failure.

    Delegates to :mod:`encre.plugins.manifest_cache` for disk-cached
    parsing — the first startup pays the TOML parse cost, subsequent
    startups hit the mtime-validated cache and skip I/O entirely.
    """
    from encre.plugins.manifest_cache import parse_pyproject_cached

    data = parse_pyproject_cached(path)
    if not data:
        logger.debug("Empty/failed pyproject.toml at %s", path)
    return data


def _extract_tool_ea(data: dict[str, Any]) -> dict[str, Any]:
    """Return the verbatim ``[tool.ea]`` table (empty dict when absent)."""
    tool_ea = data.get("tool", {}).get("ea", {})
    return tool_ea if isinstance(tool_ea, dict) else {}


def _extract_tier(data: dict[str, Any]) -> str:
    """Read the self-declared ``[tool.ea] tier`` (defaults to system-default; not a trust decision)."""
    tool_ea = _extract_tool_ea(data)
    if tool_ea.get("tier") in (TIER_MANDATORY, TIER_SYSTEM_DEFAULT, TIER_USER):
        return tool_ea["tier"]
    return TIER_SYSTEM_DEFAULT


def _derive_module_name(pkg_dir: Path, data: dict[str, Any]) -> str | None:
    """Derive the top-level importable package name for a package.

    Prefers the ``ea.plugins`` entry-point value (``module:factory``) — using
    only its first dotted component so ``ea_tool_foo.plugin:create_plugin``
    yields the top-level package ``ea_tool_foo`` — falling back to the
    standard ``ea-tool-foo -> ea_tool_foo`` name transform.
    """
    eps = data.get("project", {}).get("entry-points", {}).get(_ENTRY_POINT_GROUP)
    if isinstance(eps, dict) and eps:
        for target in eps.values():
            if isinstance(target, str) and ":" in target:
                top = target.split(":", 1)[0].split(".", 1)[0]
                if top.startswith("ea_"):
                    return top
    # Fallback: ea-tool-file-read -> ea_tool_file_read
    name = data.get("project", {}).get("name", pkg_dir.name)
    if isinstance(name, str):
        module = name.replace("-", "_")
        # Reject non-package names (e.g. bare "ea_tools")
        if module.startswith("ea_") and module != _EA_TOOLS_DIRNAME:
            return module
    return None


def _module_entry_present(module_name: str, pkg_dir: Path) -> bool:
    """Pure filesystem existence check for *module_name* inside *pkg_dir*.

    Never touches ``sys.path`` or ``sys.modules``: plugin directories are
    loaded exclusively by ``_ea_loader.load_module_explicit`` from their
    verified directory so sibling folders cannot shadow imports.
    """
    top = str(module_name or "").split(".", 1)[0]
    if not top.isidentifier():
        return False
    return (pkg_dir / top / "__init__.py").is_file() or (pkg_dir / f"{top}.py").is_file()


def is_trusted_ea_package(pkg_dir: Path, tier: str, *, bundled: set[str] | None = None) -> bool:
    """True only when *pkg_dir* is a host-verified bundled package of *tier*.

    Requires all of:
    1. *tier* is ``mandatory`` or ``system-default`` and the directory name is
       shipped (live host source listing when a source provider is registered,
       HMAC-verified ``_trust_store`` names otherwise);
    2. the directory is a real non-symlink/junction directory directly inside
       ``ea_tools_root()`` (no link redirection);
    3. its current byte digest matches the host shipped source package (host
       drift is re-mirrored from source outside guard scopes; inside guard
       scopes a mismatch fails closed) or the HMAC-ledger digest when no
       source provider is registered.
    """
    path = Path(pkg_dir)
    if tier not in (TIER_MANDATORY, TIER_SYSTEM_DEFAULT) or not _safe_pkg_name(path.name):
        return False
    try:
        root = ea_tools_root()
        if root is None:
            return False
        root_resolved = root.resolve()
        resolved = path.resolve()
        if path.is_symlink() or resolved != root_resolved / path.name or resolved.parent != root_resolved:
            return False
        is_junction = getattr(path, "is_junction", None)
        if callable(is_junction) and is_junction():
            return False
    except OSError as exc:
        logger.debug("EA package path resolution failed for %s: %s", path, exc)
        return False
    names = bundled if bundled is not None else bundled_deployed_names()
    if path.name not in names:
        return False
    pkg_digest = _trust_store.verified_package_digest(path)
    if not pkg_digest:
        return False
    source = _bundled_source()
    if source is not None:
        src_pkg = source / path.name
        try:
            if not src_pkg.is_dir() or src_pkg.is_symlink() or src_pkg.resolve().parent != source.resolve():
                return False
        except OSError as exc:
            logger.debug("Bundled source package check failed for %s: %s", src_pkg, exc)
            return False
        src_digest = _trust_store.verified_package_digest(src_pkg)
        if not src_digest:
            return False
        if pkg_digest != src_digest:
            if _trust_store.guard_scope_active():
                return False
            if not _deploy_one_package(src_pkg, path):
                return False
            try:
                if path.is_symlink() or path.resolve().parent != root_resolved:
                    return False
            except OSError as exc:
                logger.debug("Redeployed path check failed for %s: %s", path, exc)
                return False
            pkg_digest = _trust_store.verified_package_digest(path)
            if not pkg_digest or pkg_digest != src_digest:
                logger.warning("Redeployed package %s still differs from shipped source", path.name)
                return False
        return True
    expected = str(_trust_store.load_trust()["digests"].get(path.name, "") or "")
    return bool(expected) and pkg_digest == expected


def scan_ea_package(pkg_dir: Path, *, bundled: set[str] | None = None) -> EaPackageInfo | None:
    """Scan one EA package directory and return its metadata, or ``None``.

    Shared by :func:`iter_ea_packages` (full install-root scan) and the
    single-package discovery used by install/hot-reload paths, so both apply
    the exact same validation, trust and tier rules.
    """
    from encre.builtin_plugins import is_builtin_plugin_name

    # Prefix decides the plugin kind: ea-skill-* (pure skills),
    # ea-connector-* (IM/MCP/sub-agent connectors), ea-tool-* (agent
    # tools) and ea-plugin-* (core plugins, including central-repository
    # wheels unpacked by the market installer).
    if not pkg_dir.is_dir() or not pkg_dir.name.startswith(PLUGIN_PACKAGE_PREFIXES):
        return None
    # Harness-shipped built-ins (file read/write/edit, terminal, search,
    # manage, memory) register in-process and are never part of the EA
    # package scan; a stale/leftover directory with the same name under the
    # data root must not be treated as a user package.
    if is_builtin_plugin_name(pkg_dir.name):
        logger.debug("Skipping built-in plugin directory %s (not an EA package)", pkg_dir)
        return None
    if pkg_dir.name.lower() in _RETIRED_INTERNAL_PACKAGE_NAMES:
        logger.debug("Skipping retired internal capability package %s", pkg_dir.name)
        return None
    pyproject = pkg_dir / "pyproject.toml"
    if not pyproject.is_file():
        logger.debug("Skipping EA package directory %s: no pyproject.toml", pkg_dir.name)
        return None
    data = _parse_pyproject(pyproject)
    if not data:
        logger.debug("Skipping EA package directory %s: unreadable pyproject.toml", pkg_dir.name)
        return None
    module_name = _derive_module_name(pkg_dir, data)
    if module_name is None:
        logger.warning('Could not resolve module name for EA package %s', pkg_dir.name)
        return None
    if not _module_entry_present(module_name, pkg_dir):
        logger.debug("EA package module %s not present in %s", module_name, pkg_dir)
        return None

    project = data.get("project", {}) if isinstance(data, dict) else {}
    name = project.get("name", pkg_dir.name) if isinstance(project, dict) else pkg_dir.name
    if is_builtin_plugin_name(str(name)):
        logger.debug("Skipping built-in plugin package %s (not an EA package)", name)
        return None
    if str(name).lower() in _RETIRED_INTERNAL_PACKAGE_NAMES:
        logger.debug("Skipping retired internal capability package %s", name)
        return None
    version = project.get("version", "0.0.0") if isinstance(project, dict) else "0.0.0"
    description = project.get("description", "") if isinstance(project, dict) else ""
    authors = project.get("authors") if isinstance(project, dict) else []
    author = ""
    co_authors: list[str] = []
    if isinstance(authors, list) and authors:
        first = authors[0]
        if isinstance(first, dict):
            author = first.get("name", "") or (first.get("email") or "")
        for extra in authors[1:]:
            extra_name = ""
            if isinstance(extra, dict):
                extra_name = str(extra.get("name") or extra.get("email") or "").strip()
            elif isinstance(extra, str):
                extra_name = extra.strip()
            if extra_name:
                co_authors.append(extra_name)
    tool_ea = _extract_tool_ea(data)
    declared_co_authors = tool_ea.get("co_authors")
    if isinstance(declared_co_authors, list):
        co_authors = [str(item).strip() for item in declared_co_authors if str(item).strip()]

    eps = project.get("entry-points", {}).get(_ENTRY_POINT_GROUP) if isinstance(project, dict) else None
    factory_target = ""
    if isinstance(eps, dict) and eps:
        factory_target = next(iter(eps.values()), "")
    if not isinstance(factory_target, str):
        factory_target = ""
    if factory_target and ":" not in factory_target:
        factory_target = f"{module_name}:create_plugin" if factory_target else ""
    if bundled is None:
        bundled = bundled_deployed_names()
    declared_tier = _extract_tier(data)
    trusted = is_trusted_ea_package(pkg_dir, declared_tier, bundled=bundled)
    tier = declared_tier if trusted else TIER_USER
    if declared_tier != tier:
        logger.warning(
            "EA package '%s' declares tier '%s' but failed bundled trust/integrity; treating as '%s'",
            pkg_dir.name,
            declared_tier,
            tier,
        )
    skills_dir = pkg_dir / module_name / "skills"
    return EaPackageInfo(
        name=str(name),
        version=str(version),
        description=str(description),
        author=author,
        tier=tier,
        module_name=module_name,
        factory_target=factory_target or f"{module_name}:create_plugin",
        pkg_dir=pkg_dir,
        skills_dir=skills_dir if skills_dir.is_dir() else None,
        tool_ea=tool_ea,
        declared_tier=declared_tier,
        co_authors=co_authors,
    )


def iter_ea_packages() -> Iterator[EaPackageInfo]:
    """Yield one :class:`EaPackageInfo` per installed EA package directory.

    Scans ``<data_root>/plugins`` for ``ea-tool-*`` / ``ea-skill-*`` style
    directories, reads each package's ``pyproject.toml``, and resolves its
    plugin factory.  Only directories passing :func:`is_trusted_ea_package`
    keep their declared ``[tool.ea] tier``; every other directory is
    normalised to ``tier="user"`` regardless of pyproject claims or plaintext
    ledger files.  Package directories are never appended to ``sys.path``.
    Packages whose metadata is unreadable or whose module name is invalid are
    skipped with a warning — they never break the rest of discovery.
    """
    root = ea_tools_root()
    if root is None or not root.is_dir():
        return
    bundled = bundled_deployed_names()
    for pkg_dir in sorted(root.iterdir()):
        pkg = scan_ea_package(pkg_dir, bundled=bundled)
        if pkg is not None:
            yield pkg

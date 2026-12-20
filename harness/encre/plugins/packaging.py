#!/usr/bin/env python3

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

"""Unified install pipeline: convert anything into a standard EA plugin package.

MCP servers, skills and sub-agents -- whatever their origin (the model's
``manage`` tool, the desktop settings UI, a dropped SKILL.md / zip) -- are
never installed directly.  They are converted into a standard EA Python
plugin package (a directory holding ``pyproject.toml``, an importable
``ea_*`` module with a ``create_plugin()`` factory and the static payload),
and that package then goes through the one install path every plugin uses:

    convert -> write package -> discover -> ledger -> confirm_activation

``confirm_activation`` is where the registry applies its gates (manifest
validation, dependency contract, integrity re-check, transport policy for
the ``user`` tier).

Standard packages are Python packages, not ZIP archives: an uploaded archive
is accepted directly when it already is a Python package (a wheel or an EA
source package carrying ``pyproject.toml`` and an ``ea.plugins`` entry point),
while plain skill zips (``SKILL.md``) and legacy manifest-only archives are
converted into generated standard packages before installation.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import pprint
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from encre.contracts.version import HARNESS_VERSION
from encre.logging_config import get_logger
from encre.plugins.manifest import MANIFEST_FILENAME, is_valid_plugin_name

logger = get_logger("encre.plugins.packaging")

#: Contribution kinds a generated package may carry, mapped to the
#: ``contributes`` key the legacy manifest loader used.
KIND_CONTRIBUTES_KEY: dict[str, str] = {
    "skill": "skills",
    "rule": "rules",
    "mcp": "mcp_servers",
    "agent": "agents",
}

#: Manifest field that carries each contribution kind's entries.
KIND_PROVIDES_FIELD: dict[str, str] = {
    "skill": "provides_skills",
    "rule": "provides_rules",
    "mcp": "provides_mcp",
    "agent": "provides_agent",
}

#: Lucide icon name used by generated packages per kind.
_KIND_ICONS: dict[str, str] = {
    "skill": "sparkles",
    "rule": "list-checks",
    "mcp": "plug",
    "agent": "bot",
}

_SAFE_RE = re.compile(r"[^\w.-]+", re.UNICODE)

#: Signed-package sidecar; a source tree being copied never carries it over.
_SIG_FILENAME = "encre-plugin.sig"

#: Size guards for uploaded plugin archives.
_MAX_ZIP_BYTES = 32 * 1024 * 1024
_MAX_UNPACKED_BYTES = 128 * 1024 * 1024

#: Directory and project prefixes the ``ea_scan`` scanner recognizes.
_EA_PKG_PREFIXES = ("ea-tool-", "ea-skill-", "ea-rule-", "ea-plugin-", "ea-connector-")


def package_name(kind: str, name: str) -> str:
    """Return the canonical plugin identity for a converted contribution.

    One naming rule for every install surface: ``ea-plugin-<kind>-<safe name>``
    so the generated package is picked up by the EA scanner and loaded like
    any other plugin.  The name is lowercased; everything outside ``\\w``,
    ``.`` and ``-`` collapses to ``-`` (``\\w`` is Unicode-aware, so CJK names
    survive intact).  The result falls back to ``item`` when nothing usable
    remains.  Raises ``ValueError`` when *kind* is unknown or the result is
    not a valid plugin name.
    """
    if kind not in KIND_CONTRIBUTES_KEY:
        raise ValueError(f"unsupported package kind '{kind}'")
    safe = _SAFE_RE.sub("-", str(name).strip()).lower().strip(".-")[:64].strip(".-")
    if not safe:
        safe = "item"
    ident = f"ea-plugin-{kind}-{safe}"
    if not is_valid_plugin_name(ident):
        raise ValueError(f"invalid plugin name '{ident}'")
    return ident


@dataclass
class PackageSpec:
    """A contribution converted into a standard EA Python plugin package."""

    kind: str
    name: str
    description: str = ""
    entries: list[dict[str, Any]] = field(default_factory=list)
    #: Static payload files written inside the package module directory
    #: (relative path -> text).
    files: dict[str, str] = field(default_factory=dict)
    #: Directory tree copied into the package before ``files`` are written.
    source_dir: Path | None = None
    #: Fixed plugin identity; empty means derive it from ``kind`` and ``name``.
    ident: str = ""
    display_name: str = ""
    author: str = "user"
    source: str = "user"
    #: Extra ``provides_*`` manifest fields (legacy multi-contribution packages).
    provides: dict[str, Any] = field(default_factory=dict)
    #: Copy the static payload straight into the package module directory
    #: instead of the per-skill ``skills/<name>/`` subdirectory.
    root_payload: bool = False

    def __post_init__(self) -> None:
        if self.kind not in KIND_CONTRIBUTES_KEY:
            raise ValueError(f"unsupported package kind '{self.kind}'")
        if self.ident and not is_valid_plugin_name(self.ident):
            raise ValueError(f"invalid plugin name '{self.ident}'")

    @property
    def plugin_name(self) -> str:
        if self.ident:
            return self.ident
        return package_name(self.kind, self.name)


def _skill_md(name: str, description: str, body: str) -> tuple[str, str]:
    """Return ``(skill_name, SKILL.md text)`` with valid YAML frontmatter."""
    text = body.lstrip("\ufeff \t\r\n")
    skill_name = name.strip().lower().replace("_", "-")
    if text.startswith("---"):
        fm_end = text.find("\n---", 3)
        front = text[: fm_end if fm_end != -1 else len(text)]
        match = re.search(r"^name:\s*[\"']?([^\"'\n]+)[\"']?\s*$", front, re.MULTILINE)
        if match:
            parsed = match.group(1).strip().lower().replace("_", "-")
            if parsed:
                skill_name = parsed
        return skill_name, body
    summary = " ".join((description or "").split()) or skill_name
    header = (
        "---\n"
        f"name: {json.dumps(skill_name, ensure_ascii=False)}\n"
        f"description: {json.dumps(summary, ensure_ascii=False)}\n"
        "---\n\n"
    )
    return skill_name, header + text


def skill_spec(name: str, description: str, body: str, *, source: str = "user") -> PackageSpec:
    """Convert a skill (SKILL.md text) into a standard package spec."""
    if not str(name).strip():
        raise ValueError("a skill requires a 'name'")
    if not body.strip():
        raise ValueError("skill body is empty")
    skill_name, text = _skill_md(str(name), description, body)
    return PackageSpec(
        kind="skill",
        name=skill_name,
        description=description or f"Skill plugin: {skill_name}",
        entries=[{"name": skill_name, "path": f"skills/{_safe_pkg_name(skill_name)}/SKILL.md"}],
        files={"SKILL.md": text},
        source=source,
    )


def mcp_spec(name: str, server: dict[str, Any], *, source: str = "user") -> PackageSpec:
    """Convert an MCP server config (``command``/``args`` or ``url``) into a package spec."""
    entry = {k: v for k, v in dict(server).items() if k != "name"}
    if not entry.get("command") and not entry.get("url"):
        raise ValueError("an MCP server needs 'command' (stdio) or 'url' (HTTP)")
    if entry.get("command") and entry.get("url"):
        raise ValueError("specify either 'command' or 'url', not both")
    entry.setdefault("type", "stdio" if entry.get("command") else "http")
    return PackageSpec(
        kind="mcp",
        name=name,
        description=f"MCP server plugin: {name}",
        entries=[{"name": name, **entry}],
        source=source,
    )


def agent_spec(definition: dict[str, Any], *, source: str = "user") -> PackageSpec:
    """Convert a sub-agent definition into a standard package spec."""
    name = str(definition.get("name", "")).strip()
    if not name:
        raise ValueError("a sub-agent definition requires a 'name'")
    clean = dict(definition)
    clean["name"] = name
    return PackageSpec(
        kind="agent",
        name=name,
        description=str(definition.get("description", "")) or f"Agent plugin: {name}",
        entries=[clean],
        display_name=name,
        source=source,
    )


def plugins_root() -> Path:
    """The single plugin install root (shared with discovery)."""
    from encre.plugins.ea_scan import _plugin_install_root

    root = Path(_plugin_install_root())
    root.mkdir(parents=True, exist_ok=True)
    return root


def _copy_source_tree(source_dir: Path, target: Path, resolved_base: Path) -> None:
    """Copy *source_dir* into *target*, skipping manifests and caches.

    Only regular files are copied; ``__pycache__`` directories, the manifest
    written by this pipeline and the signature sidecar are skipped so the
    freshly rendered ``encre-plugin.json`` is authoritative.  Every
    destination path is confined to *target* (which itself sits inside the
    plugin root), so a symlinked or crafted tree cannot escape it.
    """
    src_root = source_dir.resolve()
    if not src_root.is_dir():
        raise ValueError(f"source directory does not exist: {source_dir}")
    target_root = target.resolve()
    for path in sorted(src_root.rglob("*")):
        rel = path.relative_to(src_root)
        if "__pycache__" in rel.parts:
            continue
        if path.name in (MANIFEST_FILENAME, _SIG_FILENAME):
            continue
        if not path.is_file():
            continue
        dest = (target / rel).resolve()
        if resolved_base not in dest.parents or target_root not in dest.parents:
            raise ValueError(f"file path escapes the package: {rel}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)


def _module_name(plugin_name: str) -> str:
    """Derive an importable module name from a plugin identity."""
    module = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in plugin_name)
    if not module.startswith("ea_"):
        module = f"ea_{module}"
    return module


def _write_relative(base: Path, rel: str, text: str, package_root: Path) -> None:
    """Write *text* at *rel* below *base*, confined to *package_root*."""
    clean = str(rel).replace("\\", "/").lstrip("/")
    if not clean or clean.startswith("../") or "/../" in clean:
        raise ValueError(f"file path escapes the package: {rel}")
    root = package_root.resolve()
    base_resolved = base.resolve()
    dest = (base / clean).resolve()
    if dest == base_resolved or base_resolved not in dest.parents:
        raise ValueError(f"file path escapes the package: {rel}")
    if root not in dest.parents:
        raise ValueError(f"file path escapes the package: {rel}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8")


def _toml_key(key: Any) -> str:
    text = str(key)
    if re.fullmatch(r"[A-Za-z0-9_-]+", text):
        return text
    return json.dumps(text, ensure_ascii=False)


def _toml_value(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list | tuple | set):
        parts = [p for p in (_toml_value(v) for v in value) if p is not None]
        return "[" + ", ".join(parts) + "]"
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            encoded = _toml_value(item)
            if encoded is None:
                continue
            parts.append(f"{_toml_key(key)} = {encoded}")
        return "{ " + ", ".join(parts) + " }" if parts else "{}"
    return json.dumps(str(value), ensure_ascii=False)


def _provides_value(spec: PackageSpec) -> Any:
    """The manifest value declared for the spec's contribution kind."""
    if spec.kind == "skill":
        names = [
            str(entry.get("name", "")).strip()
            for entry in spec.entries
            if isinstance(entry, dict) and str(entry.get("name", "")).strip()
        ]
        return names or [spec.name]
    entries = [dict(entry) for entry in spec.entries if isinstance(entry, dict)]
    return entries or [{"name": spec.name}]


def _provides_fields(spec: PackageSpec) -> dict[str, Any]:
    """All ``provides_*`` manifest fields a spec declares."""
    fields: dict[str, Any] = {KIND_PROVIDES_FIELD[spec.kind]: _provides_value(spec)}
    for key, value in spec.provides.items():
        if key in KIND_PROVIDES_FIELD.values() and value:
            fields[key] = value
    return fields


def _gen_plugin_py(spec: PackageSpec) -> str:
    """Render the ``<module>/plugin.py`` factory for a generated package."""
    provides = _provides_fields(spec)
    description = spec.description or f"{spec.kind} plugin: {spec.name}"

    def fmt(value: Any) -> str:
        return pprint.pformat(value, width=84, sort_dicts=False, compact=False)

    provides_lines = "".join(
        f"        {provide_field}={fmt(value)},\n"
        for provide_field, value in provides.items()
    )
    return (
        '"""Generated standard EA plugin package (do not edit manually)."""\n\n'
        "from __future__ import annotations\n\n"
        "from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource\n\n\n"
        "class _GeneratedPlugin(EncrePlugin):\n"
        "    manifest = PluginManifest(\n"
        f"        name={fmt(spec.plugin_name)},\n"
        f"        display_name={fmt(spec.display_name or spec.name)},\n"
        f"        version={fmt(HARNESS_VERSION)},\n"
        f"        description={fmt(description)},\n"
        f"        icon={fmt(_KIND_ICONS.get(spec.kind, 'puzzle'))},\n"
        f"        author={fmt(spec.author or 'user')},\n"
        '        license="Apache-2.0",\n'
        f"        tags={fmt([spec.kind, f'source:{spec.source}', 'generated'])},\n"
        "        source=PluginSource.INSTALLED,\n"
        '        tier="user",\n'
        "        dependencies=[],\n"
        f"        engines={fmt({'encre': f'>={HARNESS_VERSION}'})},\n"
        '        activation="core",\n'
        "        permissions=[],\n"
        '        transport="local",\n'
        "        allow_local=True,\n"
        f"{provides_lines}"
        "    )\n\n\n"
        "def create_plugin() -> EncrePlugin:\n"
        "    return _GeneratedPlugin()\n"
    )


def _gen_pyproject_toml(spec: PackageSpec, module: str) -> str:
    """Render the ``pyproject.toml`` for a generated standard EA package."""
    provides = _provides_fields(spec)
    description = spec.description or f"{spec.kind} plugin: {spec.name}"
    engine = {"encre": f">={HARNESS_VERSION}"}
    tags = [spec.kind, f"source:{spec.source}", "generated"]
    lines = [
        "[build-system]",
        'requires = ["setuptools>=68"]',
        'build-backend = "setuptools.build_meta"',
        "",
        "[project]",
        f"name = {json.dumps(spec.plugin_name, ensure_ascii=False)}",
        f"version = {json.dumps(HARNESS_VERSION, ensure_ascii=False)}",
        f"description = {json.dumps(description, ensure_ascii=False)}",
        'requires-python = ">=3.10"',
        f"authors = [{{ name = {json.dumps(spec.author or 'user', ensure_ascii=False)} }}]",
        "",
        '[project.entry-points."ea.plugins"]',
        f"{module} = {json.dumps(f'{module}.plugin:create_plugin', ensure_ascii=False)}",
        "",
        "[tool.ea]",
        'tier = "user"',
        f"kind = {json.dumps(spec.kind, ensure_ascii=False)}",
        f"display_name = {json.dumps(spec.display_name or spec.name, ensure_ascii=False)}",
        f"icon = {json.dumps(_KIND_ICONS.get(spec.kind, 'puzzle'), ensure_ascii=False)}",
        f"author = {json.dumps(spec.author or 'user', ensure_ascii=False)}",
        'license = "Apache-2.0"',
        f"tags = {_toml_value(tags)}",
        f"engines = {_toml_value(engine)}",
        'activation = "core"',
        "permissions = []",
        'transport = "local"',
        "allow_local = true",
    ]
    for provide_field, value in provides.items():
        encoded = _toml_value(value)
        if encoded is not None:
            lines.append(f"{provide_field} = {encoded}")
    lines.append("")
    return "\n".join(lines)


def write_package(spec: PackageSpec, root: Path | None = None) -> Path:
    """Materialise *spec* as a standard EA Python package; returns the directory.

    An existing package with the same identity is replaced and its integrity
    baseline is dropped first so the rewritten content re-baselines.  The
    layout mirrors a hand-authored EA package: ``pyproject.toml`` plus an
    importable ``<module>/plugin.py`` exposing ``create_plugin()``; skill
    payloads land in ``<module>/skills/<name>/``.
    """
    base = Path(root) if root is not None else plugins_root()
    base.mkdir(parents=True, exist_ok=True)
    target = base / spec.plugin_name
    resolved_base = base.resolve()
    if target.resolve().parent != resolved_base:
        raise ValueError(f"package path escapes the plugin root: {target}")
    from encre.plugins.integrity import forget_integrity

    forget_integrity(spec.plugin_name)
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    module = _module_name(spec.plugin_name)
    module_dir = target / module
    module_dir.mkdir(parents=True, exist_ok=True)
    payload_dir = module_dir
    if spec.kind == "skill" and not spec.root_payload:
        payload_dir = module_dir / "skills" / _safe_pkg_name(spec.name)
        payload_dir.mkdir(parents=True, exist_ok=True)
    if spec.source_dir is not None:
        _copy_source_tree(spec.source_dir, payload_dir, resolved_base)
    for rel, text in spec.files.items():
        _write_relative(payload_dir, rel, text, target)
    (module_dir / "__init__.py").write_text(
        '"""Generated standard EA plugin package."""\n\n'
        "from .plugin import create_plugin\n\n"
        '__all__ = ["create_plugin"]\n',
        encoding="utf-8",
    )
    (module_dir / "plugin.py").write_text(_gen_plugin_py(spec), encoding="utf-8")
    (target / "pyproject.toml").write_text(
        _gen_pyproject_toml(spec, module), encoding="utf-8"
    )
    return target


@dataclass
class InstallResult:
    ok: bool
    plugin_name: str
    pkg_dir: str = ""
    reason: str = ""


def install_package(registry: Any, spec: PackageSpec, *, root: Path | None = None) -> InstallResult:
    """Write *spec* and run it through the registry's single install path.

    On any failure the ledger entry and the written directory are removed,
    so a rejected install leaves nothing behind.
    """
    plugin_name = spec.plugin_name
    if registry.get_manifest(plugin_name) is not None:
        try:
            registry.unregister(plugin_name)
        except Exception:
            logger.debug("pre-install unregister of '%s' failed", plugin_name, exc_info=True)
    try:
        pkg_dir = write_package(spec, root)
    except Exception as exc:
        return InstallResult(False, plugin_name, reason=f"package write failed: {exc}")
    try:
        registry.discover_all()
        if registry.get_manifest(plugin_name) is None:
            raise RuntimeError("package was not discovered (manifest rejected)")
        registry.record_installed(
            plugin_name, HARNESS_VERSION, source=spec.source, pkg_dir=str(pkg_dir)
        )
        if not registry.confirm_activation(plugin_name, host=registry.default_host_dict()):
            reason = registry.list_failed().get(plugin_name, "activation failed")
            raise RuntimeError(reason)
    except Exception as exc:
        logger.warning("install of '%s' rejected: %s", plugin_name, exc)
        try:
            registry.record_uninstalled(plugin_name)
            registry.unregister(plugin_name)
        except Exception:
            logger.debug("cleanup of '%s' failed", plugin_name, exc_info=True)
        shutil.rmtree(pkg_dir, ignore_errors=True)
        return InstallResult(False, plugin_name, reason=str(exc))
    return InstallResult(True, plugin_name, pkg_dir=str(pkg_dir))


def uninstall_package(registry: Any, plugin_name: str, *, root: Path | None = None) -> bool:
    """Remove a plugin's ledger record, runtime registration and package directory.

    The inverse of :func:`install_package` for rollback and manual removal:
    the installed-ledger entry is dropped first, the plugin is unregistered
    (which deactivates it), and finally the package directory on disk is
    deleted.  The directory comes from the ledger's ``pkg_dir`` when present,
    otherwise from ``(root or plugins_root()) / plugin_name``; it is only
    removed after verifying it resolves strictly inside the plugin root, so a
    tampered ledger cannot escape the install tree.  Every cleanup failure is
    logged and swallowed -- the return value reports whether the runtime
    registration was actually removed.
    """
    from encre.plugins.registry import manifest_is_builtin

    try:
        if manifest_is_builtin(registry.get_manifest(plugin_name)):
            logger.warning("refusing to uninstall built-in plugin '%s'", plugin_name)
            return False
    except Exception:
        logger.debug("built-in check failed for '%s'", plugin_name, exc_info=True)
    record: dict[str, Any] = {}
    try:
        record = registry.installed_records().get(plugin_name) or {}
    except Exception:
        logger.warning("could not read the installed ledger for '%s'", plugin_name, exc_info=True)
    try:
        registry.record_uninstalled(plugin_name)
    except Exception:
        logger.warning("could not drop the ledger entry for '%s'", plugin_name, exc_info=True)
    removed = False
    try:
        removed = bool(registry.unregister(plugin_name))
    except Exception:
        logger.warning("could not unregister plugin '%s'", plugin_name, exc_info=True)
    try:
        base = (root or plugins_root()).resolve()
        pkg_dir = str(record.get("pkg_dir", "") or "").strip()
        target = (Path(pkg_dir) if pkg_dir else base / plugin_name).resolve()
        if target != base and target.is_relative_to(base):
            if target.is_dir():
                shutil.rmtree(target)
        else:
            logger.warning(
                "package path for '%s' escapes the plugin root; not deleting", plugin_name
            )
    except Exception:
        logger.warning(
            "could not remove the package directory for '%s'", plugin_name, exc_info=True
        )
    return removed


def _safe_pkg_name(name: str) -> str:
    """Normalise an uploaded package name into a safe filesystem suffix."""
    cleaned = "".join(c if c.isalnum() or c in "._-" else "-" for c in name)
    return (cleaned.strip(".-") or "item")[:64]


def _ea_names(safe: str) -> tuple[str, str]:
    """Normalize a package suffix into ``(project_name, module_name)``."""
    proj = safe.strip().strip(".-")
    if not proj.startswith(_EA_PKG_PREFIXES):
        proj = f"ea-plugin-{proj}"
    return proj, proj.replace("-", "_")


def _is_junk_zip_name(name: str) -> bool:
    """True for OS metadata entries that are never part of a package."""
    parts = [p for p in name.replace("\\", "/").split("/") if p]
    if not parts:
        return True
    if any(p == "__MACOSX" or p.startswith("._") for p in parts):
        return True
    return parts[-1] in (".DS_Store", "Thumbs.db", "desktop.ini")


def _clean_zip_names(zf: zipfile.ZipFile) -> list[str]:
    """Return the archive's regular, non-junk member paths."""
    return [
        n.replace("\\", "/")
        for n in zf.namelist()
        if n.strip() and not _is_junk_zip_name(n)
    ]


def _single_top_dir(names: list[str]) -> str | None:
    """Return the archive's single top-level directory, if there is one."""
    dirs = {n.split("/")[0] for n in names if "/" in n}
    return next(iter(dirs)) if len(dirs) == 1 else None


def _unpack_zip_into(zf: zipfile.ZipFile, dest: Path, strip_top: bool) -> None:
    """Extract every regular file of *zf* into *dest* (zip-slip guarded)."""
    names = _clean_zip_names(zf)
    top: str | None = _single_top_dir(names) if strip_top else None
    dest_root = dest.resolve()
    for member in zf.infolist():
        if member.is_dir():
            continue
        rel = member.filename.replace("\\", "/")
        if _is_junk_zip_name(rel):
            continue
        if top and rel.startswith(top + "/"):
            rel = rel[len(top) + 1:]
        if not rel or rel.endswith("/"):
            continue
        out = (dest / rel).resolve()
        if out != dest_root and not out.is_relative_to(dest_root):
            raise ValueError("package contains an unsafe path")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(zf.read(member))


def _toml_scalar(value: Any) -> str:
    """Escape *value* as a TOML basic string."""
    return json.dumps(str(value), ensure_ascii=False)


def _gen_wheel_pyproject(project: str, factory_target: str, version: str) -> str:
    """Render the ``pyproject.toml`` beside an unpacked wheel."""
    module = factory_target.split(":", 1)[0].split(".", 1)[0]
    return "\n".join([
        "[build-system]",
        'requires = ["setuptools>=68", "wheel"]',
        'build-backend = "setuptools.build_meta"',
        "",
        "[project]",
        f"name = {_toml_scalar(project)}",
        f"version = {_toml_scalar(version)}",
        'description = ""',
        'requires-python = ">=3.11"',
        "",
        '[project.entry-points."ea.plugins"]',
        f"{module} = {_toml_scalar(factory_target)}",
        "",
        "[tool.ea]",
        'tier = "user"',
        'kind = "wheel"',
    ]) + "\n"


def _staging_dir(name: str) -> Path:
    """Return a fresh staging directory under the plugin root."""
    return Path(
        tempfile.mkdtemp(
            prefix=f".{_safe_pkg_name(name)}.",
            dir=str(plugins_root()),
        )
    )


def _force_user_tier(text: str) -> str:
    """Ensure an uploaded package's pyproject declares ``tier = "user"``.

    An uploaded archive is third-party code: it must never inherit the
    ``system-default`` fallback (which would auto-activate it without the
    dynamic-authorisation step).
    """
    lines = text.splitlines()
    in_tool = False
    header_idx = -1
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            in_tool = stripped == "[tool.ea]"
            if in_tool:
                header_idx = i
            continue
        if in_tool and re.match(r"^\s*tier\s*=", line):
            lines[i] = 'tier = "user"'
            return "\n".join(lines) + "\n"
    if header_idx != -1:
        lines.insert(header_idx + 1, 'tier = "user"')
        return "\n".join(lines) + "\n"
    base = text if text.endswith("\n") or not text else text + "\n"
    return base + '\n[tool.ea]\ntier = "user"\n'


def _legacy_ident(name: str) -> str:
    """Derive a valid standard EA plugin identity for a converted package."""
    safe = _SAFE_RE.sub("-", str(name).strip()).lower().strip(".-")[:64].strip(".-")
    if not safe:
        safe = "plugin"
    if not safe.startswith(_EA_PKG_PREFIXES):
        safe = f"ea-plugin-{safe}"
    if not is_valid_plugin_name(safe):
        raise ValueError(f"invalid plugin name '{safe}'")
    return safe


def _promote_staging(staging: Path, target: Path) -> Path:
    """Atomically move a finished staging tree onto *target* (replacing it)."""
    if target.exists():
        shutil.rmtree(str(target), ignore_errors=True)
    staging.rename(target)
    return target


def _install_wheel_package(zf: zipfile.ZipFile, filename: str) -> tuple[Path, str, str]:
    """Install a standard plugin wheel by unpacking it as an EA package."""
    import configparser

    ep_member = next(
        (n for n in zf.namelist() if n.endswith("entry_points.txt") and ".dist-info" in n), None)
    if ep_member is None:
        raise ValueError("wheel carries no entry_points.txt")
    cp = configparser.ConfigParser()
    cp.read_string(zf.read(ep_member).decode("utf-8"))
    if not cp.has_section("ea.plugins") or len(cp.options("ea.plugins")) != 1:
        raise ValueError("wheel is not a single standard Encre Agent plugin package")
    factory_target = cp.get("ea.plugins", cp.options("ea.plugins")[0]).strip()
    if ":" not in factory_target:
        raise ValueError("plugin entry point target is not 'module:factory'")
    top_module = factory_target.split(":", 1)[0].split(".", 1)[0]
    if not top_module.startswith("ea_"):
        raise ValueError(f"plugin module '{top_module}' must start with 'ea_'")
    member_names = _clean_zip_names(zf)
    if not any(
        n == f"{top_module}.py" or n.startswith(f"{top_module}/") for n in member_names
    ):
        raise ValueError(f"wheel does not contain plugin module '{top_module}'")

    dist_name = ""
    dist_version = ""
    meta_member = next(
        (n for n in zf.namelist() if n.endswith("METADATA") and ".dist-info" in n), None)
    if meta_member is not None:
        for line in zf.read(meta_member).decode("utf-8", "replace").splitlines():
            if line.startswith("Name:") and not dist_name:
                dist_name = line.split(":", 1)[1].strip()
            elif line.startswith("Version:") and not dist_version:
                dist_version = line.split(":", 1)[1].strip()
            if dist_name and dist_version:
                break
    if not dist_name:
        dist_name = Path(filename or "plugin").stem.split("-")[0]

    project, _module = _ea_names(_safe_pkg_name(dist_name))
    if not project.startswith(_EA_PKG_PREFIXES):
        raise ValueError(f"'{dist_name}' is not a standard Encre Agent plugin package")

    staging = _staging_dir(project)
    try:
        staging_root = staging.resolve()
        for member in zf.infolist():
            if member.is_dir():
                continue
            rel = member.filename.replace("\\", "/")
            if _is_junk_zip_name(rel):
                continue
            out = (staging / rel).resolve()
            if out != staging_root and not out.is_relative_to(staging_root):
                raise ValueError("wheel contains an unsafe path")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(zf.read(member))
        (staging / "pyproject.toml").write_text(
            _gen_wheel_pyproject(project, factory_target, dist_version), encoding="utf-8")
        target = _promote_staging(staging, plugins_root() / project)
    finally:
        if staging.exists():
            shutil.rmtree(str(staging), ignore_errors=True)
    logger.info("[plugin_install] unpacked standard wheel '%s' into %s", project, target)
    return target, project, dist_version or "0.0.0"


def _install_ea_package_zip(zf: zipfile.ZipFile) -> tuple[Path, str, str]:
    """Install a zip that already IS a standard EA Python package."""
    import tomllib

    names = _clean_zip_names(zf)
    strip_top = not any(n == "pyproject.toml" for n in names)
    staging = _staging_dir("ea-zip")
    try:
        _unpack_zip_into(zf, staging, strip_top)
        pyproject = staging / "pyproject.toml"
        if not pyproject.is_file():
            raise ValueError("package carries no pyproject.toml")
        raw_text = pyproject.read_text(encoding="utf-8")
        data = tomllib.loads(raw_text)
        project_data = data.get("project") if isinstance(data.get("project"), dict) else {}
        raw_name = str((project_data or {}).get("name") or "").strip()
        if not raw_name or "/" in raw_name or "\\" in raw_name or ".." in raw_name:
            raise ValueError("package pyproject.toml carries no valid project name")
        if not raw_name.startswith(_EA_PKG_PREFIXES):
            raise ValueError(
                f"standard plugin package name must carry an ea- prefix (got '{raw_name}')")
        version = str((project_data or {}).get("version") or "0.0.0")
        eps = (project_data or {}).get("entry-points")
        eps = eps.get("ea.plugins") if isinstance(eps, dict) else None
        if not isinstance(eps, dict) or not eps:
            raise ValueError("package pyproject.toml carries no ea.plugins entry point")
        factory = next((v for v in eps.values() if isinstance(v, str) and v.strip()), "")
        if ":" not in factory:
            raise ValueError("plugin entry point target is not 'module:factory'")
        module = factory.split(":", 1)[0].split(".", 1)[0]
        if not module.startswith("ea_"):
            raise ValueError(f"plugin module '{module}' must start with 'ea_'")
        if not (staging / module).is_dir() and not (staging / f"{module}.py").is_file():
            raise ValueError(f"package module '{module}' not found in the archive")
        # Uploaded archives are third-party code: force the user tier so
        # discovery keeps them pending until the install click confirms them.
        pyproject.write_text(_force_user_tier(raw_text), encoding="utf-8")
        target = _promote_staging(staging, plugins_root() / raw_name)
    finally:
        if staging.exists():
            shutil.rmtree(str(staging), ignore_errors=True)
    logger.info("[plugin_install] installed standard package '%s' into %s", raw_name, target)
    return target, raw_name, version


def _install_skill_zip(zf: zipfile.ZipFile, filename: str) -> tuple[Path, str, str]:
    """Convert a plain skill zip (``SKILL.md`` + assets) into a standard package."""
    names = _clean_zip_names(zf)
    strip_top = not any(n == "SKILL.md" for n in names)
    tmp = _staging_dir("skill-zip")
    try:
        _unpack_zip_into(zf, tmp, strip_top)
        root = tmp
        if not (root / "SKILL.md").is_file():
            candidates = sorted(p.parent for p in tmp.rglob("SKILL.md") if p.is_file())
            if not candidates:
                raise ValueError("No SKILL.md found in zip package")
            root = candidates[0]
        fallback = root.name if root != tmp and root.name else Path(filename or "skill").stem
        lower = fallback.lower()
        for prefix in _EA_PKG_PREFIXES:
            if lower.startswith(prefix):
                fallback = fallback[len(prefix):]
                break
        fallback = fallback or "skill"
        text = (root / "SKILL.md").read_text(encoding="utf-8")
        spec = skill_spec(fallback, f"Skill plugin: {fallback}", text, source="user")
        spec.source_dir = root
        target = write_package(spec)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    logger.info("[plugin_install] converted skill zip into standard package %s", target.name)
    return target, spec.plugin_name, HARNESS_VERSION


def _convert_legacy_zip(zf: zipfile.ZipFile, filename: str) -> tuple[Path, str, str]:
    """Convert a legacy declarative ``encre-plugin.json`` zip into a standard package."""
    names = _clean_zip_names(zf)
    strip_top = not any(n == MANIFEST_FILENAME for n in names)
    tmp = _staging_dir("legacy-zip")
    try:
        _unpack_zip_into(zf, tmp, strip_top)
        manifest_path = tmp / MANIFEST_FILENAME
        if not manifest_path.is_file():
            found = sorted(tmp.rglob(MANIFEST_FILENAME))
            if not found:
                raise ValueError("legacy package carries no manifest")
            manifest_path = found[0]
        root = manifest_path.parent
        if (root / "plugin.py").is_file() or (root / "pyproject.toml").is_file():
            raise ValueError(
                "package ships executable code; build it as a standard EA Python package")
        data = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError("legacy manifest must be a JSON object")
        contributes = data.get("contributes") if isinstance(data.get("contributes"), dict) else {}
        root_resolved = root.resolve()

        skill_entries: list[dict[str, Any]] = []
        skill_files: dict[str, str] = {}
        for item in contributes.get("skills") or []:
            if isinstance(item, dict):
                sname = str(item.get("name") or "").strip()
                spath = str(item.get("path") or "").strip()
            else:
                spath = str(item).strip()
                sname = Path(spath).stem
            if not spath:
                continue
            src = (root / spath).resolve()
            if root_resolved not in src.parents or not src.is_file():
                continue
            normalized, md_text = _skill_md(
                sname or src.parent.name or src.stem, "", src.read_text(encoding="utf-8")
            )
            safe_dir = _safe_pkg_name(normalized)
            skill_entries.append({"name": normalized, "path": f"skills/{safe_dir}/SKILL.md"})
            skill_files[f"skills/{safe_dir}/SKILL.md"] = md_text

        mcp_entries: list[dict[str, Any]] = []
        for item in contributes.get("mcp_servers") or []:
            if not isinstance(item, dict):
                continue
            mname = str(item.get("name") or "").strip()
            if not mname:
                continue
            entry = {k: v for k, v in item.items() if k != "name"}
            if not entry.get("command") and not entry.get("url"):
                continue
            entry.setdefault("type", "stdio" if entry.get("command") else "http")
            mcp_entries.append({"name": mname, **entry})

        agent_entries: list[dict[str, Any]] = []
        for item in contributes.get("agents") or []:
            if not isinstance(item, dict):
                continue
            aname = str(item.get("name") or "").strip()
            if not aname:
                continue
            clean = dict(item)
            clean["name"] = aname
            agent_entries.append(clean)

        if not (skill_entries or mcp_entries or agent_entries):
            raise ValueError(
                "legacy manifest declares no skills, MCP servers or sub-agents to convert")

        provides: dict[str, Any] = {}
        if skill_entries:
            provides["provides_skills"] = [e["name"] for e in skill_entries]
        if mcp_entries:
            provides["provides_mcp"] = mcp_entries
        if agent_entries:
            provides["provides_agent"] = agent_entries
        if skill_entries:
            kind, entries = "skill", skill_entries
        elif mcp_entries:
            kind, entries = "mcp", mcp_entries
        else:
            kind, entries = "agent", agent_entries

        raw_name = str(data.get("name") or "").strip()
        base_name = raw_name or Path(filename or "plugin").stem or "plugin"
        spec = PackageSpec(
            kind=kind,
            name=raw_name or base_name,
            description=str(data.get("description") or "") or f"Converted plugin: {base_name}",
            entries=entries,
            files=skill_files,
            source_dir=root,
            ident=_legacy_ident(base_name),
            display_name=str(data.get("display_name") or raw_name or base_name),
            author=str(data.get("author") or "user"),
            source="user",
            provides=provides,
            root_payload=True,
        )
        target = write_package(spec)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    logger.info(
        "[plugin_install] converted legacy manifest zip into standard package %s",
        target.name,
    )
    return target, spec.plugin_name, HARNESS_VERSION


def install_uploaded_package(
    data_b64: str, filename: str = ""
) -> tuple[Path, str, str, str]:
    """Decode, validate and install one uploaded plugin archive.

    The single archive-install path for the base and product layers.  Four
    archive shapes are accepted, all ending as standard EA Python plugin
    packages under the plugin root:

    * a wheel (``.whl`` / ``.dist-info``) declaring one ``ea.plugins`` entry;
    * a zip that already IS a standard EA Python package (``pyproject.toml`` +
      ``ea.plugins`` entry point);
    * a plain skill zip holding a ``SKILL.md`` tree, converted through
      :func:`skill_spec` into a generated standard package;
    * a legacy declarative ``encre-plugin.json`` zip, converted into a
      generated standard package carrying its skills / MCP servers /
      sub-agents.

    Returns ``(target_dir, plugin_name, version, sha256)``.
    """
    if not data_b64:
        raise ValueError("empty package payload")
    raw = base64.b64decode(data_b64, validate=False)
    if len(raw) > _MAX_ZIP_BYTES:
        raise ValueError("package exceeds the 32 MiB limit")
    if not zipfile.is_zipfile(io.BytesIO(raw)):
        raise ValueError("package is not a Python plugin package archive")

    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        names = _clean_zip_names(zf)
        total = sum(zi.file_size for zi in zf.infolist())
        if total > _MAX_UNPACKED_BYTES:
            raise ValueError("unpacked size exceeds the 128 MiB limit")
        tops = {n.split("/")[0] for n in names}
        single_top = _single_top_dir(names)
        is_wheel = filename.lower().endswith(".whl") or any(".dist-info/" in n for n in names)
        has_pyproject = any(n == "pyproject.toml" for n in names) or (
            single_top is not None and f"{single_top}/pyproject.toml" in names)
        has_manifest = any(n == MANIFEST_FILENAME for n in names) or (
            single_top is not None and f"{single_top}/{MANIFEST_FILENAME}" in names)
        has_skill = any(n == "SKILL.md" or n.endswith("/SKILL.md") for n in names)
        if is_wheel:
            target, plugin_name, version = _install_wheel_package(zf, filename)
        elif has_pyproject:
            target, plugin_name, version = _install_ea_package_zip(zf)
        elif has_manifest:
            target, plugin_name, version = _convert_legacy_zip(zf, filename)
        elif has_skill:
            target, plugin_name, version = _install_skill_zip(zf, filename)
        else:
            preview = ", ".join(sorted(tops)[:5]) or "(empty)"
            raise ValueError(
                "package is not a recognized plugin archive "
                "(expected a .whl, a standard EA Python package zip with "
                "pyproject.toml + ea.plugins entry point, a skill zip with "
                f"SKILL.md, or a legacy encre-plugin.json zip); top-level entries: {preview}")
        from encre.plugins.integrity import forget_integrity

        forget_integrity(plugin_name)
        return target, plugin_name, version, hashlib.sha256(raw).hexdigest()


__all__ = [
    "KIND_CONTRIBUTES_KEY",
    "InstallResult",
    "PackageSpec",
    "agent_spec",
    "install_package",
    "install_uploaded_package",
    "mcp_spec",
    "package_name",
    "plugins_root",
    "skill_spec",
    "uninstall_package",
    "write_package",
]

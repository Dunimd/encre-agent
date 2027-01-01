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
import json
import pprint
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from encre.capabilities.fs import copy_file, remove_tree, rename, temp_dir, write_text
from encre.contracts.version import HARNESS_VERSION
from encre.logging_config import get_logger
from encre.plugins.manifest import MANIFEST_FILENAME, is_valid_plugin_name
from encre.plugins.types import connector_entry
from ._packaging_spec import (
    KIND_PROVIDES_FIELD,
    PackageSpec,
    _EA_PKG_PREFIXES,
    _KIND_ICONS,
    _SIG_FILENAME,
    _safe_pkg_name,
)

logger = get_logger("encre.plugins.packaging")


def plugins_root() -> Path:
    """The single plugin install root (shared with discovery)."""
    from encre.storage.io import prepare_local_dir
    from encre.storage.keys import storage_key

    root = prepare_local_dir(storage_key("plugins"))
    if root is None:
        raise RuntimeError("plugin installation requires a local host store")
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
        if "__pycache__" in rel.parts or "node_modules" in rel.parts:
            continue
        if path.name in (MANIFEST_FILENAME, _SIG_FILENAME):
            continue
        if not path.is_file():
            continue
        dest = (target / rel).resolve()
        if resolved_base not in dest.parents or target_root not in dest.parents:
            raise ValueError(f"file path escapes the package: {rel}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        copy_file(path, dest)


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
    write_text(dest, text, encoding="utf-8")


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
            str(entry.get("name", "")).strip() for entry in spec.entries if isinstance(entry, dict) and str(entry.get("name", "")).strip()
        ]
        return names or [spec.name]
    entries = [dict(entry) for entry in spec.entries if isinstance(entry, dict)] or [{"name": spec.name}]
    if spec.kind == "connector":
        connectors: list[dict[str, Any]] = []
        for entry in entries:
            name = str(entry.get("name", "")).strip()
            raw_kind = str(entry.get("kind", "") or spec.connector_kind).strip().lower()
            rest = {k: v for k, v in entry.items() if k not in ("kind", "name")}
            try:
                connectors.append(connector_entry(raw_kind, name, **rest))
            except ValueError as exc:
                logger.warning("Skipping invalid generated connector entry: %s", exc)
        return connectors
    return entries


def _manifest_permissions(spec: PackageSpec) -> list[str]:
    """Surface tokens the generated manifest must declare for its contribution."""
    if spec.kind == "connector":
        return ["connectors:register"]
    if spec.kind == "agent":
        return ["sub_agents:register"]
    return []


def _spawn_program(command: str) -> str:
    """Executable stem in the form the resource matcher expects."""
    name = command.replace("\\", "/").rsplit("/", 1)[-1]
    return name[:-4] if name.lower().endswith(".exe") else name


def _manifest_resources(spec: PackageSpec) -> dict[str, list[str]]:
    """Engine resource grants matching what the generated connector touches.

    IM connector packages drive an adapter that talks to a remote service, so
    they declare outbound ``network``.  MCP packages declare the transport they
    actually use: stdio servers spawn the configured command; HTTP/SSE servers
    connect to the configured URL.
    """
    if spec.kind != "connector":
        return {}
    if spec.connector_kind == "im":
        return {"network": ["*"]}
    resources: dict[str, list[str]] = {}
    for entry in spec.entries:
        if not isinstance(entry, dict):
            continue
        command = str(entry.get("command") or "").strip()
        url = str(entry.get("url") or "").strip()
        if command:
            resources.setdefault("process_spawn", [_spawn_program(command)])
        elif url:
            resources.setdefault("network", ["*"])
    return resources or {"network": ["*"]}


def _manifest_tags(spec: PackageSpec) -> list[str]:
    """Manifest tags: canonical plugin kind first, connector subtype second."""
    if spec.kind == "connector":
        return ["connector", spec.connector_kind, f"source:{spec.source}", "generated"]
    if spec.kind == "agent":
        return ["connector", "agent", f"source:{spec.source}", "generated"]
    return [spec.kind, f"source:{spec.source}", "generated"]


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

    provides_lines = "".join(f"        {provide_field}={fmt(value)},\n" for provide_field, value in provides.items())
    resources = _manifest_resources(spec)
    resources_line = f"        resources={fmt(resources)},\n" if resources else ""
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
        f"        tags={fmt(_manifest_tags(spec))},\n"
        "        source=PluginSource.INSTALLED,\n"
        '        tier="user",\n'
        "        dependencies=[],\n"
        f"        engines={fmt({'encre': f'>={HARNESS_VERSION}'})},\n"
        '        activation="core",\n'
        f"        permissions={fmt(_manifest_permissions(spec))},\n"
        f"{resources_line}"
        '        transport="local",\n'
        "        allow_local=False,\n"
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
    tags = _manifest_tags(spec)
    tool_kind = "connector" if spec.kind in ("connector", "agent") else spec.kind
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
        f"kind = {json.dumps(tool_kind, ensure_ascii=False)}",
        f"display_name = {json.dumps(spec.display_name or spec.name, ensure_ascii=False)}",
        f"icon = {json.dumps(_KIND_ICONS.get(spec.kind, 'puzzle'), ensure_ascii=False)}",
        f"author = {json.dumps(spec.author or 'user', ensure_ascii=False)}",
        'license = "Apache-2.0"',
        f"tags = {_toml_value(tags)}",
        f"engines = {_toml_value(engine)}",
        'activation = "core"',
        f"permissions = {_toml_value(_manifest_permissions(spec))}",
        'transport = "local"',
        "allow_local = false",
    ]
    resources = _manifest_resources(spec)
    if resources:
        lines.append(f"resources = {_toml_value(resources)}")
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
        remove_tree(target)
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
    write_text(
        module_dir / "__init__.py",
        '"""Generated standard EA plugin package."""\n\nfrom .plugin import create_plugin\n\n__all__ = ["create_plugin"]\n',
        encoding="utf-8",
    )
    write_text(module_dir / "plugin.py", _gen_plugin_py(spec), encoding="utf-8")
    write_text(
        target / "pyproject.toml",
        _gen_pyproject_toml(spec, module),
        encoding="utf-8",
    )
    return target


@dataclass
class InstallResult:
    ok: bool
    plugin_name: str
    pkg_dir: str = ""
    reason: str = ""
    version: str = ""
    sha256: str = ""


def _unregister_existing(registry: Any, plugin_name: str) -> None:
    """Drop any stale live registration before re-installing *plugin_name*."""
    if registry.get_manifest(plugin_name) is None and registry.get(plugin_name) is None:
        return
    try:
        registry.unregister(plugin_name)
    except Exception:
        logger.debug("pre-install unregister of '%s' failed", plugin_name, exc_info=True)


def _finalize_install(
    registry: Any,
    *,
    plugin_name: str,
    version: str,
    pkg_dir: Path,
    source: str,
    sha256: str = "",
) -> InstallResult:
    """The one post-write pipeline shared by every install adapter.

    Every install route (generated spec, local package directory, uploaded
    archive) lands a standard EA package directory first, then enters here:
    drop any stale registration, discover just that package, write the ledger
    record, and confirm activation.  Failure rolls back the ledger entry and
    runtime registration; callers decide whether to delete the directory.
    """
    _unregister_existing(registry, plugin_name)
    from encre.plugins.integrity import forget_integrity
    from encre.plugins.package_deps import install_package_dependencies

    forget_integrity(plugin_name)
    try:
        # Third-party dependencies are part of the install contract: install
        # them BEFORE discovery/activation so a package is never registered in
        # a half-usable state and a failed install rolls back cleanly.
        install_package_dependencies(pkg_dir, plugin_name, force=True)
        discover_package = getattr(registry, "discover_package", None)
        if callable(discover_package):
            if not discover_package(pkg_dir):
                raise RuntimeError("package was not discovered (manifest rejected)")
        else:
            registry.discover_all()
        if registry.get_manifest(plugin_name) is None:
            raise RuntimeError("package was not discovered (manifest rejected)")
        record_kwargs: dict[str, Any] = {"source": source, "pkg_dir": str(pkg_dir)}
        if sha256:
            record_kwargs["sha256"] = sha256
        registry.record_installed(plugin_name, version, **record_kwargs)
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
        return InstallResult(
            False,
            plugin_name,
            pkg_dir=str(pkg_dir),
            reason=str(exc),
            version=version,
            sha256=sha256,
        )
    return InstallResult(
        True,
        plugin_name,
        pkg_dir=str(pkg_dir),
        version=version,
        sha256=sha256,
    )


def install_package(registry: Any, spec: PackageSpec, *, root: Path | None = None) -> InstallResult:
    """Write *spec* and run it through the registry's single install path.

    On any failure the ledger entry and the written directory are removed,
    so a rejected install leaves nothing behind.
    """
    plugin_name = spec.plugin_name
    _unregister_existing(registry, plugin_name)
    try:
        pkg_dir = write_package(spec, root)
    except Exception as exc:
        return InstallResult(False, plugin_name, reason=f"package write failed: {exc}")
    result = _finalize_install(
        registry,
        plugin_name=plugin_name,
        version=HARNESS_VERSION,
        pkg_dir=pkg_dir,
        source=spec.source,
    )
    if not result.ok:
        remove_tree(pkg_dir, ignore_errors=True)
    return result


def _local_package_meta(src: Path) -> tuple[str, str]:
    """Validate a local standard EA package directory; return (name, version)."""
    if not src.is_dir():
        raise ValueError(f"local plugin package directory does not exist: {src}")
    pyproject = src / "pyproject.toml"
    if not pyproject.is_file():
        raise ValueError("local plugin package has no pyproject.toml")
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    name = str((project or {}).get("name") or "").strip()
    if not name or "/" in name or "\\" in name or ".." in name:
        raise ValueError("package pyproject.toml carries no valid project name")
    if not name.startswith(_EA_PKG_PREFIXES):
        raise ValueError(f"standard plugin package name must carry an ea- prefix (got '{name}')")
    if not is_valid_plugin_name(name):
        raise ValueError(f"invalid plugin name '{name}'")
    eps = (project or {}).get("entry-points")
    eps = eps.get("ea.plugins") if isinstance(eps, dict) else None
    if not isinstance(eps, dict) or not eps:
        raise ValueError("package pyproject.toml carries no ea.plugins entry point")
    factory = next((v for v in eps.values() if isinstance(v, str) and v.strip()), "")
    if ":" not in factory:
        raise ValueError("plugin entry point target is not 'module:factory'")
    module = factory.split(":", 1)[0].split(".", 1)[0]
    if not module.startswith("ea_"):
        raise ValueError(f"plugin module '{module}' must start with 'ea_'")
    if not (src / module).is_dir() and not (src / f"{module}.py").is_file():
        raise ValueError(f"package module '{module}' not found in the directory")
    return name, str((project or {}).get("version") or "0.0.0")


def _copy_local_tree(src_root: Path, dest_root: Path) -> None:
    """Copy an authored package directory into staging, skipping caches."""
    for path in sorted(src_root.rglob("*")):
        rel = path.relative_to(src_root)
        if any(part in ("__pycache__", ".git", "node_modules") for part in rel.parts):
            continue
        if path.is_symlink() or not path.is_file():
            continue
        if path.suffix in (".pyc", ".pyo"):
            continue
        if path.name in (MANIFEST_FILENAME, _SIG_FILENAME):
            continue
        dest = (dest_root / rel).resolve()
        if dest_root not in dest.parents:
            raise ValueError(f"file path escapes the package: {rel}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        copy_file(path, dest)


def install_local_package(registry: Any, source: str | Path, *, root: Path | None = None) -> InstallResult:
    """Install an authored local standard EA package directory.

    The package is copied into the plugin root (staged first), recorded in the
    installed ledger, discovered and activated in one step.  Relative paths are
    resolved by the caller; this function receives the concrete directory.
    """
    src = Path(source).expanduser().resolve()
    try:
        plugin_name, version = _local_package_meta(src)
    except Exception as exc:
        return InstallResult(False, src.name, reason=f"invalid local plugin package: {exc}")
    staging: Path | None = None
    target: Path | None = None
    in_place = False
    try:
        base = (Path(root) if root is not None else plugins_root()).resolve()
        base.mkdir(parents=True, exist_ok=True)
        target = (base / plugin_name).resolve()
        if target.parent != base:
            raise ValueError(f"package path escapes the plugin root: {target}")
        in_place = src == target
        _unregister_existing(registry, plugin_name)
        if not in_place:
            staging = Path(temp_dir(prefix=f".local-{_safe_pkg_name(plugin_name)}.", directory=str(base)))
            _copy_local_tree(src, staging)
            if target.exists():
                remove_tree(target, ignore_errors=True)
            rename(staging, target)
            staging = None
        pkg_dir = target
        result = _finalize_install(
            registry,
            plugin_name=plugin_name,
            version=version,
            pkg_dir=pkg_dir,
            source="user",
        )
        if not result.ok and not in_place:
            remove_tree(pkg_dir, ignore_errors=True)
        return result
    except Exception as exc:
        logger.warning("local install of '%s' rejected: %s", plugin_name, exc)
        if staging is not None:
            remove_tree(staging, ignore_errors=True)
        if not in_place and target is not None:
            remove_tree(target, ignore_errors=True)
        return InstallResult(False, plugin_name, reason=str(exc))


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
                remove_tree(target)
        else:
            logger.warning("package path for '%s' escapes the plugin root; not deleting", plugin_name)
    except Exception:
        logger.warning("could not remove the package directory for '%s'", plugin_name, exc_info=True)
    return removed

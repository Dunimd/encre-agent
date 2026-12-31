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
import importlib.util
import os
import sys
import tomllib
from pathlib import Path
from typing import Any
from encre.logging_config import get_logger
from encre.plugins.manifest import MANIFEST_FILENAME as _MANIFEST_FILENAME
from encre.plugins.manifest import DeclarativePlugin as _DeclarativePlugin
from encre.plugins.manifest import load_manifest as _load_manifest
from encre.plugins.types import EncrePlugin, PluginManifest, PluginSource, PluginState
from encre.plugins.manifest import is_valid_plugin_name as _is_valid_plugin_name
from ._discovery_common_part import (
    _EA_ENTRY_POINT_GROUP,
    _EA_PACKAGE_DIR_PREFIXES,
    _ENTRY_POINT_GROUP,
    _ProcessLazyPlugin,
    _static_plugin_meta,
)

logger = get_logger("encre.plugins")


class _PluginDiscoveryLoaderMixin:
    def _guarded_ea_load(self, pkg: Any, plugin_name: str) -> Any:
        """Explicit host-policy local opt-in load for a confirmed PENDING EA package."""
        self._enforce_sdk(
            str(getattr(pkg, "pkg_dir", "") or ""), PluginSource.INSTALLED, plugin_name
        )
        return self._import_ea_plugin_code(pkg)

    def _instantiate_ea_plugin(self, pkg: Any) -> Any:
        """Instantiate a trust- and digest-verified bundled EA plugin in the host.

        Packages not verified against the host shipped source (or HMAC trust
        store) and byte digest, or declaring tier ``user``, never have their
        code imported in the host here, regardless of ``pyproject.toml``.
        """
        from encre.plugins.ea_scan import TIER_USER, is_trusted_ea_package

        pkg_dir = Path(pkg.pkg_dir)
        if getattr(pkg, "tier", TIER_USER) == TIER_USER or not is_trusted_ea_package(
            pkg_dir, str(getattr(pkg, "tier", TIER_USER) or "")
        ):
            raise RuntimeError(
                f"Refusing in-process instantiation of non-bundled EA package "
                f"'{getattr(pkg, 'name', pkg_dir.name)}' (bundled trust/integrity not verified)"
            )
        label = str(getattr(pkg, "name", "") or pkg_dir.name)
        self._enforce_sdk(str(pkg_dir), PluginSource.BUNDLED, label)
        from encre.plugins.sdk_guard import enforce

        violations = enforce(str(pkg_dir), strict=False, plugin=label)
        if violations:
            logger.warning(
                "Bundled EA package '%s' reported %d non-blocking SDK violation(s)",
                label,
                len(violations),
            )
        return self._import_ea_plugin_code(pkg)

    @staticmethod
    def _import_ea_plugin_code(pkg: Any) -> Any:
        """Verify, import and instantiate an EA package under a guard policy.

        Delegates to the shared explicit loader (no ``sys.path`` injection or
        ambient lookup; imports serialised inside the loader) and wraps both
        module execution and factory invocation in a minimal ``guard`` scope.
        """
        from encre.plugins._ea_loader import load_ea_plugin_from_package
        from encre.plugins.ea_scan import TIER_USER

        verify_bundled = getattr(pkg, "tier", TIER_USER) != TIER_USER
        return load_ea_plugin_from_package(pkg, verify_bundled=verify_bundled)

    def _discover_directory(
        self,
        dir_path: str,
        source: PluginSource,
        *,
        skip_ea_packages: bool = False,
    ) -> None:
        """Scan a directory for plugin packages and single-file plugins.

        ``skip_ea_packages`` skips the directory names owned by the EA package
        scanner (:mod:`encre.plugins.ea_scan`).  It must be set for that
        scanner's install root: two scanners over one tree used to fight --
        the EA scan registers a market-installed package as PENDING (its code
        never imported), then this generic scan imported the same package
        eagerly and replaced the shell with a ``DISCOVERED`` instance that no
        activation path picks up, so the plugin stayed invisible forever.
        """
        path = Path(dir_path).expanduser().resolve()
        if not path.is_dir():
            return
        skip_prefixes = _EA_PACKAGE_DIR_PREFIXES if skip_ea_packages else ()

        for entry in sorted(path.iterdir()):
            if entry.name.startswith("."):
                continue
            if entry.is_dir():
                if entry.name.startswith(skip_prefixes):
                    continue
                self._load_plugin_from_dir(entry, source)
            elif entry.suffix == ".py" and entry.stem != "__init__":
                self._load_plugin_from_file(entry, source)

    def _may_run_in_host(self, manifest: PluginManifest, source: PluginSource) -> bool:
        """True when plugin code from *source* may be imported in this process."""
        from encre.plugins.transport import effective_allow_local

        if source in (PluginSource.BUNDLED, PluginSource.MANDATORY) or str(source) in (
            "bundled",
            "mandatory",
        ):
            return True
        return effective_allow_local(manifest)

    def _register_process_shell(
        self,
        manifest: PluginManifest,
        source: PluginSource,
        *,
        scan_target: str = "",
    ) -> bool:
        """Register an out-of-process lazy shell without importing plugin code."""
        from encre.plugins.sdk_guard import PluginRejected

        manifest.source = source
        manifest.transport = "process"
        if not manifest.pkg_dir:
            manifest.pkg_dir = str(Path(scan_target).resolve().parent) if scan_target else ""
        name = manifest.name
        try:
            self._enforce_sdk(scan_target or manifest.pkg_dir, source, name)
        except PluginRejected as exc:
            logger.warning("Plugin '%s' rejected by SDK guard: %s", name, exc)
            self._failed[name] = str(exc)
            return False
        shell = _ProcessLazyPlugin(manifest)
        self.register(shell)
        if self._plugins.get(name) is shell:
            logger.info(
                "Registered out-of-process plugin shell '%s' (transport=process, code unimported)",
                name,
            )
            return True
        return False

    @staticmethod
    def _apply_static_meta(manifest: PluginManifest, meta: dict[str, Any]) -> None:
        """Overlay AST-extracted literal metadata onto *manifest* (no code execution)."""
        for field in (
            "name",
            "version",
            "description",
            "display_name",
            "icon",
            "author",
            "license",
            "activation",
        ):
            value = meta.get(field)
            if isinstance(value, str) and value:
                if field != "name" or _is_valid_plugin_name(value):
                    setattr(manifest, field, value)
        for field in (
            "provides_tools",
            "provides_skills",
            "provides_hooks",
            "provides_backends",
            "provides_connectors",
            "provides_agent",
            "permissions",
            "tags",
            "activation_events",
            "co_authors",
        ):
            value = meta.get(field)
            if isinstance(value, list):
                setattr(manifest, field, list(value))
        for field in ("engines", "contributes", "danger_levels"):
            value = meta.get(field)
            if isinstance(value, dict):
                setattr(manifest, field, dict(value))

    def _load_plugin_from_dir(self, path: Path, source: PluginSource) -> None:
        """Load a plugin from a directory (declarative-first, 9.1 dual track).

        Trusted (bundled/mandatory) code keeps the original host-import
        behaviour.  Third-party code is NEVER imported or instantiated in the
        host here: it registers an inert out-of-process shell whose code runs
        in a process worker on activation (or on its activation event).
        """
        manifest_file = path / _MANIFEST_FILENAME
        if not manifest_file.is_file() and (path / "manifest.json").is_file():
            manifest_file = path / "manifest.json"
        plugin_file = path / "plugin.py"
        init_file = path / "__init__.py"

        if manifest_file.is_file():
            manifest = _load_manifest(manifest_file)
            if manifest is not None:
                manifest.source = source
                if not manifest.pkg_dir:
                    manifest.pkg_dir = str(path)
                if plugin_file.exists():
                    if self._may_run_in_host(manifest, source):
                        if not manifest.is_lazy:
                            before = set(self._plugins)
                            self._load_module_from_file(str(plugin_file), path.stem, source)
                            for new_name in set(self._plugins) - before:
                                self._merge_manifest(self._plugins[new_name].manifest, manifest)
                            return
                        if self._states.get(manifest.name) == PluginState.ACTIVATED:
                            return
                        self._lazy[manifest.name] = (path, source, manifest)
                        self.register(_DeclarativePlugin(manifest, path))
                        self._states[manifest.name] = PluginState.LAZY
                        logger.info(
                            "Lazy plugin '%s' registered (static contributions only)", manifest.name
                        )
                        return
                    json_name = manifest.name
                    self._apply_static_meta(manifest, _static_plugin_meta(plugin_file))
                    manifest.name = json_name
                    if not manifest.factory:
                        manifest.factory = "plugin:create_plugin"
                    manifest.module_file = "plugin.py"
                    manifest.pkg_dir = str(path)
                    # register() places activation_events manifests into LAZY
                    # (_lazy_registered); emit_activation_event then calls
                    # activate() -> process transport without host imports.
                    self._register_process_shell(manifest, source, scan_target=str(path))
                    return
                # Purely declarative package: no plugin.py to execute.  Host
                # activation only touches declarative data (and never imports
                # untrusted hook/backend refs -- enforced in activation.py).
                manifest.transport = (
                    "local" if self._may_run_in_host(manifest, source) else manifest.transport
                )
                self.register(_DeclarativePlugin(manifest, path))
                logger.info(
                    "Declarative plugin '%s' loaded from %s/%s",
                    manifest.name,
                    getattr(source, "value", source),
                    path.stem,
                )
                return

        if plugin_file.exists():
            self._load_module_from_file(str(plugin_file), path.stem, source)
        elif init_file.exists():
            self._load_plugin_package(str(path), source)
        elif (path / "pyproject.toml").is_file():
            self._load_packaged_plugin(path, source)

    def _load_packaged_plugin(self, path: Path, source: PluginSource) -> None:
        """Load an installed-style package directory (pyproject + module).

        Untrusted packages register an out-of-process shell from static
        pyproject/AST metadata after ``sdk_guard`` passes; only bundled or
        host-policy-authorised packages are imported in this process.
        """
        pyproject = path / "pyproject.toml"
        target = ""
        module_name = ""
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        except Exception as exc:
            self._failed[path.name] = f"invalid pyproject.toml: {exc}"
            return
        project = data.get("project") if isinstance(data, dict) else {}
        project = project if isinstance(project, dict) else {}
        tool_section = data.get("tool") if isinstance(data, dict) else {}
        tool_ea = tool_section.get("ea", {}) if isinstance(tool_section, dict) else {}
        tool_ea = tool_ea if isinstance(tool_ea, dict) else {}
        eps = project.get("entry-points", {})
        targets = (
            (eps.get(_EA_ENTRY_POINT_GROUP) or eps.get(_ENTRY_POINT_GROUP))
            if isinstance(eps, dict)
            else None
        )
        if isinstance(targets, dict):
            target = next((str(v) for v in targets.values() if isinstance(v, str)), "")
        if ":" in target:
            module_name = target.split(":", 1)[0]
        if not module_name:
            for child in sorted(path.iterdir()):
                if child.is_dir() and (child / "plugin.py").is_file():
                    module_name = f"{child.name}.plugin"
                    break
        if not module_name:
            return
        factory_name = target.split(":", 1)[1] if ":" in target else "create_plugin"
        factory_target = target if ":" in target else f"{module_name}:{factory_name}"

        if not self._may_run_in_host(
            PluginManifest(name=str(project.get("name") or path.name), version="0"), source
        ):
            project_name = str(project.get("name") or path.name)
            if not _is_valid_plugin_name(project_name):
                self._failed[str(path.name)] = f"invalid plugin name {project_name!r}"
                return
            authors = project.get("authors")
            author = str(tool_ea.get("author") or "")
            co_authors: list[str] = []
            if isinstance(authors, list) and authors:
                first_author = authors[0]
                if not author:
                    if isinstance(first_author, dict):
                        author = str(first_author.get("name") or "")
                    elif isinstance(first_author, str):
                        author = first_author
                for extra in authors[1:]:
                    if isinstance(extra, dict):
                        name = str(extra.get("name") or extra.get("email") or "").strip()
                    elif isinstance(extra, str):
                        name = extra.strip()
                    else:
                        name = ""
                    if name:
                        co_authors.append(name)
            declared_co_authors = tool_ea.get("co_authors")
            if isinstance(declared_co_authors, list):
                co_authors = [
                    str(item).strip() for item in declared_co_authors if str(item).strip()
                ]
            license_raw = project.get("license")
            license_text = str(
                tool_ea.get("license")
                or (
                    license_raw.get("text", "")
                    if isinstance(license_raw, dict)
                    else license_raw or ""
                )
            )
            static_py = path.joinpath(*module_name.split(".")).with_suffix(".py")
            meta = _static_plugin_meta(static_py) if static_py.is_file() else {}
            manifest = PluginManifest(
                name=project_name,
                version=str(project.get("version") or "0.0.0"),
                description=str(project.get("description") or tool_ea.get("description") or ""),
                display_name=str(tool_ea.get("display_name") or ""),
                icon=str(tool_ea.get("icon") or ""),
                author=author,
                co_authors=co_authors,
                license=license_text,
                source=source,
                tier=str(tool_ea.get("tier") or "user"),
                tags=[str(t) for t in (tool_ea.get("tags") or []) if isinstance(t, str)],
                engines={
                    str(k): str(v)
                    for k, v in (tool_ea.get("engines") or project.get("engines") or {}).items()
                }
                if isinstance(tool_ea.get("engines") or project.get("engines"), dict)
                else {},
                activation=str(tool_ea.get("activation") or "deferred"),
                activation_events=[
                    str(e) for e in (tool_ea.get("activation_events") or []) if isinstance(e, str)
                ],
                permissions=[
                    str(p) for p in (tool_ea.get("permissions") or []) if isinstance(p, str)
                ],
                factory=factory_target,
                pkg_dir=str(path),
            )
            self._apply_static_meta(manifest, meta)
            manifest.name = project_name
            if tool_ea.get("activation_events"):
                manifest.activation_events = [str(e) for e in tool_ea["activation_events"]]
            if isinstance(tool_ea.get("contributes"), dict) and tool_ea["contributes"]:
                manifest.contributes = dict(tool_ea["contributes"])
            for key in (
                "provides_tools",
                "provides_skills",
                "provides_hooks",
                "provides_backends",
                "provides_connectors",
                "provides_agent",
                "permissions",
            ):
                if isinstance(tool_ea.get(key), list) and tool_ea[key]:
                    setattr(manifest, key, list(tool_ea[key]))
            for key in ("resources", "ui_permissions", "danger_levels", "resource_limits"):
                if isinstance(tool_ea.get(key), dict) and tool_ea[key]:
                    setattr(manifest, key, dict(tool_ea[key]))
            if tool_ea.get("activation"):
                manifest.activation = str(tool_ea["activation"])
            manifest.transport = "process"
            manifest.module_file = (
                ""
                if all(part.isidentifier() for part in module_name.split("."))
                else str(Path(*module_name.split(".")).with_suffix(".py"))
            )
            self._register_process_shell(manifest, source, scan_target=str(path))
            return

        path_str = str(path)
        try:
            self._enforce_sdk(str(path), source, str(path.name))
            from encre.plugins._ea_loader import (
                bundled_import_guard_kwargs,
                load_module_explicit,
            )
            from encre.sandbox import guard as _guard

            with _guard.use_policy(**bundled_import_guard_kwargs(path, str(path.name))):
                module = load_module_explicit(path, module_name, fresh=True)
                factory = getattr(module, factory_name, None)
                if not callable(factory):
                    factory = getattr(module, "create_plugin", None)
                if not callable(factory):
                    raise RuntimeError(f"{module_name} has no {factory_name}() factory")
                plugin = factory()
            if not isinstance(plugin, EncrePlugin):
                raise RuntimeError(f"{module_name}:{factory_name}() did not return an EncrePlugin")
            plugin.manifest.source = source
            plugin.manifest.pkg_dir = path_str
            self.register(plugin)
            logger.info(
                "Loaded packaged plugin '%s' from %s/%s",
                plugin.manifest.name,
                getattr(source, "value", source),
                path.name,
            )
        except Exception as exc:
            logger.warning("Failed to load packaged plugin '%s': %s", path.name, exc)
            self._failed[path.name] = str(exc)

    @staticmethod
    def _merge_manifest(target: PluginManifest, overrides: PluginManifest) -> None:
        """Fill empty fields of a code-built manifest from the JSON one.

        The JSON manifest is authoritative for anything the code manifest
        leaves at its default — otherwise declarations like
        ``activation``/``transport``/``danger_levels`` in
        ``encre-plugin.json`` would be silently ignored on the hybrid track.
        """
        if not target.description:
            target.description = overrides.description
        if not target.author:
            target.author = overrides.author
        if not target.co_authors:
            target.co_authors = list(overrides.co_authors)
        if not target.icon:
            target.icon = overrides.icon
        if not target.homepage:
            target.homepage = overrides.homepage
        for field in ("email", "repository", "docs"):
            if not getattr(target, field, ""):
                setattr(target, field, getattr(overrides, field, ""))
        if not target.tags:
            target.tags = overrides.tags
        if not target.activation_events:
            target.activation_events = overrides.activation_events
        if not target.permissions:
            target.permissions = overrides.permissions
        if not target.requires_bins:
            target.requires_bins = list(overrides.requires_bins)
        if not target.binaries:
            target.binaries = list(overrides.binaries)
        if not target.bootstrap:
            target.bootstrap = list(overrides.bootstrap)
        if not target.bin_probes:
            target.bin_probes = dict(overrides.bin_probes)
        if not target.env:
            target.env = dict(overrides.env)
        if not target.auth:
            target.auth = dict(overrides.auth)
        if not target.engines:
            target.engines = overrides.engines
        if not target.contributes:
            target.contributes = overrides.contributes
        if not target.tools_meta:
            target.tools_meta = overrides.tools_meta
        if not target.danger_levels:
            target.danger_levels = overrides.danger_levels
        if not target.resources:
            target.resources = overrides.resources
        if not target.ui_permissions:
            target.ui_permissions = overrides.ui_permissions
        if target.activation == "deferred":
            target.activation = overrides.activation
        if getattr(target, "transport", "local") == "local" and overrides.transport:
            target.transport = overrides.transport
        if not getattr(target, "endpoint", "") and overrides.endpoint:
            target.endpoint = overrides.endpoint
        if not getattr(target, "resource_limits", None):
            target.resource_limits = overrides.resource_limits
        if getattr(target, "tier", "user") == "user":
            target.tier = overrides.tier
        for field in (
            "provides_tools",
            "provides_skills",
            "provides_rules",
            "provides_hooks",
            "provides_backends",
            "provides_connectors",
            "provides_agent",
        ):
            if not getattr(target, field, None):
                setattr(target, field, getattr(overrides, field, None))

    def _load_plugin_from_file(self, path: Path, source: PluginSource) -> None:
        """Load a single-file plugin module from ``path``."""
        self._load_module_from_file(str(path), path.stem, source)

    def _load_plugin_package(self, package_path: str, source: PluginSource) -> None:
        """Load a plugin package via its ``__init__.py`` (in-process only when trusted)."""
        path = Path(package_path)
        probe = PluginManifest(name=path.stem, version="0", source=source, pkg_dir=package_path)
        if not self._may_run_in_host(probe, source):
            meta = _static_plugin_meta(path / "__init__.py")
            name = str(meta.get("name") or path.stem)
            manifest = PluginManifest(
                name=name if _is_valid_plugin_name(name) else path.stem,
                version=str(meta.get("version") or "0.0.0"),
                source=source,
                factory=":create_plugin",
                module_file="__init__.py",
                pkg_dir=str(path),
            )
            self._apply_static_meta(manifest, meta)
            manifest.name = name if _is_valid_plugin_name(name) else path.stem
            self._register_process_shell(manifest, source, scan_target=str(path))
            return
        try:
            self._enforce_sdk(package_path, source, path.stem)
            spec = importlib.util.spec_from_file_location(
                f"encre_plugin_{path.stem}",
                os.path.join(package_path, "__init__.py"),
            )
            if spec is None or spec.loader is None:
                return
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            spec._initializing = False
            self._extract_plugin(module, path.stem, source)
        except Exception as e:
            logger.warning("Failed to load plugin package '%s': %s", package_path, e)
            self._failed[path.stem] = str(e)

    def _enforce_sdk(self, path: str, source: PluginSource, plugin: str) -> None:
        """Refuse a plugin that bypasses the plugin SDK (static scan, never imports)."""
        strict = source not in (PluginSource.BUNDLED, PluginSource.MANDATORY)
        if not strict:
            return
        from encre.plugins.sdk_guard import enforce

        enforce(path, strict=True, plugin=plugin)

    def _load_module_from_file(self, filepath: str, name: str, source: PluginSource) -> None:
        """Load an arbitrary module file (process shell for untrusted code)."""
        file_path = Path(filepath)
        probe = PluginManifest(name=name, version="0", source=source, pkg_dir=str(file_path.parent))
        if not self._may_run_in_host(probe, source):
            meta = _static_plugin_meta(file_path)
            manifest = PluginManifest(
                name=name,
                version=str(meta.get("version") or "0.0.0"),
                source=source,
                pkg_dir=str(file_path.resolve().parent),
                module_file=file_path.name,
                factory=f"{file_path.stem}:create_plugin"
                if file_path.stem.isidentifier()
                else ":create_plugin",
            )
            self._apply_static_meta(manifest, meta)
            if not _is_valid_plugin_name(manifest.name):
                logger.warning(
                    "Skipping plugin with invalid name %r from %s", manifest.name, filepath
                )
                self._failed[name] = f"invalid plugin name {manifest.name!r}"
                return
            self._register_process_shell(manifest, source, scan_target=str(file_path))
            return
        try:
            self._enforce_sdk(filepath, source, name)
            spec = importlib.util.spec_from_file_location(f"encre_plugin_{name}", filepath)
            if spec is None or spec.loader is None:
                return
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            spec._initializing = False
            self._extract_plugin(module, name, source)
        except Exception as e:
            logger.warning("Failed to load plugin '%s' from '%s': %s", name, filepath, e)
            self._failed[name] = str(e)

    def _extract_plugin(self, module: Any, name: str, source: PluginSource) -> None:
        """Find a plugin inside a loaded module and register it.

        Tries, in order: a subclass of :class:`EncrePlugin`, a plugin
        instance attribute, and finally a ``create_plugin()`` factory.
        """
        # Look for a class that extends EncrePlugin
        for attr_name in dir(module):
            attr = getattr(module, attr_name)
            if isinstance(attr, type) and issubclass(attr, EncrePlugin) and attr is not EncrePlugin:
                plugin = attr()
                plugin.manifest.source = source
                if not plugin.manifest.pkg_dir and getattr(module, "__file__", None):
                    plugin.manifest.pkg_dir = str(Path(module.__file__).resolve().parent)
                self.register(plugin)
                logger.info("Loaded plugin '%s' from %s/%s", plugin.manifest.name, source.value, name)
                return
        # Look for a plugin instance
        for attr_name in dir(module):
            attr = getattr(module, attr_name)
            if isinstance(attr, EncrePlugin):
                attr.manifest.source = source
                if not attr.manifest.pkg_dir and getattr(module, "__file__", None):
                    attr.manifest.pkg_dir = str(Path(module.__file__).resolve().parent)
                self.register(attr)
                return
        # Look for a create_plugin() factory
        if hasattr(module, "create_plugin"):
            try:
                plugin = module.create_plugin()
                if isinstance(plugin, EncrePlugin):
                    plugin.manifest.source = source
                    if not plugin.manifest.pkg_dir and getattr(module, "__file__", None):
                        plugin.manifest.pkg_dir = str(Path(module.__file__).resolve().parent)
                    self.register(plugin)
                    return
            except Exception as e:
                # A failing factory is a real plugin failure — surface it
                # instead of silently dropping the plugin.
                logger.warning("create_plugin() failed for plugin '%s': %s", name, e)
                self._failed[name] = str(e)

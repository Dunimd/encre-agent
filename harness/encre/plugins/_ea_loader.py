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

from __future__ import annotations

__doc__ = """Explicit, ``sys.path``-free loader for EA plugin packages.

Packages are loaded straight from their verified ``pkg_dir`` via
``importlib.util.spec_from_file_location`` with ``submodule_search_locations``
pointing at the package's own directory.  Never appended to ``sys.path`` and
never resolved through ambient ``sys.path`` lookup, so a sibling directory
cannot shadow a legitimate bundled package's top-level module.  Bytecode is
re-verified (for bundled packages) immediately before import and both module
top-level execution and the plugin factory run inside a minimal ``guard``
policy scope.
"""


import importlib
import importlib.machinery
import importlib.util
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from encre.logging_config import get_logger

logger = get_logger("encre.plugins.ea_loader")

_IMPORT_LOCK = threading.RLock()


def _is_within_dir(file_path: str | None, directory: Path) -> bool:
    if not file_path:
        return False
    try:
        real_file = Path(file_path).resolve()
        real_dir = directory.resolve()
        return real_file == real_dir or real_dir in real_file.parents
    except (OSError, ValueError):
        return False


def _module_entry(pkg_dir: Path, top: str) -> tuple[Path, list[str] | None]:
    """Resolve ``top`` strictly inside *pkg_dir* (never via ``sys.path``)."""
    pkg_init = pkg_dir / top / "__init__.py"
    if pkg_init.is_file():
        resolved = pkg_init.resolve()
        return resolved, [str(resolved.parent)]
    mod_py = pkg_dir / f"{top}.py"
    if mod_py.is_file():
        return mod_py.resolve(), None
    raise ImportError(f"module {top!r} not found inside package directory {pkg_dir}")


def _module_location(mod: Any) -> str | None:
    file_path = getattr(mod, "__file__", None)
    if file_path:
        return str(file_path)
    locations = getattr(mod, "__path__", None)
    if locations:
        return str(next(iter(locations), "")) or None
    return None


def load_module_explicit(pkg_dir: Path, module_name: str, *, fresh: bool = True) -> Any:
    """Load *module_name* explicitly from *pkg_dir* without touching ``sys.path``.

    Top-level package ``__path__`` is anchored to ``pkg_dir`` so absolute
    intra-package imports (``from ea_tool_x.tool import ...``) resolve inside
    the same package directory rather than searching ``sys.path``.  Execution
    of module top-level code happens here and inherits the caller's context
    (including any active ``guard.use_policy`` scope).
    """
    if not module_name or not all(part.isidentifier() for part in module_name.split(".")):
        raise ImportError(f"Invalid plugin module name: {module_name!r}")
    base_dir = Path(pkg_dir).resolve()
    if not base_dir.is_dir():
        raise ImportError(f"Plugin package directory does not exist: {base_dir}")
    top = module_name.split(".", 1)[0]
    entry_path, search_locs = _module_entry(base_dir, top)

    with _IMPORT_LOCK:
        existing = sys.modules.get(top)
        same_location = (
            existing is not None
            and _is_within_dir(_module_location(existing), base_dir)
            and (
                Path(_module_location(existing) or entry_path).resolve() == entry_path
                or Path(str(_module_location(existing))).resolve().parent == entry_path.parent
            )
        )
        if existing is None or not same_location or fresh:
            if existing is not None and (not same_location or fresh):
                for cached in list(sys.modules):
                    if cached != top and not cached.startswith(f"{top}."):
                        continue
                    mod_file = _module_location(sys.modules.get(cached))
                    if not same_location or cached == top or _is_within_dir(mod_file, base_dir):
                        sys.modules.pop(cached, None)
            spec = importlib.util.spec_from_file_location(
                top,
                str(entry_path),
                submodule_search_locations=list(search_locs) if search_locs is not None else None,
            )
            if spec is None or spec.loader is None:
                raise ImportError(f"cannot build import spec for {entry_path}")
            module = importlib.util.module_from_spec(spec)
            module.__file__ = str(entry_path)
            prev = sys.modules.get(top)
            sys.modules[top] = module
            importlib.invalidate_caches()
            try:
                # Execute the exact bytes read here — no .pyc cache or
                # re-opening between hashing/verification and execution.
                source_bytes = entry_path.read_bytes()
                code = compile(source_bytes, str(entry_path), "exec", dont_inherit=True)
                # Freeze the verified module's code identities before its
                # top-level code runs so guard frame attribution accepts this
                # loader-created module (and rejects lookalike replacements).
                from encre.sandbox import guard as _guard

                _guard._register_verified_module(module, code=code)
                exec(code, module.__dict__)
                # Match CPython importlib's post-load marker so guard frame
                # attribution accepts this verified loader module.
                spec._initializing = False
            except BaseException:
                for cached in list(sys.modules):
                    if cached != top and cached.startswith(f"{top}."):
                        sys.modules.pop(cached, None)
                if prev is not None:
                    sys.modules[top] = prev
                else:
                    sys.modules.pop(top, None)
                raise

        if module_name == top:
            return sys.modules[top]
        # ``sys.modules[top]`` now points at *base_dir* and its ``__path__``
        # is ``pkg_dir/<top>``, so submodule import never consults ``sys.path``
        # for the top-level package.
        return importlib.import_module(module_name)


def bundled_import_guard_kwargs(pkg_dir: Path, plugin_name: str) -> dict[str, Any]:
    """Minimal write/network scope for loading byte-verified bundled packages."""
    from encre.plugins.state import plugin_data_dir

    roots = [str(plugin_data_dir(plugin_name)), tempfile.gettempdir()]
    return {
        "writable_roots": roots,
        "plugin_root": "",
        "network_patterns": {},
        "network_default": "deny",
        "allowed_commands": (),
    }


def untrusted_import_guard_kwargs(pkg: Any, pkg_dir: Path, plugin_name: str) -> dict[str, Any]:
    """Minimal guard scope for a confirmed untrusted EA package's local import."""
    from encre.plugins._transport_part import guard_policy_kwargs_for

    tool_ea = getattr(pkg, "tool_ea", {}) or {}
    if not isinstance(tool_ea, dict):
        tool_ea = {}
    resources = tool_ea.get("resources")
    permissions = tool_ea.get("permissions")
    pseudo = SimpleNamespace(
        name=plugin_name,
        pkg_dir=str(pkg_dir),
        permissions=list(permissions) if isinstance(permissions, (list, tuple)) else [],
        resources=dict(resources) if isinstance(resources, dict) else {},
    )
    return guard_policy_kwargs_for(pseudo, plugin_name)


def load_ea_plugin_from_package(pkg: Any, *, verify_bundled: bool, factory: str = "") -> Any:
    """Verify, import and instantiate an EA package factory under a guard policy.

    When ``verify_bundled`` is True, ``pkg_dir`` must pass
    :func:`encre.plugins.ea_scan.is_trusted_ea_package` (ledger + on-disk bytes
    bound to the host shipped source or HMAC trust store) immediately before
    any byte of its code is executed.  When False (explicit user confirmation
    for local execution only), ``sdk_guard`` strict mode runs first and the
    import + factory run under the filtered resource guard policy.
    """
    from encre.plugins import ea_scan
    from encre.sandbox import guard

    pkg_dir = Path(pkg.pkg_dir).resolve()
    plugin_name = str(getattr(pkg, "name", "") or pkg_dir.name)
    factory_target = factory or str(getattr(pkg, "factory_target", "") or "")
    module_path, _, attr = factory_target.partition(":")
    if not module_path:
        module_path = str(getattr(pkg, "module_name", "") or "")
    if not module_path:
        raise RuntimeError(f"EA package '{plugin_name}' declares no factory module")

    if verify_bundled:
        if not ea_scan.is_trusted_ea_package(pkg_dir, str(getattr(pkg, "tier", "") or "")):
            raise RuntimeError(
                f"Refusing in-process load of EA package '{plugin_name}': "
                "bundled trust or integrity verification failed"
            )
        guard_kwargs = bundled_import_guard_kwargs(pkg_dir, plugin_name)
    else:
        from encre.plugins.sdk_guard import enforce as _enforce_sdk

        _enforce_sdk(str(pkg_dir), strict=True, plugin=plugin_name)
        guard_kwargs = untrusted_import_guard_kwargs(pkg, pkg_dir, plugin_name)

    with guard.use_policy(**guard_kwargs):
        module = load_module_explicit(pkg_dir, module_path, fresh=True)
        plugin_factory = getattr(module, attr) if attr else module
        return plugin_factory()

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

__doc__ = """Plugin lifecycle handlers: install, uninstall, enable and disable.

Every install path lands under ``<data_dir>/plugins/``, the root the
``encre.plugins.ea_scan`` directory scanner reads, as a standard EA Python
plugin package (``pyproject.toml`` + an importable ``ea_*`` module exposing a
``create_plugin`` factory + its static payload).  Two install routes feed it:

* manual configuration (sub-agent / MCP server) is converted by
  :mod:`encre.plugins.packaging` into a standard Python package;
* uploaded archives (a wheel, a standard EA Python package zip, a plain skill
  zip holding ``SKILL.md``, or a legacy ``encre-plugin.json`` zip) are
  installed or converted by
  :func:`encre.plugins.packaging.install_uploaded_package`.

Standard packages are tier ``user``, so discovery registers them PENDING and
the install click itself confirms activation (the only point where plugin code
is imported) -- identical to the market-install flow.  After install the
lifecycle snapshot + UI sync are broadcast so every renderer updates
immediately.  Uninstalling removes the package directory from whichever root
contains it, drops it from the registry (deactivating first when needed) and
broadcasts again.

Code in an installed package is NOT imported during install -- discovery keeps
third-party plugins inert until the dynamic-authorisation flow approves them,
exactly like directory-scanned plugins.
"""


import asyncio
import contextlib
from pathlib import Path
from typing import Any

from encre_agent.server.protocol import (
    ClientGetPluginReadme,
    ClientMarketInstall,
    ClientPluginDisable,
    ClientPluginEnable,
    ClientPluginAuthClear,
    ClientPluginAuthGet,
    ClientPluginAuthLoginCancel,
    ClientPluginAuthLoginPoll,
    ClientPluginAuthLoginStart,
    ClientPluginAuthSave,
    ClientPluginConfigure,
    ClientPluginInstall,
    ClientPluginInstallAgent,
    ClientPluginInstallConnector,
    ClientPluginSystemGetSettings,
    ClientPluginSystemSetAutoActivate,
    ClientPluginUninstall,
)
from encre.plugins.guard import run_plugin_operation
from encre.logging_config import get_logger

logger = get_logger(__name__)


def _log_resync_failure(task: asyncio.Future[Any]) -> None:
    """Surface a background resync failure instead of losing it on the task.

    :meth:`PluginHandlers._resync_agent_plugins` already swallows its own
    errors, so this only catches a cancellation or an unexpected escape; the
    callback exists so such an exception is never left unretrieved.

    Args:
        task: The background resync task that just finished.
    """
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        logger.warning("background agent resync failed: %s", exc)


def _user_plugins_dir() -> Path:
    """Return the user-level plugin install root, creating it if absent.

    Returns:
        The ``<data_dir>/plugins`` directory, created on demand.
    """
    from encre.plugins.packaging import plugins_root

    return plugins_root()


def _plugin_project_dirs() -> list[Path]:
    """Return every directory root a plugin package may live in.

    Returns:
        The user plugin root plus the project-local ``.encre/plugins`` root.
    """
    roots = [_user_plugins_dir()]
    project = (Path("./.encre/plugins/")).resolve()
    roots.append(project)
    return roots


def _find_plugin_dir(name: str, pkg_dir: str = "") -> Path | None:
    """Locate the installed directory of plugin *name*.

    Args:
        name: The plugin's manifest name.
        pkg_dir: The registry's discovered package directory, when known.

    Returns:
        The installed package directory, or ``None`` when not found.
    """
    if pkg_dir:
        candidate = Path(pkg_dir)
        if candidate.is_dir():
            return candidate
    for root in _plugin_project_dirs():
        if not root.is_dir():
            continue
        candidate = root / name
        if candidate.is_dir():
            return candidate
        # Central-repository installs unpack into ea-plugin-<name> (the scanner prefix; the manifest name is the bare <name>).
        candidate = root / f"ea-plugin-{name}"
        if candidate.is_dir():
            return candidate
        # The directory name may differ from the manifest name (e.g. a zip
        # "myplugin-1.0.0.zip" unpacks to "myplugin-1.0.0"); scan manifests to match.
        for entry in sorted(root.iterdir()):
            if not entry.is_dir() or entry.name.startswith("."):
                continue
            manifest = entry / "encre-plugin.json"
            if not manifest.is_file():
                continue
            try:
                import json

                data = json.loads(manifest.read_text(encoding="utf-8"))
                if data.get("name") == name:
                    return entry
            except Exception:
                continue
    return None


#: Largest README the About tab pulls in one frame -- the tab is a page of
#: prose, not a file browser, so anything bigger is reported rather than read.
_MAX_PLUGIN_README_BYTES = 256 * 1024


def _read_plugin_readme(pkg_dir: Path) -> str:
    """Read a plugin package's root README, case-insensitively.

    A package's About sheet is the ``README.md`` at its root; publishers spell
    the name in every casing (``README.md``, ``readme.markdown``), so the
    directory listing is scanned rather than one exact path probed.

    Args:
        pkg_dir: The plugin package's installed directory.

    Returns:
        The README text, ``""`` when the package ships none (the tab then
        shows a quiet "nothing here" note instead of an error).
    """
    try:
        if not pkg_dir.is_dir():
            return ""
        for entry in sorted(pkg_dir.iterdir()):
            if not entry.is_file():
                continue
            if entry.name.lower() not in ("readme.md", "readme.markdown"):
                continue
            if entry.stat().st_size > _MAX_PLUGIN_README_BYTES:
                return ""
            return entry.read_text("utf-8", errors="replace")
    except OSError:
        return ""
    return ""


def _read_wheel_module_readme(name: str) -> str:
    """Read the README shipped inside an installed wheel's module directory.

    Central-repository installs are wheels: the package lands under its
    importable module name (``site-packages/ea_skill_…``), invisible to the
    plugin-root scan.  The plugin's ``ea.plugins`` entry point names that
    module, so the metadata registry is walked and each matching module
    directory probed for a README; the first non-empty sheet wins.

    Args:
        name: The plugin's manifest name (the entry point's name).

    Returns:
        The README text, ``""`` when nothing importable ships one.
    """
    try:
        import importlib.util
        from importlib.metadata import entry_points

        for ep in entry_points(group="ea.plugins"):
            if ep.name != name:
                continue
            module = ep.value.split(".")[0]
            spec = importlib.util.find_spec(module)
            locations = getattr(spec, "submodule_search_locations", None) if spec else None
            if not locations:
                continue
            body = _read_plugin_readme(Path(next(iter(locations))))
            if body:
                return body
    except Exception:
        return ""
    return ""


def _read_catalog_readme(name: str) -> str:
    """Fall back to the central index's README copy for the plugin.

    The ea-cwh index pins each published plugin's README so the store front
    can introduce a plugin the machine has not installed yet.

    Args:
        name: The plugin's manifest name in the index.

    Returns:
        The indexed README text, ``""`` when the index is absent or silent.
    """
    try:
        from encre_agent.market_catalog import catalog_entry

        entry = catalog_entry(name) or {}
        return str(entry.get("readme") or "")[:_MAX_PLUGIN_README_BYTES]
    except Exception:
        return ""


class PluginHandlers:
    """Plugin install/uninstall handlers.

    Mixed into :class:`encre_agent.transport.ws.EncreWSHandler`; holds no state of
    its own and uses ``_manager``, ``_send`` and the plugin broadcast helpers
    from the composed handler.

    Lifecycle: stateless, constructed once per server.
    """

    async def _h_plugin_install(self, ws: Any, msg: ClientPluginInstall) -> None:
        """Install an uploaded archive as a plugin package.

        Four upload shapes are recognised and all land under
        ``<data_dir>/plugins/`` (the root the ``encre.plugins.ea_scan``
        directory scanner reads) as standard EA Python packages:

        * a ``.whl`` wheel (or any zip carrying ``.dist-info``) whose
          ``entry_points.txt`` declares exactly one ``ea.plugins`` entry;
        * a zip that already IS a standard package (root
          ``pyproject.toml`` + an ``ea.plugins`` entry point);
        * a plain skill zip holding a ``SKILL.md`` tree, converted into a
          generated standard package;
        * a legacy declarative ``encre-plugin.json`` zip, converted into a
          generated standard package carrying its skills / MCP servers /
          sub-agents.

        Archive parsing and installation live in the base layer
        :func:`encre.plugins.packaging.install_uploaded_package`.

        After the package lands, the shared registry re-discovers it
        (tier ``user`` → PENDING), the install click records the ledger
        entry and confirms activation -- the only point where plugin code
        is imported -- and a lifecycle snapshot plus a UI sync are
        broadcast so every connected renderer updates without a
        reconnect.

        Args:
            ws: The originating connection, used for the success and error
                reply frames.
            msg: The client message carrying ``data_b64`` (zip payload) and
                an optional ``filename`` (disambiguates wheels).

        Returns:
            None.  Every outcome is reported to the client as a frame:
            ``plugin_installed`` on success, ``plugin_install_error`` on any
            failure.

        Raises:
            Nothing escapes.  Any validation or I/O error is converted into
            the error frame, so a malformed upload can never take down the
            handler.  A failed activation rolls the ledger entry back.
        """
        from encre import shared_plugin_registry_raw

        registry = shared_plugin_registry_raw()
        try:
            from encre.plugins.packaging import install_uploaded_package

            result = await run_plugin_operation(
                "plugin installation",
                install_uploaded_package,
                registry,
                msg.data_b64,
                msg.filename or "",
            )
            if not result.ok:
                raise ValueError(f"plugin '{result.plugin_name}' failed to install: {result.reason}")
            plugin_name = result.plugin_name
            logger.info("installed '%s' from upload", plugin_name)
            self._schedule_agent_resync(mcp_changed=True)
            await self.broadcast_plugin_changed(registry.snapshot_states())
            await self.broadcast_plugin_ui_sync()
            await self._send(ws, "plugin_installed", name=plugin_name)
        except Exception as e:
            logger.error("failed: %s", e)
            await self._send(ws, "plugin_install_error", message=str(e))

    async def _h_market_install(self, ws: Any, msg: ClientMarketInstall) -> None:
        """Install a catalogue plugin by name (market one-click install).

        Two sources, in order.  A plugin already discovered locally (it
        ships with the app or lives in a scanned plugin root) installs by
        writing its ``installed.json`` ledger entry and running it through
        the dynamic-authorisation activation path
        (:meth:`PluginRegistry.confirm_activation` imports pending code
        only now, re-verifies integrity, then activates).  A plugin known
        only to the central index (ea-cwh catalog) is first pip-installed
        pinned to the index version with sha256 artifact verification
        (:func:`encre.market_catalog.install_from_index`), then follows the
        exact same ledger + activation path -- clicking Install IS the user
        approval, and a failed activation rolls the ledger entry back.
        Replies ``market_installed`` / ``market_install_error``.

        Args:
            ws: The originating connection, used for the reply frames.
            msg: The client message carrying the plugin ``name`` and an
                optional ``version``.

        Returns:
            None.  Every outcome is reported to the client as a frame.
        """
        from encre import shared_plugin_registry_raw

        registry = shared_plugin_registry_raw()
        name = msg.name
        try:
            if not name:
                raise ValueError("missing plugin name")
            if registry.is_builtin(name):
                raise ValueError(f"'{name}' is a built-in plugin: it cannot be replaced; update the harness instead")
            want_version = (msg.version or "").strip()
            if want_version:
                # An explicit release picked from the version history:
                # bypasses the update check and installs exactly that version
                # through the same digest-verified path.
                manifest = await self._install_from_central_index(registry, name, want_version)
                if manifest is None:
                    raise ValueError(f"plugin '{name}' has no version '{want_version}' in the catalogue")
            else:
                manifest = registry.get_manifest(name)
                if manifest is None:
                    await run_plugin_operation("plugin discovery", registry.discover_all)
                    manifest = registry.get_manifest(name)
                if manifest is not None:
                    # Installed-but-stale: when the index pins a newer version
                    # this click means UPDATE, so pull the pinned wheel instead
                    # of re-activating the copy sitting on disk.
                    from encre_agent.market_catalog import has_update

                    if await run_plugin_operation("market update check", has_update, name, str(manifest.version or "")):
                        manifest = (await self._install_from_central_index(registry, name)) or manifest
                if manifest is None:
                    manifest = await self._install_from_central_index(registry, name)
                if manifest is None:
                    raise ValueError(f"plugin '{name}' is not in the catalogue")
            pkg_dir = str(getattr(manifest, "pkg_dir", "") or "")
            if pkg_dir:
                from encre.plugins.package_deps import install_package_dependencies

                await run_plugin_operation(
                    "plugin dependency installation",
                    install_package_dependencies,
                    pkg_dir,
                    name,
                )
            registry.record_installed(
                name,
                str(manifest.version or "0.0.0"),
                source="market",
                pkg_dir=str(getattr(manifest, "pkg_dir", "") or ""),
            )
            if not await run_plugin_operation(
                "plugin activation",
                registry.confirm_activation,
                name,
                host=registry.default_host_dict(),
            ):
                registry.record_uninstalled(name)
                reason = registry.list_failed().get(name, "activation failed")
                raise ValueError(f"plugin '{name}' failed to activate: {reason}")
            self._schedule_agent_resync(mcp_changed=True)
            await self.broadcast_plugin_changed(registry.snapshot_states())
            await self.broadcast_plugin_ui_sync()
            await self._send(ws, "market_installed", name=name)
        except Exception as e:
            logger.error("failed: %s", e)
            await self._send(ws, "market_install_error", name=name, message=str(e))

    async def _install_from_central_index(self, registry: Any, name: str, version: str = "") -> Any:
        """Install a central-repository plugin and return its manifest.

        Args:
            registry: The shared plugin registry (re-discovered after the
                pip install so the new entry point is picked up).
            name: Catalog plugin name from the market frame.
            version: Optional exact release to install from the entry's
                version history; empty installs the newest pinned one.  An
                unknown version returns ``None`` (the caller raises).

        Returns:
            The discovered ``PluginManifest``, or ``None`` when the index
            knows nothing under this name (the caller raises).

        Raises:
            Exception: pip/download/hash failures propagate verbatim into
                the ``market_install_error`` reply.
        """
        from encre_agent.market_catalog import catalog_entry, install_from_index

        entry = await run_plugin_operation("market catalog lookup", catalog_entry, name)
        if entry is None:
            return None
        version = (version or "").strip()
        if version:
            rel = next(
                (r for r in entry.get("releases") or [] if isinstance(r, dict) and str(r.get("version")) == version),
                None,
            )
            if rel is None:
                return None
            entry = {**entry, "version": version, "artifacts": rel.get("artifacts") or {}}
        await run_plugin_operation("market plugin installation", install_from_index, entry)
        await run_plugin_operation("plugin discovery", registry.discover_all)
        return registry.get_manifest(name)

    @staticmethod
    def _plugin_auth_manifest(name: str) -> Any:
        from encre import shared_plugin_registry

        if not name:
            raise ValueError("plugin name is required")
        # Plugin discovery runs in the background after the first client
        # snapshot; using the raw registry here made opening the login card
        # during warmup (or for a newly deployed package) fail with
        # "plugin '<name>' not found".  Resolve through the populated shared
        # registry, which waits for the single-flight discovery pass, and
        # rescan once on a miss for packages added after that pass.
        registry = shared_plugin_registry()
        manifest = registry.get_manifest(name)
        if manifest is None:
            discover = getattr(registry, "discover_all", None)
            if callable(discover):
                discover(wait=False)
                manifest = registry.get_manifest(name)
        if manifest is None:
            raise ValueError(f"plugin '{name}' not found")
        return manifest

    async def _h_plugin_auth_get(self, ws: Any, msg: ClientPluginAuthGet) -> None:
        """Return the masked auth declaration + live status for one plugin."""
        try:
            from encre.plugins.auth import auth_status

            manifest = await asyncio.to_thread(self._plugin_auth_manifest, msg.name)
            status = await asyncio.to_thread(auth_status, manifest, refresh=msg.refresh)
        except ValueError as exc:
            await self._send(ws, "plugin_auth_error", name=msg.name, message=str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - convert to protocol error
            logger.error("failed for '%s': %s", msg.name, exc)
            await self._send(ws, "plugin_auth_error", name=msg.name, message="auth status lookup failed")
            return
        await self._send(ws, "plugin_auth_loaded", name=msg.name, status=status)

    async def _h_plugin_auth_save(self, ws: Any, msg: ClientPluginAuthSave) -> None:
        """Persist credential fields, materialise the CLI copy, refresh state."""
        try:
            from encre.plugins.auth import set_auth_config

            manifest = await asyncio.to_thread(self._plugin_auth_manifest, msg.name)
            status = await asyncio.to_thread(
                set_auth_config,
                manifest,
                msg.values,
                method_id=msg.method_id or None,
            )
        except ValueError as exc:
            await self._send(ws, "plugin_auth_error", name=msg.name, message=str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - convert to protocol error
            logger.error("failed for '%s': %s", msg.name, exc)
            await self._send(ws, "plugin_auth_error", name=msg.name, message="auth save failed")
            return
        await self._send(ws, "plugin_auth_saved", name=msg.name, status=status)
        with contextlib.suppress(Exception):
            from encre import shared_plugin_registry_raw

            registry = shared_plugin_registry_raw()
            await self.broadcast_plugin_changed(registry.snapshot_states())

    async def _h_plugin_auth_clear(self, ws: Any, msg: ClientPluginAuthClear) -> None:
        """Logout and remove the encrypted Encre credential copy."""
        try:
            from encre.plugins.auth import cancel_plugin_login_sessions, clear_auth_config

            manifest = await asyncio.to_thread(self._plugin_auth_manifest, msg.name)
            await cancel_plugin_login_sessions(msg.name)
            status = await asyncio.to_thread(clear_auth_config, manifest)
        except ValueError as exc:
            await self._send(ws, "plugin_auth_error", name=msg.name, message=str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - convert to protocol error
            logger.error("failed for '%s': %s", msg.name, exc)
            await self._send(ws, "plugin_auth_error", name=msg.name, message="auth clear failed")
            return
        await self._send(ws, "plugin_auth_cleared", name=msg.name, status=status)
        with contextlib.suppress(Exception):
            from encre import shared_plugin_registry_raw

            registry = shared_plugin_registry_raw()
            await self.broadcast_plugin_changed(registry.snapshot_states())

    async def _h_plugin_auth_login_start(self, ws: Any, msg: ClientPluginAuthLoginStart) -> None:
        """Start one declared interactive login method (device-code flow)."""
        try:
            from encre.plugins.auth import start_login_session

            manifest = await asyncio.to_thread(self._plugin_auth_manifest, msg.name)
            session = await start_login_session(manifest, msg.method_id, msg.options)
        except ValueError as exc:
            await self._send(ws, "plugin_auth_error", name=msg.name, message=str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - convert to protocol error
            logger.error("failed for '%s': %s", msg.name, exc)
            await self._send(ws, "plugin_auth_error", name=msg.name, message="login start failed")
            return
        await self._send(ws, "plugin_auth_login_state", name=msg.name, session=session)

    async def _h_plugin_auth_login_poll(self, ws: Any, msg: ClientPluginAuthLoginPoll) -> None:
        """Return the current snapshot of an interactive login session."""
        from encre.plugins.auth import poll_login_session

        session = poll_login_session(msg.name, msg.session_id)
        if session is None:
            await self._send(ws, "plugin_auth_error", name=msg.name, message="login session not found")
            return
        await self._send(ws, "plugin_auth_login_state", name=msg.name, session=session)
        if session.get("state") == "success":
            with contextlib.suppress(Exception):
                from encre import shared_plugin_registry_raw

                registry = shared_plugin_registry_raw()
                await self.broadcast_plugin_changed(registry.snapshot_states())

    async def _h_plugin_auth_login_cancel(self, ws: Any, msg: ClientPluginAuthLoginCancel) -> None:
        """Cancel one active interactive login session."""
        try:
            from encre.plugins.auth import cancel_login_session

            session = await cancel_login_session(msg.name, msg.session_id)
        except Exception as exc:  # noqa: BLE001 - convert to protocol error
            logger.error("failed for '%s': %s", msg.name, exc)
            await self._send(ws, "plugin_auth_error", name=msg.name, message="login cancel failed")
            return
        if session is None:
            await self._send(ws, "plugin_auth_error", name=msg.name, message="login session not found")
            return
        await self._send(ws, "plugin_auth_login_state", name=msg.name, session=session)

    async def _h_plugin_configure(self, ws: Any, msg: ClientPluginConfigure) -> None:
        """Persist one plugin capability switch and make it effective live.

        Resource/surface switches are read by the CLI grant resolver and the
        Python runtime guard on every use; an already-activated plugin is
        restarted so its worker OS sandbox is re-created with the new grants
        and the engine grant table is re-pushed.
        """
        try:
            from encre.plugins.options import set_option_enabled

            changed = set_option_enabled(msg.name, msg.kind, msg.key, msg.enabled)
            if changed and msg.kind in ("resource", "surface"):
                from encre import shared_plugin_registry_raw

                registry = shared_plugin_registry_raw()
                if msg.name in registry.list_activated():

                    def _restart() -> bool:
                        registry.deactivate(msg.name)
                        return bool(registry.activate(msg.name))

                    if not await run_plugin_operation("plugin reconfiguration", _restart):
                        logger.warning(
                            "plugin '%s' failed to reactivate with updated grants",
                            msg.name,
                        )
        except ValueError as exc:
            logger.warning("rejected: %s", exc)
            await self._send(ws, "plugin_config_error", message=str(exc))
        except Exception as exc:
            logger.error("failed: %s", exc)

    async def _h_plugin_uninstall(self, ws: Any, msg: ClientPluginUninstall) -> None:
        """Uninstall a plugin by name, removing both its registry entry and files.

        Delegates the whole teardown to the canonical
        :func:`encre.plugins.packaging.uninstall_package` (deactivate,
        unregister, ledger removal, package-directory cleanup) and broadcasts
        the resulting lifecycle snapshot and UI sync.

        Args:
            ws: The originating connection, used for the success and error
                reply frames.
            msg: The client message carrying the plugin ``name``.

        Returns:
            None.  Reports ``plugin_uninstalled`` on success or
            ``plugin_uninstall_error`` on failure.

        Raises:
            Nothing escapes; every failure is converted into the error frame.

        Note:
            Registry removal precedes directory deletion deliberately: removing
            the directory first would leave any loaded plugin code holding a
            reference into files that are about to disappear.  If the name is
            neither registered nor installed anywhere, an error is raised rather
            than silently succeeding.
        """

        from encre import shared_plugin_registry_raw

        registry = shared_plugin_registry_raw()
        name = msg.name
        try:
            if not name:
                raise ValueError("missing plugin name")
            if registry.is_builtin(name):
                raise ValueError(f"plugin '{name}' is built in: it cannot be uninstalled; use plugin_reload to update it")
            if registry.get_manifest(name) is None:
                raise ValueError(f"plugin '{name}' is not installed")
            from encre.plugins.packaging import uninstall_package

            removed_registry = await run_plugin_operation(
                "plugin uninstall",
                uninstall_package,
                registry,
                name,
            )
            if not removed_registry:
                raise ValueError(f"plugin '{name}' is not installed")
            logger.info("uninstalled %s", name)
            self._schedule_agent_resync(mcp_changed=True)
            await self.broadcast_plugin_changed(registry.snapshot_states())
            await self.broadcast_plugin_ui_sync()
            await self._send(ws, "plugin_uninstalled", name=name)
        except Exception as e:
            logger.error("failed: %s", e)
            await self._send(ws, "plugin_uninstall_error", name=name, message=str(e))

    async def _h_get_plugin_readme(self, ws: Any, msg: ClientGetPluginReadme) -> None:
        """Reply with a plugin package's own README text.

        Three sources are tried in order -- the installed plugin directory,
        an installed wheel's module directory, and the central index's
        pinned copy -- so a plugin introduces itself whether it is unpacked,
        wheel-installed, or merely browsable in the store front.  A plugin
        with none of the three answers with an empty body -- the About tab
        renders a quiet note, not an error.

        Args:
            ws: The connection to answer.
            msg: The client message carrying the plugin ``name``.

        Returns:
            None.  Sends ``plugin_readme`` with the README body.
        """
        name = (msg.name or "").strip()
        try:
            if not name:
                raise ValueError("missing plugin name")
            from encre import shared_plugin_registry

            manifest = shared_plugin_registry().get_manifest(name)
            pkg_dir = await asyncio.to_thread(_find_plugin_dir, name, str(getattr(manifest, "pkg_dir", "") or ""))
            body = await asyncio.to_thread(_read_plugin_readme, pkg_dir) if pkg_dir else ""
            if not body:
                body = await asyncio.to_thread(_read_wheel_module_readme, name)
            if not body:
                body = await asyncio.to_thread(_read_catalog_readme, name)
            await self._send(ws, "plugin_readme", name=name, body=body)
        except Exception as e:
            logger.error('failed: %s', e)
            await self._send(ws, "plugin_readme", name=name, body="", error=str(e))

    # -- Enable / disable (persisted in installed.json) ---------------------

    def _schedule_agent_resync(self, mcp_changed: bool = False) -> None:
        """Reconcile the live agent with the registry without blocking the reply.

        ``reload_plugins`` re-imports every package and ``reconnect_mcp``
        performs a network handshake, so awaiting them before the
        acknowledgement left the client sitting on its progress bar for
        seconds after an enable/disable/uninstall.  The registry already holds
        the new state, so the reply and the lifecycle broadcast go out first
        and the agent catches up in the background.

        Rapid events (enable then disable within a second) coalesce into one
        drain pass instead of racing two concurrent reloads against the
        agent's tool list.

        Args:
            mcp_changed: Whether the plugin change may have altered the set of
                MCP servers, requiring a reconnect.
        """
        self._resync_pending = True
        self._resync_mcp_changed = getattr(self, "_resync_mcp_changed", False) or mcp_changed
        running = getattr(self, "_resync_task", None)
        if running is not None and not running.done():
            # A drain is already in flight; it re-checks the flag after each
            # pass, so the newest change is applied without a second reload.
            return
        self._resync_task = asyncio.ensure_future(self._drain_agent_resync())
        self._resync_task.add_done_callback(_log_resync_failure)

    async def _drain_agent_resync(self) -> None:
        """Apply ``_resync_agent_plugins`` until no lifecycle change is pending.

        ``_resync_agent_plugins`` swallows its own failures, so the loop always
        reaches the point where the pending flag is clear.
        """
        while getattr(self, "_resync_pending", False):
            self._resync_pending = False
            mcp_changed = getattr(self, "_resync_mcp_changed", False)
            self._resync_mcp_changed = False
            await self._resync_agent_plugins(mcp_changed=mcp_changed)

    async def _resync_agent_plugins(self, mcp_changed: bool = False) -> None:
        """Push the current plugin activation set into the live agent.

        Re-runs the agent's plugin loader so tool/skill/MCP/sub-agent
        injections reconcile against the registry; reconnects MCP when the
        plugin-provided server set may have changed.  Best-effort: a
        session-less server must not break the lifecycle broadcast.

        Args:
            mcp_changed: Whether the plugin change may have altered the set of
                MCP servers, requiring a reconnect.
        """
        try:
            info = self._get_or_create_session()
            self._manager.touch(info.session_id)
            info.agent.reload_plugins()
            if mcp_changed:
                await info.agent.reconnect_mcp()
        except Exception as e:
            logger.warning("agent resync failed: %s", e)

    async def _h_plugin_enable(self, ws: Any, msg: ClientPluginEnable) -> None:
        """Enable an installed plugin and make its features live.

        Persists ``enabled=True`` and activates the plugin when needed; if
        activation fails the switch is rolled back and ``plugin_enable_error``
        reports the real reason.  Replies ``plugin_enabled`` or
        ``plugin_enable_error``.

        Args:
            ws: The originating connection, used for the reply frames.
            msg: The client message carrying the plugin ``name``.

        Returns:
            None.  Every outcome is reported to the client as a frame.
        """
        from encre import shared_plugin_registry_raw

        registry = shared_plugin_registry_raw()
        name = msg.name
        try:
            if not name:
                raise ValueError("missing plugin name")
            if registry.is_builtin(name):
                raise ValueError(f"plugin '{name}' is built in: it is always active and cannot be enabled/disabled")
            if not await run_plugin_operation(
                "plugin enable",
                registry.set_plugin_enabled,
                name,
                True,
            ):
                reason = registry.list_failed().get(name) or "not installed or activation failed"
                raise ValueError(f"plugin '{name}' could not be enabled: {reason}")
            self._schedule_agent_resync(mcp_changed=True)
            await self.broadcast_plugin_changed(registry.snapshot_states())
            await self.broadcast_plugin_ui_sync()
            await self._send(ws, "plugin_enabled", name=name)
        except Exception as e:
            logger.error("failed: %s", e)
            await self._send(ws, "plugin_enable_error", name=name, message=str(e))

    async def _h_plugin_disable(self, ws: Any, msg: ClientPluginDisable) -> None:
        """Disable an installed plugin and deactivate it immediately.

        Persists ``enabled=False`` so it stays off across restarts; disabling
        withdraws all of its tools/skills/UI.  Replies ``plugin_disabled`` or
        ``plugin_disable_error``.

        Args:
            ws: The originating connection, used for the reply frames.
            msg: The client message carrying the plugin ``name``.

        Returns:
            None.  Every outcome is reported to the client as a frame.
        """
        from encre import shared_plugin_registry_raw

        registry = shared_plugin_registry_raw()
        name = msg.name
        try:
            if not name:
                raise ValueError("missing plugin name")
            if registry.is_builtin(name):
                raise ValueError(f"plugin '{name}' is built in: it is always active and cannot be enabled/disabled")
            if not await run_plugin_operation(
                "plugin disable",
                registry.set_plugin_enabled,
                name,
                False,
            ):
                raise ValueError(f"plugin '{name}' is not installed")
            self._schedule_agent_resync(mcp_changed=True)
            await self.broadcast_plugin_changed(registry.snapshot_states())
            await self.broadcast_plugin_ui_sync()
            await self._send(ws, "plugin_disabled", name=name)
        except Exception as e:
            logger.error("failed: %s", e)
            await self._send(ws, "plugin_disable_error", name=name, message=str(e))

    async def _h_plugin_system_get_settings(self, ws: Any, _msg: ClientPluginSystemGetSettings) -> None:
        """Send the global plugin-system settings (auto-activation switch)."""
        from encre import shared_plugin_registry_raw

        registry = shared_plugin_registry_raw()
        try:
            await self._send(
                ws,
                "plugin_system_settings",
                auto_activate=registry.plugin_system_auto_activate(),
            )
        except Exception as e:
            logger.error("failed: %s", e)
            await self._send(ws, "plugin_system_settings_error", message=str(e))

    async def _h_plugin_system_set_auto_activate(self, ws: Any, msg: ClientPluginSystemSetAutoActivate) -> None:
        """Set the global auto-activation switch for the plugin system.

        One switch controls every non-built-in plugin: turning it on
        activates all enabled eligible plugins now and at startup; turning it
        off deactivates every active non-built-in plugin and keeps them out
        of automatic activation (built-ins remain mandatory).  Replies
        ``plugin_system_settings`` or ``plugin_system_settings_error``.
        """
        from encre import shared_plugin_registry_raw

        registry = shared_plugin_registry_raw()
        auto = bool(msg.auto_activate)
        try:
            await run_plugin_operation(
                "plugin auto-activation switch",
                registry.set_plugin_system_auto_activate,
                auto,
            )
            self._schedule_agent_resync(mcp_changed=True)
            await self.broadcast_plugin_changed(registry.snapshot_states())
            await self.broadcast_plugin_ui_sync()
            await self._send(ws, "plugin_system_settings", auto_activate=auto)
        except Exception as e:
            logger.error("failed: %s", e)
            await self._send(ws, "plugin_system_settings_error", message=str(e))

    # -- Unified install pipeline: spec plugins (connector / agent) ---------

    async def _h_plugin_install_connector(self, ws: Any, msg: ClientPluginInstallConnector) -> None:
        """Install a connector *as a plugin* through the unified pipeline.

        One handler covers both connector subtypes: ``msg.connector_kind``
        selects ``im`` or ``mcp`` and is validated by
        :func:`encre.plugins.packaging.connector_spec`.  The generated package
        manifest records one canonical ``provides_connectors`` descriptor with
        that ``kind``, so the loader injects it into the matching subtype
        runtime (for ``mcp``: ``config.mcp_servers``) and drops it again when
        the plugin is disabled or uninstalled.  ``install_package`` performs
        write → discover → ledger → activation.  Replies
        ``plugin_installed_connector`` or ``plugin_install_connector_error``.

        Args:
            ws: The originating connection, used for the reply frames.
            msg: The client message carrying connector kind, name and config.

        Returns:
            None.  Every outcome is reported to the client as a frame.
        """
        from encre import connector_spec, install_package, shared_plugin_registry_raw

        registry = shared_plugin_registry_raw()
        try:
            kind = (msg.connector_kind or "").strip().lower()
            if kind not in ("im", "mcp"):
                raise ValueError(f"unsupported connector kind '{msg.connector_kind}'")
            name = (msg.name or "").strip()
            if not name:
                raise ValueError(f"missing {kind} connector name")
            owner = registry.connector_owner_plugin(kind, name)
            if owner:
                raise ValueError(
                    f"{kind} connector '{name}' is provided by plugin '{owner}': it belongs "
                    "to that plugin package and cannot be installed as a separate plugin"
                )
            if kind == "mcp" and (not isinstance(msg.config, dict) or not msg.config):
                raise ValueError("missing MCP connector config")
            spec = connector_spec(kind, name, msg.config, source="user")
            result = await run_plugin_operation("connector plugin installation", install_package, registry, spec)
            if not result.ok:
                raise ValueError(result.reason or f"plugin '{spec.plugin_name}' install failed")
            self._schedule_agent_resync(mcp_changed=(kind == "mcp"))
            await self.broadcast_plugin_changed(registry.snapshot_states())
            await self.broadcast_plugin_ui_sync()
            await self._send(
                ws,
                "plugin_installed_connector",
                connector_kind=kind,
                name=name,
            )
        except Exception as e:
            logger.error("failed: %s", e)
            await self._send(
                ws,
                "plugin_install_connector_error",
                connector_kind=msg.connector_kind,
                name=msg.name,
                message=str(e),
            )

    async def _h_plugin_install_agent(self, ws: Any, msg: ClientPluginInstallAgent) -> None:
        """Install a sub-agent *as a plugin* through the unified pipeline.

        The manual route: the sub-agent definition is converted by
        :func:`encre.plugins.packaging.agent_spec` into a standard EA Python
        plugin package whose manifest records ``provides_agent`` so the loader
        appends it to ``config.sub_agents``, alongside the main agent and
        never altering its identity.  ``install_package`` performs
        write → discover → ledger → activation.  Replies
        ``plugin_installed_agent`` or ``plugin_install_agent_error``.

        Args:
            ws: The originating connection, used for the reply frames.
            msg: The client message carrying the ``agent`` definition.

        Returns:
            None.  Every outcome is reported to the client as a frame.
        """
        from encre import agent_spec, install_package, shared_plugin_registry_raw

        registry = shared_plugin_registry_raw()
        try:
            agent = msg.agent if isinstance(msg.agent, dict) else {}
            name = str(agent.get("name", "")).strip()
            if not name:
                raise ValueError("sub-agent definition requires a 'name'")
            spec = agent_spec(agent, source="user")
            result = await run_plugin_operation("agent plugin installation", install_package, registry, spec)
            if not result.ok:
                raise ValueError(result.reason or f"plugin '{spec.plugin_name}' install failed")
            self._schedule_agent_resync(mcp_changed=False)
            await self.broadcast_plugin_changed(registry.snapshot_states())
            await self.broadcast_plugin_ui_sync()
            await self._send(ws, "plugin_installed_agent", name=name)
        except Exception as e:
            logger.error("failed: %s", e)
            await self._send(ws, "plugin_install_agent_error", name="", message=str(e))

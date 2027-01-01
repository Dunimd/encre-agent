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

__doc__ = """Skills domain handlers: enable, install, uninstall, update.

Owns the client-message domain for the user-skill lifecycle: turning skills
on and off, installing a skill from markdown or a zip, uninstalling one, and
re-saving its contents. :class:`SkillsHandlers` is mixed into
:class:`encre_agent.transport.ws.EncreWSHandler` and backs the ``ClientUpdateSkills``
/ ``ClientInstallSkill`` / ``ClientUninstallSkill`` / ``ClientUpdateSkill``
entries of that handler's ``_DISPATCH`` table.

Every skill is stored as a declarative plugin package under the user plugin
root: installing a skill writes ``skill-<name>/SKILL.md`` plus an
``encre-plugin.json`` manifest whose ``contributes.skills`` points at that
``SKILL.md``. The shared plugin registry is re-scanned after every write and
``info.agent.reload_plugins()`` re-registers the skill, so the skill registry
always matches the packages on disk. Because the registry is shared across
sessions, a skill installed from one window is available everywhere.

The catalogue (:meth:`SkillsHandlers._build_skills_list`) filters the registry
to the skills the user installed themselves. Bundled skills, hidden skills and
auto-generated artifacts are excluded; ``user``/``project`` and ``managed``
skills are listed. The list is primed on demand because the registry is
normally filled by the startup plugin warmup -- without that a client pulling
config before warmup completes would see an empty ``available_skills`` list.

The install path accepts three input shapes in a fixed order: a zip file on
disk, a base64-encoded zip inline in the message body, or plain ``SKILL.md``
text. Uninstall and update resolve the providing plugin package by name, so the
pipeline stays uniform across all three operations.

Public API:

- :class:`SkillsHandlers`
- :func:`_find_skill_root`
- :func:`_is_auto_generated_skill`
"""

import asyncio
import base64
import contextlib
import io
import os
import re
from encre.capabilities.fs import remove_tree, write_text
import zipfile
from pathlib import Path
from typing import Any

from encre.plugins.guard import run_plugin_operation
from encre.logging_config import get_logger
from encre_agent.server.protocol import (
    ClientGetSkillDetail,
    ClientGetSkillFile,
    ClientInstallSkill,
    ClientUninstallSkill,
    ClientUpdateSkill,
    ClientUpdateSkills,
)

logger = get_logger(__name__)


def _resolve_skill(registry: Any, name: str) -> Any:
    """Find a registered skill by the name a manifest declares.

    The registry normalises skill names per spec (lowercase, hyphens, no
    underscores), while a plugin manifest may still declare the original file
    stem (``tool-generate_image``). The lookup tries the exact name first and
    then a hyphen/underscore-agnostic comparison, so a manifest's underscored
    stem always resolves to its registered skill.
    """
    skills = dict(getattr(registry, "_skills", {}) or {})
    key = (name or "").strip()
    if not key:
        return None
    hit = skills.get(key)
    if hit is not None:
        return hit
    norm = key.lower().replace("_", "-")
    for candidate, skill in skills.items():
        if str(candidate).strip().lower().replace("_", "-") == norm:
            return skill
    return None


def _resolve_installed_plugin_skill(name: str) -> Any:
    """Resolve a skill from an installed plugin manifest, even while disabled.

    The shared skill registry only carries contributions of activated plugins,
    but the plugin market still advertises the skills of an installed plugin
    that is currently disabled.  Reading one of those skill documents is a
    read-only inspection, so resolve it from the matching manifest's packaged
    ``contributes.skills`` and let its description/body/files stay visible.
    """
    wanted = str(name or "").strip().lower().replace("_", "-")
    if not wanted:
        return None
    from encre import shared_plugin_registry_raw
    from encre.plugins.cli_readiness import manifest_for_skill
    from encre.plugins.manifest import load_manifest_skills

    manifest = manifest_for_skill(name, registry=shared_plugin_registry_raw())
    if manifest is None:
        return None
    for skill in load_manifest_skills(manifest) or ():
        skill_name = str(getattr(skill, "name", "") or "").strip().lower().replace("_", "-")
        if skill_name == wanted:
            return skill
    return None


#: Upper bound on a single skill file the reader will load into one frame.
#: The desktop reader is not a general file browser; a document beyond this
#: size is reported instead of being read partially.
_MAX_SKILL_FILE_BYTES = 256 * 1024


def _list_skill_files(skill: Any) -> list[str]:
    """Return every file of one skill's own directory, skill-relative.

    ``SKILL.md`` is excluded because the reader already displays it as the
    entry page; this list shows what else the package carries (``references/``
    subpages, templates, scripts). Dot-files and ``__pycache__`` are build
    noise and are filtered out.

    Args:
        skill: The registry's ``BundledSkillDefinition``; its ``file_path`` is
            the absolute path of the skill's ``SKILL.md``.

    Returns:
        A sorted list of forward-slashed relative paths, empty when the skill
        has no directory on disk.
    """
    file_path = getattr(skill, "file_path", "") or ""
    if not file_path:
        return []
    path = Path(file_path)
    # A flat document (``skills/<name>.md``) has no dedicated directory: its
    # parent is shared with sibling skills, so walking it would list other
    # skills' documents as if they belonged to this one.
    if path.name.upper() != "SKILL.MD":
        return []
    root = path.parent
    try:
        if not root.is_dir():
            return []
        names: list[str] = []
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(root)
            if any(part.startswith(".") or part == "__pycache__" for part in rel.parts):
                continue
            if rel.as_posix() == "SKILL.md":
                continue
            names.append(rel.as_posix())
        return sorted(names)
    except OSError:
        return []


def _read_skill_file(root: Path, rel: str) -> dict[str, Any]:
    """Read one text file inside a skill directory, confined to that directory.

    Args:
        root: The skill's own directory that the read must stay within.
        rel: The client-supplied path, relative to ``root``.

    Returns:
        ``{"content": ..., "path": <normalized relative>}`` on success, or
        ``{"content": "", "error": ...}`` when the path escapes ``root``, the
        file is missing or oversized, or the payload is not text.
    """
    try:
        resolved_root = root.resolve()
        # Links may use Windows separators on any platform; normalize to POSIX
        # before resolving so ``references\\guide.md`` stays inside the skill.
        rel = rel.replace("\\", "/")
        target = (resolved_root / rel).resolve()
        if not str(target).startswith(str(resolved_root) + os.sep):
            return {"content": "", "error": "path escapes the skill directory"}
        if not target.is_file():
            return {"content": "", "error": "file not found"}
        if target.stat().st_size > _MAX_SKILL_FILE_BYTES:
            return {"content": "", "error": "file is too large to display"}
        raw = target.read_text("utf-8")
        content = raw
        # A document whose leading bytes are the frontmatter fence is plaintext;
        # any other content is ciphertext at rest and is decrypted best-effort.
        if not raw.startswith("---"):
            from encre_agent.crypto import decrypt

            with contextlib.suppress(Exception):
                content = decrypt(raw)
        return {"content": content, "path": target.relative_to(resolved_root).as_posix()}
    except (UnicodeDecodeError, OSError):
        return {"content": "", "error": "not a text file"}


def _find_skill_root(extracted_dir: str) -> str | None:
    """Locate the directory that directly holds a ``SKILL.md``.

    Zip packages are not trusted to place the skill files at the archive
    root: most archives wrap them in a single top-level folder, and some do
    not. The install path therefore locates the marker file by walking the
    tree instead of assuming a fixed layout.

    Args:
        extracted_dir: The temporary directory the archive was unpacked into.

    Returns:
        The absolute path of the directory containing ``SKILL.md``, or
        ``None`` when no marker file is present anywhere in the tree.

    Note:
        Directories whose name starts with a dot are pruned in place, so VCS
        metadata shipped inside a package can neither be matched nor copied
        out. The marker comparison is case-insensitive because the file is
        normally ``SKILL.md`` but zips produced on case-insensitive
        filesystems may spell it differently.
    """
    for root, dirs, files in os.walk(extracted_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            if f.upper() == "SKILL.MD":
                return root
    return None


# Directory under ``<data dir>/skills`` that the skill-evolution subsystem
# uses for its own generated artifacts.
_AUTO_GENERATED_DIR = "auto_generated"


def _is_auto_generated_skill(skill: Any) -> bool:
    """Report whether *skill* is an artifact of the skill-evolution subsystem.

    Auto-generated skills live under ``<data dir>/skills/auto_generated`` and
    declare ``source: auto_generated`` in their frontmatter, yet the registry
    registers them as :class:`SkillSource.USER` because provenance follows the
    directory that was walked rather than the frontmatter. Both markers are
    checked, so the catalogue stays correct if either one changes.

    Args:
        skill: A registered skill exposing ``metadata`` and ``file_path``.

    Returns:
        ``True`` when the skill is auto-generated.

    Note:
        Hiding these from the settings panel is presentation only: the skill
        stays registered and invocable. The panel is a catalogue of skills the
        user installed, and mixed-in generated artifacts would make it
        impossible to tell which entries are user-removable.
    """
    metadata = getattr(skill, "metadata", None)
    if isinstance(metadata, dict):
        marker = str(metadata.get("source") or "")
        if marker.startswith("auto_generated"):
            return True
    file_path = str(getattr(skill, "file_path", "") or "")
    if file_path:
        parts = file_path.replace("\\", "/").split("/")
        if _AUTO_GENERATED_DIR in parts[:-1]:
            return True
    return False


def _active_plugin_skill_names(agent: Any) -> set[str] | None:
    """Collect the skill names declared by live skill plugins.

    Every skill is a plugin contribution now: a skill package is a plugin
    whose manifest lists it under ``provides.skills``. A contribution is only
    live while its plugin is installed, enabled and activated, so the
    catalogue is built from that lifecycle snapshot instead of the raw skill
    registry (which still carries legacy hand-written skills, remnants of
    disabled plugins and build-time internals).

    Args:
        agent: The session agent owning ``plugin_registry``.

    Returns:
        The set of skill names provided by installed, enabled and activated
        plugins, or ``None`` when no plugin registry is available to ask.
    """
    registry = getattr(agent, "plugin_registry", None)
    if registry is None or not hasattr(registry, "snapshot_states"):
        return None
    try:
        states = registry.snapshot_states()
    except Exception:
        return None
    names: set[str] = set()
    for entry in states or []:
        if not isinstance(entry, dict):
            continue
        if entry.get("installed") is False or entry.get("enabled") is False:
            continue
        if entry.get("state") != "activated":
            continue
        provides = entry.get("provides")
        raw_skills = provides.get("skills") if isinstance(provides, dict) else None
        for raw in raw_skills or []:
            if isinstance(raw, str):
                skill_name = raw
            elif isinstance(raw, dict):
                skill_name = str(raw.get("name") or "")
            else:
                skill_name = ""
            skill_name = skill_name.strip()
            if skill_name:
                # The skill registry normalises names to lowercase hyphenated
                # form ("tool_x" → "tool-x"), while manifests often advertise
                # the raw file stem. Compare in the registry's spelling so an
                # installed plugin's skill is never filtered out by an
                # underscore/case mismatch.
                names.add(skill_name.lower().replace("_", "-"))
    return names


class SkillsHandlers:
    """Skill lifecycle handlers backed by the user plugin pipeline.

    Mixed into :class:`encre_agent.transport.ws.EncreWSHandler`; carries no state of
    its own and reads ``_manager``, ``_persist_config``, ``_tasks`` and
    ``_send`` from the composed handler.

    Lifecycle: stateless, constructed once per server.

    Invariants:

    - Every user skill is a declarative plugin package under the user plugin
      root, so install / uninstall / update all go through the shared plugin
      registry and end with ``info.agent.reload_plugins()`` to re-register the
      skill; skipping the reload leaves the registry advertising a skill that
      no longer matches disk.
    - The registry is shared across sessions, so the catalogue is global and
      an install from one window is visible to every session.
    - The catalogue lists only skills declared by installed, enabled and
      activated skill plugins (``provides.skills``); hidden skills and
      auto-generated artifacts are filtered out. Legacy hand-written skills
      that no plugin declares and contributions of disabled/uninstalled
      plugins never appear (see :func:`_active_plugin_skill_names`).
    - Install writes are replace-in-place: the destination package directory
      is removed before the new one is written, so an update never leaves
      stale files behind.

    Args:
        None. Inherits ``__init__`` from
        :class:`~encre_agent.protocol.handlers.base.HandlerBase` through the composed
        handler.
    """

    @staticmethod
    async def _build_skills_list(info: Any) -> list[dict[str, Any]]:
        """Produce the user-skill catalogue payload for one session.

        Builds the ``available_skills`` payload the settings panel and the
        composer's More→Skills page render, filtering the registry down to
        the skills live skill plugins provide.

        Args:
            info: The :class:`~encre_agent.server.session_manager.SessionInfo` whose
                agent owns the skill registry to list.

        Returns:
            One entry per listed skill with its name, description, aliases,
            source, invocation hints, tool restrictions, context, model,
            license, compatibility, metadata and full ``body``. Never raises.

        Note:
            The body is taken from the skill when it is cached, otherwise it
            is rendered on demand via ``get_prompt_for_command``. A rendering
            failure degrades to an empty string rather than dropping the
            skill, since the rest of the entry is still useful.
        """
        results: list[dict[str, Any]] = []
        try:
            registry = info.agent.skill_registry
            # Sessions built with ``defer_plugins=True`` attach the *shared*
            # skill registry empty; the server-side plugin warmup (or the first
            # ``ensure_plugins_loaded`` / skill install) normally fills it.
            # Always prime through ``shared_skill_registry`` when this is the
            # shared registry: it also reconciles activated plugins' skills, so
            # a plugin installed/enabled after startup appears on the very next
            # catalogue build instead of waiting for a process restart.
            from encre.kernel.services import shared_skill_registry_raw

            if registry is shared_skill_registry_raw():
                from encre import shared_skill_registry

                registry = await asyncio.to_thread(shared_skill_registry)
            elif not registry.list_all():
                from encre import shared_skill_registry

                await asyncio.to_thread(shared_skill_registry)
            # Skills are plugin contributions: list only skills declared by an
            # installed, enabled and activated skill plugin. Legacy hand-written
            # (user/project) skills answer to no plugin, and a disabled or
            # uninstalled plugin's contribution is not live — both stay out.
            # Without a plugin registry (bare harness use) fall back to the
            # registry's own source filter.
            live_plugin_skills = _active_plugin_skill_names(info.agent)
            # Iterate a stable copy: the server's plugin warmup may prime the
            # shared registry from another thread while this list is built, and
            # growing a dict during iteration raises RuntimeError.
            for name, skill in list(registry._skills.items()):
                if getattr(skill, "hidden", False):
                    continue
                if _is_auto_generated_skill(skill):
                    continue
                if live_plugin_skills is not None:
                    if name.strip().lower().replace("_", "-") not in live_plugin_skills:
                        continue
                elif skill.source == "bundled":
                    continue
                entry: dict[str, Any] = {
                    "name": name,
                    "description": skill.description,
                    "aliases": skill.aliases,
                    "source": skill.source,
                    "argument_hint": skill.argument_hint,
                    "allowed_tools": skill.allowed_tools,
                    "when_to_use": skill.when_to_use,
                    "context": str(skill.context) if hasattr(skill, "context") else "inline",
                    "model": skill.model,
                    "disable_model_invocation": skill.disable_model_invocation,
                    "user_invocable": skill.user_invocable,
                    "license": getattr(skill, "license", ""),
                    "compatibility": getattr(skill, "compatibility", ""),
                    "metadata": getattr(skill, "metadata", {}),
                }
                if skill.body:
                    entry["body"] = skill.body
                else:
                    try:
                        entry["body"] = await skill.get_prompt_for_command(None, {})
                    except Exception:
                        entry["body"] = ""
                results.append(entry)
        except Exception:
            logger.exception("_build_skills_list failed")
        return results

    # ==== Zip install helpers (archive unpacking) ==========================

    @staticmethod
    def _looks_like_base64_zip(content: str) -> bool:
        """Determine whether *content* is a base64-encoded zip or markdown.

        Args:
            content: The skill body supplied by the client.

        Returns:
            ``True`` only when the text is a single line of base64 characters
            that decodes to a file starting with the zip magic bytes.

        Note:
            This is a deliberately conservative heuristic. An install payload
            is ambiguous on the wire -- the same field carries either the
            ``SKILL.md`` source or a base64 archive -- so the checks are
            stacked: multi-line text, frontmatter and anything outside the
            base64 alphabet are all treated as markdown. Only the final
            ``PK\\x03\\x04`` signature check makes a base64-looking string of
            something else fall through to the text path.
        """
        stripped = content.strip()
        if not stripped:
            return False
        if "\n" in stripped:
            return False
        if stripped.startswith("---"):
            return False
        # Outside the base64 alphabet the payload is prose or markdown, not an
        # encoded archive.
        if not re.match(r"^[A-Za-z0-9+/=]+$", stripped):
            return False
        try:
            decoded = base64.b64decode(stripped)
            # Only the PK\x03\x04 local-file-header signature distinguishes a
            # real zip from arbitrary base64 text.
            return decoded[:4] == b"PK\x03\x04"
        except Exception:
            return False

    # ==== Client message responders ========================================

    async def _h_update_skills(self, ws: Any, msg: ClientUpdateSkills) -> None:
        """Set the enabled-skill list for the session.

        Args:
            ws: The connection to answer.
            msg: ``ClientUpdateSkills`` with the full ``enabled_skills`` list.

        Returns:
            None. Sends ``skills_updated`` echoing the enabled list together
            with the refreshed catalogue.

        Note:
            The enabled set is a whole-replace, not a delta, so the client is
            responsible for sending every skill it wants to keep enabled. It
            is persisted through the shared config writer so the selection
            survives a restart.
        """
        info = self._get_or_create_session()
        self._manager.touch(info.session_id)
        info.agent.config.enabled_skills = list(msg.enabled_skills)
        self._persist_config(info)
        available = await self._build_skills_list(info)
        await self._send(ws, "skills_updated", enabled_skills=msg.enabled_skills, available_skills=available)

    async def _h_get_skill_detail(self, ws: Any, msg: ClientGetSkillDetail) -> None:
        """Answer with one skill's own description and ``SKILL.md`` body.

        The boot catalogue (``available_skills``) lists hand-installed and
        market-installed skills but never *bundled* ones, so the plugin market
        -- which shows the skills a *bundled* package provides -- asks for them
        by name instead. The text returned is the skill's own, unedited: the
        market renders it and never writes a summary of its own.

        Handles :class:`encre_agent.server.protocol.ClientGetSkillDetail`; replies
        ``skill_detail`` carrying ``name`` and either the fields or an
        ``error`` when no installed plugin or registry knows such a skill.
        Installed-but-disabled plugins fall back to their packaged skill file
        so viewing the market documentation never depends on activation state.
        """
        name = (msg.name or "").strip()
        try:
            if not name:
                raise ValueError("missing skill name")
            from encre import shared_skill_registry

            registry = await asyncio.to_thread(shared_skill_registry)
            # Copy before resolving: the shared registry may be re-scanned by
            # the plugin warmup in another thread while this reply is built.
            skill = _resolve_skill(registry, name)
            if skill is None:
                skill = await asyncio.to_thread(_resolve_installed_plugin_skill, name)
            if skill is None:
                raise ValueError(f"skill '{name}' is not registered")
            body = getattr(skill, "body", "") or ""
            if not body.strip() and getattr(skill, "file_path", ""):
                from encre import read_skill_source

                body = await asyncio.to_thread(read_skill_source, skill.file_path)
            await self._send(
                ws,
                "skill_detail",
                name=name,
                description=getattr(skill, "description", ""),
                when_to_use=getattr(skill, "when_to_use", ""),
                argument_hint=getattr(skill, "argument_hint", ""),
                source=str(getattr(skill, "source", "") or ""),
                license=getattr(skill, "license", ""),
                compatibility=getattr(skill, "compatibility", ""),
                files=await asyncio.to_thread(_list_skill_files, skill),
                body=body,
            )
        except Exception as e:
            logger.exception("skill detail failed")
            await self._send(ws, "skill_detail", name=name, error=str(e))

    async def _h_get_skill_file(self, ws: Any, msg: ClientGetSkillFile) -> None:
        """Load one file from a skill's own directory.

        ``SKILL.md`` is only the entry point: the documents it points at
        (``references/...``, templates, scripts) are the rest of the skill, and
        without them the reader shows one page of a package that is really a
        tree. ``path`` is skill-relative.

        Args:
            ws: The connection to answer.
            msg: ``ClientGetSkillFile`` with the skill ``name`` and a
                skill-relative ``path``.

        Returns:
            None. Always sends ``skill_file`` carrying ``name``, ``path`` and
            ``content``, with an ``error`` instead of content when the skill is
            unknown, the path leaves its directory, the file is missing, too
            large, or not text.

        Note:
            Same confinement the memory reader uses: join, ``resolve``, then
            require the result to sit under the resolved skill directory -- that
            is what stops ``..`` traversal in a client-supplied path. Anything
            that is not obviously plaintext is decrypted best-effort, matching
            ``encre.read_skill_source`` so evolution-generated skills read back
            whole rather than as ciphertext.
        """
        name = (msg.name or "").strip()
        rel = (msg.path or "").strip().replace("\\", "/")
        try:
            if not name or not rel:
                raise ValueError("missing skill name or path")
            from encre import shared_skill_registry

            registry = await asyncio.to_thread(shared_skill_registry)
            skill = _resolve_skill(registry, name)
            if skill is None:
                skill = await asyncio.to_thread(_resolve_installed_plugin_skill, name)
            if skill is None:
                raise ValueError(f"skill '{name}' is not registered")
            root_s = getattr(skill, "file_path", "") or ""
            if not root_s:
                raise ValueError(f"skill '{name}' has no directory on disk")
            result = await asyncio.to_thread(_read_skill_file, Path(root_s).parent, rel)
            # On success ``result`` carries the normalized path, so the reply
            # reports the exact file the reader received.
            await self._send(ws, "skill_file", **{"name": name, "path": rel, **result})
        except Exception as e:
            logger.exception("skill file read failed")
            await self._send(ws, "skill_file", name=name, path=rel, content="", error=str(e))

    async def _h_install_skill(self, ws: Any, msg: ClientInstallSkill) -> None:
        """Install or replace a skill *as a plugin* through the unified pipeline.

        Every skill install becomes a standard EA Python plugin package under
        the user plugin root, so skills, MCP servers, sub-agents and full
        plugins all share one install / enable / uninstall pipeline.  The
        package manifest declares ``provides_skills`` and its ``SKILL.md``
        payload lives at ``<module>/skills/<skill>/SKILL.md``.

        Args:
            ws: The connection to answer.
            msg: ``ClientInstallSkill`` with ``name``, ``content``, and an
                optional ``file_path`` pointing at a zip on the client's disk.

        Returns:
            None. Sends ``skill_installed`` with the refreshed catalogue, or
            ``skill_install_error`` on failure.

        Raises:
            Never.

        Note:
            The three input shapes are tried in a fixed order (zip on disk,
            base64 zip inline, plain text) so a client that sends both a path
            and content gets the archive, which is the higher-fidelity input.
            A zip is unpacked into a temporary directory, the ``SKILL.md``
            root is located, and that tree is handed to the pipeline as
            ``PackageSpec.source_dir``; the temporary directory is always
            removed.  ``install_package`` performs the single write →
            discover → ledger → activation sequence, then the agent reloads
            its plugins so the skill registry matches the packages on disk.
        """
        info = self._get_or_create_session()
        self._manager.touch(info.session_id)
        from encre import install_package, shared_plugin_registry_raw, skill_spec

        registry = shared_plugin_registry_raw()
        try:
            content = msg.content
            file_path = msg.file_path
            archive: str | bytes | None = None
            if file_path and file_path.lower().endswith(".zip") and os.path.isfile(file_path):
                archive = file_path
            elif self._looks_like_base64_zip(content):
                archive = base64.b64decode(content.strip())
            if archive is None:
                spec = skill_spec(msg.name, f"Skill plugin: {msg.name}", content, source="user")
                result = await run_plugin_operation("skill plugin installation", install_package, registry, spec)
            else:
                from encre.capabilities.fs import temp_dir

                tmpdir = temp_dir(prefix="encre_skill_")
                try:
                    with zipfile.ZipFile(archive if isinstance(archive, str) else io.BytesIO(archive)) as zf:
                        zf.extractall(tmpdir)
                    root = _find_skill_root(tmpdir)
                    if root is None:
                        raise ValueError("No SKILL.md found in zip package")
                    skill_md = Path(root) / "SKILL.md"
                    spec = skill_spec(
                        msg.name,
                        f"Skill plugin: {msg.name}",
                        skill_md.read_text(encoding="utf-8"),
                        source="user",
                    )
                    spec.source_dir = Path(root)
                    result = await run_plugin_operation("skill plugin installation", install_package, registry, spec)
                finally:
                    remove_tree(tmpdir, ignore_errors=True)
            if not result.ok:
                raise ValueError(result.reason or "skill install failed")
            info.agent.reload_plugins()
            await self.broadcast_plugin_changed(registry.snapshot_states())
            await self.broadcast_plugin_ui_sync()
            available = await self._build_skills_list(info)
            await self._send(ws, "skill_installed", name=msg.name, available_skills=available)
        except Exception as e:
            logger.exception("skill install failed")
            await self._send(ws, "skill_install_error", name=msg.name, message=str(e))

    @staticmethod
    def _find_skill_plugin(registry: Any, skill_name: str) -> tuple[str, Any] | None:
        """Resolve the installed plugin package that provides *skill_name*.

        Delegates to the single shared manifest resolver in
        :mod:`encre.plugins.cli_readiness` (same mapping the CLI gate uses),
        preserving the explicit registry the handler already holds.
        """
        from encre.plugins.cli_readiness import manifest_for_skill

        manifest = manifest_for_skill(skill_name, registry=registry)
        if manifest is None:
            return None
        return str(manifest.name), manifest

    async def _h_uninstall_skill(self, ws: Any, msg: ClientUninstallSkill) -> None:
        """Uninstall a skill through the unified plugin pipeline.

        Args:
            ws: The connection to answer.
            msg: ``ClientUninstallSkill`` naming the skill to remove.

        Returns:
            None. Sends ``skill_uninstalled`` with the refreshed catalogue, or
            an ``error`` frame on failure.

        Raises:
            Never.

        Note:
            Every skill lives as a plugin package under the user plugin root
            and is removed through the shared plugin uninstall path
            (registry unregister + ledger drop + directory delete). A skill
            that cannot be resolved to a plugin package is reported as an
            error.
        """
        info = self._get_or_create_session()
        self._manager.touch(info.session_id)
        from encre import shared_plugin_registry_raw, uninstall_package

        skill_name = msg.name
        registry = shared_plugin_registry_raw()
        try:
            # The package that provides this skill is resolved through the
            # unified plugin pipeline.
            found = self._find_skill_plugin(registry, skill_name)
            if found is None:
                logger.warning("skill not installed as plugin: %s", skill_name)
                await self._send_error(ws, "not_found", f"Skill '{skill_name}' is not installed as a plugin")
                return
            plugin_name, _manifest = found
            if not await run_plugin_operation("skill plugin uninstall", uninstall_package, registry, plugin_name):
                logger.warning("failed to uninstall plugin: %s", plugin_name)
                await self._send_error(ws, "uninstall_error", f"Failed to uninstall plugin '{plugin_name}'")
                return
            logger.info("removed plugin package %s", plugin_name)
            info.agent.reload_plugins()
            await self.broadcast_plugin_changed(registry.snapshot_states())
            await self.broadcast_plugin_ui_sync()
            available = await self._build_skills_list(info)
            await self._send(ws, "skill_uninstalled", name=skill_name, available_skills=available)
        except Exception as e:
            await self._send_internal_error(ws, e, operation="uninstall_skill")

    async def _h_update_skill(self, ws: Any, msg: ClientUpdateSkill) -> None:
        """Overwrite an existing skill's ``SKILL.md``.

        Args:
            ws: The connection to answer.
            msg: ``ClientUpdateSkill`` with the ``name`` and replacement
                ``content``.

        Returns:
            None. Sends ``skill_installed`` with the refreshed catalogue, or
            ``skill_install_error`` on failure.

        Raises:
            Never.

        Note:
            This overwrites only ``SKILL.md`` and leaves any other files the
            skill directory holds alone, so editing a skill's prompt does not
            destroy bundled assets. Re-installing is the path to replace the
            whole directory. The response type is shared with install because
            the outcome is the same for the client: the catalogue has changed.
            A skill that cannot be resolved to a plugin package is reported as
            an error.
        """
        info = self._get_or_create_session()
        self._manager.touch(info.session_id)
        from encre import shared_plugin_registry_raw
        from encre.plugins.integrity import forget_integrity

        registry = shared_plugin_registry_raw()
        try:
            # The user plugin root holds skill packages; the SKILL.md is
            # rewritten in place within that package directory.
            found = self._find_skill_plugin(registry, msg.name)
            if found is None:
                await self._send(ws, "skill_install_error", name=msg.name, message=f"Skill '{msg.name}' is not installed as a plugin")
                return
            plugin_name, manifest = found
            pkg_dir = Path(str(getattr(manifest, "pkg_dir", "") or ""))
            skill_files = sorted(pkg_dir.glob("*/skills/*/SKILL.md"))
            if not skill_files:
                await self._send(
                    ws, "skill_install_error", name=msg.name, message=f"Skill '{msg.name}' has no SKILL.md in plugin '{plugin_name}'"
                )
                return
            write_text(skill_files[0], msg.content, encoding="utf-8")
            # Package contents changed: drop the digest baseline so the next
            # verification re-baselines the updated package.
            forget_integrity(plugin_name)

            # Re-run discovery so the package re-reads its SKILL.md, then
            # re-sync the skills injected into the live agent.
            def _reload_skill_plugin() -> None:
                registry.reload_plugin(plugin_name)
                registry.discover_all()

            await run_plugin_operation("skill plugin update", _reload_skill_plugin)
            info.agent.reload_plugins()
            await self.broadcast_plugin_changed(registry.snapshot_states())
            await self.broadcast_plugin_ui_sync()
            available = await self._build_skills_list(info)
            await self._send(ws, "skill_installed", name=msg.name, available_skills=available)
        except Exception as e:
            await self._send(ws, "skill_install_error", name=msg.name, message=str(e))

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
import base64
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any
from encre.capabilities.fs import remove_tree, rename, write_bytes, write_text
from encre.contracts.version import HARNESS_VERSION
from encre.logging_config import get_logger
from encre.plugins.manifest import MANIFEST_FILENAME, is_valid_plugin_name
from encre.plugins.types import connector_entry
from ._packaging_spec import (
    PackageSpec,
    _EA_PKG_PREFIXES,
    _MAX_UNPACKED_BYTES,
    _MAX_ZIP_BYTES,
    _SAFE_RE,
    _safe_pkg_name,
    _skill_md,
    skill_spec,
)
from ._packaging_write import (
    InstallResult,
    _finalize_install,
    plugins_root,
    write_package,
)

logger = get_logger("encre.plugins.packaging")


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
    return [n.replace("\\", "/") for n in zf.namelist() if n.strip() and not _is_junk_zip_name(n)]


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
            rel = rel[len(top) + 1 :]
        if not rel or rel.endswith("/"):
            continue
        out = (dest / rel).resolve()
        if out != dest_root and not out.is_relative_to(dest_root):
            raise ValueError("package contains an unsafe path")
        out.parent.mkdir(parents=True, exist_ok=True)
        write_bytes(out, zf.read(member))


def _toml_scalar(value: Any) -> str:
    """Escape *value* as a TOML basic string."""
    return json.dumps(str(value), ensure_ascii=False)


def _gen_wheel_pyproject(
    project: str,
    factory_target: str,
    version: str,
    entry_key: str | None = None,
    dependencies: list[str] | None = None,
) -> str:
    """Render the ``pyproject.toml`` beside an unpacked wheel.

    ``entry_key`` (the canonical ``ea.plugins`` entry-point key) is used for
    BOTH ``project.name`` and the entry-point key so an unpacked wheel and a
    market or pip install of the same wheel share one plugin identity.
    """
    key = entry_key or project
    dep_line = ""
    if dependencies:
        dep_line = f"dependencies = {json.dumps([str(d) for d in dependencies], ensure_ascii=False)}"
    lines = [
        "[build-system]",
        'requires = ["setuptools>=68", "wheel"]',
        'build-backend = "setuptools.build_meta"',
        "",
        "[project]",
        f"name = {_toml_scalar(key)}",
        f"version = {_toml_scalar(version)}",
        'description = ""',
        'requires-python = ">=3.11"',
    ]
    if dep_line:
        lines.append(dep_line)
    lines += [
        "",
        '[project.entry-points."ea.plugins"]',
        f"{_toml_scalar(key)} = {_toml_scalar(factory_target)}",
        "",
        "[tool.ea]",
        'tier = "user"',
        'kind = "wheel"',
    ]
    return "\n".join(lines) + "\n"


def _staging_dir(name: str) -> Path:
    """Return a fresh staging directory under the plugin root."""
    from encre.capabilities.fs import temp_dir

    return Path(
        temp_dir(
            prefix=f".{_safe_pkg_name(name)}.",
            directory=str(plugins_root()),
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
        remove_tree(str(target), ignore_errors=True)
    rename(staging, target)
    return target


def _canonical_ep_section(cp: Any) -> str | None:
    """Pick canonical ``ea.plugins`` or legacy ``encre.plugins`` section (exactly 1 key)."""
    for section in ("ea.plugins", "encre.plugins"):
        if cp.has_section(section) and len(cp.options(section)) == 1:
            return section
    return None


def remove_conflicting_installs(
    *,
    root: Path,
    canonical_name: str = "",
    factory_target: str = "",
    keep_dir: Path | None = None,
    dir_names: tuple[str, ...] | list[str] = (),
) -> list[Path]:
    """Remove other unpacked directories in *root* belonging to the same plugin.

    Used so re-installing a wheel (upload, market unpack, or pip install) never
    leaves two on-disk copies that would be discovered as two plugins.  Never
    touches *keep_dir*, hidden staging dirs, or bundled-deployed packages.
    """
    import tomllib

    base = Path(root)
    if not base.is_dir():
        return []
    base_resolved = base.resolve()
    keep_resolved = Path(keep_dir).resolve() if keep_dir is not None else None
    bundled: set[str] = set()
    try:
        from encre.plugins.ea_scan import bundled_deployed_names

        bundled = set(bundled_deployed_names())
    except Exception:
        bundled = set()
    safe_dir_names = {str(d) for d in dir_names if d and "/" not in str(d) and "\\" not in str(d) and not str(d).startswith(".")}
    removed: list[Path] = []
    for child in sorted(base.iterdir()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        if child.name in bundled:
            continue
        try:
            resolved = child.resolve()
        except OSError:
            continue
        if keep_resolved is not None and resolved == keep_resolved:
            continue
        if resolved.parent != base_resolved:
            continue
        matched = child.name in safe_dir_names
        pyproject = child / "pyproject.toml"
        if not matched and pyproject.is_file():
            try:
                data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            except Exception:
                data = {}
            proj = data.get("project") if isinstance(data.get("project"), dict) else {}
            if canonical_name and str(proj.get("name") or "") == canonical_name:
                matched = True
            if not matched and factory_target:
                eps = proj.get("entry-points") if isinstance(proj.get("entry-points"), dict) else {}
                for section in ("ea.plugins", "encre.plugins"):
                    table = eps.get(section) if isinstance(eps, dict) else None
                    if isinstance(table, dict) and factory_target in {str(v).strip() for v in table.values()}:
                        matched = True
                        break
        if matched:
            remove_tree(str(child), ignore_errors=True)
            removed.append(child)
    if removed:
        logger.info(
            "removed %d stale duplicate plugin dir(s) under %s",
            len(removed),
            base,
        )
    return removed


def _install_wheel_package(zf: zipfile.ZipFile, filename: str) -> tuple[Path, str, str]:
    """Install a standard plugin wheel by unpacking it as an EA package."""
    import configparser

    ep_member = next((n for n in zf.namelist() if n.endswith("entry_points.txt") and ".dist-info" in n), None)
    if ep_member is None:
        raise ValueError("wheel carries no entry_points.txt")
    cp = configparser.ConfigParser()
    cp.read_string(zf.read(ep_member).decode("utf-8"))
    section = _canonical_ep_section(cp)
    if section is None:
        raise ValueError("wheel is not a single standard Encre Agent plugin package")
    ep_key = str(cp.options(section)[0]).strip()
    factory_target = cp.get(section, ep_key).strip()
    if ":" not in factory_target:
        raise ValueError("plugin entry point target is not 'module:factory'")
    top_module = factory_target.split(":", 1)[0].split(".", 1)[0]
    if not top_module.startswith("ea_"):
        raise ValueError(f"plugin module '{top_module}' must start with 'ea_'")
    member_names = _clean_zip_names(zf)
    if not any(n == f"{top_module}.py" or n.startswith(f"{top_module}/") for n in member_names):
        raise ValueError(f"wheel does not contain plugin module '{top_module}'")

    dist_name = ""
    dist_version = ""
    requires_dist: list[str] = []
    meta_member = next((n for n in zf.namelist() if n.endswith("METADATA") and ".dist-info" in n), None)
    if meta_member is not None:
        for line in zf.read(meta_member).decode("utf-8", "replace").splitlines():
            if line.startswith("Name:") and not dist_name:
                dist_name = line.split(":", 1)[1].strip()
            elif line.startswith("Version:") and not dist_version:
                dist_version = line.split(":", 1)[1].strip()
            elif line.startswith("Requires-Dist:"):
                requirement = line.split(":", 1)[1].strip()
                if requirement and "extra ==" not in requirement and "extra==" not in requirement:
                    requires_dist.append(requirement)
    if not dist_name:
        dist_name = Path(filename or "plugin").stem.split("-")[0]

    project, _module = _ea_names(_safe_pkg_name(dist_name))
    if not project.startswith(_EA_PKG_PREFIXES):
        raise ValueError(f"'{dist_name}' is not a standard Encre Agent plugin package")

    # Canonical identity is the ea.plugins key (the plugin name), matching
    # central-market and pip installs; the on-disk directory keeps the
    # EA-prefixed package name so ea_scan discovers it once.
    canonical_name = ep_key if is_valid_plugin_name(ep_key) else project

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
            write_bytes(out, zf.read(member))
        write_text(
            staging / "pyproject.toml",
            _gen_wheel_pyproject(
                project,
                factory_target,
                dist_version,
                entry_key=canonical_name,
                dependencies=requires_dist,
            ),
            encoding="utf-8",
        )
        target = _promote_staging(staging, plugins_root() / project)
    finally:
        if staging.exists():
            remove_tree(str(staging), ignore_errors=True)
    remove_conflicting_installs(
        root=plugins_root(),
        canonical_name=canonical_name,
        factory_target=factory_target,
        keep_dir=target,
    )
    logger.info("unpacked standard wheel '%s' into %s", canonical_name, target)
    return target, canonical_name, dist_version or "0.0.0"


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
            raise ValueError(f"standard plugin package name must carry an ea- prefix (got '{raw_name}')")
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
        write_text(pyproject, _force_user_tier(raw_text), encoding="utf-8")
        target = _promote_staging(staging, plugins_root() / raw_name)
    finally:
        if staging.exists():
            remove_tree(str(staging), ignore_errors=True)
    remove_conflicting_installs(
        root=plugins_root(),
        canonical_name=raw_name,
        factory_target=factory,
        keep_dir=target,
    )
    logger.info("installed standard package '%s' into %s", raw_name, target)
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
                fallback = fallback[len(prefix) :]
                break
        fallback = fallback or "skill"
        text = (root / "SKILL.md").read_text(encoding="utf-8")
        spec = skill_spec(fallback, f"Skill plugin: {fallback}", text, source="user")
        spec.source_dir = root
        target = write_package(spec)
    finally:
        remove_tree(tmp, ignore_errors=True)
    logger.info("converted skill zip into standard package %s", target.name)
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
            raise ValueError("package ships executable code; build it as a standard EA Python package")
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
            normalized, md_text = _skill_md(sname or src.parent.name or src.stem, "", src.read_text(encoding="utf-8"))
            safe_dir = _safe_pkg_name(normalized)
            skill_entries.append({"name": normalized, "path": f"skills/{safe_dir}/SKILL.md"})
            skill_files[f"skills/{safe_dir}/SKILL.md"] = md_text

        connector_entries: list[dict[str, Any]] = []
        for item in contributes.get("connectors") or []:
            if not isinstance(item, dict):
                continue
            cname = str(item.get("name") or "").strip()
            raw_kind = str(item.get("kind") or "").strip().lower()
            if not cname or raw_kind not in ("im", "mcp"):
                continue
            fields = {k: v for k, v in item.items() if k not in ("kind", "name")}
            if raw_kind == "mcp":
                if not fields.get("command") and not fields.get("url"):
                    continue
                fields.setdefault("type", "stdio" if fields.get("command") else "http")
            connector_entries.append(connector_entry(raw_kind, cname, **fields))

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

        if not (skill_entries or connector_entries or agent_entries):
            raise ValueError("legacy manifest declares no skills, connectors or sub-agents to convert")

        provides: dict[str, Any] = {}
        if skill_entries:
            provides["provides_skills"] = [e["name"] for e in skill_entries]
        if agent_entries:
            provides["provides_agent"] = agent_entries
        connector_kind = ""
        if skill_entries:
            kind, entries = "skill", skill_entries
        elif connector_entries:
            connector_kind = str(connector_entries[0].get("kind") or "")
            kind, entries = "connector", connector_entries
        else:
            kind, entries = "agent", agent_entries
        if connector_entries and kind != "connector":
            provides["provides_connectors"] = connector_entries

        raw_name = str(data.get("name") or "").strip()
        base_name = raw_name or Path(filename or "plugin").stem or "plugin"
        spec = PackageSpec(
            kind=kind,
            connector_kind=connector_kind,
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
        remove_tree(tmp, ignore_errors=True)
    logger.info(
        "converted legacy manifest zip into standard package %s",
        target.name,
    )
    return target, spec.plugin_name, HARNESS_VERSION


def install_uploaded_package(registry: Any, data_b64: str, filename: str = "") -> InstallResult:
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

    After unpacking it enters the same canonical finalize pipeline as
    generated and local installs: discover that package, write the ledger
    record, confirm activation, and roll back on failure.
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
        has_pyproject = any(n == "pyproject.toml" for n in names) or (single_top is not None and f"{single_top}/pyproject.toml" in names)
        has_manifest = any(n == MANIFEST_FILENAME for n in names) or (
            single_top is not None and f"{single_top}/{MANIFEST_FILENAME}" in names
        )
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
                f"SKILL.md, or a legacy encre-plugin.json zip); top-level entries: {preview}"
            )
        digest = hashlib.sha256(raw).hexdigest()
        result = _finalize_install(
            registry,
            plugin_name=plugin_name,
            version=version,
            pkg_dir=target,
            source="user",
            sha256=digest,
        )
        if not result.ok:
            remove_tree(target, ignore_errors=True)
        return result

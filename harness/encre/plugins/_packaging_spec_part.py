from __future__ import annotations
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from encre.plugins.manifest import is_valid_plugin_name

KIND_CONTRIBUTES_KEY: dict[str, str] = {
    "skill": "skills",
    "rule": "rules",
    "mcp": "mcp_servers",
    "agent": "agents",
}


KIND_PROVIDES_FIELD: dict[str, str] = {
    "skill": "provides_skills",
    "rule": "provides_rules",
    "mcp": "provides_mcp",
    "agent": "provides_agent",
}


_KIND_ICONS: dict[str, str] = {
    "skill": "sparkles",
    "rule": "list-checks",
    "mcp": "plug",
    "agent": "bot",
}


_SAFE_RE = re.compile(r"[^\w.-]+", re.UNICODE)


_SIG_FILENAME = "encre-plugin.sig"


_MAX_ZIP_BYTES = 32 * 1024 * 1024


_MAX_UNPACKED_BYTES = 128 * 1024 * 1024


_EA_PKG_PREFIXES = ("ea-tool-", "ea-skill-", "ea-rule-", "ea-plugin-", "ea-connector-")


def _safe_pkg_name(name: str) -> str:
    """Normalise an uploaded package name into a safe filesystem suffix."""
    cleaned = "".join(c if c.isalnum() or c in "._-" else "-" for c in name)
    return (cleaned.strip(".-") or "item")[:64]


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

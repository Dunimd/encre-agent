# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# Licensed under the Apache License, Version 2.0.

from __future__ import annotations

"""Tests for unified SkillPlugin base class and pluginapi.skills facade."""


import copy
import importlib
import types
from pathlib import Path

import pytest

import encre.pluginapi as pa
from encre.pluginapi import SkillPlugin as RootSkillPlugin
from encre.pluginapi.skills import SkillPlugin as SubfacadeSkillPlugin
from encre.plugins import sdk_guard
from encre.plugins.discovery_cache import _eager_reason, _overrides_on_activate
from encre.plugins.types import EncrePlugin, PluginManifest, PluginSource
from encre.skills.plugin import SkillPlugin
from encre.skills.registry import EncreSkillRegistry


@pytest.fixture()
def file_store():
    from encre.kernel.services import get_store, set_store
    from encre.storage.file_store import FileStore

    prev = get_store()
    set_store(FileStore())
    try:
        yield
    finally:
        set_store(prev)


def _import_skill_plugin(monkeypatch: pytest.MonkeyPatch, folder_name: str):
    import glob

    ea_tools = Path(__file__).resolve().parents[2] / "core" / "ea_tools"
    if not ea_tools.is_dir():
        pytest.skip("core/ea_tools is not present in this checkout")
    matches = glob.glob(str(ea_tools / folder_name / "*" / "plugin.py"))
    assert len(matches) == 1, f"Expected one plugin.py for {folder_name}, got {matches}"
    inner_pkg_dir = Path(matches[0]).parent
    parent_dir = inner_pkg_dir.parent
    monkeypatch.syspath_prepend(str(parent_dir))
    module = importlib.import_module(f"{inner_pkg_dir.name}.plugin")
    return module


def test_skillplugin_exported_explicitly_on_both_facades():
    assert RootSkillPlugin is SkillPlugin
    assert SubfacadeSkillPlugin is SkillPlugin
    assert pa.skills.SkillPlugin is SkillPlugin
    assert SkillPlugin.__module__ == "encre.skills.plugin"

    skills_mod = importlib.import_module("encre.pluginapi.skills")
    raw_dict = object.__getattribute__(skills_mod, "__dict__")
    exports = raw_dict["_EXPORTS"]
    assert isinstance(exports, dict)
    assert exports == {"SkillPlugin": "encre.skills.plugin"}
    assert raw_dict["__all__"] == ["SkillPlugin"]

    # Facade must never expose private attributes, non-exported names, or ModuleType.
    for forbidden_name in ("_EXPORTS", "install_facade", "_resolver", "os", "types", "ModuleType", "__dict__"):
        with pytest.raises(AttributeError):
            getattr(skills_mod, forbidden_name)
    assert not isinstance(getattr(skills_mod, "SkillPlugin"), types.ModuleType)


def test_root_skillplugin_import_passes_sdk_guard():
    source = (
        "from encre.pluginapi import SkillPlugin\n\n"
        "class MySkill(SkillPlugin):\n"
        "    name = 'ea-skill-demo'\n"
        "    category = 'dev'\n\n"
        "def create_plugin() -> SkillPlugin:\n"
        "    return MySkill()\n"
    )
    assert sdk_guard.scan_source("demo/plugin.py", source=source) == []


def test_build_manifest_defaults_and_overrides():
    class DemoSkill(SkillPlugin):
        name = "ea-skill-demo"
        display_name = "Demo Skill"
        category = "productivity"

    plugin = DemoSkill()
    assert isinstance(plugin, EncrePlugin)
    assert isinstance(plugin.manifest, PluginManifest)
    m = plugin.manifest
    assert m.name == "ea-skill-demo"
    assert m.display_name == "Demo Skill"
    assert m.description == "EA (Encre Agent) system-default skill: demo."
    assert m.provides_skills == ["demo"]
    assert m.tags == ["system-default", "skill", "productivity"]
    assert m.icon == "assets/icon.svg"
    assert m.version == "0.5.1"
    assert m.source is PluginSource.BUNDLED
    assert m.tier == "system-default"
    assert m.engines == {"encre": ">=0.5"}

    # Default without category keeps the 2-element tag list and empty display_name.
    class TwoTagSkill(SkillPlugin):
        name = "ea-skill-plain"

    assert TwoTagSkill.manifest.tags == ["system-default", "skill"]
    assert TwoTagSkill.manifest.display_name == ""
    assert TwoTagSkill.manifest.provides_skills == ["plain"]

    # Instance manifests are isolated copies, not shared mutable class state.
    p1 = DemoSkill()
    p2 = DemoSkill()
    p1.manifest.pkg_dir = "/tmp/a"
    assert p2.manifest.pkg_dir != "/tmp/a"

    # Explicit manifest class attribute is respected verbatim.
    explicit_manifest = PluginManifest(name="explicit-plugin", version="0.5.1", provides_skills=["custom"])

    class ExplicitSkill(SkillPlugin):
        manifest = explicit_manifest

    assert ExplicitSkill.manifest is explicit_manifest
    assert ExplicitSkill().manifest.name == "explicit-plugin"
    assert ExplicitSkill().manifest.provides_skills == ["custom"]


def test_frontmatter_and_manifest_metadata(tmp_path: Path, file_store):
    skill_md = tmp_path / "skills" / "sample-skill" / "SKILL.md"
    skill_md.parent.mkdir(parents=True)
    skill_md.write_text(
        "---\nname: sample-skill\ndescription: Sample skill from frontmatter\nversion: 1.2.0\n---\n\n# Sample body\n",
        encoding="utf-8",
    )

    manifest = PluginManifest(
        name="ea-skill-sample-skill",
        version="0.5.1",
        provides_skills=["sample-skill"],
        pkg_dir=str(tmp_path),
    )
    manifest.contributes = {
        "skills": [
            {"name": "sample-skill", "path": "skills/sample-skill/SKILL.md"},
            "skills/extra/SKILL.md",
            {"name": "escape", "path": "../outside/SKILL.md"},
        ]
    }
    plugin = SkillPlugin(manifest)

    meta = plugin.manifest_skill_metadata()
    assert meta["name"] == "ea-skill-sample-skill"
    assert meta["provides_skills"] == ["sample-skill"]
    assert meta["contributes_skills"] == [
        {"name": "sample-skill", "path": "skills/sample-skill/SKILL.md"},
        {"name": "", "path": "skills/extra/SKILL.md"},
        {"name": "escape", "path": "../outside/SKILL.md"},
    ]

    # Path traversal outside package root is rejected.
    files = plugin.iter_skill_files()
    assert files == [skill_md.resolve()]

    fm = plugin.read_skill_frontmatter("skills/sample-skill/SKILL.md")
    assert fm["name"] == "sample-skill"
    assert fm["description"] == "Sample skill from frontmatter"
    assert plugin.skill_frontmatters()[0]["name"] == "sample-skill"
    assert plugin.read_skill_frontmatter("skills/does-not-exist/SKILL.md") == {}


def test_activate_and_deactivate_lifecycle(tmp_path: Path, file_store):
    for sid in ("alpha", "beta"):
        p = tmp_path / "skills" / sid / "SKILL.md"
        p.parent.mkdir(parents=True)
        p.write_text(f"---\nname: {sid}\ndescription: Skill {sid}\n---\n\nBody {sid}\n", encoding="utf-8")

    manifest = PluginManifest(name="ea-skill-alpha", version="0.5.1", provides_skills=["alpha"], pkg_dir=str(tmp_path))
    manifest.contributes = {
        "skills": [
            {"name": "alpha", "path": "skills/alpha/SKILL.md"},
            {"name": "beta", "path": "skills/beta/SKILL.md"},
        ]
    }
    plugin = SkillPlugin(manifest)
    # Lazy discovery compatibility: host hooks must remain inherited from EncrePlugin.
    assert type(plugin).get_skills is EncrePlugin.get_skills
    assert type(plugin).on_activate is EncrePlugin.on_activate
    assert type(plugin).on_deactivate is EncrePlugin.on_deactivate
    assert _overrides_on_activate(plugin) is False
    assert _eager_reason(plugin) == ""

    registry = EncreSkillRegistry()
    activated = plugin.activate_skills(registry)
    assert activated == ["alpha", "beta"]
    assert registry.lookup("alpha") is not None
    assert registry.lookup("beta") is not None

    # Second activation is idempotent for this instance.
    assert plugin.activate_skills(registry) == []

    # A higher-priority replacement registered externally must survive deactivation.
    external_alpha = next(s for s in plugin.get_skills() if s.name == "alpha")
    replacement = copy.copy(external_alpha)
    replacement.description = "Override"
    original_lookup = registry.lookup
    registry.lookup = lambda name: replacement if name == "alpha" else original_lookup(name)

    removed = plugin.deactivate_skills()
    assert sorted(removed) == ["alpha", "beta"]
    assert registry.lookup("alpha") is replacement  # not removed
    assert registry.lookup("beta") is None
    assert plugin.deactivate_skills() == []


def test_representative_ea_skill_subclasses(monkeypatch: pytest.MonkeyPatch, file_store):
    cases = [
        ("ea-skill-bootstrap", "bootstrap", "Bootstrap", "assets/icon.svg", ["system-default", "skill", "web"], None),
        ("ea-tool-pubmed-edirect", "pubmed-edirect", "PubMed EDirect", "assets/icon.svg", None, "PubMed / NCBI EDirect CLI"),
        ("ea-tool-ezbookkeeping", "ezbookkeeping", None, "calculator", None, None),  # no display_name + lucide icon
        ("ea-tool-clawsignal", "clawsignal", None, "signal", ["system-default", "tool"], None),  # 2 tags + lucide icon
    ]
    for folder, sid, expected_dn, expected_icon, expected_tags, expected_desc in cases:
        mod = _import_skill_plugin(monkeypatch, folder)
        plugin = mod.create_plugin()
        assert isinstance(plugin, SkillPlugin)
        assert isinstance(plugin, EncrePlugin)
        assert plugin.manifest.name == folder
        assert plugin.manifest.provides_skills == [sid]
        kind = "tool" if folder.startswith("ea-tool-") else "skill"
        if expected_desc is not None:
            assert expected_desc in plugin.manifest.description
        else:
            assert plugin.manifest.description == f"EA (Encre Agent) system-default {kind}: {sid}."
        assert plugin.manifest.icon == expected_icon
        if expected_dn is not None:
            assert plugin.manifest.display_name == expected_dn
        if expected_tags is not None:
            assert plugin.manifest.tags == expected_tags

        # Lazy discovery snapshot flags identical to pre-migration EncrePlugin subclasses.
        assert type(plugin).get_skills is EncrePlugin.get_skills
        assert _overrides_on_activate(plugin) is False
        assert _eager_reason(plugin) == ""

        # Frontmatter and registration work against the real package SKILL.md.
        frontmatters = plugin.skill_frontmatters()
        assert len(frontmatters) >= 1
        assert frontmatters[0].get("name") or frontmatters[0].get("description")

        registry = EncreSkillRegistry()
        loaded = plugin.get_skills()
        for s in loaded:
            registry.register(s)
        assert all(registry.lookup(s.name) is not None for s in loaded)
        if loaded:
            assert loaded[0].name in {s.name for s in loaded}

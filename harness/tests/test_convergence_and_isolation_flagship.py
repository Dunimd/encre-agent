#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

"""Regression gates for flagship convergence and untrusted isolation policy."""

from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

from encre.features import adapters as feature_adapters
from encre.plugins._discovery_ea_part import _apply_ea_tool_manifest
from encre.plugins.transport import create_transport

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_untrusted_ea_manifest_cannot_opt_out_of_isolation() -> None:
    manifest = SimpleNamespace(
        tier="user",
        source=SimpleNamespace(value="installed"),
        require_isolation=False,
        allow_unisolated=True,
        transport="local",
    )
    _apply_ea_tool_manifest(
        manifest,
        {"require_isolation": False, "allow_unisolated": True, "transport": "process"},
    )
    assert manifest.require_isolation is True
    assert manifest.allow_unisolated is False
    assert manifest.transport == "process"


def test_trusted_ea_manifest_keeps_declared_unisolated_flag() -> None:
    manifest = SimpleNamespace(
        tier="mandatory",
        source=SimpleNamespace(value="mandatory"),
        require_isolation=True,
        allow_unisolated=False,
    )
    _apply_ea_tool_manifest(manifest, {"allow_unisolated": True})
    assert manifest.allow_unisolated is True


def test_create_transport_gates_untrusted_unisolated_fallback(monkeypatch) -> None:
    monkeypatch.delenv("ENCRE_ALLOW_UNISOLATED_PLUGINS", raising=False)
    manifest = SimpleNamespace(
        name="third-party",
        tier="user",
        source=SimpleNamespace(value="installed"),
        transport="process",
        factory="pkg.mod:create_plugin",
        pkg_dir=str(REPO_ROOT / "tmp"),
        module_file="",
        require_isolation=False,
        allow_unisolated=True,
        resource_limits={},
    )
    transport = create_transport(manifest)
    assert transport._require_isolation is False
    assert transport._allow_unisolated is False

    monkeypatch.setenv("ENCRE_ALLOW_UNISOLATED_PLUGINS", "1")
    opt_in = create_transport(manifest)
    assert opt_in._allow_unisolated is True


def test_feature_adapters_have_no_dynamic_import_and_resolve_lazily() -> None:
    source = (REPO_ROOT / "harness/encre/features/adapters.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        and any(alias.name == "importlib" for alias in node.names)
    ]
    assert imports == []
    assert "importlib.import_module" not in source
    assert feature_adapters.source_of("RecallEngine") == (
        "encre.memdir.recall",
        "RecallEngine",
    )
    assert feature_adapters.RecallEngine.__module__ == "encre.memdir.recall"


def test_single_exec_approval_entrypoint_across_connectors() -> None:
    common = (
        REPO_ROOT / "core/encre_agent/gateway/platforms/connector_common.py"
    ).read_text(encoding="utf-8")
    assert common.count("async def send_exec_approval(") == 1
    for platform in ("telegram", "teams", "slack", "qqbot", "matrix", "discord"):
        package_dir = (
            REPO_ROOT
            / f"core/ea_tools/ea-connector-{platform}/ea_connector_{platform}"
        )
        sources = [path.read_text(encoding="utf-8") for path in sorted(package_dir.glob("*.py"))]
        assert all("async def send_exec_approval(" not in source for source in sources), platform
        assert any("async def _send_exec_approval_prompt(" in source for source in sources), platform

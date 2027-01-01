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

"""Third-party dependency provisioning for plugin packages."""


from pathlib import Path

import pytest

from encre.plugins import package_deps
from encre.plugins.package_deps import (
    PackageDependencyError,
    install_package_dependencies,
    scan_package_dependencies,
)


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_scan_collects_python_node_rust_and_skips_host(tmp_path: Path) -> None:
    _write(
        tmp_path / "pyproject.toml",
        '[project]\nname = "ea-tool-demo"\nversion = "0.5.1"\n'
        'dependencies = ["encre-harness>=0.5.1", "encre-agent>=0.5.1", "pytest>=8", "coverage>=7.0"]\n',
    )
    _write(tmp_path / "pkg" / "skills" / "s" / "requirements.txt", "# comment\nrequests>=2.31\nencre-harness>=0.5.1\n")
    _write(tmp_path / "sidecar" / "package.json", '{"dependencies": {"spectrum-ts": "^12.19.0"}}')
    _write(tmp_path / "node_modules" / "ignored" / "package.json", '{"dependencies": {"x": "1"}}')
    _write(tmp_path / "native" / "Cargo.toml", '[package]\nname = "demo"\nversion = "0.1.0"\n[dependencies]\nserde = "1"\n')
    _write(tmp_path / "native" / "target" / "Cargo.toml", '[package]\nname = "x"\n[dependencies]\nfoo = "1"\n')

    specs = scan_package_dependencies(tmp_path)
    assert specs.python == ["pytest>=8", "coverage>=7.0", "requests>=2.31"]
    assert specs.node_dirs == [tmp_path / "sidecar"]
    assert specs.rust_manifests == [tmp_path / "native" / "Cargo.toml"]
    assert not specs.is_empty()


def test_install_runs_all_ecosystems_and_writes_marker(tmp_path: Path, monkeypatch) -> None:
    _write(tmp_path / "pyproject.toml", '[project]\nname = "ea-tool-demo"\ndependencies = ["demo-dep>=1"]\n')
    _write(tmp_path / "ui" / "package.json", '{"dependencies": {"demo-npm": "1.0.0"}}')
    _write(tmp_path / "native" / "Cargo.toml", '[package]\nname = "demo"\n[dependencies]\nserde = "1"\n')

    writes: list[tuple[str, str]] = []
    calls: list[tuple[str, object]] = []
    monkeypatch.setattr(package_deps, "_read_marker", lambda name: None)
    monkeypatch.setattr(package_deps, "_write_marker", lambda name, fp: writes.append((name, fp)))
    monkeypatch.setattr(package_deps, "_python_spec_satisfied", lambda spec: False)
    monkeypatch.setattr(package_deps, "_install_python", lambda specs, **kw: calls.append(("python", list(specs))))
    monkeypatch.setattr(package_deps, "_install_node", lambda directory, **kw: calls.append(("node", directory)))
    monkeypatch.setattr(package_deps, "_install_rust", lambda manifest, **kw: calls.append(("rust", manifest)))

    report = install_package_dependencies(tmp_path, "ea-tool-demo")
    assert report.ok and not report.skipped
    assert report.python == ["demo-dep>=1"]
    assert report.node == [str(tmp_path / "ui")]
    assert report.rust == [str(tmp_path / "native" / "Cargo.toml")]
    assert calls == [
        ("python", ["demo-dep>=1"]),
        ("node", tmp_path / "ui"),
        ("rust", tmp_path / "native" / "Cargo.toml"),
    ]
    assert len(writes) == 1
    assert writes[0][0] == "ea-tool-demo"


def test_install_skips_when_marker_matches(tmp_path: Path, monkeypatch) -> None:
    _write(tmp_path / "pyproject.toml", '[project]\nname = "ea-tool-demo"\ndependencies = ["demo-dep>=1"]\n')
    specs = scan_package_dependencies(tmp_path)
    fp = package_deps._spec_fingerprint(tmp_path, specs)
    monkeypatch.setattr(package_deps, "_read_marker", lambda name: {"fingerprint": fp})
    monkeypatch.setattr(package_deps, "_install_python", lambda *a, **kw: pytest.fail("should not run pip"))
    report = install_package_dependencies(tmp_path, "ea-tool-demo")
    assert report.ok and report.skipped


def test_install_failure_propagates(tmp_path: Path, monkeypatch) -> None:
    _write(tmp_path / "pyproject.toml", '[project]\nname = "ea-tool-demo"\ndependencies = ["demo-dep>=1"]\n')
    monkeypatch.setattr(package_deps, "_read_marker", lambda name: None)
    monkeypatch.setattr(package_deps, "_python_spec_satisfied", lambda spec: False)

    def _boom(specs, **kw):
        raise PackageDependencyError("pip failed")

    monkeypatch.setattr(package_deps, "_install_python", _boom)
    with pytest.raises(PackageDependencyError, match="pip failed"):
        install_package_dependencies(tmp_path, "ea-tool-demo")


def test_finalize_install_installs_dependencies_before_discovery(tmp_path: Path, monkeypatch, disk_store) -> None:
    from encre.plugins import package_deps as deps_mod
    from encre.plugins._packaging_write import _finalize_install

    order: list[str] = []

    def _install(pkg_dir, plugin_name, **kwargs):
        order.append("deps")
        assert pkg_dir == tmp_path
        assert plugin_name == "ea-tool-demo"
        assert kwargs.get("force") is True

    class _Manifest:
        version = "0.5.1"

    class _Registry:
        def __init__(self) -> None:
            self.installed = False
            self.confirmed = False

        def get_manifest(self, name):
            return _Manifest() if name == "ea-tool-demo" else None

        def get(self, name):
            return None

        def discover_package(self, pkg_dir):
            order.append("discover")
            return True

        def record_installed(self, name, version, **kwargs):
            self.installed = True

        def confirm_activation(self, name, host=None):
            order.append("activate")
            self.confirmed = True
            return True

        def default_host_dict(self):
            return {}

        def record_uninstalled(self, name):
            pass

        def unregister(self, name):
            return False

    monkeypatch.setattr(deps_mod, "install_package_dependencies", _install)
    registry = _Registry()
    result = _finalize_install(
        registry,
        plugin_name="ea-tool-demo",
        version="0.5.1",
        pkg_dir=tmp_path,
        source="user",
    )
    assert result.ok, result.reason
    assert order == ["deps", "discover", "activate"]

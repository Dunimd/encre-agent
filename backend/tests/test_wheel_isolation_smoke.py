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
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

"""SPEC A.5: build both wheels and verify physical isolation in a fresh venv.

Builds ``encre-harness`` (top-level package ``encre``) and ``encre-agent``
(top-level package ``encre_agent``) with ``pip wheel``, installs the harness
wheel (with its declared dependencies) into a clean venv that does *not* use
``--system-site-packages`` (the developer's global site-packages contains
editable finders pointing into ``D:\\encre`` even under ``python -I``), then
installs the product wheel with ``--no-deps`` and checks coexistence.

All temporary artifacts live in ``%TEMP%\\encre-wheel-smoke-*`` and are removed
on teardown, together with any ``build/`` or ``*.egg-info`` directories that
``pip wheel`` newly created in the source trees.
"""


import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PYTHON = Path(r"D:\Python\python.exe")
BASE_PYTHON = DEFAULT_PYTHON if DEFAULT_PYTHON.is_file() else Path(sys.executable)

_WATCH_PARENTS = (REPO_ROOT, REPO_ROOT / "harness", REPO_ROOT / "core")

_HARNESS_ONLY_PROBE = r"""
import importlib.metadata as metadata
import importlib.util
import json
import sys
import sysconfig
from pathlib import Path

repo_root = Path(sys.argv[1]).resolve()
base_site = Path(sys.argv[2]).resolve()

import encre

purelib = Path(sysconfig.get_path("purelib")).resolve()
encre_file = Path(encre.__file__).resolve()
agent_spec = importlib.util.find_spec("encre_agent")
try:
    import encre_agent  # noqa: F401
    agent_import_error = None
except ImportError as exc:
    agent_import_error = f"{type(exc).__name__}: {exc}"

sys_path_entries = [str(Path(p).resolve()) for p in sys.path if p and Path(p).exists()]
leaked_paths = [
    p for p in sys_path_entries
    if Path(p).is_relative_to(repo_root) or Path(p).is_relative_to(base_site)
]
dist_names = sorted({(d.metadata.get("Name") or "").lower() for d in metadata.distributions()})
print(json.dumps({
    "encre_file": str(encre_file),
    "expected_init": str((purelib / "encre" / "__init__.py").resolve()),
    "encre_paths": sorted(str(Path(p).resolve()) for p in encre.__path__),
    "expected_encre_paths": [str((purelib / "encre").resolve())],
    "purelib": str(purelib),
    "agent_in_modules": "encre_agent" in sys.modules,
    "agent_spec_origin": None if agent_spec is None else agent_spec.origin,
    "agent_import_error": agent_import_error,
    "leaked_paths": leaked_paths,
    "sys_prefix": sys.prefix,
    "base_prefix": sys.base_prefix,
    "harness_version": metadata.version("encre-harness"),
    "dist_names": dist_names,
}))
"""

_BOTH_PACKAGES_PROBE = r"""
import json
import sys
import sysconfig
from pathlib import Path

repo_root = Path(sys.argv[1]).resolve()
order = sys.argv[2]
purelib = Path(sysconfig.get_path("purelib")).resolve()

if order == "encre-first":
    import encre
    agent_loaded_after_encre = "encre_agent" in sys.modules
    import encre_agent
    import encre_agent.host_tools  # noqa: F401
else:
    import encre_agent
    import encre_agent.host_tools  # noqa: F401
    agent_loaded_after_encre = True
    import encre

encre_file = Path(encre.__file__).resolve()
agent_file = Path(encre_agent.__file__).resolve()
print(json.dumps({
    "order": order,
    "encre_file": str(encre_file),
    "agent_file": str(agent_file),
    "expected_encre": str((purelib / "encre" / "__init__.py").resolve()),
    "expected_agent": str((purelib / "encre_agent" / "__init__.py").resolve()),
    "encre_paths": sorted(str(Path(p).resolve()) for p in encre.__path__),
    "expected_encre_paths": [str((purelib / "encre").resolve())],
    "agent_paths": sorted(str(Path(p).resolve()) for p in encre_agent.__path__),
    "expected_agent_paths": [str((purelib / "encre_agent").resolve())],
    "agent_loaded_after_encre": agent_loaded_after_encre,
    "agent_version": encre_agent.__version__,
    "from_repo": any(
        p.is_relative_to(repo_root) for p in (encre_file, agent_file)
    ),
}))
"""


def _clean_env() -> dict[str, str]:
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME"):
        env.pop(key, None)
    env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
    env["PIP_NO_INPUT"] = "1"
    return env


def _run(cmd: list[str], *, cwd: Path, timeout: int, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env if env is not None else _clean_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    assert result.returncode == 0, (
        f"command failed ({result.returncode}): {cmd}\n"
        f"--- stdout (tail) ---\n{result.stdout[-4000:]}\n"
        f"--- stderr (tail) ---\n{result.stderr[-6000:]}"
    )
    return result


def _run_probe(venv_python: Path, probe: str, args: list[str], cwd: Path) -> dict:
    result = _run([str(venv_python), "-I", "-c", probe, *args], cwd=cwd, timeout=60)
    return json.loads(result.stdout.strip().splitlines()[-1])


def _artifact_dirs() -> set[Path]:
    found: set[Path] = set()
    for parent in _WATCH_PARENTS:
        for child in parent.iterdir():
            if child.is_dir() and (
                child.name in ("build", "dist") or child.name.endswith(".egg-info")
            ):
                found.add(child.resolve())
    return found


def _rmtree(path: Path) -> None:
    for attempt in range(6):
        if not path.exists():
            return
        try:
            shutil.rmtree(path)
            return
        except PermissionError:
            time.sleep(0.3 * (attempt + 1))
    shutil.rmtree(path, ignore_errors=True)


def _metadata_fields(text: str) -> tuple[dict[str, str], list[str]]:
    fields: dict[str, str] = {}
    requires: list[str] = []
    for line in text.splitlines():
        if ":" not in line or line.startswith((" ", "\t")):
            continue
        key, value = line.split(":", 1)
        value = value.strip()
        if key == "Requires-Dist":
            requires.append(value)
        elif key not in fields:
            fields[key] = value
    return fields, requires


def _check_wheel_contents(
    wheel: Path, expected_dist: str, expected_pkg: str, expected_version: str
) -> None:
    assert wheel.name.startswith(expected_dist.replace("-", "_") + "-"), wheel.name
    with zipfile.ZipFile(wheel) as zf:
        names = zf.namelist()
        meta_names = [n for n in names if n.endswith(".dist-info/METADATA")]
        assert len(meta_names) == 1, f"{wheel.name}: METADATA entries {meta_names}"
        fields, requires = _metadata_fields(zf.read(meta_names[0]).decode("utf-8"))
        top_level_names = [
            n for n in names if n.endswith(".dist-info/top_level.txt")
        ]
        top_levels = (
            {line.strip() for line in zf.read(top_level_names[0]).decode("utf-8").splitlines() if line.strip()}
            if top_level_names
            else {expected_pkg}
        )

    assert fields.get("Name") == expected_dist, (wheel.name, fields.get("Name"))
    assert fields.get("Version") == expected_version, (wheel.name, fields.get("Version"))
    assert top_levels == {expected_pkg}, f"{wheel.name}: top_level.txt={top_levels}"

    for raw_name in names:
        name = raw_name.rstrip("/")
        parts = name.split("/") if name else []
        if name.endswith(".py"):
            assert name.startswith(f"{expected_pkg}/") or ".dist-info/" in name, (
                f"{wheel.name}: stray .py outside {expected_pkg}/: {name}"
            )
        if not parts or parts[0].endswith((".dist-info", ".data")):
            continue
        assert parts[0] == expected_pkg, (
            f"{wheel.name}: top-level entry {raw_name!r} is not under {expected_pkg}/"
        )
        assert parts[0] not in ("tools", "toolsets"), f"{wheel.name}: forbidden {raw_name}"
    assert "toolsets.py" not in names
    assert not any(n.startswith(("tools/", "toolsets/")) for n in names)

    if expected_pkg == "encre":
        assert not any(r.lower().startswith("encre-agent") for r in requires), requires
    else:
        assert f"encre-harness=={expected_version}" in requires, requires


@pytest.mark.timeout(300)
def test_wheel_build_and_clean_venv_isolation() -> None:
    expected_version = json.loads(
        (REPO_ROOT / "version.json").read_text(encoding="utf-8")
    )["version"]
    preexisting_artifacts = _artifact_dirs()
    temp_root = Path(tempfile.mkdtemp(prefix="encre-wheel-smoke-"))
    assert temp_root.name.startswith("encre-wheel-smoke-")
    assert temp_root.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())

    started = time.perf_counter()
    try:
        wheels_dir = temp_root / "wheels"
        wheels_dir.mkdir()
        env = _clean_env()

        # 1. Build the two independent wheels with pip's wheel command.
        for subdir in ("harness", "core"):
            _run(
                [
                    str(BASE_PYTHON), "-m", "pip", "wheel",
                    "--no-deps", "--no-build-isolation",
                    "--disable-pip-version-check", "--no-input",
                    "-w", str(wheels_dir), f"./{subdir}",
                ],
                cwd=REPO_ROOT,
                timeout=180,
                env=env,
            )

        harness_wheels = sorted(wheels_dir.glob("encre_harness-*.whl"))
        agent_wheels = sorted(wheels_dir.glob("encre_agent-*.whl"))
        assert len(harness_wheels) == 1, f"unexpected harness wheels: {harness_wheels}"
        assert len(agent_wheels) == 1, f"unexpected core wheels: {agent_wheels}"
        harness_whl = harness_wheels[0]
        agent_whl = agent_wheels[0]

        # 2. Wheel archive layout: only encre/ vs only encre_agent/, no tools/toolsets.
        _check_wheel_contents(harness_whl, "encre-harness", "encre", expected_version)
        _check_wheel_contents(agent_whl, "encre-agent", "encre_agent", expected_version)

        # 3. Pure clean venv (no --system-site-packages so global editable finders
        #    pointing at D:\encre cannot leak into the interpreter).
        venv_dir = temp_root / "venv"
        _run([str(BASE_PYTHON), "-m", "venv", str(venv_dir)], cwd=temp_root, timeout=120)
        cfg = (venv_dir / "pyvenv.cfg").read_text(encoding="utf-8")
        assert re.search(r"include-system-site-packages\s*=\s*false", cfg), cfg

        venv_python = (
            venv_dir / "Scripts" / "python.exe"
            if os.name == "nt"
            else venv_dir / "bin" / "python"
        )
        assert venv_python.is_file(), venv_python
        probe_cwd = temp_root / "probe-cwd"
        probe_cwd.mkdir()
        assert not probe_cwd.resolve().is_relative_to(REPO_ROOT.resolve())

        # sysconfig of *this* pytest process may differ from BASE_PYTHON's stdlib;
        # derive BASE_PYTHON's global site-packages directly for the leak check.
        base_site_out = _run(
            [str(BASE_PYTHON), "-I", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
            cwd=temp_root,
            timeout=30,
        ).stdout.strip()
        base_site = Path(base_site_out).resolve()

        # 4. Install only the harness wheel, letting pip resolve its own dependencies.
        _run(
            [
                str(venv_python), "-m", "pip", "install",
                "--disable-pip-version-check", "--no-input", str(harness_whl),
            ],
            cwd=probe_cwd,
            timeout=240,
        )
        _run([str(venv_python), "-m", "pip", "check"], cwd=probe_cwd, timeout=60)

        payload = _run_probe(
            venv_python,
            _HARNESS_ONLY_PROBE,
            [str(REPO_ROOT), str(base_site)],
            probe_cwd,
        )
        site_packages = Path(payload["purelib"]).resolve()
        assert site_packages.is_relative_to(venv_dir.resolve()), payload["purelib"]
        assert payload["encre_file"] == payload["expected_init"], payload
        assert Path(payload["encre_file"]).is_relative_to(venv_dir.resolve())
        assert not Path(payload["encre_file"]).is_relative_to(REPO_ROOT.resolve())
        assert payload["encre_paths"] == payload["expected_encre_paths"], payload["encre_paths"]
        assert payload["agent_in_modules"] is False
        assert payload["agent_spec_origin"] is None, payload["agent_spec_origin"]
        assert payload["agent_import_error"] is not None, "encre_agent unexpectedly importable"
        assert "encre-agent" not in payload["dist_names"], payload["dist_names"]
        assert payload["leaked_paths"] == [], f"sys.path leaked repo/global site-packages: {payload}"
        assert Path(payload["sys_prefix"]).resolve() == venv_dir.resolve()

        assert not (site_packages / "tools").exists(), "site-packages/tools must not exist"
        assert not (site_packages / "toolsets.py").exists(), "site-packages/toolsets.py must not exist"
        assert not (site_packages / "encre_agent").exists()

        # 4b. Core entry imports under ``-S`` (no site/.pth processing) so a
        #     dependency's ``.pth`` cannot mask a missing ``import importlib.util``.
        _no_pth_probe = r"""
import os
import sys

site_packages = sys.argv[1]
assert "importlib.util" not in sys.modules, "importlib.util unexpectedly preloaded under -S"
sys.path.append(site_packages)  # plain path entry: executes no .pth files
os.environ["ENCRE_DATA_DIR"] = sys.argv[2]
import importlib.util

assert importlib.util.spec_from_file_location is not None
import encre.utils.tokens
import encre.safety.engine
from encre.sdk import EncreSDK
from encre.safety.engine import EncreSafetyEngine
import encre.loop.runner
import encre.model_gateway
import encre.plugins._discovery_loader_part

assert EncreSDK is not None and EncreSafetyEngine is not None
print("NO_PTH_CORE_IMPORT_OK")
"""
        clean_data = temp_root / "no-pth-data"
        no_pth = _run(
            [
                str(venv_python), "-B", "-S", "-I", "-c",
                _no_pth_probe, str(site_packages), str(clean_data),
            ],
            cwd=probe_cwd,
            timeout=60,
        )
        assert "NO_PTH_CORE_IMPORT_OK" in no_pth.stdout

        # 5. Install the product wheel with --no-deps on top and verify coexistence.
        _run(
            [
                str(venv_python), "-m", "pip", "install",
                "--no-deps", "--disable-pip-version-check", "--no-input", str(agent_whl),
            ],
            cwd=probe_cwd,
            timeout=60,
        )
        assert not (site_packages / "tools").exists()
        assert not (site_packages / "toolsets.py").exists()

        for order in ("encre-first", "agent-first"):
            both = _run_probe(
                venv_python,
                _BOTH_PACKAGES_PROBE,
                [str(REPO_ROOT), order],
                probe_cwd,
            )
            assert both["encre_file"] == both["expected_encre"], both
            assert both["agent_file"] == both["expected_agent"], both
            assert both["encre_file"] != both["agent_file"]
            assert both["encre_paths"] == both["expected_encre_paths"], both["encre_paths"]
            assert both["agent_paths"] == both["expected_agent_paths"], both["agent_paths"]
            assert both["from_repo"] is False
            assert Path(both["encre_file"]).is_relative_to(venv_dir.resolve())
            assert Path(both["agent_file"]).is_relative_to(venv_dir.resolve())
            assert both["agent_version"] == expected_version
            if order == "encre-first":
                assert both["agent_loaded_after_encre"] is False

        elapsed = time.perf_counter() - started
        print(f"\n[wheel-smoke] SPEC A.5 passed in {elapsed:.1f}s")
    finally:
        for created in sorted(
            _artifact_dirs() - preexisting_artifacts,
            key=lambda p: len(p.parts),
            reverse=True,
        ):
            _rmtree(created)
        _rmtree(temp_root)

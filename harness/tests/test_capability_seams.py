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

"""The capability seams are the only way to reach the machine.

Base and product code call ``encre.capabilities.{fs,net,host,process}``
directly; plugins call ``encre.pluginapi``, which delegates to the same seam.
This module proves the three layers of enforcement actually bite:

* **Seam** -- writes stay inside the mounted roots, egress refuses private
  addresses and unmatched hosts, one-shot process runs report timeouts.
* **Runtime guard** -- an audit hook rejects disk/network/exec use that has no
  seam frame on the stack, even when the caller imports a raw module.
* **Plugin source gate** -- a plugin importing raw modules or internal source
  is rejected before it is loaded.
"""


import sys

import pytest

from encre.capabilities import fs, host, net
from encre.capabilities.process import run_oneshot_text
from encre.plugins import sdk_guard
from encre.sandbox import guard


@pytest.fixture()
def mounted(tmp_path, monkeypatch):
    """Mount *tmp_path* as the only writable root for one test."""
    root = tmp_path / "root"
    root.mkdir()
    monkeypatch.setattr(fs, "_ROOTS", [str(root)])
    return root


def test_fs_write_stays_inside_the_mounted_root(mounted):
    target = mounted / "nested" / "artifact.txt"
    fs.write_text(target, "hello")
    assert fs.read_text(target) == "hello"


def test_fs_rejects_paths_outside_the_mounted_root(mounted, tmp_path):
    with pytest.raises(fs.FsDenied):
        fs.write_text(tmp_path / "escape.txt", "nope")
    with pytest.raises(fs.FsDenied):
        fs.confine(tmp_path / "escape.txt")
    with pytest.raises(fs.FsDenied):
        fs.remove(tmp_path / "escape.txt")


def test_fs_rejects_device_namespace_paths(mounted):
    device = "\\\\.\\PhysicalDrive0" if sys.platform == "win32" else "/dev/sda"
    with pytest.raises(fs.FsDenied):
        fs.confine(device)


def test_fs_atomic_write_replaces_in_place(mounted):
    target = mounted / "state.json"
    fs.write_text(target, '{"a": 1}')
    fs.atomic_write(target, b'{"a": 2}')
    assert target.read_text(encoding="utf-8") == '{"a": 2}'
    assert [p.name for p in mounted.iterdir()] == ["state.json"]


def test_net_refuses_private_and_loopback_targets():
    assert not net.egress_allowed("http://127.0.0.1:8080/")
    assert not net.egress_allowed("http://10.0.0.5/")
    assert not net.egress_allowed("http://localhost/")
    with pytest.raises(net.EgressDenied):
        net.check_url("http://169.254.169.254/latest/meta-data/")


def test_net_domain_policy_default_denies_unmatched_hosts():
    try:
        net.set_egress_policy({"example.com": "allow"}, default="deny")
        assert net.egress_allowed("https://example.com/path")
        assert not net.egress_allowed("https://elsewhere.test/")
    finally:
        net.set_egress_policy({}, "allow")


def test_host_identity_comes_from_the_seam():
    assert host.hostname()
    codepage = host.system_ansi_codepage()
    assert codepage is None or codepage.startswith("cp")


def test_run_oneshot_text_reports_output():
    result = run_oneshot_text([sys.executable, "-c", "print('ok')"])
    assert result["code"] == 0
    assert "ok" in result["stdout"]
    assert result["timed_out"] is False


def test_run_oneshot_text_reports_timeout():
    result = run_oneshot_text(
        [sys.executable, "-c", "import time; time.sleep(5)"],
        timeout=0.2,
    )
    assert result["timed_out"] is True
    assert result["code"] == -1


def test_guard_blocks_writes_without_a_seam_frame(tmp_path):
    root = tmp_path / "root"
    outside = tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    try:
        guard.activate(writable_roots=[str(root)])
        (root / "inside.txt").write_text("fine", encoding="utf-8")
        with pytest.raises(guard.SandboxViolation):
            (outside / "escape.txt").write_text("nope", encoding="utf-8")
    finally:
        guard.deactivate()
        fs.set_roots([])


def test_guard_blocks_raw_subprocess_without_a_seam_frame():
    import subprocess

    try:
        guard.activate(writable_roots=[], network_default="deny")
        with pytest.raises(guard.SandboxViolation):
            subprocess.run([sys.executable, "-c", "pass"], check=False)
    finally:
        guard.deactivate()
        fs.set_roots([])
        net.set_egress_policy({}, "allow")


def test_sdk_guard_rejects_raw_module_imports(tmp_path):
    plugin = tmp_path / "bad_plugin.py"
    plugin.write_text("import subprocess\n", encoding="utf-8")
    with pytest.raises(sdk_guard.PluginRejected):
        sdk_guard.enforce(plugin, strict=True, plugin="bad")


def test_sdk_guard_rejects_internal_imports(tmp_path):
    plugin = tmp_path / "internal_plugin.py"
    plugin.write_text("from encre.tools.base import Tool\n", encoding="utf-8")
    rules = {v.rule for v in sdk_guard.scan_source(plugin)}
    assert "internal-import" in rules


def test_sdk_guard_accepts_sdk_only_plugins(tmp_path):
    plugin = tmp_path / "good_plugin.py"
    plugin.write_text(
        "from encre.pluginapi import tools\n\n\ndef run():\n    return tools\n",
        encoding="utf-8",
    )
    assert sdk_guard.scan_source(plugin) == []

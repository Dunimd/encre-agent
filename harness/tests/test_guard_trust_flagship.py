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

"""Flagship regressions for sandbox guard trust, credential and scope hardening."""

from __future__ import annotations

import os
import sys
import types
from pathlib import Path

import pytest

from encre.sandbox import guard


def test_guard_frame_attribution_rejects_forged_exec_module() -> None:
    """P0-1: a forged ``sys.modules`` module cannot borrow process exec grants."""
    import encre.capabilities.process as real_proc

    forged = types.ModuleType("encre.capabilities.process")
    forged.__file__ = str(real_proc.__file__)
    forged.__spec__ = real_proc.__spec__
    forged.__loader__ = real_proc.__loader__
    payload = "import subprocess\nsubprocess.run(['cmd', '/c', 'echo', 'x'])\n" if sys.platform == "win32" else (
        "import subprocess\nsubprocess.run(['/bin/true'])\n"
    )
    code = compile(payload, forged.__file__, "exec")
    saved = sys.modules.get("encre.capabilities.process")
    sys.modules["encre.capabilities.process"] = forged
    try:
        with guard.use_policy(writable_roots=[], network_default="deny", allowed_commands=()):
            with pytest.raises(guard.SandboxViolation):
                exec(code, forged.__dict__)
    finally:
        if saved is not None:
            sys.modules["encre.capabilities.process"] = saved
        else:
            sys.modules.pop("encre.capabilities.process", None)


def test_guard_frame_attribution_rejects_forged_net_module() -> None:
    """P0-1: a forged ``encre.capabilities.net`` module cannot borrow net grants."""
    import encre.capabilities.net as real_net

    forged = types.ModuleType("encre.capabilities.net")
    forged.__file__ = str(real_net.__file__)
    forged.__spec__ = real_net.__spec__
    forged.__loader__ = real_net.__loader__
    payload = (
        "import socket\n"
        "s = socket.socket()\n"
        "try:\n"
        "    s.connect(('203.0.113.1', 80))\n"
        "finally:\n"
        "    s.close()\n"
    )
    code = compile(payload, forged.__file__, "exec")
    saved = sys.modules.get("encre.capabilities.net")
    sys.modules["encre.capabilities.net"] = forged
    try:
        with guard.use_policy(writable_roots=[], network_default="deny", allowed_commands=()):
            with pytest.raises(guard.SandboxViolation):
                exec(code, forged.__dict__)
    finally:
        if saved is not None:
            sys.modules["encre.capabilities.net"] = saved
        else:
            sys.modules.pop("encre.capabilities.net", None)


def test_guard_frame_attribution_rejects_forged_module_function() -> None:
    """P0-1: a forged module whose function self-collects code earns no grant."""
    import subprocess

    import encre.capabilities.process as real_proc

    forged = types.ModuleType("encre.capabilities.process")
    forged.__file__ = str(real_proc.__file__)
    forged.__spec__ = real_proc.__spec__
    forged.__loader__ = real_proc.__loader__
    payload = "import subprocess\ndef go():\n    subprocess.run(['cmd', '/c', 'echo', 'x'])\n"
    exec(compile(payload, forged.__file__, "exec"), forged.__dict__)
    saved = sys.modules.get("encre.capabilities.process")
    sys.modules["encre.capabilities.process"] = forged
    try:
        with guard.use_policy(writable_roots=[], network_default="deny", allowed_commands=()):
            with pytest.raises(guard.SandboxViolation):
                forged.go()
    finally:
        if saved is not None:
            sys.modules["encre.capabilities.process"] = saved
        else:
            sys.modules.pop("encre.capabilities.process", None)
        # The genuine module object remains registered after the forged
        # replacement is removed; its identity is never overwritten by the
        # lookalike above.
        assert guard._TRUSTED_MODULE_OBJECTS.get("encre.capabilities.process") is real_proc
        assert isinstance(subprocess, types.ModuleType)


def test_guard_denies_credential_paths_inside_plugin_root(tmp_path: Path) -> None:
    """P2-2: plugin_root never exempts credential files or credential directories."""
    plugin = tmp_path / "plugin"
    plugin.mkdir()
    env_file = plugin / ".env"
    env_file.write_text("SECRET=1", encoding="utf-8")
    ssh_dir = plugin / ".ssh"
    ssh_dir.mkdir()
    (ssh_dir / "id_rsa").write_text("KEY", encoding="utf-8")
    with guard.use_policy(
        writable_roots=[str(tmp_path / "out")],
        plugin_root=str(plugin),
        network_default="deny",
    ):
        with pytest.raises(guard.SandboxViolation):
            with open(env_file, "r", encoding="utf-8") as fh:
                fh.read()
        with pytest.raises(guard.SandboxViolation):
            os.listdir(ssh_dir)


def test_guard_denies_plugin_root_hardlink_to_credential_inode(tmp_path: Path) -> None:
    """P2-2: a benignly named hardlink aliasing an indexed secret inode is denied."""
    secret = tmp_path / "host_secret"
    secret.write_text("TOP-SECRET", encoding="utf-8")
    plugin = tmp_path / "plugin"
    plugin.mkdir()
    alias = plugin / "innocent.txt"
    os.link(secret, alias)
    st = os.stat(secret)
    key = (st.st_dev, st.st_ino)
    guard._SECRET_INODES.add(key)
    try:
        with guard.use_policy(
            writable_roots=[str(tmp_path / "out")],
            plugin_root=str(plugin),
            network_default="deny",
        ):
            with pytest.raises(guard.SandboxViolation):
                alias.read_text(encoding="utf-8")
    finally:
        guard._SECRET_INODES.discard(key)


def test_deactivate_only_pops_innermost_manual_scope() -> None:
    """P2-10: deactivate() ignores a use_policy scope on top of a manual activate()."""
    guard.activate(writable_roots=(), network_default="deny")
    try:
        assert guard.is_active()
        with guard.use_policy(writable_roots=(), network_default="deny"):
            guard.deactivate()  # innermost entry is use_policy -> ignored
            assert guard.is_active()
        assert guard.is_active()
    finally:
        guard.deactivate()
    assert not guard.is_active()
    # A second deactivate with no manual scope is a harmless no-op.
    guard.deactivate()
    assert not guard.is_active()
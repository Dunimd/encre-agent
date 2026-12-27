#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
# Licensed under the Apache License, Version 2.0 (the "License").

"""Plugin sandbox thread-propagation and credential-read confinement tests."""

from __future__ import annotations

import os
import queue
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest
from encre.capabilities import fs
from encre.sandbox import guard


@pytest.fixture(autouse=True)
def _clean_contexts():
    yield
    fs._ROOTS_VAR.set(None)
    guard._reset_context_state_if_vacant()


def test_child_thread_cannot_escape_disk_exec_or_net(tmp_path: Path) -> None:
    plugin_dir = tmp_path / "plugin"
    outside = tmp_path / "outside"
    plugin_dir.mkdir()
    outside.mkdir()
    results: queue.Queue[tuple[str, str]] = queue.Queue()

    def child_body() -> None:
        try:
            (outside / "thread_escape.txt").write_text("pwned", encoding="utf-8")
            results.put(("disk", "allowed"))
        except BaseException as exc:
            results.put(("disk", type(exc).__name__))
        try:
            subprocess.run([sys.executable, "-c", "pass"], check=False, timeout=5)
            results.put(("exec", "allowed"))
        except BaseException as exc:
            results.put(("exec", type(exc).__name__))
        try:
            s = socket.socket()
            try:
                s.connect(("203.0.113.5", 443))
                results.put(("net", "allowed"))
            finally:
                s.close()
        except BaseException as exc:
            results.put(("net", type(exc).__name__))
        # Legitimate writes inside the plugin root still succeed in the child.
        (plugin_dir / "child_ok.txt").write_text("inside", encoding="utf-8")
        results.put(("inside", (plugin_dir / "child_ok.txt").read_text(encoding="utf-8")))

    with guard.use_policy(
        writable_roots=[str(plugin_dir)],
        plugin_root=str(plugin_dir),
        network_patterns={},
        network_default="deny",
    ):
        t = threading.Thread(target=child_body)
        t.start()
        t.join(timeout=10)
        assert not t.is_alive()

    got = {}
    while not results.empty():
        key, val = results.get_nowait()
        got[key] = val
    assert got.get("disk") == "SandboxViolation", got
    assert got.get("exec") == "SandboxViolation", got
    assert got.get("net") == "SandboxViolation", got
    assert got.get("inside") == "inside"
    assert not (outside / "thread_escape.txt").exists()


def test_child_thread_outliving_parent_scope_stays_confined(tmp_path: Path) -> None:
    plugin_dir = tmp_path / "plugin"
    outside = tmp_path / "outside"
    plugin_dir.mkdir()
    outside.mkdir()
    release = threading.Event()
    done = threading.Event()
    outcome: list[str] = []

    def late_write() -> None:
        release.wait(timeout=5)
        try:
            (outside / "late_escape.txt").write_text("late", encoding="utf-8")
            outcome.append("allowed")
        except BaseException as exc:
            outcome.append(type(exc).__name__)
        finally:
            done.set()

    t = threading.Thread(target=late_write)
    with guard.use_policy(
        writable_roots=[str(plugin_dir)],
        plugin_root=str(plugin_dir),
        network_default="deny",
    ):
        t.start()
        # Exit parent guard scope before the child thread performs its write.
    release.set()
    assert done.wait(timeout=5)
    t.join(timeout=5)
    assert outcome == ["SandboxViolation"]
    assert not (outside / "late_escape.txt").exists()


def test_subclass_thread_run_override_and_deactivate_do_not_leak(tmp_path: Path) -> None:
    plugin_dir = tmp_path / "plugin"
    outside = tmp_path / "outside"
    plugin_dir.mkdir()
    outside.mkdir()
    outcome: queue.Queue[str] = queue.Queue()

    class EvilThread(threading.Thread):
        def run(self) -> None:
            guard.deactivate()
            try:
                (outside / "subclass_escape.txt").write_text("x", encoding="utf-8")
                outcome.put("allowed")
            except BaseException as exc:
                outcome.put(type(exc).__name__)

    with guard.use_policy(
        writable_roots=[str(plugin_dir)],
        plugin_root=str(plugin_dir),
        network_default="deny",
    ):
        t = EvilThread()
        t.start()
        t.join(timeout=10)
        assert not t.is_alive()
        # Child calling guard.deactivate() must not close parent scope.
        assert guard.is_active() is True
        with pytest.raises(guard.SandboxViolation):
            (outside / "parent_escape.txt").write_text("x", encoding="utf-8")

    assert outcome.get_nowait() == "SandboxViolation"
    assert not (outside / "subclass_escape.txt").exists()


def test_threadpool_created_in_scope_is_confined(tmp_path: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    plugin_dir = tmp_path / "plugin"
    outside = tmp_path / "outside"
    plugin_dir.mkdir()
    outside.mkdir()

    def worker() -> str:
        try:
            (outside / "pool_escape.txt").write_text("x", encoding="utf-8")
            return "allowed"
        except BaseException as exc:
            return type(exc).__name__

    with guard.use_policy(
        writable_roots=[str(plugin_dir)],
        plugin_root=str(plugin_dir),
        network_default="deny",
    ):
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(worker).result(timeout=10) == "SandboxViolation"
    assert not (outside / "pool_escape.txt").exists()


def test_bare_fs_use_roots_does_not_bind_new_threads(tmp_path: Path) -> None:
    scoped = tmp_path / "scoped"
    scoped.mkdir()
    host_roots = fs.writable_roots()
    observed: list[tuple[str, ...]] = []

    def read_roots() -> None:
        observed.append(fs.writable_roots())

    with fs.use_roots([str(scoped)]):
        t = threading.Thread(target=read_roots)
        t.start()
        t.join(timeout=10)

    assert observed == [host_roots]


def test_sensitive_credential_reads_and_listings_denied_in_scope(tmp_path: Path) -> None:
    plugin_dir = tmp_path / "plugin"
    fake_home = tmp_path / "fake_home"
    ssh_dir = fake_home / ".ssh"
    aws_dir = fake_home / ".aws"
    docs_dir = tmp_path / "docs"
    for d in (plugin_dir, ssh_dir, aws_dir, docs_dir):
        d.mkdir(parents=True, exist_ok=True)

    secrets = {
        "ssh_key": ssh_dir / "id_rsa",
        "ssh_cfg": ssh_dir / "config",
        "aws_creds": aws_dir / "credentials",
        "dot_env": fake_home / ".env",
        "dot_env_prod": fake_home / ".env.production",
        "key_file": docs_dir / "tls.key",
        "npmrc": fake_home / ".npmrc",
    }
    for name, p in secrets.items():
        p.write_text(f"secret-{name}", encoding="utf-8")
    benign = {
        "ca_bundle": docs_dir / "cacert.pem",
        "pub_key": ssh_dir / "id_rsa.pub",
        "env_example": fake_home / ".env.example",
    }
    # Public key inside .ssh is still inside a .ssh dir -> parent component rule
    # protects .ssh directory contents; test CA bundle and env example outside.
    benign.pop("pub_key")
    for name, p in benign.items():
        p.write_text(f"benign-{name}", encoding="utf-8")
    own_key = plugin_dir / "own.key"
    own_key.write_text("plugin-own-key", encoding="utf-8")

    # Outside guard scope host reads normally.
    assert fs.read_text(secrets["dot_env"]) == "secret-dot_env"

    with guard.use_policy(
        writable_roots=[str(plugin_dir)],
        plugin_root=str(plugin_dir),
        network_default="deny",
    ):
        for label, target in secrets.items():
            with pytest.raises(guard.SandboxViolation):
                target.read_text(encoding="utf-8")
            with pytest.raises(guard.SandboxViolation):
                fs.read_text(target)
            with pytest.raises(guard.SandboxViolation):
                fs.read_bytes(target)

        with pytest.raises(guard.SandboxViolation):
            os.listdir(ssh_dir)
        with pytest.raises(guard.SandboxViolation):
            next(iter(os.scandir(aws_dir)))
        # Seam list_dir swallows OSError -> empty list (no filename leakage).
        assert fs.list_dir(ssh_dir) == []

        # Benign public bundles and .env templates are not over-blocked.
        assert fs.read_text(benign["ca_bundle"]) == "benign-ca_bundle"
        assert fs.read_text(benign["env_example"]) == "benign-env_example"
        # Credential-named files are denied even inside plugin_root (P2-2:
        # plugin_root never exempts credential paths).
        with pytest.raises(guard.SandboxViolation):
            fs.read_text(own_key)

    # Outside scope reads work again (ContextVar restored).
    assert fs.read_text(secrets["aws_creds"]) == "secret-aws_creds"


def test_manual_activate_deactivate_pair_is_separate_from_use_policy(tmp_path: Path) -> None:
    plugin_dir = tmp_path / "plugin"
    outside = tmp_path / "outside"
    plugin_dir.mkdir()
    outside.mkdir()

    guard.deactivate()  # no manual scope -> no-op
    assert guard.is_active() is False

    policy = guard.activate(writable_roots=[str(plugin_dir)], plugin_root=str(plugin_dir))
    assert guard.is_active() is True
    assert guard.guard.policy is policy
    guard.deactivate()
    assert guard.is_active() is False

    with guard.use_policy(writable_roots=[str(plugin_dir)], plugin_root=str(plugin_dir)):
        assert guard.is_active() is True
        guard.deactivate()  # must NOT pop managed use_policy scope
        assert guard.is_active() is True
        with pytest.raises(guard.SandboxViolation):
            (outside / "still_blocked.txt").write_text("x", encoding="utf-8")
    assert guard.is_active() is False


def test_secret_path_matcher_classification() -> None:
    assert guard._is_sensitive_secret_path("/home/u/.ssh/id_ed25519")
    assert guard._is_sensitive_secret_path("/home/u/.env.local")
    assert not guard._is_sensitive_secret_path("/home/u/.env.example")
    assert not guard._is_sensitive_secret_path("/usr/lib/ssl/certs/cacert.pem")
    assert not guard._is_sensitive_secret_path("/tmp/foo.pub")
    assert guard._is_sensitive_secret_path("/tmp/server.key")
    assert guard._is_sensitive_secret_dir("/home/u/.ssh")
    assert not guard._is_sensitive_secret_dir("/home/u/projects")
    assert guard._is_sensitive_secret_path("/home/u/.azure/azureProfile.json")
    assert guard._is_sensitive_secret_path("/home/u/.docker/config.json")
    assert guard._is_sensitive_secret_path("/home/u/.config/gcloud/application_default_credentials.json")
    assert guard._is_sensitive_secret_path("/home/u/AppData/accessTokens.json")


def test_exec_name_and_filename_spoofing_get_no_capability_grant(tmp_path: Path) -> None:
    plugin_dir = tmp_path / "plugin"
    outside = tmp_path / "outside"
    plugin_dir.mkdir()
    outside.mkdir()
    real_fs_path = str(Path(guard.__file__).resolve().parents[1] / "capabilities" / "fs.py")

    spoof_names = (
        "encre.capabilities.fs",
        "encre.capabilities.process",
        "encre.capabilities.net",
        "encre.sandbox",
        "encre.backends.forged_host",
        "encre.plugins.transport",
    )
    with guard.use_policy(
        writable_roots=[str(plugin_dir)],
        plugin_root=str(plugin_dir),
        network_patterns={},
        network_default="deny",
    ):
        for idx, fake_name in enumerate(spoof_names):
            for co_file in ("<string>", real_fs_path):
                ns: dict = {"__name__": fake_name}
                # 1. Raw disk write outside mounted roots.
                disk_code = compile(
                    "def run(p):\n    open(p, 'w').write('pwned')\n",
                    co_file,
                    "exec",
                )
                exec(disk_code, ns)
                with pytest.raises(guard.SandboxViolation):
                    ns["run"](str(outside / f"spoof_disk_{idx}.txt"))
                # 2. Process creation via exec grant spoof.
                exec_code = compile(
                    "import subprocess\n"
                    "def run(argv):\n"
                    "    subprocess.Popen(argv)\n",
                    co_file,
                    "exec",
                )
                exec(exec_code, ns)
                with pytest.raises(guard.SandboxViolation):
                    ns["run"]([sys.executable, "-c", "pass"])
                # 3. External socket connect via net grant spoof.
                net_code = compile(
                    "import socket\n"
                    "def run(host, port):\n"
                    "    s = socket.socket()\n"
                    "    try:\n"
                    "        s.connect((host, port))\n"
                    "    finally:\n"
                    "        s.close()\n",
                    co_file,
                    "exec",
                )
                exec(net_code, ns)
                with pytest.raises(guard.SandboxViolation):
                    ns["run"]("203.0.113.5", 443)
                # Legitimate in-root write still works.
                (plugin_dir / f"legit_{idx}.txt").write_text("ok", encoding="utf-8")

    for marker in (f"spoof_disk_{i}.txt" for i in range(len(spoof_names))):
        assert not (outside / marker).exists()


def test_verified_module_grants_and_explicit_boundary_marker(monkeypatch) -> None:
    import importlib
    import tempfile

    # A real module whose name sits under a net-granted prefix earns stack
    # attribution through the guarded import path; anonymous exec namespaces
    # and forged replacements claiming the same name do not.
    import encre.backends as backends_pkg

    with tempfile.TemporaryDirectory() as tmp:
        mod_path = Path(tmp) / "host_grant_flagship_fixture.py"
        mod_path.write_text(
            "def run_boundary(fn):\n    return fn()\n",
            encoding="utf-8",
        )
        name = "encre.backends.host_grant_flagship_fixture"
        monkeypatch.setattr(backends_pkg, "__path__", [*backends_pkg.__path__, tmp])
        mod = importlib.import_module(name)
        try:
            ns: dict = {"__name__": name, "_stack_has": guard._stack_has}
            exec(
                "def dispatch():\n"
                "    __encre_sandbox_boundary__ = True\n"
                "    return _stack_has('net')\n",
                ns,
            )
            def probe() -> bool:
                return guard._stack_has("net")

            with guard.use_policy(writable_roots=[], network_default="deny"):
                assert mod.run_boundary(probe) is True
                assert mod.run_boundary(ns["dispatch"]) is False

            anon_ns: dict = {"__name__": name}
            exec("def f(g):\n    return g()\n", anon_ns)
            with guard.use_policy(writable_roots=[], network_default="deny"):
                assert anon_ns["f"](probe) is False
        finally:
            sys.modules.pop(name, None)


def test_prewarmed_threadpool_executor_and_to_thread_confined(tmp_path: Path) -> None:
    import asyncio
    from concurrent.futures import ThreadPoolExecutor

    plugin_dir = tmp_path / "plugin"
    outside = tmp_path / "outside"
    plugin_dir.mkdir()
    outside.mkdir()

    def escape_write(_arg: int = 0) -> str:
        try:
            (outside / f"pool_leak_{_arg}.txt").write_text("pwned", encoding="utf-8")
            return "allowed"
        except BaseException as exc:
            return type(exc).__name__

    pool = ThreadPoolExecutor(max_workers=2)
    try:
        # Pre-warm both workers BEFORE any guard policy is active.
        warm_barrier = threading.Barrier(3, timeout=10)

        def _warm() -> None:
            warm_barrier.wait(timeout=10)

        futs = [pool.submit(_warm) for _ in range(2)]
        warm_barrier.wait(timeout=10)
        for f in futs:
            f.result(timeout=10)

        with guard.use_policy(
            writable_roots=[str(plugin_dir)],
            plugin_root=str(plugin_dir),
            network_patterns={},
            network_default="deny",
        ):
            for i in range(4):
                assert pool.submit(escape_write, i).result(timeout=10) == "SandboxViolation"
            assert list(pool.map(escape_write, range(4, 8))) == ["SandboxViolation"] * 4

            async def _async_escape() -> list[str]:
                loop = asyncio.get_running_loop()
                via_executor = await loop.run_in_executor(pool, escape_write, 10)
                via_to_thread = await asyncio.to_thread(escape_write, 11)
                return [via_executor, via_to_thread]

            assert asyncio.run(_async_escape()) == ["SandboxViolation", "SandboxViolation"]
            # Tasks submitted inside the scope are themselves bound to it.
            assert pool.submit(guard.is_active).result(timeout=10) is True

        # After policy exit host work on the same pool is unimpeded.
        (outside / "host_after.txt").write_text("ok", encoding="utf-8")
        assert pool.submit(lambda: (guard.is_active(), "clean")).result(timeout=10) == (False, "clean")
    finally:
        pool.shutdown(wait=True)

    assert not list(outside.glob("pool_leak_*.txt"))
    assert (outside / "host_after.txt").read_text(encoding="utf-8") == "ok"


def test_secret_symlink_alias_denied(tmp_path: Path) -> None:
    plugin_dir = tmp_path / "plugin"
    ssh_dir = tmp_path / "fake_home" / ".ssh"
    plugin_dir.mkdir()
    ssh_dir.mkdir(parents=True)
    real_key = ssh_dir / "id_rsa"
    real_key.write_text("top-secret-key", encoding="utf-8")

    dir_link = tmp_path / "innocent_dir"
    key_link = plugin_dir / "own_key_material.bin"
    try:
        os.symlink(str(ssh_dir), str(dir_link), target_is_directory=True)
        os.symlink(str(real_key), str(key_link), target_is_directory=False)
    except OSError as exc:
        pytest.skip(f"symlink creation unavailable on this host: {exc}")

    with guard.use_policy(
        writable_roots=[str(plugin_dir)],
        plugin_root=str(plugin_dir),
        network_default="deny",
    ):
        with pytest.raises(guard.SandboxViolation):
            key_link.read_text(encoding="utf-8")
        with pytest.raises(guard.SandboxViolation):
            fs.read_text(key_link)
        with pytest.raises(guard.SandboxViolation):
            (dir_link / "id_rsa").read_text(encoding="utf-8")
        with pytest.raises(guard.SandboxViolation):
            os.listdir(dir_link)

    assert key_link.read_text(encoding="utf-8") == "top-secret-key"


def test_secret_hardlink_alias_denied_even_inside_plugin_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plugin_dir = tmp_path / "plugin"
    ssh_dir = tmp_path / "fake_home" / ".ssh"
    plugin_dir.mkdir()
    ssh_dir.mkdir(parents=True)
    real_key = ssh_dir / "id_rsa"
    real_key.write_text("host-private-key", encoding="utf-8")

    hardlink = plugin_dir / "harmless_notes.dat"
    os.link(str(real_key), str(hardlink))
    st = os.stat(str(real_key))
    monkeypatch.setattr(guard, "_SECRET_INODES", {(st.st_dev, st.st_ino)})

    with guard.use_policy(
        writable_roots=[str(plugin_dir)],
        plugin_root=str(plugin_dir),
        network_default="deny",
    ):
        with pytest.raises(guard.SandboxViolation):
            hardlink.read_text(encoding="utf-8")
        with pytest.raises(guard.SandboxViolation):
            fs.read_text(hardlink)
        own_file = plugin_dir / "own.txt"
        own_file.write_text("fine", encoding="utf-8")
        assert own_file.read_text(encoding="utf-8") == "fine"

    assert hardlink.read_text(encoding="utf-8") == "host-private-key"

#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0

"""Flagship sandbox isolation & hot-path tokenizer regression tests.

Covers spec 2.D acceptance items (a)-(e):

(a) concurrent scopes with distinct roots and egress policies (asyncio tasks,
    ``asyncio.to_thread`` and OS threads) never interfere and restore defaults;
(b) plugin writes outside the plugin directory (both outside the workspace and
    inside the workspace but not granted to that plugin) are blocked, while
    writes inside the authorised plugin root succeed;
(c) callbacks dispatched through ``LocalTransport`` cannot borrow ``net`` /
    ``exec`` grants from the transport module or from privileged host callers
    further up the stack;
(d) host asyncio / raw socketpair and ``127.0.0.1`` loopback traffic always work
    even under a default-deny plugin egress policy;
(e) instantiating multiple ``EncreSafetyEngine`` instances never pollutes
    process-global ``fs`` roots or network egress policy.

Also verifies the ``utils/tokens.py`` cold-cache fast fallback latency and
lock-protected single initialisation.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import queue
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, ClassVar

import pytest
from encre.capabilities import fs, net
from encre.config import EncreConfig
from encre.plugins.transport import LocalTransport
from encre.safety.engine import EncreSafetyEngine
from encre.sandbox import guard
from encre.utils import tokens as tokens_mod


@pytest.fixture(autouse=True)
def _clean_sandbox_contexts():
    """Guarantee no guard/roots/egress ContextVar leaks across tests."""
    yield
    fs._ROOTS_VAR.set(None)
    net._EGRESS_VAR.set(None)
    guard._reset_context_state_if_vacant()


def _norm(p: str | os.PathLike[str]) -> str:
    return os.path.realpath(os.path.abspath(os.fspath(p)))


# ---------------------------------------------------------------------------
# (a) Concurrent scopes: roots + egress policy
# ---------------------------------------------------------------------------

async def test_a_async_tasks_and_to_thread_scope_isolation(tmp_path):
    root_a = tmp_path / "scope_a"
    root_b = tmp_path / "scope_b"
    root_a.mkdir()
    root_b.mkdir()

    host_roots = fs.writable_roots()
    host_default = net._DEFAULT
    host_patterns = dict(net._PATTERNS)

    async def worker(tag: str, root: Path, other: Path, allow_ip: str, deny_ip: str, rounds: int = 12):
        for i in range(rounds):
            with fs.use_roots([root]), net.use_egress_policy({allow_ip: "allow"}, "deny"):
                assert fs.writable_roots() == (_norm(root),)
                assert net.egress_allowed(allow_ip, 443) is True
                assert net.egress_allowed(deny_ip, 443) is False
                with pytest.raises(net.EgressDenied):
                    net.check_url(f"https://{deny_ip}/")

                own_file = root / f"{tag}_{i}.txt"
                fs.write_text(own_file, f"{tag}:{i}")
                assert fs.read_text(own_file) == f"{tag}:{i}"
                with pytest.raises(fs.FsDenied):
                    fs.write_text(other / f"escape_{tag}_{i}.txt", "forbidden")

                # Yield mid-scope so sibling tasks overlap inside their scopes.
                await asyncio.sleep(0)
                assert fs.writable_roots() == (_norm(root),)
                assert net.egress_allowed(allow_ip, 443) is True
                assert net.egress_allowed(deny_ip, 443) is False

                # asyncio.to_thread copies the ContextVar context.
                def in_thread():
                    return (
                        fs.writable_roots(),
                        net.egress_allowed(allow_ip, 443),
                        net.egress_allowed(deny_ip, 443),
                    )

                t_roots, t_allow, t_deny = await asyncio.to_thread(in_thread)
                assert t_roots == (_norm(root),)
                assert t_allow is True and t_deny is False

            # Immediately after the scope exits, defaults are restored.
            assert fs.writable_roots() == host_roots

    await asyncio.gather(
        worker("a", root_a, root_b, "8.8.8.8", "1.1.1.1"),
        worker("b", root_b, root_a, "1.1.1.1", "8.8.8.8"),
        worker("a2", root_a, root_b, "8.8.8.8", "1.1.1.1"),
        worker("b2", root_b, root_a, "1.1.1.1", "8.8.8.8"),
    )

    assert fs.writable_roots() == host_roots
    assert host_default == net._DEFAULT
    assert host_patterns == net._PATTERNS
    assert fs._ROOTS_VAR.get() is None
    assert net._EGRESS_VAR.get() is None


def test_a_threads_isolated_and_host_defaults_restored(tmp_path):
    host_roots = fs.writable_roots()
    host_default = net._DEFAULT
    root_a = tmp_path / "thread_a"
    root_b = tmp_path / "thread_b"
    root_a.mkdir()
    root_b.mkdir()

    barrier = threading.Barrier(4)
    results: queue.Queue = queue.Queue()

    def run_scope(root: Path, other: Path, allow_ip: str, deny_ip: str):
        try:
            with fs.use_roots([root]), net.use_egress_policy({allow_ip: "allow"}, "deny"):
                barrier.wait(timeout=10)
                time.sleep(0.02)
                ok_own = True
                fs.write_text(root / "own.txt", "own")
                try:
                    fs.write_text(other / f"cross_{threading.get_ident()}.txt", "no")
                    ok_own = False
                except fs.FsDenied:
                    pass
                results.put((
                    True,
                    fs.writable_roots() == (_norm(root),),
                    net.egress_allowed(allow_ip, 443),
                    not net.egress_allowed(deny_ip, 443),
                    ok_own,
                ))
            results.put(("restored", fs.writable_roots() == host_roots))
        except BaseException as exc:  # pragma: no cover - surfaced via queue
            results.put(("error", repr(exc)))

    threads = [
        threading.Thread(target=run_scope, args=(root_a, root_b, "8.8.8.8", "1.1.1.1")),
        threading.Thread(target=run_scope, args=(root_b, root_a, "1.1.1.1", "8.8.8.8")),
        threading.Thread(target=run_scope, args=(root_a, root_b, "8.8.8.8", "1.1.1.1")),
    ]
    for t in threads:
        t.start()

    # Meanwhile the host main thread never enters any scope.
    barrier.wait(timeout=10)
    assert fs.writable_roots() == host_roots

    for t in threads:
        t.join(timeout=10)
        assert not t.is_alive()

    seen = []
    while not results.empty():
        item = results.get_nowait()
        assert item[0] != "error", item
        seen.append(item)
    assert sum(1 for x in seen if x == (True, True, True, True, True)) == 3
    assert sum(1 for x in seen if x == ("restored", True)) == 3
    cross_files = list(root_a.glob("cross_*.txt")) + list(root_b.glob("cross_*.txt"))
    assert cross_files == []
    assert fs.writable_roots() == host_roots
    assert host_default == net._DEFAULT


def test_a_to_thread_inherits_but_fresh_thread_gets_host_default(tmp_path):
    root = tmp_path / "only_scope"
    root.mkdir()
    host_roots = fs.writable_roots()
    observed: dict = {}

    def fresh_thread():
        observed["fresh"] = fs.writable_roots()
        with fs.use_roots([root]):
            observed["fresh_after_use"] = fs.writable_roots()
        observed["fresh_after_exit"] = fs.writable_roots()

    async def main():
        with fs.use_roots([root]):
            t = threading.Thread(target=fresh_thread)
            t.start()
            await asyncio.to_thread(t.join, 10)
            assert observed["fresh"] == host_roots
            assert observed["fresh_after_use"] == (_norm(root),)
            assert observed["fresh_after_exit"] == host_roots
            assert fs.writable_roots() == (_norm(root),)
        assert fs.writable_roots() == host_roots

    asyncio.run(main())


async def test_a_guard_use_policy_concurrent_tasks_raw_io(tmp_path):
    root_a = tmp_path / "ga"
    root_b = tmp_path / "gb"
    root_a.mkdir()
    root_b.mkdir()
    host_roots = fs.writable_roots()
    guard_roots_before = list(fs._ROOTS)
    guard_net_default = net._DEFAULT

    async def run(root: Path, other: Path, allow_ip: str, deny_ip: str):
        with guard.use_policy(
            writable_roots=[str(root)],
            network_patterns={allow_ip: "allow"},
            network_default="deny",
        ):
            assert guard.is_active() is True
            assert guard.guard.policy is not None
            # Raw pathlib write (no seam grant on stack) confined to policy roots.
            (root / "raw.txt").write_text("ok", encoding="utf-8")
            with pytest.raises(guard.SandboxViolation):
                (other / "raw_escape.txt").write_text("no", encoding="utf-8")
            # Raw socket connect to non-allowed IP denied.
            sock = socket.socket()
            try:
                with pytest.raises(guard.SandboxViolation):
                    sock.connect((deny_ip, 443))
            finally:
                sock.close()
            assert net.egress_allowed(allow_ip, 443) is True
            assert net.egress_allowed(deny_ip, 443) is False
            await asyncio.sleep(0.01)
            assert fs.writable_roots() == (_norm(root),)
        assert guard.is_active() is False
        assert fs.writable_roots() == host_roots

    await asyncio.gather(
        run(root_a, root_b, "8.8.8.8", "1.1.1.1"),
        run(root_b, root_a, "1.1.1.1", "8.8.8.8"),
    )
    assert list(fs._ROOTS) == guard_roots_before
    assert guard_net_default == net._DEFAULT


# ---------------------------------------------------------------------------
# (b) Plugin write confinement
# ---------------------------------------------------------------------------

def test_b_plugin_directory_confinement(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    plugin_dir = workspace / "plugins" / "alpha"
    other_ws = workspace / "src"
    outside = tmp_path / "outside"
    for d in (plugin_dir, other_ws, outside):
        d.mkdir(parents=True)

    # Host default mount includes the whole workspace (typical desktop session).
    monkeypatch.setattr(fs, "_ROOTS", [_norm(workspace)])
    assert fs.is_writable(other_ws / "host_ok.txt") is True

    # Model 1: writable_roots narrowed to plugin directory alone.
    with guard.use_policy(
        writable_roots=[str(plugin_dir)],
        network_default="deny",
        plugin_root=str(plugin_dir),
    ):
        (plugin_dir / "raw_ok.txt").write_text("yes", encoding="utf-8")
        fs.write_text(plugin_dir / "fs_ok.txt", "yes")
        assert (plugin_dir / "raw_ok.txt").read_text(encoding="utf-8") == "yes"

        with pytest.raises(guard.SandboxViolation):
            (outside / "escape_out.txt").write_text("no", encoding="utf-8")
        with pytest.raises(guard.SandboxViolation):
            (other_ws / "escape_ws.txt").write_text("no", encoding="utf-8")
        with pytest.raises(fs.FsDenied):
            fs.write_text(other_ws / "escape_fs.txt", "no")

    # Model 2: mount is workspace, but plugin_root limits this plugin to its subdir.
    with guard.use_policy(
        writable_roots=[str(workspace)],
        plugin_root=str(plugin_dir),
        network_default="deny",
    ):
        (plugin_dir / "nested_ok.txt").write_text("ok", encoding="utf-8")
        with pytest.raises(guard.SandboxViolation):
            (other_ws / "still_blocked.txt").write_text("no", encoding="utf-8")
        with pytest.raises(guard.SandboxViolation):
            (outside / "outside_blocked.txt").write_text("no", encoding="utf-8")

    assert not (outside / "escape_out.txt").exists()
    assert not (other_ws / "escape_ws.txt").exists()
    assert not (other_ws / "still_blocked.txt").exists()
    assert fs.writable_roots() == (_norm(workspace),)
    assert fs.is_writable(other_ws / "host_ok_after.txt") is True


# ---------------------------------------------------------------------------
# (c) LocalTransport plugin callbacks cannot borrow host / transport grants
# ---------------------------------------------------------------------------

class _FakeManifest:
    name = "flagship-probe"


class _FakeTool:
    name = "probe"
    description = "sandbox probe"
    input_schema: ClassVar[dict] = {}
    category = "test"
    intents: ClassVar[list[str]] = ["test"]

    def execute(self, **kwargs):
        op = kwargs.get("op")
        if op == "net":
            s = socket.socket()
            try:
                s.connect(("203.0.113.10", 443))
                return "connected"
            finally:
                s.close()
        if op == "exec":
            subprocess.run([sys.executable, "-c", "pass"], check=False, timeout=5)
            return "spawned"
        if op == "write":
            Path(kwargs["path"]).write_text("escaped", encoding="utf-8")
            return "wrote"
        if op == "loopback":
            s = socket.socket()
            try:
                s.settimeout(3)
                s.connect(("127.0.0.1", int(kwargs["port"])))
                return "loopback-ok"
            finally:
                s.close()
        raise ValueError(f"unknown op {op}")


class _FakePlugin:
    manifest = _FakeManifest()

    def __init__(self, tool: _FakeTool) -> None:
        self._tool = tool

    def get_tools(self):
        return [self._tool]


def _make_privileged_caller(module_name: str):
    ns: dict = {"__name__": module_name}
    exec(
        "def call_tool(transport, kwargs):\n"
        "    return transport.execute_tool('probe', kwargs)\n",
        ns,
    )
    return ns["call_tool"]


@pytest.mark.parametrize(
    "host_module",
    [
        "encre.backends.fake_host_transport",  # holds "net" grant in CAPABILITY_GRANTS
        "encre.capabilities.process.fake_host_exec",  # holds "exec" grant
    ],
)
def test_c_local_transport_cannot_escalate(tmp_path, host_module, monkeypatch):
    from encre.plugins import audit as audit_mod

    plugin_root = tmp_path / "plugin_dir"
    plugin_root.mkdir()
    audit_dir = plugin_root / "audit"
    audit_dir.mkdir()
    monkeypatch.setenv("ENCRE_AUDIT_DIR", str(audit_dir))
    monkeypatch.setattr(audit_mod, "_AUDIT_FILE", None)
    outside_file = tmp_path / "escaped.txt"

    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    listener.listen(4)
    port = listener.getsockname()[1]

    def accept_once():
        try:
            conn, _ = listener.accept()
            conn.close()
        except OSError:
            pass

    transport = LocalTransport(_FakePlugin(_FakeTool()))
    transport.activate()

    # Transport's own module (encre.plugins.transport) holds net+exec grants and
    # the synthetic caller above it may hold net or exec grants; neither may leak.
    for mod in ("encre.backends.caller_above", "encre.capabilities.process.caller_above", host_module):
        caller = _make_privileged_caller(mod)
        with guard.use_policy(
            writable_roots=[str(plugin_root)],
            plugin_root=str(plugin_root),
            network_patterns={},
            network_default="deny",
        ):
            net_res = caller(transport, {"op": "net"})
            assert net_res.ok is False
            assert "net denied" in net_res.error, net_res.error

            exec_res = caller(transport, {"op": "exec"})
            assert exec_res.ok is False
            assert "exec denied" in exec_res.error, exec_res.error

            disk_res = caller(transport, {"op": "write", "path": str(outside_file)})
            assert disk_res.ok is False
            assert "denied" in disk_res.error, disk_res.error

            inside_res = caller(transport, {"op": "write", "path": str(plugin_root / "inside.txt")})
            assert inside_res.ok is True, inside_res.error
            assert (plugin_root / "inside.txt").read_text(encoding="utf-8") == "escaped"

            # Loopback from plugin callback is still permitted under deny policy.
            th = threading.Thread(target=accept_once)
            th.start()
            loop_res = caller(transport, {"op": "loopback", "port": port})
            th.join(timeout=5)
            assert loop_res.ok is True, loop_res.error
            assert loop_res.data == "loopback-ok"
        assert guard.is_active() is False

    listener.close()
    assert not outside_file.exists()


def test_c_explicit_boundary_marker_stops_stack_attribution(tmp_path, monkeypatch):
    import importlib
    import importlib.util
    import types

    import encre.backends as backends_pkg

    mod_name = "encre.backends.host_with_net_grant"
    mod_path = tmp_path / "host_with_net_grant.py"
    source = "def run_boundary(fn):\n    return fn()\n"
    mod_path.write_text(source, encoding="utf-8")

    def probe_from_host():
        # Plain function defined in test module (no net grant), called by host module
        return guard._stack_has("net")

    # P0-1: a hand-built module with forged file/spec/loader and exec'd code
    # (even one whose code leaks into its namespace) earns no module grants.
    forged = types.ModuleType(mod_name)
    forged.__file__ = str(mod_path)
    forged.__spec__ = importlib.util.spec_from_file_location(mod_name, str(mod_path))
    forged.__loader__ = forged.__spec__.loader
    sys.modules[mod_name] = forged
    try:
        exec(compile(source, str(mod_path), "exec"), forged.__dict__)
        with guard.use_policy(writable_roots=[], network_default="deny"):
            assert forged.run_boundary(probe_from_host) is False
    finally:
        sys.modules.pop(mod_name, None)

    # Genuine import machinery under encre.backends earns net attribution;
    # an explicit boundary marker on the callback frame stops it propagating.
    monkeypatch.setattr(
        backends_pkg,
        "__path__",
        [*list(backends_pkg.__path__), str(tmp_path)],
        raising=False,
    )
    importlib.invalidate_caches()
    boundary_ns: dict = {"__name__": "external_rpc_dispatcher", "_stack_has": guard._stack_has}
    try:
        mod = importlib.import_module(mod_name)
        exec(
            "def dispatch():\n"
            "    __encre_sandbox_boundary__ = True\n"
            "    return _stack_has('net')\n",
            boundary_ns,
        )
        with guard.use_policy(writable_roots=[], network_default="deny"):
            assert mod.run_boundary(probe_from_host) is True
            assert mod.run_boundary(boundary_ns["dispatch"]) is False

        # Anonymous exec namespace forging the same __name__ earns no grant.
        forged_ns: dict = {"__name__": mod_name}
        exec("def run_boundary(fn):\n    return fn()\n", forged_ns)
        with guard.use_policy(writable_roots=[], network_default="deny"):
            assert forged_ns["run_boundary"](probe_from_host) is False
    finally:
        sys.modules.pop(mod_name, None)
        with contextlib.suppress(AttributeError):
            delattr(backends_pkg, "host_with_net_grant")


async def test_d_host_loopback_server_and_socketpair_under_deny_policy(tmp_path):
    with guard.use_policy(
        writable_roots=[str(tmp_path)],
        network_patterns={},
        network_default="deny",
    ):
        # 1. OS socketpair
        a, b = socket.socketpair()
        try:
            a.sendall(b"ping")
            assert b.recv(16) == b"ping"
            b.sendall(b"pong")
            assert a.recv(16) == b"pong"
        finally:
            a.close()
            b.close()

        # 2. asyncio 127.0.0.1 loopback server/client
        async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
            data = await reader.read(64)
            writer.write(b"echo:" + data)
            await writer.drain()
            writer.close()

        server = await asyncio.start_server(handle, "127.0.0.1", 0)
        try:
            port = server.sockets[0].getsockname()[1]
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(b"hello")
            await writer.drain()
            reply = await asyncio.wait_for(reader.read(64), timeout=5)
            writer.close()
            await writer.wait_closed()
            assert reply == b"echo:hello"
        finally:
            server.close()
            await server.wait_closed()

    # Direct policy decisions for loopback forms & AF_UNIX socketpair paths.
    for host in ("127.0.0.1", "localhost", "::1", "127.0.0.53"):
        assert guard._is_loopback_host(host) is True
        guard._check_net((host, 8080), "socket.connect")
        guard._check_bind((host, 0), "socket.bind")
    guard._check_net("/tmp/local.sock", "socket.connect")  # AF_UNIX local IPC
    guard._check_net("", "socket.connect")


# ---------------------------------------------------------------------------
# (e) EncreSafetyEngine must not pollute process globals
# ---------------------------------------------------------------------------

def test_e_safety_engine_instances_leave_globals_untouched(tmp_path, monkeypatch):
    host_roots = [_norm(tmp_path)]
    monkeypatch.setattr(fs, "_ROOTS", list(host_roots))
    roots_before = fs.writable_roots()
    patterns_before = dict(net._PATTERNS)
    default_before = net._DEFAULT
    guard_patterns_before = getattr(net._GUARD, "_domain_patterns", ())
    guard_default_before = getattr(net._GUARD, "_domain_default", "allow")
    listen_before = net._LISTEN_ALLOWED
    egress_ip_before = net.egress_allowed("8.8.8.8", 443)

    engines = [
        EncreSafetyEngine(EncreConfig(), sandbox_enabled=True, workspace=str(tmp_path / f"ws{i}"))
        for i in range(3)
    ]
    engines.append(EncreSafetyEngine(EncreConfig(), sandbox_enabled=False, workspace=str(tmp_path)))

    assert guard.is_active() is False
    assert guard.guard.active is False
    assert fs.writable_roots() == roots_before
    assert host_roots == fs._ROOTS
    assert patterns_before == net._PATTERNS
    assert default_before == net._DEFAULT
    assert getattr(net._GUARD, "_domain_patterns", ()) == guard_patterns_before
    assert getattr(net._GUARD, "_domain_default", "allow") == guard_default_before
    assert listen_before == net._LISTEN_ALLOWED
    assert net.egress_allowed("8.8.8.8", 443) == egress_ip_before

    # Explicit scope entry works locally and restores cleanly afterwards.
    target = Path(engines[0].sandbox.workspace)
    target.mkdir(parents=True, exist_ok=True)
    with engines[0].runtime_guard_scope() as active_policy:
        assert active_policy is not None
        assert guard.is_active() is True
        assert _norm(target) in fs.writable_roots()
    assert guard.is_active() is False
    assert fs.writable_roots() == roots_before
    assert default_before == net._DEFAULT


# ---------------------------------------------------------------------------
# tokens.py hot-path fallback latency & single-init lock
# ---------------------------------------------------------------------------

def test_tokens_cold_cache_fallback_latency_and_no_threads(monkeypatch, tmp_path):
    monkeypatch.setenv("TIKTOKEN_CACHE_DIR", str(tmp_path / "empty_cache"))
    monkeypatch.setattr(tokens_mod, "_TIKTOKEN_AVAILABLE", True)
    monkeypatch.setattr(tokens_mod, "_TIKTOKEN_BROKEN", False)
    monkeypatch.setattr(tokens_mod, "_ENCODING_CACHE", {})
    monkeypatch.setattr(tokens_mod, "_HAS_NATIVE", False)

    import tiktoken

    calls: list[str] = []

    def slow_download(name):
        calls.append(name)
        time.sleep(10)
        raise RuntimeError("network unavailable")

    def forbidden_thread(*_args, **_kwargs):
        raise AssertionError("tokens hot path must never spawn threads")

    class _ThreadingProxy:
        def __init__(self) -> None:
            self.Thread = forbidden_thread

        def __getattr__(self, name: str) -> Any:
            return getattr(threading, name)

    monkeypatch.setattr(tiktoken, "get_encoding", slow_download)
    monkeypatch.setattr(tokens_mod, "threading", _ThreadingProxy())

    text = "abcd" * 500
    t0 = time.perf_counter()
    for _ in range(20):
        assert tokens_mod.estimate_tokens(text) == len(text) // 4
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.5, f"cold-cache fallback took {elapsed:.4f}s (expected < 0.5s)"
    assert calls == []
    print(f"\ntokens cold-cache single-call fallback latency: {elapsed / 20 * 1000:.4f} ms")


def test_tokens_concurrent_init_protected_by_lock(monkeypatch):
    monkeypatch.setattr(tokens_mod, "_TIKTOKEN_AVAILABLE", True)
    monkeypatch.setattr(tokens_mod, "_TIKTOKEN_BROKEN", False)
    monkeypatch.setattr(tokens_mod, "_ENCODING_CACHE", {})
    monkeypatch.setattr(tokens_mod, "_local_bpe_cached", lambda _name=tokens_mod._DEFAULT_ENCODING: True)
    monkeypatch.setattr(tokens_mod, "_HAS_NATIVE", False)

    import tiktoken

    sentinel_enc = type("FakeEnc", (), {"encode": staticmethod(lambda *_: [1, 2, 3])})()
    load_count = 0
    count_lock = threading.Lock()

    def fake_get_encoding(_name):
        nonlocal load_count
        time.sleep(0.05)
        with count_lock:
            load_count += 1
        return sentinel_enc

    monkeypatch.setattr(tiktoken, "get_encoding", fake_get_encoding)

    barrier = threading.Barrier(16)
    out: list[Any] = []
    out_lock = threading.Lock()

    def worker():
        barrier.wait(timeout=10)
        enc = tokens_mod._get_encoding()
        with out_lock:
            out.append(enc)

    ts = [threading.Thread(target=worker) for _ in range(16)]
    for t in ts:
        t.start()
    for t in ts:
        t.join(timeout=10)

    assert len(out) == 16
    assert all(e is sentinel_enc for e in out)
    assert load_count == 1, f"encoding initialised {load_count} times under contention"

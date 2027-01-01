# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
# See the LICENSE file in the project root for license information.

from __future__ import annotations

"""Non-vacuous regression tests for SPEC I.3 atomic-write seam gate hardening.

Covers assignment aliases (``op = open``, ``rep = os.replace``, chained aliases),
bound-method aliases, untyped-receiver explicit write modes, precision controls
(non-Path ``write_bytes`` like WinRT ``DataWriter`` and ``zf.open(name)``), the
blocking exit code of ``arch_check.main`` on atomic-write violations, and the
``known_hosts`` accept-new persistence going through ``fs.open_append``.
"""


import sys
import types
from pathlib import Path

import pytest

_TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools"
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

import arch_check  # noqa: E402


_ALIAS_BYPASS_SAMPLES = {
    "open_assign.py": ("op = open\nop('a.txt', 'w').write('x')\n", "open(..., write mode)"),
    "chained_alias.py": (
        "op2 = open\nop3 = op2\nop3('a.txt', mode='w')\n",
        "open(..., write mode)",
    ),
    "os_replace_assign.py": (
        "import os\nrep = os.replace\nrep('a.txt', 'b.txt')\n",
        "os.replace",
    ),
    "os_rename_chain.py": (
        "import os\na = os.rename\nb = a\nb('1', '2')\n",
        "os.rename",
    ),
    "io_open_assign.py": (
        "import io\niop = io.open\niop('a.txt', 'x')\n",
        "io.open(..., write mode)",
    ),
    "from_io_alias_assign.py": (
        "from io import open as iop\nalias = iop\nalias('a.txt', 'r+')\n",
        "io.open(..., write mode)",
    ),
    "builtins_open_assign.py": (
        "import builtins\nbop = builtins.open\nbop('a.txt', 'a')\n",
        "builtins.open(..., write mode)",
    ),
    "method_alias_text.py": (
        "def f(dest):\n    w = dest.write_text\n    w('x')\n",
        "Path.write_text",
    ),
    "method_alias_bytes.py": (
        "from pathlib import Path\np = Path('a.bin')\nwb = p.write_bytes\nwb(b'x')\n",
        "Path.write_bytes",
    ),
    "method_alias_open.py": (
        "from pathlib import Path\ndef f():\n    dest = Path('x')\n    o = dest.open\n    o('w').write('x')\n",
        "Path.open(..., write mode)",
    ),
    "untyped_open.py": (
        "def f(dest):\n    dest.open('w').write('x')\n",
        "Path.open(..., write mode)",
    ),
}


def test_assignment_and_method_aliases_all_flagged(tmp_path: Path) -> None:
    for filename, (source, _) in _ALIAS_BYPASS_SAMPLES.items():
        (tmp_path / filename).write_text(source, encoding="utf-8")
    violations = arch_check.atomic_write_bypasses(tmp_path)
    for filename, (_, label) in _ALIAS_BYPASS_SAMPLES.items():
        matching = [v for v in violations if v.startswith(f"{filename}:")]
        assert any(label in v for v in matching), (filename, label, matching)


def test_non_path_write_bytes_and_read_aliases_not_flagged(tmp_path: Path) -> None:
    source = (
        "import os, io\n"
        "from encre.capabilities import fs as _fs\n"
        "op = open\n"
        "with op('a.txt', 'r') as fh:\n"
        "    fh.read()\n"
        "rop = os.path.exists\n"
        "rop('a.txt')\n"
        "w = _fs.write_text\n"
        "w('a.txt', 'ok')\n"
        "class Stream:\n"
        "    def write_bytes(self, data):\n"
        "        return len(data)\n"
        "s = Stream()\n"
        "s.write_bytes(b'bytes-in-memory')\n"
        "def read_zip(zf, name):\n"
        "    return zf.open(name)\n"
        "def read_dest(dest):\n"
        "    return dest.open('r')\n"
    )
    (tmp_path / "clean_alias.py").write_text(source, encoding="utf-8")
    assert arch_check.atomic_write_bypasses(tmp_path) == []


def test_real_tree_atomic_write_bypasses_is_zero() -> None:
    assert arch_check.atomic_write_bypasses() == []


def test_arch_check_main_blocks_atomic_write_bypass(monkeypatch: pytest.MonkeyPatch) -> None:
    base_report = {
        "matrix": {},
        "loop_to_agent": [],
        "oversized": [],
        "duplicates": {},
        "counts": {
            "silent_excepts": 0,
            "files_over_800_lines": 0,
            "duplicate_class_names": 0,
            "loop_to_agent_imports": 0,
        }
    }
    clean_counts = dict(base_report["counts"])
    for key in (
        "feature_violations",
        "contract_violations",
        "surface_violations",
        "product_kernel",
        "seam_bypasses",
        "plugin_sdk_bypasses",
        "forbidden_package_edges",
        "legacy_part_slices",
        "package_cycles",
        "native_entry_bypasses",
        "atomic_write_bypasses",
        "wheel_namespace",
    ):
        clean_counts[key] = 0
    report = dict(base_report)
    report["counts"] = clean_counts
    monkeypatch.setattr(arch_check, "audit", lambda: report, raising=True)
    for key in (
        "feature_violations",
        "contract_violations",
        "surface_violations",
        "product_kernel",
        "seam_bypasses",
        "plugin_sdk_bypasses",
        "forbidden_package_edges",
        "legacy_part_slices",
        "package_cycles",
        "native_entry_bypasses",
        "atomic_write_bypasses",
        "wheel_namespace",
    ):
        report[key] = []
    assert arch_check.main(["--report"]) == 0
    report["atomic_write_bypasses"] = ["evil.py:1 -> open(..., write mode)"]
    report["counts"]["atomic_write_bypasses"] = 1
    assert arch_check.main([]) != 0


def test_open_append_explicit_roots_and_hardlink_guard(tmp_path: Path) -> None:
    from encre.capabilities.fs import FsDenied, open_append

    target = tmp_path / "sub" / "known_hosts"
    with open_append(target, roots=(str(target.parent),)) as fh:
        fh.write("host keytype base64\n")
    assert target.read_text(encoding="utf-8") == "host keytype base64\n"

    victim = tmp_path / "secret.txt"
    victim.write_text("KEEP\n", encoding="utf-8")
    hardlink = tmp_path / "link_hosts"
    import os

    os.link(victim, hardlink)
    with pytest.raises(FsDenied):
        open_append(hardlink, roots=(str(hardlink.parent),))
    assert victim.read_text(encoding="utf-8") == "KEEP\n"


def test_ssh_accept_new_stages_known_hosts_pin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from encre.capabilities.ssh_session import _make_ssh_client

    monkeypatch.setitem(
        sys.modules,
        "asyncssh",
        types.SimpleNamespace(SSHClient=type("_SSHClientStub", (), {})),
    )
    kh = tmp_path / ".ssh" / "known_hosts"
    target = {
        "host": "example.com",
        "port": 22,
        "host_key_policy": "accept-new",
        "known_hosts_path": str(kh),
    }

    class _FakeKey:
        def get_algorithm(self) -> str:
            return "ssh-ed25519"

        def export_public_key(self) -> bytes:
            return b"ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFakeKeyMaterialOnlyForTest"

    client = _make_ssh_client(target)
    assert client.validate_host_public_key("example.com", "192.0.2.1", 22, _FakeKey()) is True
    assert client.pending_pin == (
        "example.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFakeKeyMaterialOnlyForTest\n"
    )
    assert not kh.exists()
    # Re-validating the accepted key during the same handshake must not queue a duplicate pin.
    first_pin = client.pending_pin
    assert client.validate_host_public_key("example.com", "192.0.2.1", 22, _FakeKey()) is True
    assert client.pending_pin == first_pin

    strict = _make_ssh_client({**target, "host_key_policy": "strict"})
    assert strict.validate_host_public_key("example.com", "192.0.2.1", 22, _FakeKey()) is False
    assert "not in" in strict.error

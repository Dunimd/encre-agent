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

"""Test bootstrap for the standalone Encre Agent Harness.

The repository also contains ``core/encre`` (the gateway distribution) and an
editable install of it can register a namespace finder for the top-level
``encre`` package.  Tests here must exercise **this** tree
(``harness/encre``), never the core one, so the harness root is put at the
front of ``sys.path`` before anything imports ``encre``.

Running the suite::

    python -m pytest harness/tests -q

from the repository root, or ``python -m pytest -q`` from ``harness/``.
"""


import os
import sys
import tempfile
from pathlib import Path

import pytest

HARNESS_ROOT = Path(__file__).resolve().parents[1]
HARNESS_PACKAGE = HARNESS_ROOT / "encre"

# ``encre`` must resolve to harness/encre.  Inserting at index 0 is enough
# because harness/encre is a regular package (has __init__.py); a namespace
# finder for core/encre only wins when no regular package is reachable.
sys.path.insert(0, str(HARNESS_ROOT))

# Keep every test isolated from the developer's real data directory.
_TEST_DATA_DIR = Path(
    os.environ.get("ENCRE_TEST_DATA_DIR")
    or tempfile.mkdtemp(prefix="encre-harness-tests-")
)
_TEST_DATA_DIR.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("ENCRE_DATA_DIR", str(_TEST_DATA_DIR))


def pytest_configure(config: object) -> None:  # noqa: ARG001 - pytest hook name
    """Fail fast when the core tree shadowed the harness."""
    import encre

    resolved = Path(getattr(encre, "__file__", "") or "").resolve()
    if resolved.parent != HARNESS_PACKAGE:
        raise RuntimeError(
            "tests resolved the wrong 'encre' package: "
            f"{resolved} (expected {HARNESS_PACKAGE})"
        )


# ---------------------------------------------------------------------------
# Durable-store fixture
# ---------------------------------------------------------------------------
#
# The harness persists nothing by default: ``get_store()`` returns a
# ``MemoryStore``.  Tests that must prove the *durable* path (turn files on
# disk, a ledger that survives a restart) inject this plain-filesystem store,
# which implements the same ``StorePort`` surface the product ``FileStore``
# does.  Keeping it here means the harness never grows a second persistence
# implementation of its own.


class DiskStore:
    """Minimal durable :class:`~encre.contracts.ports.StorePort` for tests."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        p = Path(str(key).replace("\\", "/"))
        return p if p.is_absolute() else self.root / p

    # ---- key/value -----------------------------------------------------

    def read(self, key: str) -> bytes | None:
        path = self._path(key)
        try:
            return path.read_bytes()
        except OSError:
            return None

    def write(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(bytes(data))

    def compare_and_swap(self, key: str, expected: bytes | None, new: bytes) -> bool:
        if self.read(key) != expected:
            return False
        self.write(key, new)
        return True

    def delete(self, key: str) -> None:
        path = self._path(key)
        try:
            path.unlink()
        except OSError:
            pass
        log = path.with_suffix(path.suffix + ".log")
        try:
            log.unlink()
        except OSError:
            pass

    def exists(self, key: str) -> bool:
        return self._path(key).exists() or self.is_dir(key)

    def is_dir(self, key: str) -> bool:
        return self._path(key).is_dir()

    def list(self, key: str) -> list:
        from encre.contracts.storage import StoreEntry

        base = self._path(key)
        if not base.is_dir():
            return []
        entries = []
        for child in sorted(base.iterdir(), key=lambda p: p.name):
            rel_key = str(key).replace("\\", "/").strip("/")
            is_abs = Path(str(key)).is_absolute()
            child_key = (
                str(child).replace("\\", "/")
                if is_abs
                else (f"{rel_key}/{child.name}" if rel_key else child.name)
            )
            entries.append(
                StoreEntry(
                    key=child_key,
                    name=child.name,
                    is_dir=child.is_dir(),
                    size=child.stat().st_size if child.is_file() else 0,
                    mtime=child.stat().st_mtime,
                )
            )
        return entries

    # ---- append log ----------------------------------------------------

    def append(self, key: str, record: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("ab") as handle:
            handle.write(bytes(record) + b"\n")

    def read_lines(self, key: str) -> list[bytes]:
        path = self._path(key)
        try:
            raw = path.read_bytes()
        except OSError:
            return []
        return [line for line in raw.split(b"\n") if line]

    # ---- binary object -------------------------------------------------

    def put_object(self, key: str, data: bytes, *, content_type: str = "") -> None:  # noqa: ARG002
        self.write(key, data)

    def get_object(self, key: str) -> bytes | None:
        return self.read(key)

    def object_info(self, key: str):
        from encre.contracts.storage import StoreEntry

        path = self._path(key)
        try:
            stat = path.stat()
        except OSError:
            return None
        return StoreEntry(
            key=str(path).replace("\\", "/"),
            name=path.name,
            is_dir=path.is_dir(),
            size=stat.st_size,
            mtime=stat.st_mtime,
        )

    def rename(self, key: str, new_key: str) -> None:
        source = self._path(key)
        target = self._path(new_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        source.replace(target)

    def delete_tree(self, key: str) -> None:
        import shutil

        path = self._path(key)
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            try:
                path.unlink()
            except OSError:
                pass

    def local_path(self, key: str) -> str | None:
        return str(self._path(key))

    def prepare_dir(self, key: str) -> str | None:
        path = self._path(key)
        path.mkdir(parents=True, exist_ok=True)
        return str(path)


@pytest.fixture()
def disk_store(tmp_path: Path):
    """Install a durable store for the duration of one test."""
    from encre.kernel.services import get_store, set_store

    previous = get_store()
    set_store(DiskStore(tmp_path / "store"))
    try:
        yield tmp_path / "store"
    finally:
        set_store(previous)


def use_data_root(root: Path | str | None) -> None:
    """Point the harness store at *root* (``None`` restores the memory store).

    Replaces the removed harness ``set_data_root`` helper: the harness no longer
    owns a data root, so tests inject the durable store with an explicit root.
    """
    from encre.kernel.services import set_store
    from encre.storage.file_store import install_storage

    if root is None:
        set_store(None)
        return
    install_storage(root=Path(root))


@pytest.fixture(autouse=True)
def _isolate_global_store():
    """Isolate process-global ``kernel.services._STORE`` per harness test.

    Every harness test starts with a fresh default store (``None`` -> fresh
    ``MemoryStore`` on first ``get_store``) and the previous global is restored
    afterwards, preventing cross-file ``install_storage``/``set_store`` leaks.
    """
    from encre.kernel import services as _svc

    previous = _svc._STORE
    _svc.set_store(None)
    try:
        yield
    finally:
        _svc.set_store(previous)

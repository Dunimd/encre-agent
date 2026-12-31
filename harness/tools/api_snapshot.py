#!/usr/bin/env python3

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

from __future__ import annotations

"""Public-API snapshot gate for the harness.

The top-level ``encre`` namespace is the compatibility contract for products
and third-party plugins.  This script freezes every exported name together
with its kind and call signature in ``api_snapshot.json``; any change fails
the gate until the snapshot is refreshed deliberately.

Usage:
    python harness/tools/api_snapshot.py            # verify, exit 1 on drift
    python harness/tools/api_snapshot.py --update   # rewrite the snapshot

Only the harness distribution (``encre-harness``, the sole owner of the
``encre`` package) is inspected.  Reflection uses ``inspect`` and never executes
user code.
"""


import argparse
import importlib
import inspect
import json
import re
import sys
from pathlib import Path
from typing import Any

_SNAPSHOT = Path(__file__).with_name("api_snapshot.json")
_ADDRESS = re.compile(r"0x[0-9a-fA-F]+")


def _ensure_source_tree() -> None:
    """Put the source trees first so the tool works without an editable install.

    Put ``harness/`` and ``core/`` first on ``sys.path`` so the tool resolves
    the in-tree ``encre`` package even when an editable install is absent.
    """
    repo_root = Path(__file__).resolve().parents[2]
    for root in (repo_root / "harness", repo_root / "core"):
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))


def _format_default(value: Any) -> str:
    """Render a default deterministically (opaque objects collapse to ``<default>``).

    Defaults are dataclass instances whose repr contains sets/classes, and set
    iteration order varies per process; only scalar defaults are recorded.
    """
    if value is inspect.Parameter.empty:
        return ""
    if isinstance(value, (str, int, float, bool)) or value is None:
        return f"={value!r}"
    if isinstance(value, tuple) and all(
        isinstance(item, (str, int, float, bool)) or item is None for item in value
    ):
        return f"={value!r}"
    return "=<default>"


def _signature(obj: Any) -> str:
    """Return a deterministic parameter-shape string for *obj*."""
    try:
        sig = inspect.signature(obj)
    except (TypeError, ValueError):
        return ""
    params = ",".join(
        f"{param.name}:{param.kind.name}{_format_default(param.default)}"
        for param in sig.parameters.values()
    )
    result = f"({params})"
    if sig.return_annotation is not inspect.Signature.empty:
        result += f"->{sig.return_annotation}"
    return _ADDRESS.sub("0x?", result)


def _describe(name: str) -> dict[str, str]:
    """Describe one exported symbol by kind and signature."""
    obj = getattr(importlib.import_module("encre"), name)
    if inspect.isclass(obj):
        return {"kind": "class", "signature": _signature(obj)}
    if inspect.isfunction(obj) or inspect.isbuiltin(obj):
        return {"kind": "function", "signature": _signature(obj)}
    if inspect.ismodule(obj):
        return {"kind": "module", "signature": ""}
    return {"kind": "data", "signature": ""}


def build_snapshot() -> dict[str, Any]:
    """Return the current public surface of the ``encre`` package."""
    encre = importlib.import_module("encre")
    names = sorted(getattr(encre, "__all__", ()))
    return {
        "version": 1,
        "symbols": {name: _describe(name) for name in names},
    }


def main(argv: list[str] | None = None) -> int:
    """Verify or refresh the snapshot; returns the process exit code."""
    parser = argparse.ArgumentParser(description="Check the public encre API surface")
    parser.add_argument("--update", action="store_true", help="rewrite api_snapshot.json")
    args = parser.parse_args(argv)

    _ensure_source_tree()
    current = build_snapshot()
    if args.update:
        _SNAPSHOT.write_text(
            json.dumps(current, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"[api] snapshot written: {len(current['symbols'])} symbols")
        return 0

    if not _SNAPSHOT.is_file():
        print(f"[api] missing snapshot: {_SNAPSHOT}", file=sys.stderr)
        print("[api] run: python harness/tools/api_snapshot.py --update", file=sys.stderr)
        return 1

    expected = json.loads(_SNAPSHOT.read_text(encoding="utf-8"))
    old = expected.get("symbols", {})
    new = current["symbols"]

    removed = sorted(set(old) - set(new))
    added = sorted(set(new) - set(old))
    changed = sorted(
        name for name in set(old) & set(new) if old[name] != new[name]
    )
    if not (removed or added or changed):
        print(f"[api] OK: {len(new)} public symbols unchanged")
        return 0

    for label, names in (("removed", removed), ("added", added), ("changed", changed)):
        if names:
            print(f"[api] {label}: {', '.join(names)}", file=sys.stderr)
    print(
        "[api] public API drifted; update the snapshot and document the migration "
        "in the same change.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

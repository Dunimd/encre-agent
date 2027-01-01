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

from __future__ import annotations

# ---------------------------------------------------------------------------
# Module summary
# ---------------------------------------------------------------------------
# Top-level build orchestrator for the Encre project.
#
# This script builds the native Rust extension, compiles the desktop TypeScript
# front-end, marks the prebuilt ``node-pty`` binary so Electron's rebuild is
# skipped, packages the desktop installer, and finally copies the produced
# installer artifacts to the repository root.  It also deploys the bundled EA
# plugin packages into the unique plugin install directory
# (``~/.dunimd/encre/plugins``) so both the dev run (``npm start``) and the
# packaged app see the same plugin set — the runtime scanner looks ONLY there.
#
# Usage (run from the repository root):
#     python build.py          # full build (deps + rust + wheels + server + cli + desktop)
#     python build.py plugins  # deploy bundled plugin packages to the install dir
#     python build.py cli      # build only the standalone encre-plugin executable
#     python build.py vendor   # batch-build official packages -> dist/vendor/ for the registry
#     python build.py sign     # sign bundled plugin packages + refresh the runtime trust root
#     python build.py clean    # remove build artifacts
#     python build.py version-check  # verify every internal version matches version.json
#     python build.py mirror   # refresh the split-repository mirrors and push them
# ---------------------------------------------------------------------------
import argparse
import concurrent.futures
import errno
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NATIVE = ROOT / "native"
DESKTOP = ROOT / "desktop"
# Two independent distributions with two separate regular top-level packages:
#   harness/encre     -> distribution encre-harness, import package encre
#   core/encre_agent  -> distribution encre-agent,   import package encre_agent
# They never share or merge a single package directory.
HARNESS_PKG = ROOT / "harness" / "encre"
AGENT_PKG = ROOT / "core" / "encre_agent"
SERVER_DIST = ROOT / "build" / "server"  # PyInstaller output directory
CLI_SRC = ROOT / "cli"  # encre-plugin source package
CLI_DIST = ROOT / "build" / "cli"  # PyInstaller output directory
# Single source of truth for the internal version of every shipped component.
# The file is standard JSON so tooling in any language can read it without a
# custom parser: {"version": "x.y.z"}.
VERSION_FILE = ROOT / "version.json"

IS_WIN = platform.system() == "Windows"
EXT = ".pyd" if IS_WIN else ".so"
SERVER_EXE = "encre-server.exe" if IS_WIN else "encre-server"
CLI_EXE = "encre-plugin.exe" if IS_WIN else "encre-plugin"

# Bundled EA plugin packages live at <repo>/core/ea_tools; the runtime plugin
# scanner looks exclusively at ~/.dunimd/encre/plugins, so both the dev run
# and the packaged app need them materialized there.
PLUGINS_SRC = ROOT / "core" / "ea_tools"
PLUGIN_INSTALL_DIR = Path.home() / ".dunimd" / "encre" / "plugins"

# Split-repository mirrors.  ``harness/`` + ``native/`` and ``core/ea_tools/``
# also ship as standalone repositories, but this repository stays the single
# source of truth: ``python build.py mirror`` regenerates those checkouts from
# the source trees above and pushes them, so no file is ever copied by hand.
MIRROR_ROOT = Path(os.environ.get("ENCRE_MIRROR_ROOT", str(ROOT / "repos")))

# Mirror name -> ((source tree, destination sub-path), ...).  An empty
# destination sub-path places the tree contents at the mirror root.
MIRROR_LAYOUT: dict[str, tuple[tuple[Path, str], ...]] = {
    "encre-agent-harness": ((ROOT / "harness", ""), (NATIVE, "native")),
    "encre-agent-plugins": ((PLUGINS_SRC, ""),),
}

# Mirror-only files (this repository keeps its own root-level copies) stored
# under ``.github/mirror/<name>/`` and copied into the matching checkout.
MIRROR_SEED = ROOT / ".github" / "mirror"

# Mirrors carry source only: caches, compiled artifacts, generated signature
# stamps and runtime state never cross the boundary.
MIRROR_EXCLUDE = shutil.ignore_patterns(
    "__pycache__", "*.py[cod]", "*.pyd", "*.so", "*.sig", "target",
    ".pytest_cache", ".ruff_cache", ".mypy_cache", "*.egg-info", "dist", "data", "tmp",
)

# Locale alias map: user-friendly short names →canonical registry keys.
# "en" is always injected as a mandatory fallback regardless of input.
LOCALE_ALIASES: dict[str, str] = {
    "cn": "zh",
    "zh": "zh",
    "zh-hant": "zh-Hant",
    "zh-tw": "zh-Hant",
    "zh-hk": "zh-Hant",
    "en": "en",
    "ja": "ja",
    "ko": "ko",
    "de": "de",
    "tr": "tr",
    "es": "es",
    "pt": "pt",
    "ar": "ar",
    "he": "he",
}

ALL_REGISTRY_LOCALES = ["zh", "en", "zh-Hant", "ja", "ko", "de", "es", "pt", "tr", "ar", "he"]

# harness/ and core/ declare requires-python = ">=3.11" (aligned repo floor).
MIN_PYTHON = (3, 11)

# Last-resort package index, used when the user's configured mirror is blocked.
DEFAULT_INDEX = "https://pypi.org/simple/"


def run(cmd, **kw):
    """Run a shell command, echoing it first.

    Args:
        cmd: The shell command string to execute.
        **kw: Extra keyword arguments forwarded to :func:`subprocess.run`.
              ``cwd`` may be given to override the default repository root
              (used e.g. for ``python -m build`` which would otherwise
              resolve to this repo's own ``build.py``).
    """
    print(f"$ {cmd}")
    cwd = kw.pop("cwd", ROOT)
    subprocess.run(cmd, shell=True, check=True, cwd=cwd, **kw)


def rmtree_retry(path: Path) -> None:
    """Remove a directory tree, retrying transient filesystem errors.

    Network-backed workspaces and overlay mounts intermittently return EAGAIN
    for ``rmdir`` on deep trees (for example monaco-editor's nested folders),
    which aborts ``npm ci`` while it clears ``node_modules``.
    """
    if not path.exists():
        return
    for attempt in range(6):
        try:
            shutil.rmtree(path)
            return
        except OSError as exc:
            if exc.errno not in (errno.EAGAIN, errno.EBUSY, errno.ENOTEMPTY):
                raise
            time.sleep(0.4 * (attempt + 1))
    shutil.rmtree(path)


# Internal version locations stamped from the root ``version.json`` file.  Keys are
# paths relative to the repository root; values describe how to rewrite the
# version literal:
#   ("toml", "<table>")    -> ``version = "..."`` inside that TOML table
#   ("json", "")           -> the top-level ``"version"`` field
#   ("regex", "<pattern>") -> every match whose group 1 precedes the literal
#   ("regex-open", "<pattern>") -> like "regex" but group 1 already ends with
#                                 the opening quote, so no quote is re-added
_VERSION_TARGETS: dict[str, tuple[tuple[str, str], ...]] = {
    # Python packaging metadata.
    "core/pyproject.toml": (
        ("toml", "project"),
        ("regex-open", r'("encre-harness==)[0-9][^"]*'),
    ),
    "harness/pyproject.toml": (("toml", "project"),),
    "cli/pyproject.toml": (("toml", "project"),),
    # Rust crate metadata.
    "native/crates/encre-core/Cargo.toml": (("toml", "package"),),
    "native/crates/encre-py/Cargo.toml": (("toml", "package"),),
    # Node package manifests.
    "desktop/package.json": (("json", ""),),
    "sdk/package.json": (("json", ""),),
    "docs/help/package.json": (("json", ""),),
    # Harness contract / policy / verification constants.
    "harness/encre/contracts/version.py": (
        ("regex", r'(?m)^(HARNESS_VERSION\s*=\s*)"[^"]*"'),
    ),
    "harness/encre/policy_version.py": (
        ("regex",
         r'(?m)^(\s*"(?:permission_rules|system_prompt|classifier_prompt|compaction_params)"\s*:\s*)"[^"]*"'),
    ),
    "harness/encre/improve/verification.py": (
        ("regex", r'(?m)^(\s*VERIFIER_VERSION\s*=\s*)"[^"]*"'),
    ),
    "harness/encre/contracts/tools.py": (
        ("regex", r'(?m)^(    version: str = )"[^"]*"'),
        ("regex", r'(data\.get\("version", )"[^"]*"'),
    ),
    "harness/encre/plugins/types.py": (
        ("regex", r'(engines\s*=\s*\{"encre":\s*">=)[^"]*"'),
    ),
    # CLI and plugin SDK versions.
    "cli/ea_plugin_cli/__init__.py": (
        ("regex", r'(?m)^(__version__\s*=\s*)"[^"]*"'),
    ),
    "sdk/src/contract.ts": (
        ("regex", r'(?m)^(export const PLUGIN_SDK_VERSION\s*=\s*)"[^"]*"'),
    ),
    "desktop/renderer/src/plugin_sdk/contract.ts": (
        ("regex", r'(?m)^(export const PLUGIN_SDK_VERSION\s*=\s*)"[^"]*"'),
    ),
    "cli/ea_plugin_cli/sdk_dist/index.js": (
        ("regex", r'(?m)^(var PLUGIN_SDK_VERSION\s*=\s*)"[^"]*"'),
    ),
    "cli/ea_plugin_cli/sdk_dist/contract.d.ts": (
        ("regex", r'(?m)^(export declare const PLUGIN_SDK_VERSION\s*=\s*)"[^"]*"'),
    ),
    "desktop/renderer/src/settings/settings.ts": (
        ("regex", r'(?m)^(export const APP_VERSION\s*=\s*)"[^"]*"'),
    ),
}


def _read_version() -> str:
    """Return the version declared by the root ``version.json`` file.

    The file is standard JSON with a single required string key ``version``.
    Keeping the contract to one key lets any language or CI step read it with
    a stock JSON parser instead of a bespoke line reader.
    """
    try:
        raw = VERSION_FILE.read_text(encoding="utf-8")
    except OSError as exc:
        raise SystemExit(f"  [!!] cannot read {VERSION_FILE}: {exc}") from exc
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"  [!!] {VERSION_FILE} is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise SystemExit(f"  [!!] {VERSION_FILE} must contain a JSON object")
    version = payload.get("version")
    if not isinstance(version, str) or not version.strip():
        raise SystemExit(f'  [!!] {VERSION_FILE} must contain a non-empty "version" string')
    version = version.strip()
    if "\n" in version or "\r" in version:
        raise SystemExit(f'  [!!] {VERSION_FILE} "version" must be a single line')
    return version


def _replace_toml_version(text: str, table: str, version: str) -> str:
    """Rewrite ``version = "..."`` inside the given TOML ``[table]`` only."""
    header = f"[{table}]"
    start = text.find(header)
    if start < 0:
        raise ValueError(f"missing [{table}] table")
    body_start = start + len(header)
    nxt = re.search(r"(?m)^\[", text[body_start:])
    body_end = body_start + nxt.start() if nxt else len(text)
    pattern = re.compile(r'(?m)^(version\s*=\s*)"[^"]*"')
    updated, count = pattern.subn(rf'\g<1>"{version}"', text[body_start:body_end], count=1)
    if count != 1:
        raise ValueError(f"missing version key in [{table}]")
    return text[:body_start] + updated + text[body_end:]


def _stamp_text(kind: str, spec: str, text: str, version: str) -> str:
    """Return ``text`` with the literal selected by ``spec`` set to ``version``."""
    if kind == "toml":
        return _replace_toml_version(text, spec, version)
    if kind == "json":
        pattern = re.compile(r'(?m)^(\s*"version"\s*:\s*)"[^"]*"')
        limit, template = 1, rf'\g<1>"{version}"'
    elif kind == "regex":
        pattern = re.compile(spec)
        limit, template = 0, rf'\g<1>"{version}"'
    elif kind == "regex-open":
        pattern = re.compile(spec)
        limit, template = 0, rf'\g<1>{version}'
    else:
        raise ValueError(f"unknown target kind {kind!r}")
    updated, count = pattern.subn(template, text, count=limit)
    if count == 0:
        raise ValueError(f"no {kind} target matched")
    return updated


def _stamp_file(path: Path, edits: tuple[tuple[str, str], ...], version: str) -> tuple[str, str]:
    """Return ``(original, updated)`` text for one version target file."""
    original = path.read_bytes().decode("utf-8")
    updated = original
    for kind, spec in edits:
        updated = _stamp_text(kind, spec, updated, version)
    return original, updated


def write_versions() -> str:
    """Stamp every internal version location from the root ``version.json`` file.

    Rewrites packaging metadata (pyproject/Cargo/package.json) and the shipped
    version constants in place, preserving each file's layout and encoding.
    Returns the version that was applied; called at the start of :func:`build`
    so every artifact produced below carries one version.
    """
    version = _read_version()
    print(f"\n=== Stamping version {version} from version.json ===")
    for rel, edits in _VERSION_TARGETS.items():
        path = ROOT / rel
        if not path.is_file():
            print(f"  [skip] {rel} (not present)")
            continue
        try:
            original, updated = _stamp_file(path, edits, version)
        except ValueError as exc:
            raise SystemExit(f"  [!!] {rel}: {exc}") from exc
        if updated != original:
            path.write_bytes(updated.encode("utf-8"))
            print(f"  [OK] {rel} -> {version}")
    return version


def check_versions() -> bool:
    """Verify every internal version location matches the root ``version.json``.

    Returns True when all targets agree.  Drift is reported with the offending
    file and line; the caller decides the exit code (``version-check`` exits
    non-zero on any mismatch).
    """
    version = _read_version()
    print(f"\n=== Checking internal versions against version.json ({version}) ===")
    ok = True
    for rel, edits in _VERSION_TARGETS.items():
        path = ROOT / rel
        if not path.is_file():
            print(f"  [skip] {rel} (not present)")
            continue
        try:
            original, expected = _stamp_file(path, edits, version)
        except ValueError as exc:
            print(f"  [!!] {rel}: {exc}")
            ok = False
            continue
        if expected == original:
            print(f"  [OK] {rel}")
            continue
        ok = False
        actual_lines, expected_lines = original.splitlines(), expected.splitlines()
        if len(actual_lines) != len(expected_lines):
            print(f"  [!!] {rel}: line count changed")
        for lineno, (actual, want) in enumerate(
                zip(actual_lines, expected_lines, strict=False), 1):
            if actual != want:
                print(f"  [!!] {rel}:{lineno}: found {actual.strip()!r}, "
                      f"expected {want.strip()!r}")
    print("  [OK] internal versions match version.json" if ok
          else "  [!!] internal version drift detected")
    return ok


def _probe_index(index_url: str, timeout: int = 10) -> bool:
    """True when ``index_url`` answers a real simple-index request."""
    req = urllib.request.Request(
        index_url.rstrip("/") + "/setuptools/",
        headers={"User-Agent": "pip/22.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def _ambient_index() -> str | None:
    """The index URL pip would use here (PIP_INDEX_URL, else pip.conf)."""
    url = os.environ.get("PIP_INDEX_URL")
    if url:
        return url
    try:
        r = subprocess.run(
            [sys.executable, "-m", "pip", "config", "get", "global.index-url"],
            capture_output=True, text=True, cwd=str(ROOT), timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    val = r.stdout.strip()
    # pip prints placeholders like <merged>/<env> when nothing is configured.
    return val if val and not val.startswith("<") else None


def reachable_index() -> str:
    """Return a package index that actually answers HTTP requests.

    Linux/WSL developer boxes routinely point pip at a university mirror that
    has since been blocked, retired or rate-limited.  When that happens pip
    reports "Could not find a version that satisfies the requirement
    setuptools>=68 (from versions: none)" -- an empty version list with no
    hint that the index itself refused the request.  Probe the configured
    index and fall back to the public PyPI index instead of that dead end.

    ``ENCRE_PIP_INDEX_URL`` forces a specific index (and skips the probe).
    """
    override = os.environ.get("ENCRE_PIP_INDEX_URL")
    if override:
        return override.rstrip("/") + "/"
    ambient = _ambient_index()
    candidates = [c.rstrip("/") + "/"
                  for c in dict.fromkeys([x for x in (ambient, DEFAULT_INDEX) if x])]
    for idx in candidates:
        if _probe_index(idx):
            if ambient and idx.rstrip("/") != ambient.rstrip("/"):
                print(f"  [pip] configured index is unreachable: {ambient}")
                print(f"  [pip] falling back to {idx}")
            return idx
    print(f"  [pip] no reachable index; using {DEFAULT_INDEX}")
    return DEFAULT_INDEX


def install_deps():
    """Install build-time dependencies for Python and Node.js.

    Pip-installs the ``harness`` and ``core`` source trees in editable mode so
    their declared dependencies land in the active interpreter (the same one
    PyInstaller later uses), plus the ``build``/``pyinstaller`` tooling.  The
    desktop Node dependencies are installed by ``npm ci`` further down.

    Three layers of hardening, all needed on Linux/WSL developer boxes:

      1. Resolve a reachable package index (see :func:`reachable_index`).
      2. Upgrade ``pip``, ``setuptools`` and ``wheel`` in the active
         interpreter first -- the Ubuntu distro ships setuptools 59, which
         cannot honour the ``setuptools>=68`` the pyproject build-system
         tables declare.
      3. Install the source trees with ``--no-build-isolation``.  All three
         use the plain ``setuptools.build_meta`` backend, so pip reuses the
         ambient setuptools/wheel from step 2 instead of spawning an isolated
         build-dependency subprocess that would have to re-download
         setuptools from the (possibly blocked) index -- the exact subprocess
         that dies with "No matching distribution found for setuptools>=68".
    """
    print("\n=== Installing Python build dependencies ===")
    index = reachable_index()
    idx = f'--index-url "{index}"'
    base = f'"{sys.executable}" -m pip install --disable-pip-version-check --no-input'
    print(f"  [pip] using index: {index}")

    run(f'{base} {idx} -U pip "setuptools>=68" wheel')
    # Editable installs of the source trees (pure setuptools backend).
    # ea-cwh is an independent sub-repo (own .git, never committed here), so a
    # fresh CI checkout has no ./ea-cwh tree: fall back to the released PyPI
    # package, which carries the same catalog data that the PyInstaller
    # --collect-data step in build_server() needs.  Local dev checkouts with
    # the sub-repo present keep the editable install.
    ea_req = " -e ./ea-cwh" if (ROOT / "ea-cwh").is_dir() else " ea-cwh"
    # cli/ is also an independent sub-repo (own .git, never committed here):
    # fall back to the released ea-plugin-cli package the same way ea-cwh
    # does -- build_cli() compiles the frozen exe from the installed source.
    cli_req = "" if (ROOT / "cli").is_dir() else " ea-plugin-cli"
    # The product build ships the optional capabilities (OCR, desktop
    # automation, platform-native extras); PDF, cloud backends, tracing,
    # the A2A server and the local model backend live in the main dependency
    # set.  The native group is OS-specific -- winrt/pywin32 only resolve on
    # Windows, pyobjc only on macOS -- so pick the one matching this host;
    # asking for the wrong group installs nothing and silently drops the
    # packaged app's OCR stack.
    extra_names = ["ocr", "desktop"]
    if IS_WIN:
        extra_names.append("windows")
    elif platform.system() == "Darwin":
        extra_names.append("macos")
    harness_req = f'-e "./harness[{",".join(extra_names)}]"'
    run(f'{base} {idx} --no-build-isolation {harness_req} -e ./core{ea_req}{cli_req}')
    # Build tooling ships binary wheels; keep the isolated build env for them.
    run(f'{base} {idx} build pyinstaller')


def _python_version(exe: str) -> tuple[int, int] | None:
    """(major, minor) of an interpreter, or None when it cannot be probed."""
    try:
        r = subprocess.run([exe, "--version"], capture_output=True,
                           text=True, timeout=20)
        out = (r.stdout or "") + (r.stderr or "")
        m = re.search(r"(\d+)\.(\d+)", out)
    except (OSError, subprocess.SubprocessError):
        return None
    return (int(m.group(1)), int(m.group(2))) if m else None


def _candidate_pythons() -> list[str]:
    """Interpreter candidates worth trying, best-first (current one excluded)."""
    out: list[str] = []
    override = os.environ.get("ENCRE_PYTHON")
    if override:
        out.append(override)
    for name in ("python3.14", "python3.13", "python3.12", "python3.11", "python", "python3"):
        found = shutil.which(name)
        if found:
            out.append(found)
    # Common locations that are not on PATH.
    out += [str(p) for p in sorted(Path("/usr/local/bin").glob("python3.1*"))]
    out += [str(p) for p in sorted(
        Path(os.path.expanduser("~/.pyenv/versions")).glob("3.1*/bin/python3"))]
    # uv-managed interpreters (the documented way to get 3.14): they are never
    # put on PATH, so probe the uv data dir directly.
    out += [str(p) for p in sorted(
        Path(os.path.expanduser("~/.local/share/uv/python")).glob(
            "cpython-3.1*/bin/python3"))]
    current = str(Path(sys.executable).resolve())
    return [p for p in dict.fromkeys(out)
            if str(Path(p).resolve()) != current]


def ensure_build_python() -> None:
    """Re-exec the build with a Python interpreter new enough for this repo.

    ``harness``/``core`` declare ``requires-python = ">=3.11"``.  On a Linux
    box whose only interpreter is the distribution Python (3.10) the editable
    installs fail inside the resolver, with no mention of the version floor.

    Preference order: ``ENCRE_PYTHON``, then any newer interpreter already on
    the box (PATH, /usr/local/bin, pyenv).  If none exists, print how to get
    one instead of letting pip fail cryptically.
    """
    cur = _python_version(sys.executable) or (0, 0)
    if cur >= MIN_PYTHON:
        return
    for cand in _candidate_pythons():
        ver = _python_version(cand)
        if ver and ver >= MIN_PYTHON:
            print(f"  [python] {sys.executable} is {cur[0]}.{cur[1]}, too old for "
                  f"this repo -- switching to {cand} ({ver[0]}.{ver[1]})")
            os.execv(cand, [cand, str(Path(__file__).resolve()), *sys.argv[1:]])
            return
    needed = ".".join(map(str, MIN_PYTHON))
    print(f"\n  [!!] build aborted: {sys.executable} is Python {cur[0]}.{cur[1]}, "
          f"but Encre Agent requires Python {needed}+")
    print("      harness/core declare requires-python >= 3.11, so pip cannot "
          "install them.")
    print("      Install Python 3.11+ and point build.py at it:")
    print(f"          ENCRE_PYTHON=/path/to/python{needed} python3 build.py")
    print(f"      To obtain one: `uv python install {needed}` (see `uv python find {needed}`)")
    print(f"      or `pyenv install {needed}`.  build.py also probes uv/pyenv/")
    print("      /usr/local/bin for a suitable interpreter on its own.")
    sys.exit(1)


def check_prerequisites(command: str) -> None:
    """Fail fast when a required toolchain binary is missing.

    The Rust, wheel and desktop steps each take minutes, so a missing binary
    should surface as one clear line up front rather than a mid-build failure
    of whichever step needs it.  Only the commands that actually need the tool
    are gated -- ``plugins``/``clean`` need nothing but Python.
    """
    print("\n=== Checking build prerequisites ===")
    names = ("python3", "cargo", "node", "npm", "make", "g++")
    found = {name: shutil.which(name) for name in names}
    for name in names:
        print(f"  [{found[name] or 'missing':<44}] {name}")

    required = set()
    if command in ("build", "cli", "vendor"):
        required.add("cargo")
    if command == "build":
        required |= {"node", "npm"}
        if not IS_WIN:
            # npm ci compiles node-pty from source via node-gyp.
            required |= {"make", "g++"}
    missing = [n for n in names if n in required and not found[n]]
    if missing:
        print(f"  [!!] missing required tool(s): {', '.join(missing)} -- aborting.")
        if not found["cargo"]:
            print("      Rust: https://rustup.rs")
        if not found["node"] or not found["npm"]:
            print("      Node: install a NATIVE build for this OS "
                  "(>= 20, npm 10+) from https://nodejs.org")
            if not IS_WIN and (shutil.which("npm") or shutil.which("npx")):
                print("      Note: an npm/npx shim from a Windows install is not "
                      "usable inside Linux/WSL.")
        if platform.system() == "Linux":
            print("      Linux deps: build-essential plus the Electron runtime "
                  "libraries")
            print("      (libwebkit2gtk-4.0-37 libnss3 libatk1.0-0 "
                  "libatk-bridge2.0-0 libcups2 libdrm2 libgtk-3-0 libxss1 "
                  "libasound2).")
        elif platform.system() == "Darwin":
            print("      macOS deps: Xcode Command Line Tools "
                  "(xcode-select --install) for the node-gyp build.")
        sys.exit(1)


def build_wheels():
    """Build the two published Python wheels in dependency order.

    The pipeline is deliberately three-stage:

    1. Rust: ``_native`` is compiled and copied into ``harness/encre`` before
       this function runs, because the harness imports it at runtime.
    2. ``encre-harness``: the embeddable base wheel.
    3. ``encre-agent``: the product wheel, which declares
       ``encre-harness==<version>`` as a dependency.

    Produces ``dist/wheels/encre_harness-*.whl`` and
    ``dist/wheels/encre_agent-*.whl`` so the base and the product can be
    pip-installed independently.  Each wheel is checked to contain only its
    own top-level import package (``encre`` or ``encre_agent``) and never a
    stray top-level ``tools`` package or ``toolsets.py`` module.
    """
    print("\n=== Building Python library wheels (encre-harness -> encre-agent) ===")
    wheels = ROOT / "dist" / "wheels"
    wheels.mkdir(parents=True, exist_ok=True)
    # Run from a neutral working directory: `python -m build` must resolve to
    # the PyPA `build` package, not this repo's own build.py.
    neutral = ROOT / "build"
    neutral.mkdir(parents=True, exist_ok=True)
    for proj, dist in (("harness", "encre-harness"), ("core", "encre-agent")):
        print(f"  [build] {dist}")
        run(f'"{sys.executable}" -m build --wheel --outdir "{wheels}" "{ROOT / proj}"', cwd=neutral)
    built = []
    for prefix, dist in (("encre_harness-", "encre-harness"), ("encre_agent-", "encre-agent")):
        matches = sorted(wheels.glob(prefix + "*.whl"))
        if not matches:
            print(f"  !!! {dist} wheel was not produced in {wheels}")
            sys.exit(1)
        print(f"  >>> {matches[-1].name}")
        built.append(matches[-1])
    _verify_library_wheel(built[0], "encre-harness", "encre")
    _verify_library_wheel(built[1], "encre-agent", "encre_agent")


def _verify_library_wheel(wheel_path: Path, dist_name: str, top_pkg: str) -> None:
    """Fail unless ``wheel_path`` ships exactly one top-level package ``top_pkg``."""
    with zipfile.ZipFile(wheel_path) as zf:
        names = zf.namelist()
        meta_paths = [n for n in names if n.endswith(".dist-info/METADATA")]
        if len(meta_paths) != 1:
            raise SystemExit(f"  [!!] {wheel_path.name}: expected one METADATA, got {meta_paths}")
        metadata = zf.read(meta_paths[0]).decode("utf-8")
    found_dist = None
    requirements: list[str] = []
    for line in metadata.splitlines():
        if line.startswith("Name:"):
            found_dist = line.split(":", 1)[1].strip()
        elif line.startswith("Requires-Dist:"):
            requirements.append(line.split(":", 1)[1].strip())
    if found_dist != dist_name:
        raise SystemExit(f"  [!!] {wheel_path.name}: METADATA Name is {found_dist!r}, expected {dist_name!r}")
    for name in names:
        if ".dist-info/" in name or ".data/" in name:
            continue
        first = name.split("/", 1)[0]
        if first != top_pkg or name in ("toolsets.py",):
            raise SystemExit(
                f"  [!!] {wheel_path.name}: unexpected top-level entry {name!r} "
                f"(only {top_pkg}/ is allowed)")
    if top_pkg == "encre_agent" and not any(r.startswith("encre-harness==") for r in requirements):
        raise SystemExit(f"  [!!] {wheel_path.name}: missing pinned encre-harness== requirement")
    if top_pkg == "encre" and any(r.lower().startswith("encre-agent") for r in requirements):
        raise SystemExit(f"  [!!] {wheel_path.name}: harness wheel must not depend on encre-agent")


def _resolve_locales(cli_input: str) -> list[str]:
    """Resolve a --locales CLI value into a sorted list of canonical locale keys.

    Rules:
      - Aliases in LOCALE_ALIASES are expanded (e.g. "cn" →"zh").
      - "en" is always included as a mandatory fallback.
      - "all" selects every locale in ALL_REGISTRY_LOCALES.
      - Input is comma-separated (e.g. "cn,ja" or "all").
    """
    if cli_input == "all":
        return list(ALL_REGISTRY_LOCALES)
    selected: set[str] = set()
    for token in cli_input.replace(" ", ",").split(","):
        token = token.strip().lower()
        if not token:
            continue
        canonical = LOCALE_ALIASES.get(token)
        if canonical is None:
            print(f"  [locale] unknown alias '{token}', skipping.")
            continue
        selected.add(canonical)
    # English is mandatory
    selected.add("en")
    # Preserve original display order, filter to only selected locales
    result = [loc for loc in ALL_REGISTRY_LOCALES if loc in selected]
    return result


def build_frontend(locale_list: list[str]) -> None:
    """Install desktop Node deps and build the TypeScript renderer with the given locales.

    Passes the locale list via the LOCALES environment variable so that esbuild's
    --define:BUILD_LOCALES_LIST conditional compiles only the requested locales
    into the bundle (unused locale modules are tree-shaken away).
    """
    print(f"\n=== Building frontend (locales: {locale_list}) ===")
    # npm ci clears node_modules before installing.  On network-backed
    # workspaces that cleanup intermittently dies with EAGAIN on deep trees,
    # aborting the whole build; force a clean tree and retry.
    for attempt in range(3):
        try:
            run("cd desktop && npm ci")
            break
        except subprocess.CalledProcessError:
            if attempt == 2:
                raise
            print("  [!!] npm ci hit a transient filesystem error; "
                  "cleaning node_modules and retrying")
            rmtree_retry(DESKTOP / "node_modules")
    env = os.environ.copy()
    env["LOCALES"] = ",".join(locale_list)
    run("cd desktop && node build.js", env=env)


def sign_plugins() -> None:
    """Sign every bundled EA plugin package and refresh the runtime trust root.

    The private key comes from ``ENCRE_SIGNING_KEY_FILE`` (default
    ``~/.encre/signing/ea-plugin-ed25519.pem``) and is generated on first use.
    Each immediate ``core/ea_tools`` directory that ships ``encre-plugin.json``
    or ``pyproject.toml`` gets an ``encre-plugin.sig`` sidecar written by
    :func:`encre.plugins.signing.sign_package`; the matching public key is
    merged into ``harness/encre/plugins/trust/plugin_keys.json``.  The digest
    and signature algorithms live in the harness module -- never reimplemented
    here.
    """
    print("\n=== Signing bundled plugin packages ===")
    # The harness tree is the source of truth for the signing contract; make
    # it importable when build.py runs from a source checkout.
    harness_root = str(ROOT / "harness")
    if harness_root not in sys.path:
        sys.path.insert(0, harness_root)
    from encre.plugins import signing

    if not PLUGINS_SRC.is_dir():
        print(f"  [!!] No bundled plugin packages at {PLUGINS_SRC} -- skipped.")
        return

    key_path = Path(os.environ.get(
        "ENCRE_SIGNING_KEY_FILE",
        str(Path.home() / ".encre" / "signing" / "ea-plugin-ed25519.pem"),
    ))
    key_id, private_pem, public_pem = signing.load_or_create_private_key(key_path)
    print(f"  [i] signing key {key_id} from {key_path}")

    count = 0
    for pkg in sorted(PLUGINS_SRC.iterdir()):
        if not pkg.is_dir():
            continue
        if not ((pkg / "encre-plugin.json").is_file() or (pkg / "pyproject.toml").is_file()):
            continue
        signing.sign_package(pkg, private_pem, key_id)
        count += 1
    print(f"  [OK] signed {count} plugin package(s)")

    trust_file = HARNESS_PKG / "plugins" / "trust" / "plugin_keys.json"
    trust_file.parent.mkdir(parents=True, exist_ok=True)
    keys: dict[str, str] = {}
    if trust_file.is_file():
        try:
            data = json.loads(trust_file.read_text("utf-8"))
            if isinstance(data, dict) and isinstance(data.get("keys"), dict):
                keys = {str(k): str(v) for k, v in data["keys"].items()}
        except ValueError:
            pass
    keys[key_id] = public_pem.decode("utf-8")
    trust_file.write_text(
        json.dumps({"keys": keys}, indent=2) + "\n", encoding="utf-8")
    print(f"  [OK] trusted key {key_id} recorded in {trust_file}")


def deploy_plugins():
    """Deploy bundled EA plugin packages to the unique install directory.

    Copies every package from ``<repo>/core/ea_tools`` into
    ``~/.dunimd/encre/plugins`` (overwrite per package).  The runtime plugin
    scanner looks exclusively there, so this makes the dev run (``npm start``
    spawning the source backend) see the same plugin set as a packaged app.
    Third-party packages already present in the install dir are untouched;
    only names that exist in the bundled tree are managed here.
    """
    print("\n=== Deploying plugin packages to ~/.dunimd/encre/plugins ===")
    if not PLUGINS_SRC.is_dir():
        print(f"  [!!] No bundled plugin packages at {PLUGINS_SRC} -- skipped.")
        return
    PLUGIN_INSTALL_DIR.mkdir(parents=True, exist_ok=True)
    count = 0
    for pkg in sorted(PLUGINS_SRC.iterdir()):
        if pkg.is_dir():
            shutil.copytree(
                pkg, PLUGIN_INSTALL_DIR / pkg.name, dirs_exist_ok=True,
                ignore=shutil.ignore_patterns("__pycache__", "*.egg-info", "node_modules"),
            )
            count += 1
    print(f"  [OK] {count} plugin package(s) available at {PLUGIN_INSTALL_DIR}")


def build_native(env: dict[str, str]) -> None:
    """Compile the Rust extension and deploy it into the harness package.

    Must run before any step that imports ``encre`` in this process: the
    signing and vendor steps load ``_native`` into the build interpreter, and
    Windows keeps a loaded image locked, so a later overwrite fails with
    ``WinError 32``.
    """
    print("\n=== Building native extension ===")
    run("cd native && cargo build --release -p encre-py", env=env)
    # Pick the real compiled binary: skip .d/.exp/.lib/.pdb auxiliary files.
    # Cargo prefixes Unix cdylib output with "lib" (lib_native.so/
    # lib_native.dylib) but leaves Windows bare (_native.dll), so accept both.
    exts = (".dll", ".pyd", ".so", ".dylib")
    src = next((f for f in sorted((NATIVE/"target"/"release").glob("*native*"))
                if f.suffix in exts and f.stem in ("_native", "lib_native")), None)
    if not src:
        # Hard failure: the Rust extension is a mandatory runtime component
        # (the permission engine and all native accel live in it), so the
        # build must never silently continue without it.
        print("  !!! native extension not found in native/target/release -- "
              "aborting: the package must never ship without the Encre Agent Core.")
        sys.exit(1)
    # A running dev server maps the previous _native.pyd, and on Windows the
    # mapping is released slightly after the process exits (and virus scanners
    # may hold the fresh DLL briefly).  Retry instead of failing the whole build.
    for attempt in range(10):
        try:
            shutil.copy2(src, HARNESS_PKG / f"_native{EXT}")
            break
        except PermissionError:
            if attempt == 9:
                raise
            import time
            time.sleep(1)
    print(f"  [OK] native extension deployed: {src.name} -> harness/encre/_native{EXT}")
    # Remove stale ABI-tagged copies (for example ``_native.cp314-win_amd64.pyd``
    # left by an older ``build_ext``).  Python prefers those suffixes over the
    # generic ``_native.pyd``/``.so``, so a leftover copy would silently shadow
    # the freshly deployed extension.  Best-effort: a running process may hold
    # one; report it instead of failing the build.
    canonical = HARNESS_PKG / f"_native{EXT}"
    for stale in HARNESS_PKG.glob("_native.*"):
        if stale == canonical or stale.suffix in (".pyi", ".py", ".json"):
            continue
        if stale.name.startswith("_native."):
            try:
                stale.unlink()
            except OSError as exc:
                print(f"  [WARN] could not remove stale native copy {stale.name}: {exc}")
    # ``_native`` belongs solely to ``encre`` (encre-harness).  The product is
    # a separate top-level package (``encre_agent``), so no core path can
    # shadow ``encre._native`` at runtime.


def require_build_secret() -> None:
    """Abort when the vendor build secret is missing.

    ``_native`` reads ``ENCRE_EA_SECRET`` at compile time through
    ``option_env!``; a build without it emits an extension whose
    ``build_secret()`` returns ``None``.  That difference is invisible at build
    time and only surfaces at runtime, so refuse to compile rather than ship an
    artifact that silently behaves differently from a release build.
    """
    if os.environ.get("ENCRE_EA_SECRET", "").strip():
        return
    print("\n[!!] ENCRE_EA_SECRET is not set -- refusing to compile.")
    print("     The value is baked into _native at compile time "
          "(option_env! in")
    print("     native/crates/encre-py/src/lib.rs); a build without it")
    print("     produces an extension whose build_secret() is None.")
    print("     Configure it before building:")
    print("       PowerShell : $env:ENCRE_EA_SECRET = '<secret>'")
    print("       bash/zsh   : export ENCRE_EA_SECRET='<secret>'")
    print("       CI         : repository Actions secret ENCRE_EA_SECRET")
    print("                    (wired in .github/workflows/build-binary.yml)")
    sys.exit(1)


def require_search_key() -> str:
    """Return the Exa search API key, refusing to compile without it.

    The key is read from ``ENCRE_EXA_API_KEY`` at build time and baked into
    the packaged server bundle (``build/encre_stage/search/_build_baked.py``
    -> ``_internal/encre/search/_build_baked.py``) so the frozen app can
    search without relying on the launch environment.  Only
    ``ENCRE_EXA_API_KEY`` is supported.
    """
    key = (os.environ.get("ENCRE_EXA_API_KEY") or "").strip()
    if key:
        return key
    print("\n[!!] ENCRE_EXA_API_KEY is not set -- refusing to compile.")
    print("     The Exa web search key is baked into the packaged server at")
    print("     build time. Configure it before building:")
    print("       PowerShell : $env:ENCRE_EXA_API_KEY = '<key>'")
    print("       bash/zsh   : export ENCRE_EXA_API_KEY='<key>'")
    sys.exit(1)


def _bake_search_key(stage_dir: Path, key: str) -> Path:
    """Write the build-time Exa key into a staged harness package tree."""
    target = stage_dir / "search" / "_build_baked.py"
    target.write_text(
        "# Generated by build.py at build time. Do not edit or commit.\n"
        "BUILT_EXA_API_KEY = " + repr(key) + "\n",
        encoding="utf-8",
    )
    return target


def build(locale_list: list[str] | None = None, publish_vendor: bool = False) -> None:
    """Run the full Encre build pipeline.

    Steps performed (in order):
      0. Stamp every internal version location from the root ``version.json`` file.
      0b. Compile the Rust native extension and deploy it before any step that
          imports ``encre`` in-process (signing loads and locks ``_native``).
      0c. Sign the bundled EA plugin packages and refresh the runtime trust root.
      1. Install Python/Node build dependencies.
      2. Deploy bundled EA plugin packages to the unique install directory.
      3. Build importable wheels in dependency order: ``encre-harness`` then
         ``encre-agent`` (the product depends on the harness package).
      5. Bundle the Python backend into a standalone executable via PyInstaller.
      6. Compile the standalone encre-plugin CLI executable via PyInstaller.
      7. Compile the official tools/skills into wheels + catalog.d entries
         (dist/vendor/) — the same packages already bundled into the installer,
         re-built so they can be published to the central repository.
      8. Install desktop Node dependencies and build the TypeScript front-end
         (with the requested locale subset; default: all).
      9. Stamp a prebuilt ``node-pty`` marker so Electron source rebuild is skipped.
      10. Package the desktop installer via ``electron-builder``.
      11. Copy the resulting installer(s) to the repository root.
      12. If ``publish_vendor`` (``--publish-vendor``): upload the official wheels
         to PyPI and open the registry PR (the ONLY step that touches the network).
    """
    require_build_secret()
    search_key = require_search_key()
    env = os.environ.copy()
    # The project floor is Python 3.11 (see pyproject requires-python), so the
    # abi3 forward-compatibility escape hatch is always on for the Rust build.
    env["PYO3_USE_ABI3_FORWARD_COMPATIBILITY"] = "1"

    # Default to the host architecture.  A hardcoded "x64" produced an x64
    # installer carrying an arm64 _native.so on Apple Silicon, which loads fine
    # on the build machine and dies on the target one.  CI still overrides it
    # through TARGET_ARCH.
    _machine = platform.machine().lower()
    _host_arch = "arm64" if _machine in ("arm64", "aarch64") else "x64"
    target_arch = os.environ.get("TARGET_ARCH") or _host_arch

    # 0. Stamp every internal version location from the root version.json file so
    # every wheel, crate, and manifest built below carries the same version.
    write_versions()

    # 0b. Compile and deploy the native extension first: the signing step
    # imports encre in-process, which loads _native and locks the file on
    # Windows for the rest of the build.
    build_native(env)

    # 0c. Sign bundled plugin packages before deployment so the sidecars are
    # copied along with each package into the install directory.
    sign_plugins()

    # 1. Install Python build dependencies (harness/core deps + pyinstaller/build).
    install_deps()

    # 2. Deploy bundled plugin packages (dev + packaged apps share one dir).
    deploy_plugins()

    # 3. Build importable wheels in dependency order: the harness base first,
    # then the product wheel that depends on it.
    build_wheels()

    # 4. Bundle encre_agent.server.app into a standalone executable with all dependencies.
    build_server(search_key)

    # 4b. Compile the standalone encre-plugin CLI executable for this OS.
    # With no ./cli sub-repo checkout (fresh CI) the source comes from the
    # PyPI-released ea-plugin-cli package instead (see build_cli).
    build_cli()

    # 4c. Compile the official tools/skills into wheels + catalog.d entries.
    # These are the SAME packages step 2/4 already bundled into the installer;
    # compiling them here produces the registry-ready artifacts for publishing
    # to the central repository.  The per-package builds run in PARALLEL (see
    # build_vendor) -- serially this is 250+ pip builds and the single
    # biggest wall-clock sink of the whole pipeline.
    build_vendor()

    # 8. Install desktop Node dependencies (locked) and build the TS front-end.
    locales = locale_list if locale_list is not None else list(ALL_REGISTRY_LOCALES)
    build_frontend(locales)

    # 9. Stamp the prebuilt node-pty binary so Electron source rebuild is skipped.
    meta = DESKTOP / "node_modules" / "node-pty" / "build" / "Release" / ".forge-meta"
    meta.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text(f"{target_arch}--146")

    # 10. Package the Encre Agent Desktop into an installer (no publishing).
    # Pass target arch so only the runner's native arch is built.
    cmd = "cd desktop && npx electron-builder --publish never"
    if target_arch in ("arm64", "x64"):
        cmd += f" --{target_arch}"
    # Packaging is strictly local.  Publish tokens (GH_TOKEN and friends) make
    # electron-builder auto-detect a provider even with --publish never; when
    # the checkout has no resolvable repository it records a null provider and
    # the update-info step crashes.
    eb_env = os.environ.copy()
    for token in ("GH_TOKEN", "GITHUB_TOKEN", "GITLAB_TOKEN", "KEYGEN_TOKEN",
                  "BITBUCKET_TOKEN", "BT_TOKEN"):
        eb_env.pop(token, None)
    # fpm's rpm template mixes US-ASCII and UTF-8: when the container locale
    # (e.g. zh_CN.UTF-8) is not generated, Ruby falls back to US-ASCII and the
    # rpm target aborts with an Encoding::CompatibilityError.  Pin a UTF-8
    # locale that glibc always provides.
    # macOS ships no C.UTF-8 locale (its libc only knows en_US.UTF-8), so this
    # pin is Linux-only; forcing it on Darwin breaks locale lookups instead of
    # fixing them.
    if platform.system() == "Linux":
        eb_env["LANG"] = "C.UTF-8"
        eb_env["LC_ALL"] = "C.UTF-8"
    rmtree_retry(DESKTOP / "release")
    run(cmd, env=eb_env)

    # 11. Copy the produced installer(s) up to the repository root for easy access.
    for pattern in ("EA-*",):
        for f in (DESKTOP/"release").glob(pattern):
            shutil.copy2(f, ROOT / f.name)
            print(f"  >>> {f.name}")

    # 12. Optional: publish the compiled official plugins to the central repo.
    # The one network-touching step, and only when explicitly asked for.
    if publish_vendor:
        publish_vendor_registry()


def publish_vendor_registry() -> None:
    """Publish ``dist/vendor/`` (official wheels + catalog.d) to the registry.

    Uploads every compiled wheel to PyPI, then copies the generated
    ``catalog.d`` entries into the local registry checkout and lets the
    registry's own publish-index workflow regenerate + release ``ea-cwh``.
    This is deliberately the only step that reaches the network, gated behind
    ``--publish-vendor`` because a PyPI upload is irreversible.

    Requires ``TWINE_USERNAME``/``TWINE_PASSWORD`` and a ``gh``-authenticated
    registry checkout (``ENCRE_REGISTRY_DIR``, default ``../ea-cwh``).
    """
    print("\n=== Publishing official plugins to the central repository ===")
    staging = ROOT / "dist" / "vendor"
    wheels = sorted((staging / "wheels").glob("*"))
    entries = sorted((staging / "catalog.d").glob("*.json"))
    if not wheels or not entries:
        print("  [!!] nothing staged under dist/vendor -- run the build first")
        sys.exit(1)

    host = sys.executable
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(CLI_SRC), env.get("PYTHONPATH")]))

    print(f"  uploading {len(wheels)} artifact(s) to PyPI ...")
    r = subprocess.run([host, "-m", "twine", "upload", *[str(w) for w in wheels]],
                       cwd=str(ROOT), env=env)
    if r.returncode != 0:
        print("  [!!] twine upload failed")
        sys.exit(1)

    registry = Path(os.environ.get("ENCRE_REGISTRY_DIR", str(ROOT.parent / "ea-cwh")))
    if not (registry / ".git").is_dir():
        print(f"  [!!] no registry checkout at {registry} "
              "(set ENCRE_REGISTRY_DIR); wheels uploaded, PR not opened")
        sys.exit(1)
    (registry / "catalog.d").mkdir(exist_ok=True)
    for e in entries:
        shutil.copy2(e, registry / "catalog.d" / e.name)
    print(f"  staged {len(entries)} catalog.d entries into {registry}")
    print("  commit + push the registry to open the PR; publish-index.yml then "
          "regenerates ea-cwh and releases it to PyPI.")


def build_server(search_key: str) -> None:
    """Bundle the Python backend into a standalone executable via PyInstaller.

    Produces ``build/server/encre-server[.exe]`` containing the full Python
    runtime, all encre modules, prompt templates, skill definitions, and the
    Rust native extension.  The resulting binary can be spawned by the
    Electron Encre Agent Desktop without requiring a system Python installation.
    """
    print("\n=== Building Python backend (PyInstaller) ===")

    # Ensure PyInstaller is available
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("Installing PyInstaller...")
        run(f'"{sys.executable}" -m pip install pyinstaller')

    # Clean previous build
    if SERVER_DIST.exists():
        shutil.rmtree(SERVER_DIST)
    SERVER_DIST.mkdir(parents=True, exist_ok=True)

    # Ship both source packages as separate raw trees at their own top-level
    # names: harness/encre -> <bundle>/encre and core/encre_agent ->
    # <bundle>/encre_agent.  They are independent regular packages, not a
    # merged namespace.  String-based lazy imports (encre.pluginapi,
    # importlib-based dynamic loading) are invisible to PyInstaller's static
    # modulegraph and enumerating every module as --hidden-import blows past
    # the Windows command-line length limit, so both trees are materialized on
    # disk alongside their data files (prompts/, skills/, _native.pyd) and
    # resolved from <bundle>/_internal/ at runtime.  __pycache__ and egg-info
    # are stripped from the staged copies.
    datas = []
    for src, stage_name, dest_name in (
        (HARNESS_PKG, "encre_stage", "encre"),
        (AGENT_PKG, "encre_agent_stage", "encre_agent"),
    ):
        if not src.is_dir():
            print(f"  [!!] ERROR: expected package source tree not found: {src}")
            sys.exit(1)
        stage_dir = ROOT / "build" / stage_name
        if stage_dir.exists():
            shutil.rmtree(stage_dir)
        shutil.copytree(src, stage_dir,
                        ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
        if dest_name == "encre":
            # Bake the Exa search key into the staged harness copy only; the
            # generated module never exists in the repository or public wheels.
            _bake_search_key(stage_dir, search_key)
        datas.append((str(stage_dir), dest_name))

    # Ship the entire EA packages tree as raw data.  At runtime (frozen) the
    # product registers this bundle location (encre_agent.bundled_plugins), and the
    # harness deploys the packages into the unique install dir under the data
    # root before scanning only that dir (encre.plugins.ea_scan): it reads each
    # package's pyproject.toml, imports its plugin module from the deployed
    # source, and loads its bundled skills/.  No package is hardcoded here --
    # dropping a new package into core/ea_tools/ ships it automatically.
    # __pycache__ / egg-info are stripped from the copy.
    # (EA extension packages belong to the product distribution; the seven
    # mandatory system tools live in harness as encre.builtin_plugins.)
    ea_src = ROOT / "core" / "ea_tools"
    if ea_src.is_dir():
        ea_stage = ROOT / "build" / "ea_tools_stage"
        if ea_stage.exists():
            shutil.rmtree(ea_stage)
        shutil.copytree(ea_src, ea_stage,
                        ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
        datas.append((str(ea_stage), "ea_tools"))

    # Build --add-data arguments
    sep = ";" if IS_WIN else ":"
    data_args = []
    for src, dst in datas:
        data_args.extend(["--add-data", f"{src}{sep}{dst}"])

    # No encre.*/encre_agent.* hidden imports are needed: both package source
    # trees ship as raw data and resolve from <bundle>/_internal/encre/ and
    # <bundle>/_internal/encre_agent/ at runtime (see datas above), so
    # PyInstaller only needs the third-party modules that belong in the PYZ.
    hidden_imports = [
        "tiktoken_ext",
        "tiktoken_ext.openai_public",
        "numpy",
        "pydantic",
        "httpx",
        "websockets",
        "cryptography",
    ]
    hidden_args = []
    for mod in hidden_imports:
        hidden_args.extend(["--hidden-import", mod])
    # Ship the CURRENT central index snapshot inside the server bundle: the
    # market renders it offline from first launch (frozen builds refresh it
    # via HTTPS into the data-dir cache afterwards — encre.market_catalog).
    hidden_args.extend(["--hidden-import", "ea_cwh", "--collect-data", "ea_cwh"])

    # Exclude heavy optional dependencies to keep bundle smaller
    excludes = [
        "torch", "transformers", "tensorflow", "keras",
        "boto3", "botocore",
        "matplotlib", "scipy", "pandas",
        "tkinter", "unittest",
    ]
    exclude_args = []
    for mod in excludes:
        exclude_args.extend(["--exclude-module", mod])

    # Module search path: PyInstaller must see BOTH source roots so the two
    # regular packages "encre" (harness/) and "encre_agent" (core/) resolve.
    # EA packages need no --paths/--hidden-import: they ship as raw source
    # data and the runtime scanner inserts their dirs into sys.path itself.
    # ea-cwh may be absent (fresh CI checkout): its PyPI package installed by
    # install_deps() satisfies the hidden import from site-packages instead.
    path_args = []
    for p in [ROOT / "harness", ROOT / "core", ROOT / "ea-cwh"]:
        if p.is_dir():
            path_args.extend(["--paths", str(p)])

    # Run PyInstaller
    cmd_parts = [
        f'"{sys.executable}"', "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--name", "encre-server",
        "--distpath", str(SERVER_DIST),
        "--workpath", str(ROOT / "build" / "pyinstaller-work"),
        "--specpath", str(ROOT / "build"),
        *data_args,
        *hidden_args,
        *exclude_args,
        *path_args,
        "--contents-directory", "_internal",
        str(AGENT_PKG / "server" / "app.py"),
    ]
    run(" ".join(cmd_parts))

    # Verify output
    output_exe = SERVER_DIST / "encre-server" / SERVER_EXE
    if output_exe.exists():
        size_mb = output_exe.stat().st_size / (1024 * 1024)
        print(f"  [OK] Backend bundled: {output_exe} ({size_mb:.1f} MB)")
    else:
        print(f"  [!!] ERROR: Expected output not found at {output_exe}")
        sys.exit(1)

    # Hard-verify both staged packages and the Rust extension made it into the
    # bundle at their own top-level names: raw-data trees only fail at runtime
    # with ImportError when a file is missing, so fail the build here instead.
    internal_dir = SERVER_DIST / "encre-server" / "_internal"
    for required in (
        internal_dir / "encre" / "__init__.py",
        internal_dir / "encre_agent" / "__init__.py",
        internal_dir / "encre_agent" / "server" / "app.py",
        internal_dir / "encre" / f"_native{EXT}",
    ):
        if not required.exists():
            print(f"  [!!] ERROR: expected file missing from the server bundle: "
                  f"{required} -- aborting.")
            sys.exit(1)
    baked_search = internal_dir / "encre" / "search" / "_build_baked.py"
    if not baked_search.is_file():
        print(f"  [!!] ERROR: search key module missing from the server bundle: "
              f"{baked_search} -- aborting.")
        sys.exit(1)
    if search_key not in baked_search.read_text(encoding="utf-8"):
        print(f"  [!!] ERROR: search key was not baked into the server bundle: "
              f"{baked_search} -- aborting.")
        sys.exit(1)
    print(f"  [OK] both packages, native extension and search key present in server bundle: {internal_dir}")


def build_plugin_sdk():
    """Rebuild the distributable plugin UI SDK and embed it in the CLI."""
    print("\n=== Building plugin UI SDK ===")
    node = shutil.which("node")
    if not node:
        print("  [!!] ERROR: node is required to build the plugin UI SDK")
        sys.exit(1)
    run(f'"{node}" "{ROOT / "sdk" / "build.mjs"}"')
    src = ROOT / "sdk" / "dist"
    dst = CLI_SRC / "ea_plugin_cli" / "sdk_dist"
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        target = dst / item.name
        if item.is_dir():
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(item, target)
        else:
            shutil.copy2(item, target)
    # Drift guard: the CLI's embedded snapshot must be byte-identical to the
    # freshly built dist, otherwise plugin builds validate against a stale
    # contract (unknown-but-valid slots/RPCs get rejected at publish time).
    def _walk(root_dir):
        for p in sorted(root_dir.rglob("*")):
            if p.is_file():
                yield p.relative_to(root_dir)
    for rel in list(_walk(src)) + list(_walk(dst)):
        a, b = src / rel, dst / rel
        if not (a.exists() and b.exists() and a.read_bytes() == b.read_bytes()):
            print(f"  [!!] ERROR: sdk_dist/{rel.as_posix()} does not match sdk/dist after copy")
            sys.exit(1)
    print(f"  [OK] SDK embedded in {dst}")


def build_cli():
    """Compile the encre-plugin CLI into a standalone executable for THIS OS.

    ``--onefile`` packs the interpreter plus the (stdlib-only) ea_plugin_cli
    package into a single download-and-run binary: ``encre-plugin.exe`` on
    Windows, extension-free on macOS/Linux — platform and architecture come
    from whatever machine runs the build (PyInstaller does not cross-compile).
    The exe still shells out to a host Python for build/verify/twine work, so
    nothing has to be pip-installed for the CLI itself.

    Source of truth: the local ``cli/`` sub-repo checkout when present.
    ``cli/`` is an independent sub-repo (own .git, never committed here), so a
    fresh CI checkout has no local tree -- in that case the CLI source comes
    from the PyPI-released ``ea-plugin-cli`` package (pip-installed by
    :func:`install_deps`), and the thin ``pyi_entry.py`` launcher is
    regenerated into ``build/``: when ``ea_plugin_cli/__main__.py`` runs as
    ``__main__`` inside a frozen executable its relative imports break, so the
    entry must stay a top-level module that imports ``main()`` by package path.

    Output: ``build/cli/encre-plugin[.exe]``.
    """
    print("\n=== Building encre-plugin CLI (PyInstaller) ===")

    cli_tree = CLI_SRC.is_dir()
    if cli_tree:
        build_plugin_sdk()
        cli_pkg_dir = CLI_SRC / "ea_plugin_cli"
    else:
        try:
            import ea_plugin_cli as _cli
        except ImportError:
            print("  [!!] no ./cli tree and ea_plugin_cli is not installed -- "
                  "install_deps() should have pip-installed ea-plugin-cli")
            sys.exit(1)
        cli_pkg_dir = Path(_cli.__file__).resolve().parent
        print(f"  [i] no ./cli sub-repo checkout; using released "
              f"ea_plugin_cli from {cli_pkg_dir}")

    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("Installing PyInstaller...")
        run(f'"{sys.executable}" -m pip install pyinstaller')

    if CLI_DIST.exists():
        shutil.rmtree(CLI_DIST)
    CLI_DIST.mkdir(parents=True, exist_ok=True)

    # PyInstaller entry: the local cli/pyi_entry.py when the sub-repo is
    # checked out; otherwise regenerate the identical thin launcher under
    # build/ (never point PyInstaller at __main__.py directly).
    if cli_tree:
        entry_script = CLI_SRC / "pyi_entry.py"
    else:
        entry_script = ROOT / "build" / "pyi_entry.py"
        entry_script.parent.mkdir(parents=True, exist_ok=True)
        entry_script.write_text(
            "from ea_plugin_cli.__main__ import main\n"
            "\n"
            'if __name__ == "__main__":\n'
            "    main()\n",
            encoding="utf-8",
        )

    # Plugin UI SDK ships as data so `encre-plugin init/sdk` works in the
    # downloaded onefile executable without a network fetch.  The local tree
    # embeds it via build_plugin_sdk(); the released wheel carries its own
    # copy.  Neither present -> omit rather than fail PyInstaller.
    sdk_args = []
    if (cli_pkg_dir / "sdk_dist").is_dir():
        sdk_args = ["--add-data",
                    f"{cli_pkg_dir / 'sdk_dist'}{os.pathsep}ea_plugin_cli/sdk_dist"]

    cmd_parts = [
        f'"{sys.executable}"', "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--name", "encre-plugin",
        "--distpath", str(CLI_DIST),
        "--workpath", str(ROOT / "build" / "pyinstaller-work-cli"),
        "--specpath", str(ROOT / "build"),
        *(["--paths", str(CLI_SRC)] if cli_tree else []),
        # ea_cwh rides along so `encre-plugin catalog regen|check` works in
        # the downloaded exe too (registry-side index validation).  With no
        # local ea-cwh tree (fresh CI checkout) the PyPI package installed by
        # install_deps() satisfies the hidden import from site-packages.
        *(["--paths", str(ROOT / "ea-cwh")] if (ROOT / "ea-cwh").is_dir() else []),
        "--hidden-import", "ea_cwh",
        *sdk_args,
        str(entry_script),
    ]
    run(" ".join(cmd_parts))

    output_exe = CLI_DIST / CLI_EXE
    if not output_exe.exists():
        print(f"  [!!] ERROR: Expected output not found at {output_exe}")
        sys.exit(1)
    size_mb = output_exe.stat().st_size / (1024 * 1024)
    print(f"  [OK] CLI bundled: {output_exe} ({size_mb:.1f} MB, "
          f"{platform.system()}/{platform.machine()})")


def build_vendor() -> None:
    """Batch-build the official EA packages into a registry-ready staging dir.

    Compiles every ``ea-skill-*`` / ``ea-tool-*`` / ``ea-connector-*`` package
    under ``core/ea_tools`` into ``dist/vendor/catalog.d/<name>.json`` +
    ``dist/vendor/wheels/`` — the registry-ready artifacts for publishing to
    PyPI / the ea-cwh registry (a GENERATOR: it uploads nothing and opens no
    PR — reviewing/publishing is a separate, deliberate ``encre-plugin
    publish`` step).

    The per-package build itself stays owned by the ea-plugin-cli package
    (``_build_one``: tier gate, plugin frontend compile, ``python -m build``,
    sha256 digests) — no logic is duplicated here.  What this function adds
    is PARALLELISM: 250+ sequential pip builds are the single biggest
    wall-clock sink of the pipeline, so packages compile on a thread pool
    sized to the machine.  Every worker shells out to its own subprocesses
    and touches only that package's own dist/ plus per-name staging files,
    so concurrent builds cannot clash.  The only shared resource — pip
    installing the build backend into the host interpreter — is warmed up
    once on the main thread before the pool starts.

    Unlike the CLI's serial ``vendor`` command, failures never stop the
    batch: all packages are attempted and every failure is reported at the
    end (the build exits non-zero if any package failed).

    Optional flags pass through: ``--filter <substr>`` (repeatable) to build
    a subset.
    """
    print("\n=== Building official plugin catalogue (parallel vendor) ===")

    # Resolve the CLI package: pip-installed (CI installs the released
    # ea-plugin-cli), or the local ./cli sub-repo checkout on dev machines
    # (not necessarily pip-installed -- put it on the import path).
    try:
        import ea_plugin_cli  # noqa: F401
    except ImportError:
        if not CLI_SRC.is_dir():
            print("  [!!] ea_plugin_cli is not importable -- install_deps() "
                  "should have pip-installed ea-plugin-cli")
            sys.exit(1)
        sys.path.insert(0, str(CLI_SRC))
    import ea_plugin_cli.__main__ as _cli_mod

    try:
        from ea_plugin_cli.rules import RESERVED_PREFIXES, VENDOR_TIERS
    except ImportError:
        print("  [!!] ea_plugin_cli.rules is missing -- the installed "
              "ea-plugin-cli release is too old")
        sys.exit(1)

    if not PLUGINS_SRC.is_dir():
        print(f"  [!!] no bundled plugin packages at {PLUGINS_SRC}")
        sys.exit(1)
    filters = _pass_through("filter")
    dirs = [
        d
        for d in sorted(PLUGINS_SRC.iterdir())
        if d.is_dir()
        and (d / "pyproject.toml").is_file()
        and d.name.startswith(RESERVED_PREFIXES)
        and (not filters or any(f in d.name for f in filters))
    ]
    if not dirs:
        print(f"  [!!] no {RESERVED_PREFIXES} packages under {PLUGINS_SRC}")
        sys.exit(1)

    staging = ROOT / "dist" / "vendor"
    catalog_dir = staging / "catalog.d"
    wheels_dir = staging / "wheels"
    catalog_dir.mkdir(parents=True, exist_ok=True)
    wheels_dir.mkdir(parents=True, exist_ok=True)

    # Warm the shared build backend ONCE: every worker would otherwise race
    # `pip install build wheel setuptools` into the same site-packages.
    _cli_mod._ensure_pytools(_cli_mod._host_python(), "build", "wheel", "setuptools")

    def _compile(pkg: Path) -> tuple[str, str | None]:
        """Build one package and stage its catalog entry; returns (name, error)."""
        try:
            entry = _cli_mod._build_one(pkg, allowed_tiers=VENDOR_TIERS, no_isolation=True)
        except SystemExit as exc:
            return pkg.name, f"build failed (exit {exc.code})"
        (catalog_dir / f"{entry['name']}.json").write_text(
            json.dumps(entry, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        for fname in entry["artifacts"]:
            src_file = pkg / "dist" / fname
            if src_file.is_file():
                shutil.copy2(src_file, wheels_dir / fname)
        return pkg.name, None

    jobs = min(len(dirs), max(2, os.cpu_count() or 4), 8)
    total = len(dirs)
    print(f"  [i] compiling {total} package(s) on {jobs} workers")
    failed: list[str] = []
    done = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        for name, err in pool.map(_compile, dirs):
            done += 1
            if err:
                failed.append(name)
                print(f"  [{done}/{total}] [!!] {name}: {err}")
            else:
                print(f"  [{done}/{total}] [OK] {name}")

    if failed:
        print(f"  [!!] vendor build failed for {len(failed)}/{total} package(s): "
              + ", ".join(failed))
        sys.exit(1)
    print(f"  [OK] {total} package(s) staged -> {staging}")


def _pass_through(name: str) -> list[str]:
    """Re-surface ``--name`` occurrences from the build.py argv to the CLI."""
    out, argv, take = [], sys.argv[1:], False
    for tok in argv:
        if take and not tok.startswith("-"):
            out += [f"--{name}", tok]
            take = False
        elif tok == f"--{name}":
            take = True
        elif tok.startswith(f"--{name}="):
            out += [f"--{name}", tok.split("=", 1)[1]]
    return out


def clean():
    """Remove all build artifacts produced by :func:`build`.

    Deletes the Rust ``target`` directory, the compiled native extension inside
    the Python package, desktop build outputs (``dist``, renderer assets,
    ``release``), the PyInstaller server bundle, and any installer artifacts
    at the repository root.
    """
    for d in [NATIVE/"target", ROOT/"build", ROOT/"dist"]:
        if d.exists():
            shutil.rmtree(d)
    for f in HARNESS_PKG.glob("_native.*"):
        f.unlink()
    for p in [DESKTOP/"dist", DESKTOP/"renderer"/"vs",
              DESKTOP/"renderer"/"bundle.js", DESKTOP/"renderer"/"xterm.css",
              DESKTOP/"release"]:
        if p.exists():
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
    for pattern in ("EA-*", "EA Setup*", "Encre*Setup*"):
        for f in ROOT.glob(pattern):
            f.unlink()


def _force_remove(path: Path) -> None:
    """Remove a file or directory tree, retrying Windows sharing violations.

    Antivirus scanners, the IDE indexer and the running desktop app briefly hold
    handles on freshly written files, so a delete can fail with ``WinError 32``;
    a short bounded retry clears that transient lock without hiding a real one.
    """
    for attempt in range(6):
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            return
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.4)


def _mirror_reset(dest: Path) -> None:
    """Empty a mirror checkout in place, keeping only its ``.git`` directory.

    Every run starts from a clean tree, so files deleted upstream disappear from
    the mirror instead of lingering as stale copies.
    """
    dest.mkdir(parents=True, exist_ok=True)
    for child in dest.iterdir():
        if child.name == ".git":
            continue
        _force_remove(child)


def _mirror_commit(dest: Path, name: str, push: bool) -> None:
    """Commit the regenerated mirror checkout, pushing when it has a remote.

    A checkout without ``.git`` is initialized on ``main`` so a bare directory
    works; CI clones the target repository first, which keeps the history linear
    so the push fast-forwards instead of being rejected.
    """
    if not (dest / ".git").is_dir():
        subprocess.run(["git", "init", "-b", "main"], cwd=str(dest), check=True,
                       stdout=subprocess.DEVNULL)
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                          capture_output=True, text=True)
    sha = head.stdout.strip() or "worktree"
    subprocess.run(["git", "add", "-A"], cwd=str(dest), check=True)
    staged = subprocess.run(["git", "status", "--porcelain"], cwd=str(dest),
                            capture_output=True, text=True)
    if not staged.stdout.strip():
        print("     [i] mirror already up to date")
    else:
        subprocess.run(
            ["git", "-c", "user.name=Dunimd Team",
             "-c", "user.email=dunimd@outlook.com",
             "commit", "-m", f"sync: {name} from {sha}"],
            cwd=str(dest), check=True,
        )
    remotes = subprocess.run(["git", "remote"], cwd=str(dest),
                             capture_output=True, text=True).stdout.split()
    # Origin first, then any additional publication target (GitHub + Gitee).
    remotes.sort(key=lambda name_: (name_ != "origin", name_))
    if not push or not remotes:
        print("     [i] no remote configured -- checkout refreshed, nothing pushed")
        return
    for remote in remotes:
        print(f"     [push] {remote}")
        # Gitee stalls on HTTP/2 for large first pushes; HTTP/1.1 with a wide
        # post buffer keeps the 80 MB plugin mirror moving instead of hanging.
        subprocess.run(
            ["git", "-c", "http.version=HTTP/1.1",
             "-c", "http.postBuffer=524288000",
             "push", remote, "main"],
            cwd=str(dest), check=True,
        )


def mirror_repos(push: bool = True) -> None:
    """Regenerate the split-repository mirrors from the main source trees.

    ``harness/`` + ``native/`` and ``core/ea_tools/`` are published as two
    standalone repositories while their sources stay tracked here.  Each run
    wipes the checkout under :data:`MIRROR_ROOT` (keeping ``.git``), re-copies
    the source trees, drops in the mirror-only files from :data:`MIRROR_SEED`,
    then commits and pushes.

    Args:
        push: Push the resulting commit to every configured remote (GitHub and
            Gitee, both set up by CI).  A local checkout usually has none, so
            the refresh stays local; CI adds the remotes so this same code
            publishes.
    """
    print("\n=== Regenerating split-repository mirrors ===")
    for name, layout in MIRROR_LAYOUT.items():
        dest = MIRROR_ROOT / name
        if dest.resolve() == ROOT.resolve():
            print(f"  [!!] refusing to mirror into the repository root: {dest}")
            sys.exit(1)
        print(f"  -> {name} ({dest})")
        _mirror_reset(dest)
        for src, sub in layout:
            if not src.is_dir():
                print(f"  [!!] missing source tree: {src}")
                sys.exit(1)
            shutil.copytree(src, dest / sub if sub else dest,
                            ignore=MIRROR_EXCLUDE, dirs_exist_ok=True)
        seed = MIRROR_SEED / name
        if seed.is_dir():
            shutil.copytree(seed, dest, dirs_exist_ok=True)
        shutil.copy2(ROOT / "LICENSE", dest / "LICENSE")
        _mirror_commit(dest, name, push)
    print("  [OK] mirrors refreshed")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Encre build orchestrator")
    parser.add_argument("command", nargs="?", default="build",
                        choices=["build", "plugins", "sign", "cli", "vendor", "clean",
                                 "version-check", "mirror"],
                        help="Command to run (default: build). 'plugins' only deploys "
                             "bundled plugin packages to ~/.dunimd/encre/plugins; "
                             "'sign' only signs the bundled packages and refreshes the "
                             "runtime trust root; "
                             "'cli' only builds the standalone encre-plugin executable; "
                             "'vendor' only batch-builds the official packages into "
                             "dist/vendor/ for registry publishing; "
                             "'mirror' only regenerates the split-repository mirrors "
                             "from the source trees and pushes them; "
                             "'version-check' verifies every internal version matches "
                             "version.json without building.")
    parser.add_argument("--locales", "-L",
                        default="all",
                        help='Locale filter for frontend build. Comma-separated alias list '
                             '(e.g. "cn", "cn,ja", "all"). "en" is always included. Default: all.')
    parser.add_argument("--filter", action="append", default=[],
                        help="vendor only: package-name substring (repeatable)")
    parser.add_argument("--publish-vendor", action="store_true",
                        help="with the full build: after compiling, upload the official "
                             "wheels to PyPI and stage catalog.d into the registry checkout "
                             "(network + irreversible; off by default)")
    parser.add_argument("--no-push", action="store_true",
                        help="mirror only: refresh the mirror checkouts without pushing")
    args = parser.parse_args()

    # Mirroring is pure file + git work: it must run on any interpreter and must
    # not pull in the toolchain checks below (CI runs it with the stock runner
    # Python, long before 3.14 or Rust exists).
    if args.command == "mirror":
        mirror_repos(push=not args.no_push)
        sys.exit(0)

    # Fail fast (or switch interpreter) before any step spends minutes on
    # dependencies: an interpreter below the repo's requires-python floor breaks
    # pip's resolver and would later be the very runtime PyInstaller bundles.
    ensure_build_python()
    check_prerequisites(args.command)

    if args.command == "clean":
        clean()
    elif args.command == "plugins":
        deploy_plugins()
    elif args.command == "sign":
        sign_plugins()
    elif args.command == "cli":
        build_cli()
    elif args.command == "vendor":
        build_vendor()
    elif args.command == "version-check":
        if not check_versions():
            sys.exit(1)
    else:
        locale_list = _resolve_locales(args.locales)
        print(f"Locale build target: {locale_list}")
        build(locale_list, publish_vendor=args.publish_vendor)

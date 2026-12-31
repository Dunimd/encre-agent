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

# ruff: noqa: E402

"""
Workspace initialization for Evolution Skill.
Scans workspace files, classifies status, generates file-registry.json.
Read-only: does NOT modify any workspace files.
"""

import os
import sys
import json
import hashlib
from pathlib import Path
from datetime import datetime, timezone

# Force UTF-8 on std streams so Chinese content survives.
for stream in [sys.stdout, sys.stderr, sys.stdin]:
    if stream and hasattr(stream, "reconfigure") and stream.encoding != "utf-8":
        stream.reconfigure(encoding="utf-8")

# Resolve workspace and registry locations.
from _workspace import resolve_workspace_root

WORKSPACE = Path(resolve_workspace_root())
EVOLUTION_DIR = WORKSPACE / "evolution-data"
REGISTRY_PATH = EVOLUTION_DIR / "file-registry.json"
SKILL_VERSION = "0.1.0"

# Directories excluded from the scan.
EXCLUDE_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    "evolution-data",
}

# Known root files and their layer/governance/write-tier metadata.
KNOWN_FILES = {
    "SOUL.md": {
        "layer": "identity",
        "governs": ["tone", "values", "style", "boundaries"],
        "write_tier": "high",
        "baseline_lines": 37,
    },
    "IDENTITY.md": {
        "layer": "identity",
        "governs": ["name", "persona", "appearance"],
        "write_tier": "high",
        "baseline_lines": 24,
    },
    "USER.md": {
        "layer": "context",
        "governs": ["user-prefs", "timezone", "conventions"],
        "write_tier": "medium",
        "baseline_lines": 20,
    },
    "MEMORY.md": {
        "layer": "context",
        "governs": ["long-term-memory"],
        "write_tier": "medium",
        "baseline_lines": 10,
    },
    "AGENTS.md": {
        "layer": "protocol",
        "governs": ["rules", "permissions", "workflows"],
        "write_tier": "high",
        "baseline_lines": 210,
    },
    "TOOLS.md": {
        "layer": "protocol",
        "governs": ["device-config", "search-prefs", "local-env"],
        "write_tier": "low",
        "baseline_lines": 41,
    },
    "HEARTBEAT.md": {
        "layer": "protocol",
        "governs": ["periodic-checks"],
        "write_tier": "low",
        "baseline_lines": 10,
    },
    "BOOTSTRAP.md": {
        "layer": "protocol",
        "governs": ["first-run-setup"],
        "write_tier": "low",
        "baseline_lines": 30,
    },
}

# Prefix patterns for directories whose files share a layer/status.
KNOWN_PATTERNS = {
    "memory/": {
        "layer": "context",
        "governs": ["daily-logs", "short-term-memory"],
        "write_tier": "low",
    },
    "skills/byted-ark-evolve/": {
        "status_override": "skill-owned",
        "layer": "capability",
        "governs": ["evolution-logic"],
        "write_tier": "medium",
    },
    "skills/": {
        "layer": "capability",
        "governs": ["skill-logic"],
        "write_tier": "medium",
    },
}

# Strings that mark a file as still containing default template content.
PLACEHOLDERS = [
    "_(待定)_",
    "_(optional)_",
    "_(未设置)_",
    "Fill this in",
    "Add whatever helps",
    "_(What do they care about?",
    "Make it yours",
    "This is a starting point",
]


def sha256_file(path: Path) -> str:
    """Hash the file contents in chunks and return a truncated digest tag.

    Only the first 16 hex characters are kept, which is enough for change
    detection without storing the full digest.

    Args:
        path: Path of the file to hash.

    Returns:
        str: "sha256:" followed by the first 16 hex characters of the digest.
    """
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return f"sha256:{h.hexdigest()[:16]}"


def count_lines(path: Path) -> int:
    """Count the lines of a text file, tolerating unreadable files.

    Args:
        path: Path of the file to count.

    Returns:
        int: Line count, or 0 when the file cannot be read.
    """
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return sum(1 for _ in f)
    except Exception:
        return 0


def has_placeholders(path: Path) -> bool:
    """Detect whether a file still contains default template placeholders.

    Args:
        path: Path of the file to inspect.

    Returns:
        bool: True when any known placeholder string occurs in the content.
    """
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
        return any(p in content for p in PLACEHOLDERS)
    except Exception:
        return False


def get_runtime_version() -> str:
    """Read the running Encre Agent harness version.

    Args:
        None.

    Returns:
        str: ``encre.__version__`` when the harness package is importable,
        otherwise "unknown" (the scripts also run standalone from a checkout).
    """
    try:
        from importlib import metadata

        return metadata.version("encre-harness")
    except Exception:
        return os.environ.get("ENCRE_VERSION") or "unknown"


def classify_file(rel_path: str, full_path: Path) -> dict:
    """Classify a single file into a status/layer/write-tier record.

    Resolution order: pattern overrides with an explicit status, known root
    files (placeholder/line-count based), pattern-based paths, then unknown
    files flagged for review.

    Args:
        rel_path: Workspace-relative path with forward slashes.
        full_path: Absolute Path to the file.

    Returns:
        dict: Status, layer, governs, write_tier, line count, and hash.
    """
    filename = os.path.basename(rel_path)
    lines = count_lines(full_path)
    file_hash = sha256_file(full_path)

    # 1. Pattern overrides: a matching prefix may carry an explicit status.
    for pattern, meta in KNOWN_PATTERNS.items():
        if rel_path.startswith(pattern):
            if "status_override" in meta:
                return {
                    "status": meta["status_override"],
                    "layer": meta["layer"],
                    "governs": meta["governs"],
                    "write_tier": meta["write_tier"],
                    "lines": lines,
                    "hash": file_hash,
                }
            # Pattern matched without a status override; remember it and keep checking.
            known_meta = meta
            break
    else:
        known_meta = None

    # 2. Known root files: decide evolvable vs user-owned from placeholders/lines.
    if filename in KNOWN_FILES:
        meta = KNOWN_FILES[filename]
        baseline = meta["baseline_lines"]

        # Placeholder content or below-baseline size means the agent may evolve it.
        if has_placeholders(full_path):
            status = "evolvable"
        elif lines < baseline * 1.2:
            status = "evolvable"
        else:
            status = "user-owned"

        return {
            "status": status,
            "layer": meta["layer"],
            "governs": meta["governs"],
            "write_tier": meta["write_tier"],
            "lines": lines,
            "hash": file_hash,
        }

    # 3. Pattern paths with user-authored content are treated as user-owned.
    if known_meta:
        return {
            "status": "user-owned",  # pattern files with user content.
            "layer": known_meta["layer"],
            "governs": known_meta["governs"],
            "write_tier": known_meta["write_tier"],
            "lines": lines,
            "hash": file_hash,
        }

    # 4. Anything else is unclassified and needs human review.
    return {
        "status": "needs_review",
        "layer": None,
        "governs": None,
        "write_tier": "unknown",
        "lines": lines,
        "hash": file_hash,
    }


def scan_workspace() -> dict:
    """Scan all workspace files and classify each one.

    Returns:
        dict[str, dict]: Mapping of workspace-relative path to its
        classification record.
    """
    files = {}

    for root, dirs, filenames in os.walk(WORKSPACE):
        # Prune excluded directories in place so os.walk skips them.
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]

        for fname in filenames:
            full_path = Path(root) / fname
            rel_path = str(full_path.relative_to(WORKSPACE)).replace("\\", "/")
            files[rel_path] = classify_file(rel_path, full_path)

    return files


def load_existing_registry() -> dict | None:
    """Load an existing file-registry.json if present.

    Returns:
        dict | None: Parsed registry, or None when missing or corrupt.
    """
    if REGISTRY_PATH.exists():
        try:
            with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None
    return None


def merge_with_existing(new_files: dict, existing: dict | None) -> dict:
    """Merge a fresh scan with a previous registry without downgrading status.

    Files an earlier registry marked user-owned stay user-owned even when this
    scan labels them evolvable, and layer/governs/write_tier from the saved
    record are carried over for files whose layer is otherwise unknown.

    Args:
        new_files: Classification records from the current scan.
        existing: Saved registry from an earlier run, or None.

    Returns:
        dict[str, dict]: Merged classification records.
    """
    if not existing or "files" not in existing:
        return new_files

    for path, info in new_files.items():
        old = existing["files"].get(path)
        if old and old.get("status") == "user-owned" and info["status"] == "evolvable":
            # A file the user owns stays user-owned across re-inits.
            info["status"] = "user-owned"
        if old and old.get("layer") and info.get("layer") is None:
            # Carry over the previous layer/governs/write_tier when the new scan lacks them.
            info["layer"] = old["layer"]
            info["governs"] = old.get("governs")
            info["write_tier"] = old.get("write_tier", "unknown")
            if info["status"] == "needs_review":
                info["status"] = old.get("status", "needs_review")

    return new_files


def build_registry(files: dict) -> dict:
    """Assemble the registry document from classified files and metadata.

    Args:
        files: Mapping of workspace-relative path to classification record.

    Returns:
        dict: Registry document with timestamps, version identifiers, the
        file records, and the write policy applied per status.
    """
    return {
        "initialized_at": datetime.now(timezone.utc).isoformat(),
        "agent_version": get_runtime_version(),
        "skill_version": SKILL_VERSION,
        "files": files,
        "write_policy": {
            "evolvable": "section-edit",
            "user-owned": "append-only",
            "skill-owned": "skill-managed",
            "needs_review": "blocked-until-classified",
        },
    }


def print_summary(files: dict):
    """Print a human-readable summary of the classification results.

    Args:
        files: Mapping of workspace-relative path to classification record.
    """
    status_counts = {}
    for info in files.values():
        s = info["status"]
        status_counts[s] = status_counts.get(s, 0) + 1

    total = len(files)
    print("\nEvolution init complete:")
    print(f"  Files scanned: {total}")
    for status in ["evolvable", "user-owned", "skill-owned", "needs_review"]:
        count = status_counts.get(status, 0)
        if count:
            names = [p for p, i in files.items() if i["status"] == status]
            preview = ", ".join(names[:5])
            if len(names) > 5:
                preview += f" (+{len(names) - 5} more)"
            print(f"  {status}: {count} ({preview})")

    if REGISTRY_PATH.exists():
        print(f"  Registry: updated ({REGISTRY_PATH})")
    else:
        print(f"  Registry: created ({REGISTRY_PATH})")

    # Welcome message + command reference.
    print("""
========================================
  欢迎使用进化系统
========================================

这个系统让 Agent 能从你的反馈中学习：
  - 你日常的纠正、建议会被自动记录  - 攒够一定数量后，系统会分析并提出改进方案  - 所有改动必须经你确认才会执行
可用命令：  /evolve           手动触发一次进化分析  /evolve scan      扫描历史对话提取反馈
  /evolve dashboard 生成进化 Dashboard
  /evolve help      查看完整引导
""")


def main():
    """Initialise the file registry for the evolution system.

    Scans the workspace, merges the results with any previous registry so
    user-owned statuses survive re-initialisation, persists the registry
    JSON, prints a summary, and reports whether the evolution database still
    needs to be created.
    """
    if not WORKSPACE.exists():
        print(f"Error: workspace not found at {WORKSPACE}", file=sys.stderr)
        sys.exit(1)

    # Make sure the data directory exists before writing the registry.
    EVOLUTION_DIR.mkdir(parents=True, exist_ok=True)

    # Load any previous registry so statuses can be preserved.
    existing = load_existing_registry()

    # Scan the workspace and merge with the previous registry.
    files = scan_workspace()
    files = merge_with_existing(files, existing)

    # Build the registry document and persist it to file-registry.json.
    registry = build_registry(files)
    with open(REGISTRY_PATH, "w", encoding="utf-8") as f:
        json.dump(registry, f, ensure_ascii=False, indent=2)

    # Print the human-readable summary of the scan.
    print_summary(files)

    # Emit the full registry as JSON when --json is passed.
    if "--json" in sys.argv:
        print(json.dumps(registry, ensure_ascii=False, indent=2))

    # Report whether the evolution DB still needs to be initialized.
    db_path = EVOLUTION_DIR / "evolution.db"
    if not db_path.exists():
        print(
            "\n  DB not found. Run: python skills/byted-ark-evolve/scripts/db-init.py"
        )
    else:
        print(f"  DB: exists ({db_path})")


if __name__ == "__main__":
    main()
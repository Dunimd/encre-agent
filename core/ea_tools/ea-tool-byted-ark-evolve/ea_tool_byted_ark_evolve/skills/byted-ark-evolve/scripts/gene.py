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

"""Inspect the bundled static gene library.

Genes ship as a read-only file at ``references/gene-library.json`` and travel
with the skill release. This module only exposes that file through the
``--list`` / ``--show`` / ``--summary`` CLI modes; it performs no gene matching
and no network access of its own.
"""


import argparse
import json
import sys
from pathlib import Path

# Absolute location of the shipped library, resolved once at import time.
LIBRARY_PATH = (
    Path(__file__).resolve().parent.parent / "references" / "gene-library.json"
)

# Keep the standard streams on UTF-8 so Chinese gene text prints correctly.
for stream in [sys.stdout, sys.stderr, sys.stdin]:
    if stream and hasattr(stream, "reconfigure") and stream.encoding != "utf-8":
        stream.reconfigure(encoding="utf-8")


def load_library():
    """Load every gene definition from the bundled JSON library.

    Returns:
        The list of gene dicts held by the library file.

    Raises:
        SystemExit: When the library file is missing.
    """
    if not LIBRARY_PATH.exists():
        raise SystemExit(f"gene library not found: {LIBRARY_PATH}")
    return json.loads(LIBRARY_PATH.read_text(encoding="utf-8"))


def _gene_summary(g: dict) -> dict:
    """Reduce one gene dict to the compact fields used by ``--list``.

    Args:
        g: A gene entry from the library.

    Returns:
        Dict with id, summary, pattern_key, rule_text truncated to 200
        characters, and created_at.
    """
    return {
        "id": g.get("id") or g.get("gene_id"),
        "summary": g.get("summary") or g.get("name") or g.get("gene_name"),
        "pattern_key": g.get("pattern_key"),
        "rule_text": (g.get("rule_text") or "")[:200],
        "created_at": g.get("created_at"),
    }


def list_genes():
    """Return one compact summary entry per gene in the library.

    Returns:
        List of summary dicts in library order.
    """
    return [_gene_summary(g) for g in load_library()]


def show_gene(gene_id: str):
    """Return the full entry of the gene with the given id.

    Args:
        gene_id: Identifier to look up; compared as a string so numeric ids
            match too.

    Returns:
        The matching gene dict.

    Raises:
        SystemExit: When no gene carries that id.
    """
    for g in load_library():
        if str(g.get("id") or g.get("gene_id")) == str(gene_id):
            return g
    raise SystemExit(f"gene not found in library: {gene_id}")


def summary():
    """Compute library-level statistics for the ``--summary`` mode.

    Returns:
        Dict with the backend name, library path, gene count and the ten most
        frequent pattern keys with their counts.
    """
    data = load_library()
    pattern_keys = {}
    for g in data:
        key = str(g.get("pattern_key") or "")
        if key:
            pattern_keys[key] = pattern_keys.get(key, 0) + 1
    return {
        "backend": "static-library",
        "library_path": str(LIBRARY_PATH),
        "gene_count": len(data),
        "top_pattern_keys": sorted(
            pattern_keys.items(), key=lambda x: x[1], reverse=True
        )[:10],
    }


def main():
    """CLI entry point dispatching between the three inspection modes.

    Prints the JSON result of the requested mode, or the help text when no
    mode flag is supplied.
    """
    parser = argparse.ArgumentParser(description="Inspect bundled gene templates")
    parser.add_argument(
        "--list", action="store_true", help="List all genes (summary form)"
    )
    parser.add_argument(
        "--show", metavar="GENE_ID", help="Show full content of one gene by id"
    )
    parser.add_argument(
        "--summary", action="store_true", help="Show gene library statistics"
    )
    args = parser.parse_args()

    if args.list:
        print(json.dumps(list_genes(), ensure_ascii=False, indent=2))
        return
    if args.show:
        print(json.dumps(show_gene(args.show), ensure_ascii=False, indent=2))
        return
    if args.summary:
        print(json.dumps(summary(), ensure_ascii=False, indent=2))
        return
    parser.print_help()


if __name__ == "__main__":
    main()
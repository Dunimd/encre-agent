#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre.
# The Encre project belongs to the Dunimd Team.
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

from __future__ import annotations

"""The memory directory: entrypoint + store-backed memory files.

Encre's memory (``memdir``) is a directory of markdown files with a clear
split:

* ``MEMORY.md`` — the entrypoint the agent reads every turn. Written and
  read as plain text through :mod:`encre.memdir.entrypoint`.
* other ``*.md`` files — the searchable layer store. These go through the
  storage port (``encre.kernel.services.get_store``), because memory files
  are encrypted at rest when the product registers its file store. Writes
  that bypass the store are invisible to the memory system.

This example runs fully offline (the default store is in-process memory).

Run:
    python examples/memory_read_write.py
"""

import tempfile

from encre.kernel.services import get_store
from encre.memdir.entrypoint import load_entrypoint_raw, write_entrypoint
from encre.memdir.system import EncreMemorySystem


def main() -> None:
    with tempfile.TemporaryDirectory() as memory_dir:
        # 1. Entrypoint: what the agent sees every turn (plain text).
        write_entrypoint(memory_dir, "# Project Notes\n\n- Uses Python 3.11+\n")

        # 2. A searchable memory file, written through the storage port.
        #    Front matter carries the metadata the memory system uses.
        get_store().write(
            f"{memory_dir}/deploy.md",
            (
                "---\n"
                "description: Deployment target\n"
                "type: fact\n"
                "tags: [infra]\n"
                "---\n\n"
                "Production deploys go to a single Rust-accelerated worker.\n"
            ).encode("utf-8"),
        )

        # 3. Read everything back through the file-I/O facade.
        system = EncreMemorySystem(auto_memory_path=memory_dir)
        for header in system.scan():
            print("memory file:", header.filename, "|", header.description)

        print("--- entrypoint ---")
        print(load_entrypoint_raw(memory_dir)["content"])


if __name__ == "__main__":
    main()

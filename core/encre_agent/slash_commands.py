#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

__doc__ = """Product-layer slash-command definitions.

The harness owns the command model, registry, parsing and agent-execution
semantics.  The product layer owns commands that operate on sessions, model
configuration and host status; their definitions live here and are injected
into the harness registry once at import.  Every endpoint (desktop WS, gateway
adapters, CLI) consumes the same registry, so no layer redeclares metadata.
"""


from encre import EncreCommandRegistry, SlashCommandDef
from encre.slash_commands import (
    CommandSource,
    all_builtin_commands,
    get_slash_command_defs,
    register_builtin_commands,
)


def _product(name: str, title: str, description: str, icon: str, **kwargs) -> SlashCommandDef:
    return SlashCommandDef(
        name,
        title,
        description,
        icon=icon,
        source=CommandSource.BUNDLED,
        layer="product",
        **kwargs,
    )


PRODUCT_SLASH_COMMANDS: tuple[SlashCommandDef, ...] = (
    _product("new", "New Session", "Start a fresh conversation", "plus-circle"),
    _product(
        "sessions",
        "Sessions",
        "List this conversation's sessions with their ids",
        "rows-3",
    ),
    _product(
        "resume",
        "Resume Session",
        "Switch this conversation to one of its own sessions",
        "history",
        argument_hint="<id>",
    ),
    _product(
        "clear",
        "Clear Session",
        "Clear the current conversation",
        "eraser",
    ),
    _product(
        "model",
        "Model",
        "Show or set the model for this conversation",
        "cpu",
        argument_hint="[<model-id>]",
    ),
    _product(
        "status",
        "Status",
        "Show session id, mode, model, context and workspace",
        "activity",
    ),
    _product("help", "Help", "Show available commands", "circle-help"),
)

# Importing this module installs the product definitions into the shared
# harness built-in set.  Every EncreCommandRegistry created afterwards seeds
# both core and product commands from the same tuple.
register_builtin_commands(PRODUCT_SLASH_COMMANDS)


def ensure_product_commands(registry: EncreCommandRegistry) -> None:
    """Seed product built-ins into an already-created registry.

    Registries are normally seeded from ``all_builtin_commands()`` at
    construction, but a session created before this module was imported would
    miss the product layer.  Registering is idempotent and only fills gaps.
    """
    for command in all_builtin_commands():
        if registry.lookup(command.name) is None:
            registry.register(command)


def unified_command_defs(registry: EncreCommandRegistry | None = None) -> list[dict]:
    """Serialise the single slash-command catalogue for every endpoint."""
    if registry is not None:
        ensure_product_commands(registry)
    return get_slash_command_defs(registry)
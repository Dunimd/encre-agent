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

"""
Raft external-agent package for Encre's IM gateway layer.

This package is the surface of the ``ea-connector-raft`` connector plugin.
Its single adapter module, :mod:`ea_connector_raft.adapter`, implements
:class:`encre.pluginapi.gateway.BasePlatformAdapter` on top of Raft's
external-agent wake-channel bridge (https://docs.raft.build/). The adapter
hosts a loopback ``GET /health`` and ``POST /wake`` endpoint, spawns and
supervises ``raft agent bridge --wake-adapter wake-channel``, and turns each
content-free wake hint into a background agent turn. The agent pulls messages
with ``raft message check`` and replies with ``raft message send``; outbound
``send`` is a no-op because the bridge/CLI owns Raft delivery.

Registration is declarative: ``ea_connector_raft.plugin`` bridges a
``GatewayAdapterSpec`` into the platform registry at plugin activation, which
makes the ``raft`` platform discoverable to
``encre_agent.gateway.run.GatewayRunner`` and ``encre gateway status``.

Public API (re-exported for the platform registry):
    - :class:`RaftAdapter` -- the adapter class registered for platform
      ``raft``.
    - :func:`check_raft_requirements` -- dependency probe (``raft`` CLI on
      ``PATH``; ``aiohttp`` is a regular package dependency).
    - ``_build_adapter`` -- registry factory constructing :class:`RaftAdapter`.
"""

from .adapter import (
    RaftAdapter,
    _build_adapter,
    check_raft_requirements,
)

__all__ = [
    "RaftAdapter",
    "_build_adapter",
    "check_raft_requirements",
]

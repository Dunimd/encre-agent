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

__doc__ = """Shared CLI configuration loading for product transports.

Both the JSONL headless transport and the ACP stdio adapter accept the same
runtime overrides (``--config``, ``--model``, ``--backend-type`` ...) and must
resolve them through one implementation so their precedence never drifts.
"""

import argparse

from encre.config import EncreConfig
from encre.logging_config import get_logger

logger = get_logger(__name__)

__all__ = ["PERMISSION_MODES", "add_runtime_arguments", "load_runtime_config"]

PERMISSION_MODES = [
    "default",
    "accept_edits",
    "bypass",
    "dont_ask",
    "goal",
    "spec",
    "auto",
    "blacklist",
    "custom",
]


def add_runtime_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the shared runtime-override flags to *parser*."""
    parser.add_argument(
        "--config", default=None,
        help="Config file to load (default: the standard location).",
    )
    parser.add_argument("--model", default=None, help="Override the model name.")
    parser.add_argument(
        "--backend-type", default=None,
        help="Override the backend type (e.g. openai, anthropic).",
    )
    parser.add_argument("--api-key", default=None, help="Override the API key.")
    parser.add_argument("--base-url", default=None, help="Override the API base URL.")
    parser.add_argument("--workspace", default=None, help="Set the workspace root.")
    parser.add_argument(
        "--permission-mode", default=None, choices=PERMISSION_MODES,
        help="How tool permissions are gated.",
    )


def load_runtime_config(args: argparse.Namespace) -> EncreConfig:
    """Load the configuration for a transport run.

    A config load failure is degraded to defaults with a warning rather than
    aborting, because a missing config file should never block a caller that
    passed every setting on the command line.
    """
    try:
        config = EncreConfig.from_file(args.config)
    except Exception as exc:
        logger.warning("config load failed (%s); using defaults", exc)
        config = EncreConfig()
    for attr in (
        "model",
        "backend_type",
        "api_key",
        "base_url",
        "workspace",
        "permission_mode",
    ):
        value = getattr(args, attr, None)
        if value:
            setattr(config, attr, value)
    return config

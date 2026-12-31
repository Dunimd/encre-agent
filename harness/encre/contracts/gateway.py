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

__doc__ = """Connector contract shared by the harness and the product layer.

These types are the vocabulary a plugin uses to describe one IM connector:
:class:`Platform` is the canonical platform id, :class:`PlatformConfig` is the
per-platform configuration slice, and :class:`GatewayAdapterSpec` is what a
plugin returns from ``on_activate``.

They live in the harness so ``encre.pluginapi`` never has to import the product
gateway.  The product layer (``core/encre/gateway/``) keeps the loader
(:func:`load_gateway_config`), the registry and the runner; only the shared
vocabulary moved down here.
"""


import enum
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


class Platform(enum.Enum):
    """Every messaging platform the gateway can bridge.

    The member *value* is the canonical platform id: it is the key used for
    ``adapter_<value>_`` settings prefixes, the name adapters report via
    ``BasePlatformAdapter.name``, the platform id persisted in the session
    source, and the key used by the platform registry.  Changing a value is
    therefore a breaking change across config, session history, and pairing
    state, not just a rename.

    Note that not every value matches the vendor's marketing name: ``QQ`` is
    ``"qqbot"`` because that is the adapter directory and bot api id, while
    ``WEIXIN``, ``FEISHU`` and ``WECOM`` are distinct integrations.
    """

    TELEGRAM = "telegram"
    DISCORD = "discord"
    QQ = "qqbot"
    FEISHU = "feishu"
    DINGTALK = "dingtalk"
    WEIXIN = "weixin"
    WECOM = "wecom"
    SLACK = "slack"
    SIGNAL = "signal"
    MATRIX = "matrix"
    WHATSAPP = "whatsapp"
    EMAIL = "email"
    HOMEASSISTANT = "homeassistant"
    MSGRAPH = "msgraph"
    SMS = "sms"
    WEBHOOK = "webhook"
    BLUEBUBBLES = "bluebubbles"
    GOOGLE_CHAT = "google_chat"
    IRC = "irc"
    LINE = "line"
    MATTERMOST = "mattermost"
    NTFY = "ntfy"
    PHOTON = "photon"
    RAFT = "raft"
    SIMPLEX = "simplex"
    TEAMS = "teams"
    RELAY = "relay"


@dataclass
class PlatformConfig:
    """Configuration for one platform adapter.

    Deliberately narrow: two well-known scalars and an open dict.  Adapters
    differ enormously in what they need (bot tokens, app ids, webhook urls,
    allowed users, signal cli paths, phone numbers, device stores), so anything
    beyond :attr:`enabled` and :attr:`token` lives in :attr:`extra` and is read
    by the adapter itself.  Keeping the contract vendor-agnostic is what allows
    adding a platform without touching this module.

    Attributes:
        enabled: Whether the adapter should be started by the runner.
        token: Primary credential.  Some vendors repurpose this field for a
            non-token value; adapters know their own convention.
        extra: Platform-specific keys, everything left over after
            ``enabled`` and ``token`` are extracted.
        home_channel: Default delivery destination for cron and notification
            output.  Not populated by the loader; adapters that use it receive
            it from the runner or from their own seeding flow.
    """

    enabled: bool = False
    token: str = ""
    extra: dict[str, Any] = field(default_factory=dict)
    home_channel: HomeChannel | None = None


@dataclass
class HomeChannel:
    """Default delivery channel for cron and notification output on one platform.

    When an agent run produces output outside a live conversation (a cron job,
    a heartbeat, a background result), the gateway needs a place to send it.
    Resolution order in the delivery path is: explicit target, then this home
    channel, then nothing (dropped with a warning).

    Attributes:
        chat_id: Target chat/channel/group id in the form the adapter's
            ``send()`` expects.
        name: Human-friendly display name, for UI and log legibility only.
        thread_id: Thread or topic id within the chat; ``None`` for the top
            level.  Needed by platforms that namespace messages inside a chat.
    """

    chat_id: str = ""
    name: str = ""
    thread_id: str | None = None


@dataclass
class GatewayAdapterSpec:
    """Plugin-side description of one IM connector adapter.

    A plugin returns instances of this spec (or duck-typed equivalents, or a
    ready registry entry) from ``on_activate`` via
    ``context.gateway_adapters.register(spec)``.  The runner bridges each spec
    into the registry with ``source="plugin"``, so plugin connectors ride the
    same start/stop/validate/status path as built-in adapters.

    Attributes:
        name: Registry name for the platform (e.g. ``"qqbot"``).  Doubles as
            the ``adapter_<name>_`` settings prefix and the platform identity
            when no :class:`Platform` member exists.
        label: Human-readable display label for logs and the adapter panel.
        adapter_factory: Callable receiving a :class:`PlatformConfig` and
            returning the adapter instance.
        check_fn: Dependency probe called before instantiation; must not raise.
        platform: Optional :class:`Platform` member or explicit string; when
            omitted the bridge falls back to ``name``.
        validate_config: Optional config validator; ``None`` skips validation.
        required_env: Env var names shown by the setup UI.
        install_hint: Hint displayed when ``check_fn`` returns False.
        max_message_length: Per-message size cap used by delivery truncation.
        platform_hint: System-prompt hint injected for sessions on this
            platform.
        emoji: Display emoji for CLI/UI surfaces.
        plugin_name: Name of the contributing plugin, used for ownership
            display and teardown filtering.
        ui: Declarative connector-card definition rendered by the desktop
            client (JSON-safe).
    """

    name: str
    label: str
    adapter_factory: Callable[[PlatformConfig], Any]
    check_fn: Callable[[], bool]
    platform: Platform | str | None = None
    validate_config: Callable[[PlatformConfig], bool] | None = None
    required_env: list[str] = field(default_factory=list)
    install_hint: str = ""
    max_message_length: int = 0
    platform_hint: str = ""
    emoji: str = "🔌"
    plugin_name: str = ""
    ui: dict[str, Any] = field(default_factory=dict)


__all__ = [
    "GatewayAdapterSpec",
    "HomeChannel",
    "Platform",
    "PlatformConfig",
]

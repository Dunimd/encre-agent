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

__doc__ = """Shared connector primitives for ``ea-connector-*`` platform adapters.

This module hosts the cross-connector logic that used to be copy-pasted into
each platform adapter: text-batch enqueue/key generation, approval choice and
button-selection helpers, approval/slash-confirm resolution and interaction
rendering helpers, DM allowlist policy evaluation, YAML-to-env config bridging,
generic markdown block packing, and reconnect backoff helpers.

Connectors (``core/ea_tools/ea-connector-*``) import ``BasePlatformConnector``
and these helpers from here; platform-specific wire protocols, payload types,
guards and error handling stay in each adapter.
"""


import asyncio
import json
import math
import os
import re
from collections.abc import Callable, Iterable, Mapping, MutableMapping, Sequence
from typing import Any

from encre_agent.gateway.config import DEFAULT_STREAMING_CURSOR
from encre_agent.gateway.platforms.base import SendResult
from encre_agent.gateway.session import build_session_key
from encre_agent.host_tools import slash_confirm as _slash_confirm_mod
from encre_agent.host_tools.approval import (
    has_blocking_approval as _has_blocking_approval,
)
from encre.logging_config import get_logger
from encre_agent.host_tools.approval import (
    resolve_gateway_approval as _resolve_gateway_approval,
)

logger = get_logger(__name__)


def strip_stream_cursor(content: str) -> str:
    """Remove the gateway's trailing streaming cursor from preview content."""
    if content.endswith(DEFAULT_STREAMING_CURSOR):
        return content[: -len(DEFAULT_STREAMING_CURSOR)]
    return content


SMART_DENY_NOTICE = "Smart DENY: owner override applies to this one operation only."
EXEC_APPROVAL_CHOICES: tuple[str, ...] = ("once", "session", "always", "deny")

_APPROVAL_ACTION_ALIASES: dict[str, str] = {
    "approve_once": "once",
    "encre_approve_once": "once",
    "once": "once",
    "approve_session": "session",
    "encre_approve_session": "session",
    "session": "session",
    "approve_always": "always",
    "encre_approve_always": "always",
    "always": "always",
    "deny": "deny",
    "encre_deny": "deny",
}

_SLASH_CONFIRM_ACTION_ALIASES: dict[str, str] = {
    "encre_confirm_once": "once",
    "confirm_once": "once",
    "once": "once",
    "encre_confirm_always": "always",
    "confirm_always": "always",
    "always": "always",
    "encre_confirm_cancel": "cancel",
    "confirm_cancel": "cancel",
    "cancel": "cancel",
}


def approval_choices(allow_permanent: bool = True, smart_denied: bool = False) -> list[str]:
    """Return the ordered approval choices offered for a command prompt."""
    choices = ["once"]
    if not smart_denied:
        choices.append("session")
        if allow_permanent:
            choices.append("always")
    choices.append("deny")
    return choices


def truncate_text_preview(
    text: str,
    limit: int,
    suffix: str = "...",
    *,
    threshold: int | None = None,
) -> str:
    """Truncate *text* to ``limit`` characters with ``suffix`` when over cutoff."""
    cutoff = limit if threshold is None else threshold
    return text[:limit] + suffix if len(text) > cutoff else text


def fit_text_budget(
    text: str,
    budget: int,
    suffix: str = "...",
    *,
    reserve: int | None = None,
) -> str:
    """Fit *text* within ``budget`` reserving space for ``suffix`` on overflow."""
    res = len(suffix) if reserve is None else reserve
    return text[: max(0, budget - res)] + suffix if len(text) > budget else text


def markdown_code_block(text: str, lang: str = "") -> str:
    """Wrap *text* in a fenced markdown code block with an optional language."""
    return f"```{lang}\n{text}\n```"


def pack_markdown_blocks(
    blocks: Iterable[str],
    max_length: int,
    *,
    joiner: str = "\n\n",
    split_oversized: Callable[[str], Iterable[str]] | None = None,
) -> list[str]:
    """Greedily pack markdown blocks into chunks no larger than ``max_length``.

    Oversized single blocks are delegated to ``split_oversized`` when provided.
    """
    packed: list[str] = []
    current = ""
    for block in blocks:
        candidate = block if not current else f"{current}{joiner}{block}"
        if len(candidate) <= max_length:
            current = candidate
            continue
        if current:
            packed.append(current)
            current = ""
        if len(block) <= max_length:
            current = block
            continue
        if split_oversized is not None:
            packed.extend(split_oversized(block))
        else:
            packed.append(block[:max_length])
    if current:
        packed.append(current)
    return packed


def map_approval_action(token: str, default: str | None = None) -> str | None:
    """Normalize platform button/action identifiers to approval choice names."""
    return _APPROVAL_ACTION_ALIASES.get(str(token or ""), default)


def map_slash_confirm_action(token: str, default: str = "cancel") -> str:
    """Normalize slash-confirm action identifiers to ``once``/``always``/``cancel``."""
    return _SLASH_CONFIRM_ACTION_ALIASES.get(str(token or ""), default)


def coerce_allowlist(value: Any) -> list[str]:
    """Coerce a config allowlist value into a trimmed list of strings.

    Accepts ``None``, a comma-separated string, an iterable, or a single scalar
    so every connector stores allowlists in one canonical form.
    """
    if value is None:
        return []
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value).strip()] if str(value).strip() else []


def normalize_allow_entry(raw: str, *, prefixes: Sequence[str] = ()) -> str:
    """Strip whitespace and optional vendor/type prefixes from an allowlist entry."""
    value = str(raw).strip()
    for prefix in prefixes:
        value = re.sub(rf"^{re.escape(prefix)}", "", value, flags=re.IGNORECASE)
    return value.strip()


def allowlist_entry_matches(
    entries: Iterable[str],
    target: str,
    *,
    prefixes: Sequence[str] = (),
) -> bool:
    """Case-insensitive allowlist match with ``*`` wildcard and prefix stripping."""
    normalized_target = str(target).strip().lower()
    for entry in entries:
        normalized = normalize_allow_entry(entry, prefixes=prefixes).lower()
        if normalized == "*" or normalized == normalized_target:
            return True
    return False


def is_csv_entry_allowed(allowed_csv: str, principal: str) -> bool:
    """Return whether ``principal`` passes a comma-separated allowlist.

    An empty allowlist allows everyone (matching the open-default behavior);
    ``*`` in the list also matches any principal.
    """
    if not allowed_csv:
        return True
    allowed_ids = {uid.strip() for uid in str(allowed_csv).split(",") if uid.strip()}
    return principal in allowed_ids or "*" in allowed_ids


def build_section_context_blocks(
    message: Mapping[str, Any] | None,
    decision_text: str,
    fallback_text: str,
) -> list[dict[str, Any]]:
    """Build Slack ``section`` + ``context`` blocks for a resolved prompt."""
    original_text = ""
    if isinstance(message, Mapping):
        for block in message.get("blocks", []):
            if isinstance(block, Mapping) and block.get("type") == "section":
                text_obj = block.get("text") if isinstance(block.get("text"), Mapping) else {}
                original_text = text_obj.get("text", "")
                break
    return [
        {
            "type": "section",
            "text": {"type": "mrkdwn", "text": original_text or fallback_text},
        },
        {
            "type": "context",
            "elements": [{"type": "mrkdwn", "text": decision_text}],
        },
    ]


def resolve_exec_approval_choice(session_key: str, choice: str) -> Any:
    """Resolve a pending exec approval through the host approval service."""
    return _resolve_gateway_approval(session_key, choice)


def has_pending_exec_approval(session_key: str | None = None) -> bool:
    """Return whether a blocking exec approval is pending for ``session_key``."""
    return _has_blocking_approval(session_key)


async def resolve_slash_confirm_choice(
    session_key: str,
    confirm_id: str,
    choice: Any,
) -> str | None:
    """Resolve a slash-command confirmation through the host service."""
    return await _slash_confirm_mod.resolve(session_key, confirm_id, choice)


def set_env_value_if_absent(
    env_key: str,
    value: Any,
    *,
    lower: bool = False,
    environ: MutableMapping[str, str] | None = None,
    getenv: Callable[[str], Any] | None = None,
) -> None:
    """Seed ``environ[env_key] = str(value)`` when value is non-None and env unset."""
    target_env = os.environ if environ is None else environ
    get_env = os.getenv if getenv is None else getenv
    if value is not None and not get_env(env_key):
        target_env[env_key] = str(value).lower() if lower else str(value)


def apply_yaml_env_fields(
    cfg: Mapping[str, Any],
    specs: Iterable[tuple[str, str, str]],
    *,
    environ: MutableMapping[str, str] | None = None,
    getenv: Callable[[str], Any] | None = None,
) -> None:
    """Seed env vars from a YAML config mapping using declarative specs.

    Each spec is ``(yaml_key, env_key, mode)`` with modes:
    ``bool`` (``key in cfg`` -> ``str(v).lower()``), ``bool_not_none`` (non-None
    ``.get(key)`` -> ``str(v).lower()``), ``str`` (``key in cfg`` -> ``str(v)``),
    ``strip`` (``str(v).strip()``), ``json`` (``json.dumps``), ``csv`` (list ->
    comma-joined), ``value`` (non-None ``str(v)``) and ``rtm`` (``reply_to_mode``
    with ``extra.reply_to_mode`` fallback and ``False -> "off"``).

    Existing non-empty environment values always win over YAML values.
    """
    target_env = os.environ if environ is None else environ
    get_env = os.getenv if getenv is None else getenv
    for yaml_key, env_key, mode in specs:
        if get_env(env_key):
            continue
        if mode in ("bool", "str", "strip", "json"):
            if yaml_key not in cfg:
                continue
            raw = cfg[yaml_key]
            if mode == "bool":
                value: Any = str(raw).lower()
            elif mode == "str":
                value = str(raw)
            elif mode == "strip":
                value = str(raw).strip()
            else:
                value = json.dumps(raw)
            target_env[env_key] = value
        elif mode == "bool_not_none":
            raw = cfg.get(yaml_key)
            if raw is not None:
                target_env[env_key] = str(raw).lower()
        elif mode in ("csv", "value"):
            raw = cfg.get(yaml_key)
            if raw is not None:
                if mode == "csv" and isinstance(raw, list):
                    raw = ",".join(str(v) for v in raw)
                target_env[env_key] = str(raw)
        elif mode == "rtm":
            extra_cfg = cfg.get("extra") if isinstance(cfg.get("extra"), Mapping) else {}
            raw = cfg[yaml_key] if yaml_key in cfg else extra_cfg.get(yaml_key)
            if raw is not None:
                target_env[env_key] = "off" if raw is False else str(raw).lower()
        else:
            raise ValueError(f"Unknown YAML env spec mode: {mode!r}")


def table_backoff(schedule: Sequence[float], index: int) -> float:
    """Look up a reconnect delay from a backoff schedule, clamping ``index``."""
    return schedule[min(index, len(schedule) - 1)]


def exponential_backoff(
    attempt: int,
    *,
    base: int | float = 1,
    cap: int | float | None = None,
) -> int | float:
    """Compute ``base * 2**attempt`` optionally capped at ``cap``."""
    delay = base * (2**attempt)
    return min(delay, cap) if cap is not None else delay


class BasePlatformConnector:
    """Mixin providing shared behavior for ``BasePlatformAdapter`` subclasses.

    Subclass before ``BasePlatformAdapter`` in the MRO (e.g.
    ``class FooAdapter(BasePlatformConnector, BasePlatformAdapter)``).  No
    ``__init__`` override is required; instances keep their own adapter
    initialization and platform-specific protocol implementations.
    """

    #: Batch class toggles for platform-specific batching policies.
    text_batch_drop_after_disconnect: bool = False
    text_batch_track_chunk_len: bool = True
    text_batch_session_key: bool = True
    text_batch_key_profile: bool = True
    text_batch_recover_topic: bool = False

    def _text_batch_key(self, event: Any) -> str:
        """Build the session-scoped key used for text message batching."""
        if not self.text_batch_session_key:
            return f"{event.source.platform.value}:{event.source.chat_id}"
        if self.text_batch_recover_topic:
            self._apply_topic_recovery(event)
        kwargs: dict[str, Any] = {
            "group_sessions_per_user": self.config.extra.get("group_sessions_per_user", True),
            "thread_sessions_per_user": self.config.extra.get("thread_sessions_per_user", False),
        }
        if self.text_batch_key_profile:
            kwargs["profile"] = event.source.profile
        return build_session_key(event.source, **kwargs)

    def _enqueue_text_event(self, event: Any) -> None:
        """Buffer a text event, merge follow-ups and reset the flush timer."""
        if self.text_batch_drop_after_disconnect and self._should_drop_delayed_delivery():
            logger.debug("Dropping text batch enqueue after disconnect started")
            return
        key = self._text_batch_key(event)
        existing = self._pending_text_batches.get(key)
        if existing is None:
            if self.text_batch_track_chunk_len:
                event._last_chunk_len = len(event.text or "")
            self._pending_text_batches[key] = event
        else:
            if event.text:
                existing.text = f"{existing.text}\n{event.text}" if existing.text else event.text
            if self.text_batch_track_chunk_len:
                existing._last_chunk_len = len(event.text or "")
            if event.media_urls:
                existing.media_urls.extend(event.media_urls)
                existing.media_types.extend(event.media_types)

        prior_task = self._pending_text_batch_tasks.get(key)
        if prior_task and not prior_task.done():
            prior_task.cancel()
        self._pending_text_batch_tasks[key] = asyncio.create_task(self._flush_text_batch(key))

    async def _flush_text_batch(self, key: str) -> None:
        """Wait out the quiet period, then dispatch the aggregated text event.

        A batch whose last chunk reached ``_SPLIT_THRESHOLD`` waits for the
        longer split delay because a continuation is likely on the way.
        Cancellation is delivered at the next await, so the ownership check and
        the pop below stay synchronous: a superseding enqueue cannot lose the
        merged event between the sleep and the pop.
        """
        current_task = asyncio.current_task()
        try:
            pending = self._pending_text_batches.get(key)
            last_len = getattr(pending, "_last_chunk_len", 0) if pending else 0
            delay = self._text_batch_split_delay_seconds if last_len >= self._SPLIT_THRESHOLD else self._text_batch_delay_seconds
            await asyncio.sleep(delay)
            if self._pending_text_batch_tasks.get(key) is not current_task:
                return
            event = self._pending_text_batches.pop(key, None)
            if not event:
                return
            await self.handle_message(event)
        finally:
            if self._pending_text_batch_tasks.get(key) is current_task:
                self._pending_text_batch_tasks.pop(key, None)

    def _coerce_float_extra(self, key: str, default: float) -> float:
        """Read a non-negative finite float from ``config.extra`` safely."""
        value = self.config.extra.get(key) if getattr(self.config, "extra", None) else None
        if value is None:
            return float(default)
        try:
            parsed = float(value)
        except (TypeError, ValueError):
            return float(default)
        if not math.isfinite(parsed) or parsed < 0:
            return float(default)
        return parsed

    @property
    def enforces_own_access_policy(self) -> bool:
        """Return True for connectors enforcing their own DM/group allowlists."""
        return True

    #: Prefixes stripped from allowlist entries before matching.
    _allowlist_prefixes: tuple[str, ...] = ()
    #: Platform-specific env var that opts into ``dm_policy: open``.
    _dm_allow_all_env: str = ""

    @staticmethod
    def _coerce_list(value: Any) -> list[str]:
        """Coerce a config allowlist value into a trimmed string list."""
        return coerce_allowlist(value)

    def _entry_matches(self, entries: Iterable[str], target: str) -> bool:
        """Match one principal against an allowlist collection."""
        return allowlist_entry_matches(entries, target, prefixes=self._allowlist_prefixes)

    def _open_dm_opted_in(self) -> bool:
        """Return whether an "open" DM policy was explicitly opted into via env."""
        if os.getenv("GATEWAY_ALLOW_ALL_USERS", "").lower() in {"true", "1", "yes"}:
            return True
        if not self._dm_allow_all_env:
            return False
        return os.getenv(self._dm_allow_all_env, "").lower() in {"true", "1", "yes"}

    def _is_dm_allowed(self, sender_id: str) -> bool:
        """Whether the adapter may reply to a DM from ``sender_id``."""
        return self._dm_policy_allows(sender_id, for_intake=False, strip_principal=False)

    def _is_dm_intake_allowed(self, sender_id: str) -> bool:
        """Whether an inbound DM from ``sender_id`` should be processed."""
        return self._dm_policy_allows(sender_id, for_intake=True)

    def _is_group_allowed(self, group_id: str, sender_id: str = "") -> bool:
        """Whether a group message is permitted under ``group_policy``.

        ``pairing`` is rejected outright (no group pairing flow).  ``allowlist``
        requires the group id to match; a per-group sender allowlist from
        ``_resolve_group_cfg`` is applied when the connector configures one.
        """
        if self._group_policy in ("disabled", "pairing"):
            return False
        if self._group_policy not in ("allowlist", "open"):
            return False
        if self._group_policy == "allowlist" and not self._entry_matches(self._group_allow_from, group_id):
            return False
        resolver = getattr(self, "_resolve_group_cfg", None)
        if callable(resolver):
            group_cfg = resolver(group_id)
            sender_allow = coerce_allowlist((group_cfg or {}).get("allow_from"))
            if sender_allow:
                return self._entry_matches(sender_allow, sender_id)
        return True

    def _match_allow_entry(self, entries: Any, principal: str) -> bool:
        """Match one principal against an allowlist collection."""
        matcher = getattr(self, "_entry_matches", None)
        if callable(matcher):
            return bool(matcher(entries, principal))
        return principal in entries

    def _dm_policy_allows(
        self,
        sender_id: str,
        *,
        for_intake: bool,
        strip_principal: bool = True,
    ) -> bool:
        """Evaluate ``_dm_policy`` (disabled/allowlist/pairing/open) for a sender."""
        principal = str(sender_id or "").strip() if strip_principal else sender_id
        if strip_principal and for_intake and not principal:
            return False
        policy = self._dm_policy
        if policy == "disabled":
            return False
        if policy == "allowlist":
            return self._match_allow_entry(self._allow_from, principal)
        if policy == "pairing" and for_intake:
            return True
        if policy == "open":
            return self._open_dm_opted_in()
        return False

    def approval_choices(
        self,
        allow_permanent: bool = True,
        smart_denied: bool = False,
    ) -> list[str]:
        """Return the ordered approval choices offered by this connector."""
        return approval_choices(allow_permanent, smart_denied)

    def _exec_approval_connection_error(self) -> str | None:
        """Return why this connector cannot send an approval prompt, or None."""
        return None

    def _exec_approval_failure(self, exc: Exception) -> SendResult:
        """Convert an approval transport exception into a failed SendResult."""
        name = getattr(self, "name", type(self).__name__)
        logger.error('%s send_exec_approval failed: %s', name, exc, exc_info=True)
        return SendResult(success=False, error=str(exc))

    async def send_exec_approval(
        self,
        chat_id: str,
        command: str,
        session_key: str,
        description: str = "dangerous command",
        metadata: dict[str, Any] | None = None,
        allow_permanent: bool = True,
        smart_denied: bool = False,
    ) -> SendResult:
        """Single cross-connector approval entrypoint.

        It applies the shared connection guard and choice policy, then
        delegates platform rendering and wire transport to
        :meth:`_send_exec_approval_prompt`, which every approval-capable
        connector implements with its own protocol payload.
        """
        error = self._exec_approval_connection_error()
        if error is not None:
            return SendResult(success=False, error=error)
        choices = self.approval_choices(allow_permanent, smart_denied)
        try:
            return await self._send_exec_approval_prompt(
                chat_id=chat_id,
                command=command,
                session_key=session_key,
                description=description,
                metadata=metadata,
                choices=choices,
                allow_permanent=allow_permanent,
                smart_denied=smart_denied,
            )
        except Exception as exc:
            return self._exec_approval_failure(exc)

    async def _send_exec_approval_prompt(
        self,
        *,
        chat_id: str,
        command: str,
        session_key: str,
        description: str,
        metadata: dict[str, Any] | None,
        choices: list[str],
        allow_permanent: bool,
        smart_denied: bool,
    ) -> SendResult:
        """Render and send the platform-specific exec-approval prompt."""
        raise NotImplementedError

    def resolve_exec_approval(self, session_key: str, choice: str) -> Any:
        """Resolve a pending exec approval for ``session_key``."""
        return resolve_exec_approval_choice(session_key, choice)

    def has_pending_exec_approval(self, session_key: str | None = None) -> bool:
        """Return whether a blocking approval is pending for ``session_key``."""
        return has_pending_exec_approval(session_key)

    async def resolve_slash_confirm(
        self,
        session_key: str,
        confirm_id: str,
        choice: Any,
    ) -> str | None:
        """Resolve a slash-confirm prompt for ``session_key``."""
        return await resolve_slash_confirm_choice(session_key, confirm_id, choice)

    async def wait_for_reconnection(
        self,
        timeout: float,
        poll_interval: float,
        *,
        on_reconnected: Callable[[float], None] | None = None,
    ) -> bool:
        """Poll ``self.is_connected`` until reconnected or ``timeout`` elapses."""
        waited = 0.0
        while waited < timeout:
            await asyncio.sleep(poll_interval)
            waited += poll_interval
            if self.is_connected:
                if on_reconnected is not None:
                    on_reconnected(waited)
                return True
        return False

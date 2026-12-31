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

"""SMS (Twilio) platform adapter for Encre's IM gateway.

Outbound delivery is a REST call to the Twilio Programmable Messaging
Messages resource
(``POST /2010-04-01/Accounts/{AccountSid}/Messages.json`` with ``From``,
``To``, ``Body`` and optional ``StatusCallback``); inbound delivery is an HTTP
``POST`` that Twilio pushes to ``/webhooks/twilio``.  The adapter hosts that
webhook server locally, verifies ``X-Twilio-Signature`` (HMAC-SHA1 over the
callback URL plus sorted form parameters), deduplicates retries by
``MessageSid``, downloads MMS media against Twilio's Basic-auth media URL, and
maps the message onto a :class:`MessageEvent` whose chat id and user id are
the sender's E.164 number.

Gateway-side settings: ``SMS_WEBHOOK_PORT`` (default 8080),
``SMS_WEBHOOK_HOST`` (default 127.0.0.1), ``SMS_WEBHOOK_URL`` (the public URL
Twilio posts to, required so request signatures can be verified),
``SMS_INSECURE_NO_SIGNATURE`` (``true`` to disable verification, development
only), ``SMS_ALLOWED_USERS``, ``SMS_ALLOW_ALL_USERS`` and
``SMS_HOME_CHANNEL`` are handled by the gateway authz/attachment layers.

Credentials resolve from connector UI fields in ``config.extra``
(``account_sid``, ``auth_token``, ``phone_number``) first and fall back to
``TWILIO_ACCOUNT_SID``, ``TWILIO_AUTH_TOKEN`` and ``TWILIO_PHONE_NUMBER`` so
they can stay shared with the telephony skill.

Public API:
    * :class:`SmsAdapter` -- the adapter contract implementation.
    * :func:`check_sms_requirements` -- environment credential probe.
    * :func:`validate_sms_config` -- connector-config credential probe.
    * :func:`_standalone_send` -- out-of-process delivery for callers that
      have no live adapter instance, such as cron jobs.
"""

import asyncio
import base64
import hashlib
import hmac
import json
import mimetypes
import os
import urllib.parse
from typing import Any, Dict, List, Optional

import aiohttp

from encre.pluginapi import Platform, PlatformConfig
from encre.pluginapi.system import get_logger
from encre.pluginapi.gateway import (
    BasePlatformAdapter,
    MessageDeduplicator,
    MessageEvent,
    MessageType,
    SendResult,
    cache_media_bytes,
    classify_send_error,
    proxy_kwargs_for_aiohttp,
    redact_phone,
    resolve_proxy_url,
    strip_markdown,
)

logger = get_logger(__name__)

# Twilio REST v2010-04-01 account resource root.  The Messages endpoint is
# appended with the account SID; Twilio keeps this version pinned.
TWILIO_API_BASE = "https://api.twilio.com/2010-04-01/Accounts"

# Twilio accepts up to 1600 characters per message body; longer bodies are
# segmented by Twilio, so the adapter splits first to keep page boundaries
# predictable.  The page indicator added by truncate_message is reserved.
MAX_SMS_LENGTH = 1600
_SMS_CHUNK_LIMIT = MAX_SMS_LENGTH - 16

# Loopback by default: binding outside 127.0.0.1 exposes the webhook to the
# network, and although signature validation gates the handler, the address
# the gateway listens on is still an operator decision.
DEFAULT_WEBHOOK_PORT = 8080
DEFAULT_WEBHOOK_HOST = "127.0.0.1"

# Hard ceiling on an inbound webhook body, in bytes.
_TWILIO_WEBHOOK_MAX_BODY_BYTES = 65_536

# Twilio enforces Basic auth on all Media subresource URLs and caps media at
# 10 files / 5 MB total per message.  Downloads are bounded to the same limit.
_MAX_MEDIA_FILES = 10
_MAX_MEDIA_BYTES = 5 * 1024 * 1024

# Outbound sends are retried on throttling/5xx with a short bounded backoff.
_SEND_MAX_ATTEMPTS = 3
_MAX_RETRY_DELAY_SECONDS = 30.0

_EMPTY_TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'

_EXTENSION_BY_MIME = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "audio/mpeg": ".mp3",
    "audio/ogg": ".ogg",
    "audio/amr": ".amr",
    "video/mp4": ".mp4",
}


def _as_int(value: Any, default: int) -> int:
    """Coerce *value* to an integer, returning *default* when invalid."""
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _resolve_sms_settings(extra: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
    """Resolve Twilio credentials from connector fields and environment.

    Args:
        extra: ``PlatformConfig.extra`` mapping with UI fields.

    Returns:
        Mapping with ``account_sid``, ``auth_token`` and ``from_number``.
    """
    extra = extra or {}
    account_sid = str(extra.get("account_sid") or os.getenv("TWILIO_ACCOUNT_SID", "")).strip()
    auth_token = str(extra.get("auth_token") or os.getenv("TWILIO_AUTH_TOKEN", "")).strip()
    from_number = str(extra.get("phone_number") or os.getenv("TWILIO_PHONE_NUMBER", "")).strip()
    return {
        "account_sid": account_sid,
        "auth_token": auth_token,
        "from_number": from_number,
    }


def _credentials_present(settings: Dict[str, str]) -> bool:
    """Return whether the resolved settings carry usable Twilio credentials."""
    return bool(settings["account_sid"] and settings["auth_token"] and settings["from_number"])


def _dependencies_available() -> bool:
    """Return whether the declared HTTP dependency is usable.

    ``aiohttp`` is declared in ``pyproject.toml`` and imported at module load,
    so this probe only fails in a broken environment.
    """
    return hasattr(aiohttp, "ClientSession")


def check_sms_requirements() -> bool:
    """Report whether environment-based SMS settings are complete.

    Returns:
        ``True`` when account SID, auth token and phone number are all present
        in ``config.extra``/environment.
    """
    return _credentials_present(_resolve_sms_settings())


def validate_sms_config(config: PlatformConfig) -> bool:
    """Report whether a platform configuration carries usable Twilio settings.

    Args:
        config: Platform configuration to inspect.

    Returns:
        ``True`` when account SID, auth token and phone number resolve from
        ``config.extra`` or the environment.
    """
    extra = getattr(config, "extra", None) or {}
    return _credentials_present(_resolve_sms_settings(extra))


def _basic_auth(account_sid: str, auth_token: str) -> aiohttp.BasicAuth:
    """Build HTTP Basic credentials for the Twilio REST and Media APIs."""
    return aiohttp.BasicAuth(account_sid, auth_token)


def _parse_retry_after(value: Optional[str]) -> Optional[float]:
    """Parse an HTTP ``Retry-After`` delay in seconds, or return ``None``."""
    if not value:
        return None
    try:
        delay = float(value.strip())
    except ValueError:
        return None
    return min(max(delay, 0.0), _MAX_RETRY_DELAY_SECONDS)


def _parse_json_body(raw_text: str) -> Dict[str, Any]:
    """Parse a Twilio response body as JSON, tolerating non-JSON errors."""
    if not raw_text:
        return {}
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        return {"message": raw_text}
    return parsed if isinstance(parsed, dict) else {"message": str(parsed)}


async def _post_twilio_message(
    session: aiohttp.ClientSession,
    account_sid: str,
    auth_token: str,
    from_number: str,
    to_number: str,
    body: str,
    *,
    status_callback: Optional[str] = None,
    request_kwargs: Optional[Dict[str, Any]] = None,
) -> SendResult:
    """Create a Twilio Message resource with bounded retries.

    Args:
        session: HTTP session to reuse.
        account_sid: Twilio Account SID.
        auth_token: Twilio Auth Token.
        from_number: E.164 sender.
        to_number: E.164 recipient.
        body: Message body chunk.
        status_callback: Optional ``StatusCallback`` URL for outbound updates.
        request_kwargs: Extra per-request kwargs (proxy overrides).

    Returns:
        :class:`SendResult` with the Twilio message ``sid`` or a classified
        error.
    """
    url = f"{TWILIO_API_BASE}/{account_sid}/Messages.json"
    auth = _basic_auth(account_sid, auth_token)
    kwargs = request_kwargs or {}
    last_error = "Twilio send failed"
    last_kind = "transient"
    last_retry_after: Optional[float] = None

    for attempt in range(1, _SEND_MAX_ATTEMPTS + 1):
        form = aiohttp.FormData()
        form.add_field("From", from_number)
        form.add_field("To", to_number)
        form.add_field("Body", body)
        if status_callback:
            form.add_field("StatusCallback", status_callback)
        try:
            async with session.post(url, data=form, auth=auth, **kwargs) as resp:
                raw_text = await resp.text()
                payload = _parse_json_body(raw_text)
                if resp.status < 400:
                    return SendResult(
                        success=True,
                        message_id=str(payload.get("sid", "")),
                        raw=payload,
                    )
                error_msg = str(payload.get("message") or raw_text or f"HTTP {resp.status}")
                error_code = payload.get("code")
                retry_after = _parse_retry_after(resp.headers.get("Retry-After"))
                logger.error(
                    "send failed to %s: %s %s",
                    redact_phone(to_number),
                    resp.status,
                    error_msg,
                )
                is_throttled = resp.status == 429 or str(error_code or "") == "20429"
                retryable = is_throttled or resp.status >= 500 or resp.status == 408
                if is_throttled:
                    kind = "rate_limited"
                elif resp.status >= 500 or resp.status == 408:
                    kind = "transient"
                else:
                    kind = classify_send_error(error_text=error_msg)
                last_error = f"Twilio {resp.status}: {error_msg}"
                last_kind = kind
                last_retry_after = retry_after
                if attempt >= _SEND_MAX_ATTEMPTS or not retryable:
                    return SendResult(
                        success=False,
                        error=last_error,
                        retryable=retryable,
                        error_kind=kind,
                        retry_after=retry_after,
                        raw=payload,
                    )
                delay = retry_after if retry_after is not None else float(attempt)
                await asyncio.sleep(delay)
        except asyncio.CancelledError:
            raise
        except (asyncio.TimeoutError, aiohttp.ClientError) as e:
            logger.error("send error to %s: %s", redact_phone(to_number), e)
            last_error = str(e)
            last_kind = "transient"
            if attempt >= _SEND_MAX_ATTEMPTS:
                return SendResult(
                    success=False,
                    error=last_error,
                    retryable=True,
                    error_kind="transient",
                )
            await asyncio.sleep(float(attempt))
        except Exception as e:
            logger.error("send error to %s: %s", redact_phone(to_number), e)
            kind = classify_send_error(exc=e)
            return SendResult(success=False, error=str(e), retryable=False, error_kind=kind)

    return SendResult(
        success=False,
        error=last_error,
        retryable=True,
        error_kind=last_kind,
        retry_after=last_retry_after,
    )


def _media_extension(content_type: str) -> str:
    """Pick a file extension for a Twilio ``MediaContentTypeN`` value."""
    clean = (content_type or "").split(";", 1)[0].strip().lower()
    if clean in _EXTENSION_BY_MIME:
        return _EXTENSION_BY_MIME[clean]
    return mimetypes.guess_extension(clean) or ".bin"


class SmsAdapter(BasePlatformAdapter):
    """Twilio SMS adapter for the Encre gateway.

    Implements :class:`encre.gateway.platforms.base.BasePlatformAdapter` for
    SMS delivery over a Twilio account.  The adapter is deliberately
    multi-tenant: the sender's E.164 number is used as both the chat id and
    the user id, so each caller is resolved by
    :func:`encre.gateway.session.build_session_key` into a distinct session
    and one number never shares agent context with another.  Every outbound
    message is sent from the single configured ``phone_number`` /
    ``TWILIO_PHONE_NUMBER``.

    Invariants:
        * ``_webhook_url`` is non-empty whenever signature validation is
          expected, because the signed URL must match the URL Twilio
          configured in its console byte for byte.  Validation is skipped
          entirely only under the explicit
          ``SMS_INSECURE_NO_SIGNATURE`` development override.
        * ``_http_session`` is created once in :meth:`connect` and reused by
          every :meth:`send`, so outbound delivery never opens a fresh
          connection pool for each message.  A call before ``connect`` still
          works by opening a short-lived fallback session that is closed in
          the ``finally`` block.
        * ``_runner`` and ``_http_session`` are both cleared on
          :meth:`disconnect`, making disconnect idempotent and safe to call
          more than once.

    Lifecycle:
        Constructed by the gateway runner with a
        :class:`encre.gateway.config.PlatformConfig`; :meth:`connect` binds
        the webhook server and the outbound session; :meth:`send` posts to
        Twilio; :meth:`disconnect` tears both down.

    Async-safety:
        All state is touched only from the adapter's own event loop.  Inbound
        work is spawned onto a tracked background task in
        :meth:`_handle_webhook`, so the HTTP handler never blocks on an agent
        turn and Twilio receives its acknowledgement quickly.

    Attributes:
        _account_sid: Twilio account identifier from ``config.extra`` or
            ``TWILIO_ACCOUNT_SID``.
        _auth_token: Twilio auth token from ``config.extra`` or
            ``TWILIO_AUTH_TOKEN``.  Also the HMAC key for inbound signature
            verification.
        _from_number: E.164 number replies are sent from.
        _dedup: TTL cache suppressing Twilio webhook retry duplicates.
        _webhook_port: TCP port the webhook server binds.
        _webhook_host: Interface the webhook server binds.
        _webhook_url: Public callback URL (fragment stripped) signed by Twilio.
        _runner: ``aiohttp.web.AppRunner`` owning the webhook server.
        _http_session: Shared outbound HTTP client session.
    """

    SUPPORTS_MESSAGE_EDITING = False
    splits_long_messages = True
    max_message_length = MAX_SMS_LENGTH

    def __init__(self, config: PlatformConfig):
        """Initialize adapter state and read configuration.

        Construction is network-free by contract: the runner builds the
        adapter, wires in collaborators, and only then calls
        :meth:`connect`.  Credentials resolve from ``config.extra`` UI fields
        first, then ``TWILIO_*`` environment variables.  Missing credentials
        are reported as a fatal error in :meth:`connect` rather than raising
        from the constructor.

        Args:
            config: Platform configuration for this platform.  ``config.extra``
                carries ``account_sid``, ``auth_token`` and ``phone_number``.
        """
        super().__init__(config, Platform.SMS)
        extra = getattr(config, "extra", None) or {}
        settings = _resolve_sms_settings(extra)
        self._account_sid: str = settings["account_sid"]
        self._auth_token: str = settings["auth_token"]
        self._from_number: str = settings["from_number"]
        port = _as_int(os.getenv("SMS_WEBHOOK_PORT"), DEFAULT_WEBHOOK_PORT)
        self._webhook_port: int = port if 1 <= port <= 65535 else DEFAULT_WEBHOOK_PORT
        host = (os.getenv("SMS_WEBHOOK_HOST") or DEFAULT_WEBHOOK_HOST).strip()
        self._webhook_host: str = host or DEFAULT_WEBHOOK_HOST
        # Twilio excludes the URL fragment from the signature computation.
        self._webhook_url: str = os.getenv("SMS_WEBHOOK_URL", "").strip().split("#", 1)[0]
        self._insecure_no_signature: bool = os.getenv("SMS_INSECURE_NO_SIGNATURE", "").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        self._auth: Optional[aiohttp.BasicAuth] = (
            _basic_auth(self._account_sid, self._auth_token) if self._account_sid and self._auth_token else None
        )
        # Twilio retries webhooks; remember MessageSid across retry windows.
        self._dedup = MessageDeduplicator(max_size=2000, ttl_seconds=3600.0)
        self._runner: Optional[aiohttp.web.AppRunner] = None
        self._http_session: Optional[aiohttp.ClientSession] = None

    async def _handle_health(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        """Liveness probe used by local tooling and container health checks."""
        return aiohttp.web.Response(text="ok")

    async def _stop_runner(self) -> None:
        """Tear down the webhook server if it is running."""
        if self._runner is not None:
            runner = self._runner
            self._runner = None
            try:
                await runner.cleanup()
            except Exception as e:
                logger.debug("webhook runner cleanup error: %s", e)

    # ------------------------------------------------------------------
    # Required abstract methods
    # ------------------------------------------------------------------

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        """Start the webhook server and prepare outbound delivery.

        There is no vendor socket to open, so "connected" for this platform
        means the HTTP listener is bound and reachable.  Configuration errors
        that would make the platform unusable are recorded through
        :meth:`BasePlatformAdapter._set_fatal_error` with ``retryable=False``
        rather than raised, so the runner stops supervising instead of
        looping on a permanently unfixable configuration.

        Args:
            is_reconnect: Accepted for signature compatibility with the base
                contract.

        Returns:
            ``True`` once the listener is bound and the outbound session is
            open.  ``False`` when configuration is incomplete or startup fails.

        Raises:
            Nothing; all failures are logged and returned.
        """
        missing = [
            name
            for name, value in (
                ("TWILIO_ACCOUNT_SID", self._account_sid),
                ("TWILIO_AUTH_TOKEN", self._auth_token),
                ("TWILIO_PHONE_NUMBER", self._from_number),
            )
            if not value
        ]
        if missing:
            msg = "[sms] Not configured — missing " + ", ".join(missing)
            logger.error(msg)
            self._set_fatal_error("sms_missing_configuration", msg, retryable=False)
            return False

        if not self._webhook_url and not self._insecure_no_signature:
            msg = (
                "[sms] Refusing to start: SMS_WEBHOOK_URL is required for Twilio "
                "signature validation. Set it to the public URL configured in your "
                "Twilio console (e.g. https://example.com/webhooks/twilio). "
                "For local development without validation, set "
                "SMS_INSECURE_NO_SIGNATURE=true (NOT recommended for production)."
            )
            logger.error(msg)
            self._set_fatal_error("sms_missing_webhook_url", msg, retryable=False)
            return False

        if self._insecure_no_signature and not self._webhook_url:
            logger.warning(
                "SMS_INSECURE_NO_SIGNATURE=true — Twilio signature validation "
                "is DISABLED. Any client that can reach port %d can inject messages. "
                "Do NOT use this in production.",
                self._webhook_port,
            )

        # The body cap is enforced here and again in the handler.  aiohttp
        # applies its own limit only when a Content-Length header is present,
        # so a chunked transfer without one would otherwise stream an
        # unbounded body straight past the handler's 413 check.
        app = aiohttp.web.Application(client_max_size=_TWILIO_WEBHOOK_MAX_BODY_BYTES)
        app.router.add_post("/webhooks/twilio", self._handle_webhook)
        app.router.add_get("/health", self._handle_health)
        runner = aiohttp.web.AppRunner(app)
        try:
            await runner.setup()
            site = aiohttp.web.TCPSite(runner, self._webhook_host, self._webhook_port)
            await site.start()
        except Exception as e:
            logger.error("Failed to start webhook server on %s:%d: %s", self._webhook_host, self._webhook_port, e)
            try:
                await runner.cleanup()
            except Exception:
                pass
            return False
        self._runner = runner
        try:
            self._http_session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=30),
                trust_env=True,
            )
        except Exception as e:
            logger.error("Failed to create HTTP session: %s", e)
            await self._stop_runner()
            return False
        self._mark_connected()

        logger.info(
            "Twilio webhook server listening on %s:%d, from: %s",
            self._webhook_host,
            self._webhook_port,
            redact_phone(self._from_number),
        )
        return True

    async def disconnect(self) -> None:
        """Stop accepting webhooks, cancel in-flight work, and close sessions."""
        await self._stop_runner()
        await self._cancel_background_tasks()
        if self._http_session:
            session = self._http_session
            self._http_session = None
            await session.close()
        self._mark_disconnected()
        logger.info("Disconnected")

    async def send(
        self,
        chat_id: str,
        content: str,
        reply_to: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> SendResult:
        """Send outbound text to *chat_id* via the Twilio Messages API.

        The body is downgraded through :meth:`format_message` and split with
        :meth:`BasePlatformAdapter.truncate_message` to the 1600-character
        Twilio body budget before any network call.  Chunks are posted in
        order and the first failure aborts the remainder.

        Args:
            chat_id: Destination phone number in E.164 form.
            content: Outbound text, still containing agent markdown.
            reply_to: Accepted for contract compatibility.  SMS has no
                threading primitive, so this is ignored.
            metadata: Accepted for contract compatibility and ignored.

        Returns:
            :class:`SendResult` describing the outcome.  On success
            ``message_id`` carries the ``sid`` of the last chunk.
        """
        if not (self._account_sid and self._auth_token and self._from_number):
            return SendResult(
                success=False,
                error="SMS not configured",
                retryable=False,
                error_kind="unknown",
            )

        formatted = self.format_message(content)
        chunks = self.truncate_message(formatted, _SMS_CHUNK_LIMIT) if formatted else []
        last_result = SendResult(success=True)
        if not chunks:
            return last_result

        shared_session = self._http_session if self._http_session and not self._http_session.closed else None
        session = shared_session or aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=30),
            trust_env=True,
        )
        owns_session = shared_session is None
        try:
            for chunk in chunks:
                result = await _post_twilio_message(
                    session,
                    self._account_sid,
                    self._auth_token,
                    self._from_number,
                    chat_id,
                    chunk,
                    status_callback=self._webhook_url or None,
                )
                if not result.success:
                    return result
                last_result = result
        finally:
            if owns_session:
                await session.close()

        return last_result

    async def get_chat_info(self, chat_id: str) -> Dict[str, Any]:
        """Describe a chat for the gateway's session and UI listing.

        SMS has no server-side chat object to look up; the identifier itself
        is the conversation.  Every number is therefore reported as a
        direct message, which is the truthful shape.

        Args:
            chat_id: E.164 phone number to describe.

        Returns:
            Mapping with ``name`` set to the number and ``type`` set to
            ``"dm"``.  The redaction helper is deliberately not applied
            here because this value is displayed in the desktop UI, where
            the operator needs the real number.
        """
        return {"name": chat_id, "type": "dm"}

    # ------------------------------------------------------------------
    # SMS-specific formatting
    # ------------------------------------------------------------------

    def format_message(self, content: str) -> str:
        """Downgrade agent markdown to plaintext suitable for SMS.

        SMS terminals render markup as literal characters, so an unsanitized
        reply arrives as ``**bold**`` and ```` ``` ```` noise.  Delegation
        goes to the shared helper so the downgrade rules stay identical
        across every platform that faces a markup-free channel.

        Args:
            content: Outbound text, possibly containing markdown.

        Returns:
            Plain text with emphasis, code, heading and link markup removed.
        """
        return strip_markdown(content)

    # ------------------------------------------------------------------
    # Twilio signature validation
    # ------------------------------------------------------------------

    def _validate_twilio_signature(
        self,
        url: str,
        post_params: dict,
        signature: str,
    ) -> bool:
        """Validate an ``X-Twilio-Signature`` header value.

        The algorithm is Twilio's documented HMAC-SHA1 construction: the
        callback URL followed by each POST parameter name and value in
        lexicographic key order, base64-encoded digest.  The signature is
        the only thing standing between this webhook and an arbitrary
        peer, so a mismatch means the request is not from Twilio.

        Args:
            url: Callback URL the signature was computed over, in the exact
                form Twilio configured in its console.
            post_params: Flat parameter mapping.  Values must already be
                single strings, matching how the webhook handler flattens
                the parsed form.
            signature: Base64 digest value from the request header.

        Returns:
            ``True`` when the signature matches either the given URL or its
            port-toggled variant.

        Note:
            Twilio may compute the signature over the URL with or without an
            explicit default port, depending on how the console stored it.
            Computing both variants is what makes the check tolerate that
            ambiguity instead of rejecting genuine traffic.
        """
        # Twilio omits the URL fragment from the signature computation.
        clean_url = url.split("#", 1)[0]
        if self._check_signature(clean_url, post_params, signature):
            return True

        variant = self._port_variant_url(clean_url)
        if variant and self._check_signature(variant, post_params, signature):
            return True

        return False

    def _check_signature(
        self,
        url: str,
        post_params: dict,
        signature: str,
    ) -> bool:
        """Compute one candidate signature and compare it in constant time.

        Key order is significant to the vendor algorithm: parameters must
        be concatenated in ascending key order after the URL, so the sort
        is not cosmetic.  A dict that was not sorted would produce a
        different digest and reject valid requests.

        Args:
            url: Callback URL to include as the digest prefix.
            post_params: Flat parameter mapping to concatenate.
            signature: Base64 digest supplied by the caller.

        Returns:
            ``True`` when the computed digest equals the supplied one.
        """
        data_to_sign = url
        for key in sorted(post_params.keys()):
            data_to_sign += key + post_params[key]
        mac = hmac.new(
            self._auth_token.encode("utf-8"),
            data_to_sign.encode("utf-8"),
            hashlib.sha1,
        )
        computed = base64.b64encode(mac.digest()).decode("utf-8")
        # The digest is compared as bytes, not strings.  compare_digest
        # raises TypeError on a non-ASCII str, and the signature arrives as a
        # raw request header that may not be ASCII-clean.
        return hmac.compare_digest(computed.encode(), signature.encode())

    @staticmethod
    def _port_variant_url(url: str) -> str | None:
        """Return *url* with its scheme-default port toggled, or ``None``.

        The only ambiguity worth tolerating is whether the default port for
        the scheme is written explicitly (``:443``) or omitted.  Anything
        with a non-standard port is left alone, since that port is
        meaningful and is part of the canonical identity.

        Args:
            url: Callback URL to normalize.

        Returns:
            A URL with the default port stripped when it was explicit, one
            with the default port added when it was absent, or ``None``
            when the scheme has no known default port or the URL carries a
            non-standard port.
        """
        parsed = urllib.parse.urlparse(url)
        default_ports = {"https": 443, "http": 80}
        default_port = default_ports.get(parsed.scheme)
        if default_port is None or not parsed.hostname:
            return None
        try:
            port = parsed.port
        except ValueError:
            return None
        host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname

        if port == default_port:
            # The default port is written out explicitly, so it is removed
            # to yield the implicit form Twilio would have signed.
            return urllib.parse.urlunparse((parsed.scheme, host, parsed.path, parsed.params, parsed.query, ""))
        if port is None:
            # No port at all, so the scheme default is written in to yield
            # the explicit form Twilio may have signed instead.
            netloc = f"{host}:{default_port}"
            return urllib.parse.urlunparse((parsed.scheme, netloc, parsed.path, parsed.params, parsed.query, ""))

        # A non-default port is meaningful identity, not ambiguity.
        return None

    # ------------------------------------------------------------------
    # Twilio webhook handler
    # ------------------------------------------------------------------

    @staticmethod
    def _twiml(status: int = 200) -> aiohttp.web.Response:
        """Build the empty TwiML acknowledgement response."""
        return aiohttp.web.Response(text=_EMPTY_TWIML, content_type="application/xml", status=status)

    @staticmethod
    def _extract_media(form: Dict[str, List[str]]) -> List[tuple[str, str]]:
        """Extract ``(MediaUrlN, MediaContentTypeN)`` pairs from a webhook.

        Twilio sends ``NumMedia`` plus numbered ``MediaUrlN`` /
        ``MediaContentTypeN`` fields for MMS.  When ``NumMedia`` is missing the
        URLs are scanned directly, capped at Twilio's 10-media maximum.
        """
        count = _as_int((form.get("NumMedia") or ["0"])[0], 0)
        if count <= 0:
            count = 0
            while count < _MAX_MEDIA_FILES and (form.get(f"MediaUrl{count}") or [""])[0].strip():
                count += 1
        items: List[tuple[str, str]] = []
        for idx in range(min(max(count, 0), _MAX_MEDIA_FILES)):
            media_url = (form.get(f"MediaUrl{idx}") or [""])[0].strip()
            if not media_url:
                continue
            content_type = (form.get(f"MediaContentType{idx}") or [""])[0].strip()
            items.append((media_url, content_type))
        return items

    async def _download_media(
        self,
        media_url: str,
        content_type: str,
        message_sid: str,
        index: int,
    ) -> Optional[str]:
        """Download one Twilio Media URL and cache it locally.

        Twilio enforces HTTP Basic authentication on all Media URLs, so the
        account credentials used for the REST API are sent on the request.

        Returns:
            Cached local path, or ``None`` when the download fails or exceeds
            the 5 MB Twilio media limit.
        """
        if self._auth is None:
            return None
        shared_session = self._http_session if self._http_session and not self._http_session.closed else None
        session = shared_session or aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=30),
            trust_env=True,
        )
        owns_session = shared_session is None
        data = b""
        try:
            async with session.get(media_url, auth=self._auth) as resp:
                if resp.status >= 400:
                    logger.warning(
                        "media download failed for %s media %d: HTTP %s",
                        message_sid or "unknown",
                        index,
                        resp.status,
                    )
                    return None
                data = await resp.content.read(_MAX_MEDIA_BYTES + 1)
                if len(data) > _MAX_MEDIA_BYTES:
                    logger.warning(
                        "media %d for %s exceeds %d bytes; skipped",
                        index,
                        message_sid or "unknown",
                        _MAX_MEDIA_BYTES,
                    )
                    return None
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning(
                "media download error for %s media %d: %s",
                message_sid or "unknown",
                index,
                e,
            )
            return None
        finally:
            if owns_session:
                await session.close()
        if not data:
            return None
        mime = content_type or "application/octet-stream"
        filename = f"twilio_{message_sid or 'media'}_{index}{_media_extension(mime)}"
        cached = cache_media_bytes(data, filename=filename, mime_type=mime)
        if not cached:
            logger.warning("failed to cache media %d for %s", index, message_sid or "unknown")
        return cached

    async def _process_inbound(
        self,
        from_number: str,
        to_number: str,
        text: str,
        message_sid: str,
        media_items: List[tuple[str, str]],
        form: Dict[str, List[str]],
    ) -> None:
        """Download MMS media and dispatch one inbound message event."""
        media_urls: List[str] = []
        media_types: List[str] = []
        msg_type = MessageType.TEXT
        for idx, (media_url, content_type) in enumerate(media_items):
            mime = content_type or "application/octet-stream"
            cached = await self._download_media(media_url, content_type, message_sid, idx)
            if not cached:
                continue
            media_urls.append(cached)
            media_types.append(mime)
            if msg_type == MessageType.TEXT:
                if mime.startswith("image/"):
                    msg_type = MessageType.PHOTO
                elif mime.startswith("audio/"):
                    msg_type = MessageType.AUDIO
                elif mime.startswith("video/"):
                    msg_type = MessageType.VIDEO
                else:
                    msg_type = MessageType.DOCUMENT
        if not text and not media_urls:
            logger.warning(
                "dropping message %s: no text and all media downloads failed",
                message_sid or "unknown",
            )
            return
        source = self.build_source(
            chat_id=from_number,
            chat_name=from_number,
            chat_type="dm",
            user_id=from_number,
            user_name=from_number,
        )
        event = MessageEvent(
            text=text,
            message_type=msg_type,
            source=source,
            raw_message=form,
            message_id=message_sid,
            media_urls=media_urls,
            media_types=media_types,
        )
        await self.handle_message(event)

    async def _handle_webhook(self, request: aiohttp.web.Request) -> aiohttp.web.Response:
        """Handle one inbound Twilio webhook POST.

        Processing order is a security filter chain: size check, form parse,
        ``X-Twilio-Signature`` verification, status-callback acknowledgement,
        identity extraction, echo suppression, then deduplication by
        ``MessageSid``.  Agent work and media downloads are spawned onto a
        tracked background task so Twilio gets its acknowledgement immediately.

        Args:
            request: ``aiohttp`` request for a ``POST`` to ``/webhooks/twilio``.

        Returns:
            Empty TwiML ``Response``.  ``200`` for accepted and ignored
            deliveries, ``400`` for unparseable bodies, ``403`` for a missing
            or invalid signature, and ``413`` for an oversized body.
        """
        content_length = request.content_length
        if content_length is not None and content_length > _TWILIO_WEBHOOK_MAX_BODY_BYTES:
            return self._twiml(413)
        try:
            raw = await request.read()
        except Exception as e:
            logger.error("webhook read error: %s", e)
            return self._twiml(400)
        if len(raw) > _TWILIO_WEBHOOK_MAX_BODY_BYTES:
            return self._twiml(413)
        try:
            # Twilio delivers application/x-www-form-urlencoded.  Blank values
            # are preserved because they are still signed parameters.
            form = urllib.parse.parse_qs(raw.decode("utf-8"), keep_blank_values=True)
        except Exception as e:
            logger.error("webhook parse error: %s", e)
            return self._twiml(400)

        if not self._insecure_no_signature:
            if not self._webhook_url:
                logger.warning("Rejected: SMS_WEBHOOK_URL is not configured")
                return self._twiml(403)
            twilio_sig = request.headers.get("X-Twilio-Signature", "")
            if not twilio_sig:
                logger.warning("Rejected: missing X-Twilio-Signature header")
                return self._twiml(403)
            flat_params = {k: v[0] for k, v in form.items() if v}
            if not self._validate_twilio_signature(self._webhook_url, flat_params, twilio_sig):
                logger.warning("Rejected: invalid Twilio signature")
                return self._twiml(403)

        # parse_qs yields lists, so each field is unwrapped to its first value.
        from_number = (form.get("From", [""]))[0].strip()
        to_number = (form.get("To", [""]))[0].strip()
        text = (form.get("Body", [""]))[0].strip()
        message_sid = (form.get("MessageSid", [""]))[0].strip()
        message_status = (form.get("MessageStatus") or form.get("SmsStatus") or [""])[0].strip()
        error_code = (form.get("ErrorCode") or [""])[0].strip()

        # Status callbacks for outbound messages hit the same webhook with a
        # MessageStatus/SmsStatus field and no Body.
        if message_status and not text:
            logger.debug(
                "status callback sid=%s status=%s error=%s",
                message_sid or "unknown",
                message_status,
                error_code or "-",
            )
            return self._twiml()

        media_items = self._extract_media(form)
        if not from_number or (not text and not media_items):
            return self._twiml()

        # Echo suppression: messages from the bot's own number must not loop.
        if from_number == self._from_number:
            logger.debug("ignoring echo from own number %s", redact_phone(from_number))
            return self._twiml()

        # Twilio retries webhook deliveries on timeouts; drop repeats.
        if self._dedup.is_duplicate(from_number, message_sid or None, text):
            logger.debug("duplicate webhook ignored: sid=%s", message_sid or "unknown")
            return self._twiml()

        logger.info(
            "inbound from %s -> %s (%d media): %s",
            redact_phone(from_number),
            redact_phone(to_number),
            len(media_items),
            text[:80],
        )
        self._spawn_task(
            self._process_inbound(from_number, to_number, text, message_sid, media_items, form),
            name=f"sms-inbound-{message_sid or 'message'}",
        )
        return self._twiml()


# ---- Standalone delivery ---------------------------------------------------
#
# Serves callers that need SMS delivery without an adapter instance alive in
# their process.  Uses the same configuration resolution and Twilio request
# helper as :class:`SmsAdapter`.


async def _standalone_send(
    pconfig,
    chat_id,
    message,
    *,
    thread_id=None,
    media_files=None,
    force_document=False,
):
    """Deliver one SMS out of process through the Twilio REST API.

    Args:
        pconfig: Platform config object; reads ``extra`` connector fields and
            falls back to ``TWILIO_*`` environment variables.
        chat_id: Destination number in E.164 form.
        message: Outbound text.
        thread_id: Ignored; SMS has no threading primitive.
        media_files: Ignored; outbound MMS media requires publicly hosted URLs.
        force_document: Ignored; accepted for contract parity.

    Returns:
        A dict with ``success``, ``platform``, ``chat_id`` and ``message_id``
        on success, or ``error`` on failure.
    """
    extra = getattr(pconfig, "extra", None) or {}
    settings = _resolve_sms_settings(extra)
    if not _credentials_present(settings):
        return {"error": "SMS not configured (account_sid, auth_token and phone_number are required)"}

    formatted = strip_markdown(message or "")
    chunks = BasePlatformAdapter.truncate_message(formatted, _SMS_CHUNK_LIMIT) if formatted else []
    if not chunks:
        return {"success": True, "platform": "sms", "chat_id": chat_id, "message_id": ""}

    proxy_url = resolve_proxy_url()
    sess_kw, req_kw = proxy_kwargs_for_aiohttp(proxy_url)
    last_message_id = ""
    try:
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=30),
            **sess_kw,
        ) as session:
            for chunk in chunks:
                result = await _post_twilio_message(
                    session,
                    settings["account_sid"],
                    settings["auth_token"],
                    settings["from_number"],
                    chat_id,
                    chunk,
                    request_kwargs=req_kw,
                )
                if not result.success:
                    return {"error": f"Twilio API error: {result.error}"}
                last_message_id = result.message_id or ""
    except Exception as e:
        return {"error": f"SMS send failed: {e}"}
    return {
        "success": True,
        "platform": "sms",
        "chat_id": chat_id,
        "message_id": last_message_id,
    }


def _build_adapter(config):
    """Construct an adapter for the platform registry.

    Args:
        config: Resolved :class:`encre.gateway.config.PlatformConfig`.

    Returns:
        A new :class:`SmsAdapter` bound to *config*.
    """
    return SmsAdapter(config)

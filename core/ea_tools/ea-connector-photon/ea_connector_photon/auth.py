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

"""Photon Dashboard API client and the RFC 8628 device-code login flow.

This module is pure Python and intentionally does not depend on
``spectrum-ts`` (that SDK is driven by the Node sidecar at runtime). Every
management-plane operation -- device login, project lookup/creation, project
secret rotation, user registration, and the iMessage line listing -- talks to
Photon's **Dashboard API** on a single host, exactly like the official Photon
CLI (``photon-hq/cli``):

    Dashboard API   https://app.photon.codes/api/...
                    OAuth 2.0 device flow, Bearer access token

A Photon project has exactly one identifier: the dashboard ``id`` *is* the
Spectrum Cloud project id. Every project is created with matching ids and the
rows that had diverged were backfilled, so ``project.id == spectrumProjectId``
everywhere. Spectrum is always provisioned at create-time, so there is no
separate enable/toggle step.

The ``spectrum-ts`` SDK (run by the Node sidecar) authenticates to Spectrum
Cloud with an ``(id, projectSecret)`` pair -- the same ``id`` that appears in
the Dashboard API paths -- and Encre persists it as ``PHOTON_PROJECT_ID`` for
the runtime.

Credential storage mirrors every other Encre channel:

    * runtime SDK creds  -> ``data dir/.env`` (``PHOTON_PROJECT_ID`` = project
      id, ``PHOTON_PROJECT_SECRET``) via ``save_env_value``
    * management metadata -> ``data dir/auth.json`` under
      ``credential_pool.photon`` (device token),
      ``credential_pool.photon_project`` (dashboard id, spectrum id, name), and
      ``credential_pool.photon_user`` (operator number + assigned text line)

Reference: https://github.com/photon-hq/cli and
https://photon.codes/docs/api-reference/device-login/request-device-+-user-code
"""


import json

import logging

import os

import re

import time

from base64 import b64encode

from dataclasses import dataclass

from pathlib import Path

from typing import Any, Callable, Dict, List, Optional, Tuple


from encre.pluginapi.system import save_env_value
from encre.pluginapi.system import read_json


import httpx


logger = logging.getLogger(__name__)


class PhotonDashboardAuthError(RuntimeError):
    """Error raised when Photon rejects a device-flow token for the Dashboard API.

    Distinguishes "Photon gave us a token that the project APIs do not accept"
    from a generic HTTP failure so callers can present a precise setup hint.
    """


# ---------------------------------------------------------------------------

# Module-wide constants: device-flow client identity, hosts, defaults.


# Hosted Photon allowlists device clients on the device-code endpoint -- an
# unregistered client_id is rejected with `400 {"error":"invalid_client"}`.
# Reuse Photon's published CLI device client (the same value as
# `CLI_CLIENT_ID` in photon-hq/cli) until the Dashboard API registers Encre as
# its own client_id.

DEFAULT_CLIENT_ID = "photon-cli"

DEFAULT_SCOPE = "openid profile email"


DEFAULT_DASHBOARD_HOST = "https://app.photon.codes"

DEFAULT_SPECTRUM_HOST = "https://spectrum.photon.codes"


# Default name given to the project Encre provisions for the operator.

DEFAULT_PROJECT_NAME = "Encre Agent"


# Polling defaults per RFC 8628. Photon overrides them via `interval` /
# `expires_in` in the device-code response, and those values take precedence.

DEFAULT_POLL_INTERVAL = 5

DEFAULT_POLL_TIMEOUT = 1800  # 30 minute default, matching the CLI's fallback


E164_RE = re.compile(r"^\+[1-9]\d{6,14}$")


# ---------------------------------------------------------------------------

# auth.json helpers -- this file is shared with the rest of Encre.


def _auth_json_path() -> Path:
    """Resolve ``<data dir>/gateway/connectors/photon/auth.json`` for the
    currently active Encre profile.

    Falls back to a plain ``data dir``-relative path if the plugin API helper
    is unavailable.

    Returns:
        The ``Path`` to the encrypted ``auth.json`` credential store.
    """

    try:
        from encre.pluginapi.system import get_data_dir

        return Path(get_data_dir()) / "gateway" / "connectors" / "photon" / "auth.json"

    except Exception:
        return Path(os.path.expanduser("data dir")) / "gateway" / "connectors" / "photon" / "auth.json"


def _load_auth() -> Dict[str, Any]:
    """Read the connector ``auth.json`` and return the parsed credential dict.

    A missing, undecryptable, or malformed file yields an empty dict, so
    ``status`` and ``setup`` commands behave cleanly on a pristine install. The
    read goes through ``read_json`` from ``encre.secure_io``, which also
    handles decryption on the way in.

    Returns:
        The decoded credential dict, or ``{}`` when nothing usable was read.
    """

    path = _auth_json_path()

    if not path.exists():
        return {}

    try:
        return read_json(path, default={}) or {}

    except (OSError, json.JSONDecodeError) as e:
        logger.warning("photon: could not read %s: %s", path, e)

        return {}


def _save_auth(data: Dict[str, Any]) -> None:
    """Atomically persist ``data`` to ``data dir/auth.json``.

    The dict is encrypted with ``encre.crypto.encrypt``, written to a temporary
    ``.json.tmp`` sibling, ``chmod``-ed to ``0o600`` on platforms that honour
    it (best effort; ignored on Windows), then atomically ``os.replace``-d over
    the real file so a crash mid-write leaves the previous auth.json intact.

    Args:
        data: The full credential dict to store (replaces the file).
    """

    from encre.pluginapi.system import encrypt

    path = _auth_json_path()

    path.parent.mkdir(parents=True, exist_ok=True)

    tmp = path.with_suffix(".json.tmp")

    with tmp.open("w", encoding="utf-8") as fh:
        fh.write(encrypt(json.dumps(data, indent=2, sort_keys=True)))

    try:
        os.chmod(tmp, 0o600)

    except OSError:
        pass

    tmp.replace(path)


def load_photon_token() -> Optional[str]:
    """Return the device-flow bearer token stored by ``login()``, or ``None``.

    Reads ``credential_pool.photon`` from auth.json and falls back to the
    alternate ``providers.photon`` storage shape.

    Returns:
        The dashboard bearer token, or ``None`` when no token is stored.
    """

    auth = _load_auth()

    pool = auth.get("credential_pool", {}).get("photon") or []

    if isinstance(pool, list) and pool:
        token = pool[0].get("access_token") or pool[0].get("token")

        if token:
            return str(token)

    # Alternate storage shape: providers.photon.access_token

    legacy = auth.get("providers", {}).get("photon", {})

    if legacy.get("access_token"):
        return str(legacy["access_token"])

    return None


def store_photon_token(token: str) -> None:
    """Persist a dashboard bearer token under ``credential_pool.photon``.

    Records an ``issued_at`` epoch timestamp alongside the token for later
    diagnostics.

    Args:
        token: The device-flow bearer token to store.
    """

    auth = _load_auth()

    auth.setdefault("credential_pool", {})["photon"] = [{"access_token": token, "issued_at": int(time.time())}]

    _save_auth(auth)


def load_project_credentials() -> Tuple[Optional[str], Optional[str]]:
    """Return the runtime SDK creds ``(spectrum_project_id, project_secret)``.

    Precedence: process env wins (``data dir/.env`` is loaded into the
    gateway's environment at startup), then ``auth.json`` for offline / status
    use. This is the pair the Node sidecar feeds to ``spectrum-ts``; the id is
    the unified project id (dashboard id == spectrumProjectId).

    Returns:
        A ``(project_id, project_secret)`` tuple with ``None`` for either slot
        when it is unavailable.
    """

    env_id = os.getenv("PHOTON_PROJECT_ID")

    env_sec = os.getenv("PHOTON_PROJECT_SECRET")

    if env_id and env_sec:
        return env_id, env_sec

    auth = _load_auth()

    proj = auth.get("credential_pool", {}).get("photon_project") or []

    if isinstance(proj, list) and proj:
        entry = proj[0]

        # Records written without a spectrum id carry it under "project_id".

        sid = entry.get("spectrum_project_id") or entry.get("project_id")

        return (env_id or sid, env_sec or entry.get("project_secret"))

    return env_id, env_sec


def load_dashboard_project_id() -> Optional[str]:
    """Return the project id used for management API calls.

    The dashboard id and the Spectrum id are the same value now, so the stored
    ``spectrum_project_id`` is preferred: a stored ``dashboard_project_id`` may
    hold a diverged id that now 404s, while the Spectrum id always matches the
    live project row. Other stored keys are used as fallbacks.

    Returns:
        The dashboard project id, or ``None`` when nothing is configured.
    """

    env_id = os.getenv("PHOTON_DASHBOARD_PROJECT_ID")

    if env_id:
        return env_id

    auth = _load_auth()

    proj = auth.get("credential_pool", {}).get("photon_project") or []

    if isinstance(proj, list) and proj:
        entry = proj[0]

        return entry.get("spectrum_project_id") or entry.get("dashboard_project_id") or entry.get("project_id")

    return None


def store_project_credentials(
    *,
    spectrum_project_id: str,
    project_secret: str,
    dashboard_project_id: Optional[str] = None,
    name: Optional[str] = None,
) -> None:
    """Persist project credentials to both .env (runtime) and auth.json (mgmt).

    The runtime SDK creds land in ``data dir/.env`` via the same
    ``save_env_value`` helper every other channel uses, so the gateway picks
    them up from the environment with zero adapter changes. A copy of the
    non-secret ids (plus the secret, for offline ``status``) is written to
    ``auth.json`` so management commands work even when ``.env`` has not been
    loaded into the current process.

    Args:
        spectrum_project_id: The unified project id used against Spectrum Cloud.
        project_secret: The secret paired with ``spectrum_project_id``.
        dashboard_project_id: Dashboard-side project id, recorded when known.
        name: Human-readable project name, recorded when known.
    """

    auth = _load_auth()

    record: Dict[str, Any] = {
        "spectrum_project_id": spectrum_project_id,
        "project_secret": project_secret,
        "issued_at": int(time.time()),
    }

    if dashboard_project_id:
        record["dashboard_project_id"] = dashboard_project_id

    if name:
        record["name"] = name

    auth.setdefault("credential_pool", {})["photon_project"] = [record]

    _save_auth(auth)

    _persist_runtime_env(spectrum_project_id, project_secret)


def store_user_numbers(
    *,
    phone_number: Optional[str] = None,
    assigned_phone_number: Optional[str] = None,
    user_id: Optional[str] = None,
    dashboard_project_id: Optional[str] = None,
) -> None:
    """Persist non-secret Photon user numbers for offline ``status`` output.

    No-op when neither phone number is supplied, so callers can pass whatever
    they resolved without bookkeeping.

    Args:
        phone_number: The operator's own E.164 number.
        assigned_phone_number: The iMessage line the operator texts on.
        user_id: The Spectrum user id, when known.
        dashboard_project_id: The project the user belongs to, when known.
    """

    if not phone_number and not assigned_phone_number:
        return

    auth = _load_auth()

    record: Dict[str, Any] = {"issued_at": int(time.time())}

    if phone_number:
        record["phone_number"] = phone_number

    if assigned_phone_number:
        record["assigned_phone_number"] = assigned_phone_number

    if user_id:
        record["user_id"] = user_id

    if dashboard_project_id:
        record["dashboard_project_id"] = dashboard_project_id

    auth.setdefault("credential_pool", {})["photon_user"] = [record]

    _save_auth(auth)


def _persist_runtime_env(spectrum_project_id: str, project_secret: str) -> None:
    """Write the SDK creds to ``data dir/.env`` (canonical runtime store).

    Isolated in its own helper so the secret value flows straight into
    ``save_env_value`` without ever being bound to a printable local in a
    caller -- same static-analysis-clean-flow rationale as the rest of this
    module. Failures are logged, never raised: the auth.json copy still holds
    the credentials.

    Args:
        spectrum_project_id: Value written to ``PHOTON_PROJECT_ID``.
        project_secret: Value written to ``PHOTON_PROJECT_SECRET``.
    """

    try:
        save_env_value("PHOTON_PROJECT_ID", spectrum_project_id)

        save_env_value("PHOTON_PROJECT_SECRET", project_secret)

    except Exception as e:  # pragma: no cover - defensive
        logger.warning("photon: could not write project creds to .env: %s", e)


# ---------------------------------------------------------------------------

# Device login flow (RFC 8628)


@dataclass
class DeviceCode:
    """RFC 8628 device-flow artifacts returned by ``/api/auth/device/code``.

    Bundles the server-side code submitted to the token endpoint, the short
    human code the operator types at ``verification_uri``, and the timing values
    that drive ``poll_for_token``.

    Attributes:
        device_code: Server-side code submitted to ``/api/auth/device/token``.
        user_code: Human code shown to the operator at ``verification_uri``.
        verification_uri: Base verification URL, always present.
        verification_uri_complete: Full verification URL with the code
            pre-filled; falls back to ``verification_uri`` when the Dashboard
            omits it.
        expires_in: Lifetime of both codes, in seconds, from the Dashboard.
        interval: Poll interval in seconds suggested by the Dashboard.
    """

    device_code: str

    user_code: str

    verification_uri: str

    verification_uri_complete: Optional[str]

    expires_in: int

    interval: int


@dataclass(frozen=True)
class _DeviceTokenCandidate:
    """A token-like value extracted from a device-token response.

    Frozen because candidates are compared and passed around as a set of
    immutable facts about one response.

    Attributes:
        source: Which response key or header the value came from.
        token: The cleaned bearer token string.
    """

    source: str

    token: str


def _dashboard_host() -> str:
    """Return the Dashboard API base URL (no trailing slash).

    ``PHOTON_DASHBOARD_HOST`` overrides the default ``app.photon.codes`` so
    self-hosted Photon installs can be pointed at their own endpoint. The
    ``rstrip('/')`` lets callers concatenate ``/api/...`` segments
    unconditionally.

    Returns:
        The trailing-slash-free Dashboard base URL.
    """

    return (os.getenv("PHOTON_DASHBOARD_HOST") or DEFAULT_DASHBOARD_HOST).rstrip("/")


def _spectrum_host() -> str:
    """Return the Spectrum Cloud API base URL (no trailing slash).

    ``PHOTON_SPECTRUM_HOST`` overrides the default ``spectrum.photon.codes``.
    Spectrum is a separate service from the Dashboard and authenticates with
    project-id/secret pairs from ``_basic`` rather than the Dashboard bearer
    token.

    Returns:
        The trailing-slash-free Spectrum Cloud base URL.
    """

    return (os.getenv("PHOTON_SPECTRUM_HOST") or DEFAULT_SPECTRUM_HOST).rstrip("/")


def _bearer(token: str) -> Dict[str, str]:
    """Build the ``Authorization: Bearer <token>`` header for Dashboard calls.

    The Dashboard API authenticates exclusively with the device-flow bearer
    token produced by ``poll_for_token``.

    Args:
        token: The device-flow bearer token to authenticate with.

    Returns:
        A single-key header mapping for ``httpx`` calls.
    """

    return {"Authorization": f"Bearer {token}"}


def _basic(project_id: str, project_secret: str) -> Dict[str, str]:
    """Build the ``Authorization: Basic <b64>`` header for Spectrum Cloud calls.

    Spectrum Cloud authenticates with the ``(project_id, project_secret)`` pair
    instead of the Dashboard bearer token, base64-encoded as
    ``project_id:project_secret`` with no trailing newline (per the HTTP Basic
    auth spec).

    Args:
        project_id: The Spectrum project id used as the Basic username.
        project_secret: The Spectrum project secret used as the Basic password.

    Returns:
        A single-key header mapping for ``httpx`` calls.
    """

    token = b64encode(f"{project_id}:{project_secret}".encode("utf-8")).decode("ascii")

    return {"Authorization": f"Basic {token}"}


def _response_error_detail(resp: Any) -> str:
    """Extract a human-readable error string from an error response body.

    Tries JSON keys ``error``, ``message``, and ``detail`` in order (that
    covers the shapes Photon has returned across versions), then falls back to a
    ``sort_keys`` JSON dump capped at 500 characters, and finally to the raw
    ``resp.text`` if the body is not valid JSON. Always returns a string and
    never raises.

    Args:
        resp: An ``httpx.Response``-like object with ``json()`` and ``text``.

    Returns:
        The best available one-line explanation of the failure.
    """

    try:
        data = resp.json()

    except Exception:
        data = None

    if isinstance(data, dict):
        for key in ("error", "message", "detail"):
            val = data.get(key)

            if val:
                return str(val)

        return json.dumps(data, sort_keys=True)[:500]

    text = getattr(resp, "text", "") or ""

    return text[:500] if text else "no response body"


def _raise_for_status(resp: Any, action: str) -> None:
    """Raise ``RuntimeError`` if ``resp`` is not a 2xx success.

    ``action`` is a short label the caller passes so the resulting error message
    reads e.g. ``"Photon list-users failed: HTTP 401: ..."`` -- useful because
    these helpers are otherwise positionally symmetric. Responses below HTTP 400
    return without raising.

    Args:
        resp: An ``httpx.Response``-like object with ``status_code``.
        action: Short human label (e.g. ``"list-users"``) for the error text.

    Raises:
        RuntimeError: If ``resp.status_code >= 400``.
    """

    status = getattr(resp, "status_code", 200)

    if status < 400:
        return

    raise RuntimeError(f"Photon {action} failed: HTTP {status}: {_response_error_detail(resp)}")


def request_device_code(
    *,
    client_id: str = DEFAULT_CLIENT_ID,
    scope: Optional[str] = DEFAULT_SCOPE,
) -> DeviceCode:
    """POST ``/api/auth/device/code`` and return the device + user codes.

    Args:
        client_id: Registered device client id to authenticate with.
        scope: Requested OAuth scopes; omit by passing a falsy value.

    Returns:
        The parsed ``DeviceCode`` with the server code, human code, and timing.

    Raises:
        RuntimeError: If ``httpx`` is unavailable.
    """

    if httpx is None:
        raise RuntimeError("httpx is required for Photon device login")

    url = f"{_dashboard_host()}/api/auth/device/code"

    body: Dict[str, Any] = {"client_id": client_id}

    if scope:
        body["scope"] = scope

    resp = httpx.post(url, json=body, timeout=30.0)

    resp.raise_for_status()

    data = resp.json()

    return DeviceCode(
        device_code=data["device_code"],
        user_code=data["user_code"],
        verification_uri=data["verification_uri"],
        verification_uri_complete=data.get("verification_uri_complete"),
        expires_in=int(data.get("expires_in") or DEFAULT_POLL_TIMEOUT),
        interval=int(data.get("interval") or DEFAULT_POLL_INTERVAL),
    )


def poll_for_token(
    code: DeviceCode,
    *,
    client_id: str = DEFAULT_CLIENT_ID,
    timeout: Optional[int] = None,
    interval: Optional[int] = None,
    on_pending: Optional[Callable[[], None]] = None,
) -> str:
    """Poll ``/api/auth/device/token`` until the user approves.

    Mirrors the official CLI's polling loop: sleep first, then poll;
    ``authorization_pending`` keeps the interval, ``slow_down`` adds 5s,
    HTTP 429 adds 10s, and ``access_denied`` / ``expired_token`` abort.

    The bearer token comes from the response body's top-level
    ``access_token`` (better-auth device-grant shape), with
    ``session.access_token`` and the ``set-auth-token`` header kept as
    fallbacks for API drift.

    Args:
        code: The device-code artifacts to poll with.
        client_id: Device client id registered with Photon.
        timeout: Absolute wait budget in seconds; defaults to ``code.expires_in``.
        interval: Poll interval override in seconds; defaults to ``code.interval``.
        on_pending: Callback invoked on each pending/slow-down response so the
            caller can keep the operator informed.

    Returns:
        The bearer token once the device flow completes.

    Raises:
        RuntimeError: If the flow is denied, expired, or the response carries
            no usable token candidate.
        TimeoutError: If the wait budget elapses without approval.
    """

    if httpx is None:
        raise RuntimeError("httpx is required for Photon device login")

    url = f"{_dashboard_host()}/api/auth/device/token"

    deadline = time.time() + (timeout or code.expires_in or DEFAULT_POLL_TIMEOUT)

    sleep = interval if interval is not None else (code.interval or DEFAULT_POLL_INTERVAL)

    while time.time() < deadline:
        time.sleep(sleep)

        try:
            resp = httpx.post(
                url,
                json={
                    "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                    "device_code": code.device_code,
                    "client_id": client_id,
                },
                timeout=30.0,
            )

        except httpx.RequestError as e:
            logger.warning("photon: device-token poll failed: %s", e)

            continue

        if resp.status_code == 200:
            body: Dict[str, Any] = {}

            try:
                decoded = resp.json() or {}

                body = decoded if isinstance(decoded, dict) else {}

            except (TypeError, ValueError, json.JSONDecodeError):
                body = {}

            candidates = _device_response_token_candidates(
                body,
                headers=getattr(resp, "headers", {}),
            )

            if not candidates:
                raise RuntimeError(
                    "Photon returned 200 but no token candidate in the "
                    "device-token response (expected access_token, "
                    "data.access_token, accessToken, or set-auth-token)."
                )

            return candidates[0].token

        if resp.status_code == 429:
            # RFC 8628 section 3.5 -- treat 429 as slow_down.

            sleep += 10

            if on_pending:
                _safe(on_pending)

            continue

        if resp.status_code == 400:
            body = {}

            try:
                body = resp.json() or {}

            except json.JSONDecodeError:
                pass

            err = body.get("error") or body.get("message") or ""

            if err == "authorization_pending":
                if on_pending:
                    _safe(on_pending)

                continue

            if err == "slow_down":
                sleep += 5

                if on_pending:
                    _safe(on_pending)

                continue

            if err in ("expired_token", "access_denied"):
                raise RuntimeError(f"Photon login failed: {err}")

            raise RuntimeError(f"Photon device token error: {err or resp.text}")

        logger.warning(
            "photon: device-token unexpected status %s",
            resp.status_code,
            resp.text[:200],
        )

    raise TimeoutError("Photon device login timed out")


def _device_response_token_candidates(
    body: Dict[str, Any],
    *,
    headers: Optional[Any] = None,
) -> list:
    """Extract de-duplicated token candidates from a device-token response.

    Photon's device-token endpoint has returned tokens under several keys
    across versions (``access_token``, ``accessToken``, ``data.*``) and the
    documented ``set-auth-token`` response header. Every shape is collected so
    the caller can validate each against the dashboard API before trusting it.

    Args:
        body: The decoded JSON body of the device-token response.
        headers: The response headers, if available.

    Returns:
        A list of ``_DeviceTokenCandidate`` entries in discovery order.
    """

    candidates: list = []

    seen: set = set()

    def add(source: str, value: Any) -> None:
        """Register a token candidate on the enclosing ``candidates`` list.

        Nested helper in ``_device_response_token_candidates``. Routes the value
        through ``_clean_bearer_token``, discards empty results, and
        de-duplicates against the shared ``seen`` set so each distinct token
        appears exactly once. ``source`` records which response key (or header)
        the value came from so the caller can name the failure precisely.

        Args:
            source: Label naming the response key or header the value came from.
            value: The raw value to clean; non-strings and empties are dropped.
        """

        token = _clean_bearer_token(value)

        if not token or token in seen:
            return

        seen.add(token)

        candidates.append(_DeviceTokenCandidate(source=source, token=token))

    add("access_token", body.get("access_token"))

    add("accessToken", body.get("accessToken"))

    session = body.get("session")

    if isinstance(session, dict):
        add("session.access_token", session.get("access_token"))

    data = body.get("data")

    if isinstance(data, dict):
        add("data.access_token", data.get("access_token"))

        add("data.accessToken", data.get("accessToken"))

    add("set-auth-token", _header_value(headers, "set-auth-token"))

    return candidates


def _clean_bearer_token(value: Any) -> Optional[str]:
    """Normalise a raw token value to a bare bearer string, or ``None``.

    Non-string values return ``None`` so callers can drop them safely. String
    values are stripped, and an optional case-insensitive ``"Bearer "`` prefix
    is peeled off -- the Dashboard returns some candidates already prefixed,
    others bare. Returns ``None`` if the result is empty after cleaning.

    Args:
        value: The raw candidate value from a response body or header.

    Returns:
        The cleaned bearer token, or ``None`` if it is not a usable string.
    """

    if not isinstance(value, str):
        return None

    token = value.strip()

    if token.lower().startswith("bearer "):
        token = token[7:].strip()

    return token or None


def _header_value(headers: Optional[Any], name: str) -> Optional[str]:
    """Look up a header value case-insensitively, defensively.

    Tries ``headers.get(name)``, then falls back to iterating a ``dict`` view
    of the object and comparing lowercased keys. Returns ``None`` on any
    failure so a malformed or non-header-like object cannot propagate up as an
    exception from inside the token-extraction helper.

    Args:
        headers: An ``httpx``-style header mapping, or ``None``.
        name: The header name to look up.

    Returns:
        The header value as a string, or ``None`` if it is absent/unreadable.
    """

    if not headers:
        return None

    try:
        value = headers.get(name)

        if value:
            return str(value)

    except AttributeError:
        pass

    try:
        for key, value in dict(headers).items():
            if str(key).lower() == name.lower() and value:
                return str(value)

    except (TypeError, ValueError):
        return None

    return None


def _dashboard_get(path: str, token: str) -> Any:
    """GET a Dashboard API path with a Bearer-authorized request.

    Returns the raw ``httpx.Response`` (not the decoded body) so callers can
    layer their own status and JSON handling on top. Uses a 30-second timeout to
    match the other Dashboard calls in this module.

    Args:
        path: API path such as ``"/api/auth/get-session"``.
        token: The bearer token to send.

    Returns:
        The raw ``httpx.Response`` for the caller to inspect.

    Raises:
        RuntimeError: If ``httpx`` is not installed.
    """

    if httpx is None:
        raise RuntimeError("httpx is required for Photon device login")

    url = f"{_dashboard_host()}{path}"

    return httpx.get(
        url,
        headers={"Authorization": f"Bearer {token}"},
        timeout=30.0,
    )


def validate_photon_token(token: str) -> Dict[str, Any]:
    """Verify a device-flow token is usable for dashboard project APIs.

    The device flow can return a token that authenticates the Better Auth
    session lookup but is rejected by the project APIs. Validate against
    ``/api/auth/get-session`` and ``/api/projects/`` so we fail loudly at login
    instead of saving a token that 404s/401s downstream.

    Args:
        token: The bearer token to validate.

    Returns:
        The authenticated user dict from the session lookup.

    Raises:
        PhotonDashboardAuthError: If the session lookup or the project API
            rejects the token.
    """

    resp = _dashboard_get("/api/auth/get-session", token)

    if resp.status_code in (401, 403):
        raise PhotonDashboardAuthError("Photon issued a device token, but the dashboard session lookup rejected it.")

    resp.raise_for_status()

    data = resp.json()

    user = data.get("user") if isinstance(data, dict) else None

    if not isinstance(user, dict) or not user:
        raise PhotonDashboardAuthError("Photon issued a device token, but the dashboard session lookup did not recognize it.")

    projects_resp = _dashboard_get("/api/projects/", token)

    if projects_resp.status_code in (401, 403):
        raise PhotonDashboardAuthError("Photon device token was accepted for the session lookup but rejected by the project API.")

    projects_resp.raise_for_status()

    return user


def _validated_dashboard_token(candidates: list) -> str:
    """Return the first candidate token that passes dashboard validation.

    Tries each candidate in order so a response carrying several token shapes
    still yields a usable credential. If none validate, the accumulated
    ``PhotonDashboardAuthError`` is raised with the tried sources named.

    Args:
        candidates: Token candidates collected from the device-token response.

    Returns:
        The first candidate accepted by the Dashboard project APIs.

    Raises:
        RuntimeError: If no candidates were supplied.
        PhotonDashboardAuthError: If every candidate is rejected by the Dashboard.
    """

    if not candidates:
        raise RuntimeError("Photon returned 200 but no token candidate in the device-token response.")

    dashboard_error: Optional[PhotonDashboardAuthError] = None

    last_error: Optional[BaseException] = None

    for candidate in candidates:
        try:
            validate_photon_token(candidate.token)

            return candidate.token

        except PhotonDashboardAuthError as exc:
            dashboard_error = exc

            last_error = exc

            continue

        except Exception as exc:
            last_error = exc

            continue

    if dashboard_error is not None:
        sources = ", ".join(c.source for c in candidates) or "none"

        raise PhotonDashboardAuthError(
            f"{dashboard_error} Device login returned no project-valid dashboard token (tried: {sources})."
        ) from dashboard_error

    if last_error is not None:
        raise last_error

    raise RuntimeError("Photon did not return a usable dashboard token")


def _safe(fn: Callable[[], None]) -> None:
    """Invoke ``fn`` while swallowing any exception.

    Used around the ``on_pending`` / ``on_user_code`` hooks during device login
    so a hostile or buggy caller callback cannot break the polling loop or
    abort the login flow for a cosmetic reason.

    Args:
        fn: Zero-argument callback to invoke best-effort.
    """

    try:
        fn()

    except Exception:
        pass


def login_device_flow(
    *,
    client_id: str = DEFAULT_CLIENT_ID,
    open_browser: bool = True,
    on_user_code: Optional[Callable[["DeviceCode"], None]] = None,
) -> str:
    """Run the full device-code login flow and persist the token.

    Returns the bearer token. ``on_user_code`` receives the ``DeviceCode`` so
    callers can print it and optionally open a browser.

    Args:
        client_id: Registered device client id to use for the flow.
        open_browser: Whether to open the verification URL in a web browser.
        on_user_code: Callback receiving the ``DeviceCode`` for display.

    Returns:
        The validated dashboard bearer token, also stored in auth.json.
    """

    code = request_device_code(client_id=client_id)

    if on_user_code:
        _safe(lambda: on_user_code(code))

    if open_browser:
        try:
            import webbrowser

            target = code.verification_uri_complete or code.verification_uri

            webbrowser.open(target, new=2)

        except Exception:
            pass

    # Poll once for the approved token, then wrap it as a candidate so we can
    # validate against the dashboard API before persisting (avoids saving a
    # token that authenticates the session lookup but 404s on the project APIs).

    first_token = poll_for_token(code, client_id=client_id)

    candidates = [_DeviceTokenCandidate(source="poll", token=first_token)]

    token = _validated_dashboard_token(candidates)

    store_photon_token(token)

    return token


def get_session(token: str) -> Dict[str, Any]:
    """GET ``/api/auth/get-session`` -- confirm the token and fetch the user.

    Args:
        token: The bearer token to validate.

    Returns:
        The decoded session payload, or ``{}`` when the body is empty.

    Raises:
        RuntimeError: If ``httpx`` is not installed.
    """

    if httpx is None:
        raise RuntimeError("httpx is required for Photon")

    url = f"{_dashboard_host()}/api/auth/get-session"

    resp = httpx.get(url, headers=_bearer(token), timeout=30.0)

    resp.raise_for_status()

    return resp.json() or {}


# ---------------------------------------------------------------------------

# Dashboard API: projects


def _unwrap_list(data: Any) -> List[Dict[str, Any]]:
    """Unwrap a list-shaped API response into ``List[Dict[str, Any]]``.

    Photon APIs return list endpoints either bare or nested under one of several
    envelope keys (``data``, ``projects``, ``users``, ``lines``, ``items``) at
    up to two levels deep. Returns an empty list when no list is found so
    callers can iterate without a guard.

    Args:
        data: The decoded JSON body of a list endpoint.

    Returns:
        The inner list, or ``[]`` when no list is present.
    """

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for key in ("data", "projects", "users", "lines", "items"):
            inner = data.get(key)

            if isinstance(inner, list):
                return inner

            if isinstance(inner, dict):
                for nested_key in ("projects", "users", "lines", "items"):
                    nested = inner.get(nested_key)

                    if isinstance(nested, list):
                        return nested

    return []


def list_projects(token: str) -> List[Dict[str, Any]]:
    """GET ``/api/projects`` -- return the caller's projects.

    Args:
        token: The bearer token to authenticate with.

    Returns:
        The list of project dicts visible to the token.

    Raises:
        RuntimeError: If ``httpx`` is not installed.
    """

    if httpx is None:
        raise RuntimeError("httpx is required for Photon")

    url = f"{_dashboard_host()}/api/projects"

    resp = httpx.get(url, headers=_bearer(token), timeout=30.0)

    resp.raise_for_status()

    return _unwrap_list(resp.json())


def find_project_by_name(token: str, name: str) -> Optional[Dict[str, Any]]:
    """Return the first project whose name matches (case-insensitive).

    Args:
        token: The bearer token to authenticate with.
        name: The project name to look up.

    Returns:
        The matching project dict, or ``None`` if there is no match.
    """

    target = (name or "").strip().lower()

    for proj in list_projects(token):
        if (proj.get("name") or "").strip().lower() == target:
            return proj

    return None


def create_project(
    token: str,
    *,
    name: str = DEFAULT_PROJECT_NAME,
    location: str = "United States",
) -> Dict[str, Any]:
    """POST ``/api/projects`` and return the created project payload.

    Spectrum is always provisioned at create-time, so the request body carries
    no ``spectrum`` flag -- that field does not exist in the API.

    Args:
        token: The bearer token to authenticate with.
        name: Name of the project to create.
        location: Deployment region label for the new project.

    Returns:
        The decoded project payload, including its ``id``.

    Raises:
        RuntimeError: If ``httpx`` is missing, the API reports an error, or no
            project id comes back.
    """

    if httpx is None:
        raise RuntimeError("httpx is required for Photon project creation")

    url = f"{_dashboard_host()}/api/projects"

    body: Dict[str, Any] = {
        "name": name,
        "location": location,
        "template": False,
        "observability": False,
    }

    resp = httpx.post(url, json=body, headers=_bearer(token), timeout=30.0)

    resp.raise_for_status()

    data = resp.json() or {}

    if data.get("error"):
        raise RuntimeError(f"Photon create-project failed: {data['error']}")

    if not data.get("id"):
        raise RuntimeError("Photon create-project did not return a project id")

    return data


def regenerate_project_secret(token: str, project_id: str) -> str:
    """POST ``/api/projects/{id}/regenerate-secret`` -> the new project secret.

    This is the only way to read a project secret (the dashboard shows it
    exactly once), so callers should persist the returned value immediately.

    Args:
        token: The bearer token to authenticate with.
        project_id: The project whose secret is rotated.

    Returns:
        The freshly generated project secret.

    Raises:
        RuntimeError: If ``httpx`` is missing, the API reports an error, or no
            ``projectSecret`` is returned.
    """

    if httpx is None:
        raise RuntimeError("httpx is required for Photon")

    url = f"{_dashboard_host()}/api/projects/{project_id}/regenerate-secret"

    resp = httpx.post(url, json={}, headers=_bearer(token), timeout=30.0)

    resp.raise_for_status()

    data = resp.json() or {}

    if data.get("error"):
        raise RuntimeError(f"Photon regenerate-secret failed: {data['error']}")

    secret = data.get("projectSecret")

    if not secret:
        raise RuntimeError("Photon regenerate-secret returned no projectSecret")

    return str(secret)


# ---------------------------------------------------------------------------

# Spectrum API: users


def _normalize_phone(phone: str) -> str:
    """Reduce a phone string to ``+`` and digits for dedup comparison.

    Args:
        phone: The raw phone string as supplied by the caller or the API.

    Returns:
        Only the leading ``+`` and the digits of the input.
    """

    return re.sub(r"[^\d+]", "", phone or "")


def list_users(project_id: str, project_secret: str) -> List[Dict[str, Any]]:
    """GET Spectrum Cloud ``/projects/{id}/users/`` -> the project's users.

    Args:
        project_id: The Spectrum project id, used as the Basic username.
        project_secret: The Spectrum project secret, used as the Basic password.

    Returns:
        The list of ``SpectrumUser`` dicts in the project.

    Raises:
        RuntimeError: If ``httpx`` is not installed.
    """

    if httpx is None:
        raise RuntimeError("httpx is required for Photon")

    url = f"{_spectrum_host()}/projects/{project_id}/users/"

    resp = httpx.get(url, headers=_basic(project_id, project_secret), timeout=30.0)

    _raise_for_status(resp, "list-users")

    return _unwrap_list(resp.json())


def find_user_by_phone(
    project_id: str,
    project_secret: str,
    phone_number: str,
) -> Optional[Dict[str, Any]]:
    """Return an existing Spectrum user with the given phone number, or ``None``.

    Comparison uses the ``_normalize_phone`` form so formatting differences do
    not defeat the lookup.

    Args:
        project_id: The Spectrum project id.
        project_secret: The Spectrum project secret.
        phone_number: The phone number to match, in any formatting.

    Returns:
        The matching user dict, or ``None`` if the number is unregistered.
    """

    target = _normalize_phone(phone_number)

    for user in list_users(project_id, project_secret):
        if _normalize_phone(user.get("phoneNumber") or "") == target:
            return user

    return None


def create_user(
    project_id: str,
    project_secret: str,
    *,
    phone_number: str,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    email: Optional[str] = None,
    send_invite: bool = False,
) -> Dict[str, Any]:
    """POST Spectrum Cloud ``/projects/{id}/users/`` and return the new user.

    Args:
        project_id: The Spectrum project id.
        project_secret: The Spectrum project secret.
        phone_number: The E.164 number to register as a shared user.
        first_name: Optional display first name.
        last_name: Optional display last name.
        email: Optional contact email.
        send_invite: Accepted for signature compatibility; Spectrum shared-user
            creation ignores it, which is logged at debug level.

    Returns:
        The created user dict.

    Raises:
        ValueError: If ``phone_number`` is not in E.164 form.
        RuntimeError: If ``httpx`` is missing, the API errors, or the response
            has no usable user object.
    """

    if httpx is None:
        raise RuntimeError("httpx is required for Photon user creation")

    if not E164_RE.match(phone_number):
        raise ValueError(f"phone_number must be E.164 (e.g. +15551234567); got {phone_number!r}")

    url = f"{_spectrum_host()}/projects/{project_id}/users/"

    body: Dict[str, Any] = {"type": "shared", "phoneNumber": phone_number}

    if send_invite:
        logger.debug("photon: send_invite is ignored by Spectrum shared-user creation")

    if first_name:
        body["firstName"] = first_name

    if last_name:
        body["lastName"] = last_name

    if email:
        body["email"] = email

    resp = httpx.post(
        url,
        json=body,
        headers=_basic(project_id, project_secret),
        timeout=30.0,
    )

    _raise_for_status(resp, "create-user")

    data = resp.json() or {}

    if data.get("error"):
        raise RuntimeError(f"Photon create-user failed: {data['error']}")

    user = data.get("user") or data.get("data") or data

    if isinstance(user, dict):
        return user

    raise RuntimeError("Photon create-user returned an unexpected response")


def register_user_if_absent(
    project_id: str,
    project_secret: str,
    *,
    phone_number: str,
    first_name: Optional[str] = None,
    last_name: Optional[str] = None,
    email: Optional[str] = None,
) -> Tuple[Dict[str, Any], bool]:
    """Idempotently register a Spectrum user.

    Returns ``(user, created)`` -- ``created`` is ``False`` when a user with
    the same phone number already exists (the official CLI does no dedup, so we
    add it here to make ``setup`` safely re-runnable).

    Args:
        project_id: The Spectrum project id.
        project_secret: The Spectrum project secret.
        phone_number: The E.164 number to register.
        first_name: Optional display first name.
        last_name: Optional display last name.
        email: Optional contact email.

    Returns:
        A ``(user_dict, created)`` tuple where ``created`` reports whether this
        call performed the registration.
    """

    existing = find_user_by_phone(project_id, project_secret, phone_number)

    if existing is not None:
        return existing, False

    user = create_user(
        project_id,
        project_secret,
        phone_number=phone_number,
        first_name=first_name,
        last_name=last_name,
        email=email,
    )

    return user, True


def user_assigned_line(user: Optional[Dict[str, Any]]) -> Optional[str]:
    """Return the iMessage number a Spectrum user is assigned to text on.

    This is the user's ``assignedPhoneNumber`` (the dashboard's "TEXTS ON"
    column) -- i.e. the number to text to reach the agent, as opposed to the
    user's own ``phoneNumber``. On shared-number plans there is no dedicated
    entry in ``/lines``, so this per-user field is the source of truth.

    Args:
        user: The Spectrum user dict, or ``None``.

    Returns:
        The assigned number, or ``None`` when unset (e.g. a freshly created,
        not-yet-assigned user).
    """

    if not user:
        return None

    val = user.get("assignedPhoneNumber")

    return str(val) if val else None


def load_user_numbers() -> Tuple[Optional[str], Optional[str]]:
    """Return ``(operator_phone_number, assigned_phone_number)`` for status.

    Reads ``credential_pool.photon_user`` from auth.json; when the operator
    number is missing it is inferred from the Photon env settings.

    Returns:
        A ``(operator_phone, assigned_line)`` tuple with ``None`` slots.
    """

    auth = _load_auth()

    user_entries = auth.get("credential_pool", {}).get("photon_user") or []

    if isinstance(user_entries, list) and user_entries:
        entry = user_entries[0] or {}

        if isinstance(entry, dict):
            phone = entry.get("phone_number") or entry.get("phoneNumber")

            assigned = entry.get("assigned_phone_number") or entry.get("assignedPhoneNumber")

            if phone or assigned:
                return (
                    str(phone) if phone else _configured_operator_phone(),
                    str(assigned) if assigned else None,
                )

    return _configured_operator_phone(), None


def refresh_user_numbers(
    project_id: str,
    project_secret: str,
) -> Tuple[Optional[str], Optional[str]]:
    """Refresh cached user numbers from Photon without provisioning anything.

    Locates the operator's Spectrum user by the stored phone number (or the
    sole project user when none is stored), prefers the live dashboard phone
    number when it is well formed, and falls back to the assigned iMessage
    line lookup when the user record has no assigned number. Results are cached
    via ``store_user_numbers``.

    Args:
        project_id: The Spectrum project id.
        project_secret: The Spectrum project secret.

    Returns:
        The refreshed ``(operator_phone, assigned_line)`` pair.
    """

    phone, cached_assigned = load_user_numbers()

    user: Optional[Dict[str, Any]] = None

    if phone:
        user = find_user_by_phone(project_id, project_secret, phone)

    else:
        users = list_users(project_id, project_secret)

        if len(users) == 1:
            user = users[0]

    user_id = None

    assigned: Optional[str] = cached_assigned

    if user:
        user_id = user.get("id")

        dashboard_phone = _normalize_phone(str(user.get("phoneNumber") or ""))

        if E164_RE.match(dashboard_phone):
            phone = dashboard_phone

        assigned = user_assigned_line(user)

    dashboard_id = load_dashboard_project_id()

    if not assigned:
        dashboard_token = load_photon_token()

        if dashboard_token and dashboard_id:
            try:
                line = get_imessage_line(
                    dashboard_token,
                    dashboard_id,
                    create_if_missing=False,
                )

            except Exception as e:
                logger.debug("photon: could not refresh iMessage line for status: %s", e)

            else:
                if line and line.get("phoneNumber"):
                    assigned = str(line["phoneNumber"])

    store_user_numbers(
        phone_number=phone,
        assigned_phone_number=assigned,
        user_id=str(user_id) if user_id else None,
        dashboard_project_id=dashboard_id,
    )

    return phone, assigned


def _configured_operator_phone() -> Optional[str]:
    """Infer the operator's E.164 number from existing Photon env settings.

    Tries ``PHOTON_HOME_CHANNEL`` first, then accepts ``PHOTON_ALLOWED_USERS``
    only when it contains exactly one well-formed number, so an ambiguous
    allowlist is never guessed at.

    Returns:
        The inferred operator number, or ``None`` when it cannot be determined.
    """

    home = _get_config_env_value("PHOTON_HOME_CHANNEL")

    if home:
        normalized = _normalize_phone(home)

        if E164_RE.match(normalized):
            return normalized

    allowed = _get_config_env_value("PHOTON_ALLOWED_USERS")

    if not allowed:
        return None

    candidates = []

    for part in re.split(r"[,\s]+", allowed):
        normalized = _normalize_phone(part)

        if E164_RE.match(normalized):
            candidates.append(normalized)

    if len(candidates) == 1:
        return candidates[0]

    return None


def _get_config_env_value(key: str) -> Optional[str]:
    """Read a config environment value through Encre's config store.

    Goes via ``encre.config.get_env_value`` rather than ``os.getenv`` so values
    written by ``save_env_value`` to the active profile's ``.env`` are picked up
    without a process restart.

    Args:
        key: The environment variable name to read.

    Returns:
        The configured value, or ``None`` when it is unset.
    """

    from encre.pluginapi.system import get_env_value

    return get_env_value(key)


# ---------------------------------------------------------------------------

# Dashboard API: iMessage lines (the assigned number inventory)


def list_lines(token: str, project_id: str) -> List[Dict[str, Any]]:
    """GET ``/api/projects/{id}/lines`` -> ``[{id, platform, phoneNumber, status}]``.

    Args:
        token: The bearer token to authenticate with.
        project_id: The project whose lines are listed.

    Returns:
        The list of provisioned line dicts.

    Raises:
        RuntimeError: If ``httpx`` is not installed.
    """

    if httpx is None:
        raise RuntimeError("httpx is required for Photon")

    url = f"{_dashboard_host()}/api/projects/{project_id}/lines"

    resp = httpx.get(url, headers=_bearer(token), timeout=30.0)

    resp.raise_for_status()

    return _unwrap_list(resp.json())


def add_line(
    token: str,
    project_id: str,
    *,
    platform: str = "imessage",
) -> Dict[str, Any]:
    """POST ``/api/projects/{id}/lines`` to provision a new line.

    Args:
        token: The bearer token to authenticate with.
        project_id: The project the line is added to.
        platform: The messaging platform to provision (default ``imessage``).

    Returns:
        The created line dict (unwrapped from the ``line`` key when present).

    Raises:
        RuntimeError: If ``httpx`` is missing or the API reports an error.
    """

    if httpx is None:
        raise RuntimeError("httpx is required for Photon")

    url = f"{_dashboard_host()}/api/projects/{project_id}/lines"

    resp = httpx.post(
        url,
        json={"platform": platform},
        headers=_bearer(token),
        timeout=30.0,
    )

    resp.raise_for_status()

    data = resp.json() or {}

    if data.get("error"):
        raise RuntimeError(f"Photon add-line failed: {data['error']}")

    return data.get("line") or data


def get_imessage_line(
    token: str,
    project_id: str,
    *,
    create_if_missing: bool = True,
) -> Optional[Dict[str, Any]]:
    """Return the project's iMessage line (the number to text the agent).

    If none exists and ``create_if_missing`` is set, provision one. Returns
    ``None`` if there is no line and provisioning failed or was not requested.

    Args:
        token: The bearer token to authenticate with.
        project_id: The project to look up.
        create_if_missing: Whether to provision a line when none exists.

    Returns:
        The iMessage line dict, or ``None`` when unavailable.
    """

    for line in list_lines(token, project_id):
        if (line.get("platform") or "").lower() == "imessage":
            return line

    if create_if_missing:
        try:
            return add_line(token, project_id, platform="imessage")

        except Exception as e:
            logger.warning("photon: could not auto-provision iMessage line: %s", e)

            return None

    return None


# ---------------------------------------------------------------------------

# Credential status (display-only -- never emits raw secret material)


def print_credential_summary(emit: Any = print) -> None:
    """Pretty-print the credential status table via the *emit* callback.

    Every secret-bearing read is reduced to a display literal inside this
    function (``"ok: stored"`` / ``"ok: missing"`` / a non-secret id); the
    callback only ever receives the assembled banner string, so no tainted
    value escapes into the caller's scope.

    Args:
        emit: Callable receiving the rendered banner text (defaults to ``print``).
    """

    labels: Dict[str, str] = {}

    labels["device_token"] = "✅stored" if load_photon_token() else "✅missing (run `encre photon setup`)"

    sid, sec = load_project_credentials()

    # Dashboard id and Spectrum id are the same value now, so there is a single
    # project id to show.

    labels["project_id"] = sid if sid else "✅missing"

    labels["project_key"] = "✅stored" if sec else "✅missing"

    phone, assigned = load_user_numbers()

    labels["phone_number"] = phone if phone else "✅missing (run `encre photon setup --phone ...`)"

    labels["assigned_phone_number"] = assigned if assigned else "✅missing (run `encre photon setup`)"

    rows = [
        "Photon iMessage status",
        "──────────────────────",
        "  device token        : " + labels["device_token"],
        "  project id          : " + labels["project_id"],
        "  project secret      : " + labels["project_key"],
        "  my number           : " + labels["phone_number"],
        "  assigned number     : " + labels["assigned_phone_number"],
    ]

    emit("\n".join(rows))


def credential_summary() -> Dict[str, str]:
    """Return a fully pre-formatted credential status dict (no raw secrets).

    Each value is built by a dedicated cell formatter so secret material never
    escapes to callers -- only display literals and non-secret ids are returned.

    Returns:
        A mapping of status label to rendered display string.
    """

    def _present_token() -> str:
        """Format the device-token status cell for the credential summary.

        Returns a checkmark-plus-stored string when a device token is present,
        otherwise a cross-plus-missing marker pointing at ``encre photon setup``.
        Called by ``credential_summary``; only display-safe text is returned --
        the raw bearer token never escapes to callers.

        Returns:
            The rendered device-token status cell.
        """

        return "✅stored" if load_photon_token() else "✅missing (run `encre photon setup`)"

    def _present_project_id() -> str:
        """Format the project-id cell for the credential summary.

        Returns the unified project id, or a missing-marker when none is
        stored. With the dashboard/Spectrum ids unified a single id is enough to
        display, so only one ``sid`` is exposed.

        Returns:
            The project id, or the missing-marker text.
        """

        sid, _sec = load_project_credentials()

        return sid or "✅missing"

    def _present_secret() -> str:
        """Format the project-secret cell for the credential summary.

        Returns a checkmark-plus-stored string when a project secret is
        present, otherwise a cross-plus-missing marker. Never returns the
        secret value itself -- status output is display-only.

        Returns:
            The rendered project-secret status cell.
        """

        _sid, sec = load_project_credentials()

        return "✅stored" if sec else "✅missing"

    def _present_phone() -> str:
        """Format the operator phone-number cell for the credential summary.

        Returns the operator's E.164 number, or a missing-marker pointing at
        ``encre photon setup --phone ...`` when the operator has not been
        recorded yet. This is the operator's own number, not the iMessage line
        the agent texts from.

        Returns:
            The operator number, or the missing-marker text.
        """

        phone, _assigned = load_user_numbers()

        return phone or "✅missing (run `encre photon setup --phone ...`)"

    def _present_assigned_phone() -> str:
        """Format the assigned-phone-number cell for the credential summary.

        Returns the iMessage number the agent texts from, or a missing-marker
        pointing at ``encre photon setup``. Never returns the operator's own
        phone -- that one is surfaced by ``_present_phone``.

        Returns:
            The assigned number, or the missing-marker text.
        """

        _phone, assigned = load_user_numbers()

        return assigned or "✅missing (run `encre photon setup`)"

    return {
        "device_token": _present_token(),
        "project_id": _present_project_id(),
        "project_key": _present_secret(),
        "phone_number": _present_phone(),
        "assigned_phone_number": _present_assigned_phone(),
    }
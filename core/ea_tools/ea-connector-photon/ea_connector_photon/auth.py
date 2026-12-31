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

This module talks to Photon's **Stable 1.0** management APIs. Every management
operation -- device login, project lookup/creation, project secret rotation,
user registration, and the iMessage line listing -- goes through the two
official HTTP surfaces:

    Dashboard API   https://app.photon.codes/api/...
                    OAuth 2.0 device flow, Bearer access token
    Spectrum API    https://spectrum.photon.codes/projects/{id}/...
                    HTTP Basic auth with projectId:projectSecret

References:
    * https://photon.codes/docs/api-reference/introduction
    * https://photon.codes/docs/legacy/cli/authentication
    * https://photon.codes/docs/api-reference/oauth

A Photon project has a single identifier: the dashboard ``id`` is the Spectrum
Cloud project id. The TypeScript ``spectrum-ts`` SDK (driven by the Node
sidecar at runtime) authenticates to Spectrum Cloud with the
``(projectId, projectSecret)`` pair, which Encre persists as
``PHOTON_PROJECT_ID`` / ``PHOTON_PROJECT_SECRET``.

Credential storage mirrors the other Encre channels:

    * runtime SDK creds  -> env store (``PHOTON_PROJECT_ID``, ``PHOTON_PROJECT_SECRET``)
      via ``save_env_value``
    * management metadata -> ``<data dir>/gateway/connectors/photon/auth.json``
      under ``credential_pool.photon`` (device token),
      ``credential_pool.photon_project`` (project id/secret/name), and
      ``credential_pool.photon_user`` (operator number + assigned text line)
"""

import json
import re
import time
import webbrowser
from base64 import b64encode
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx

from encre.pluginapi.fs import makedirs, write_text
from encre.pluginapi.system import encrypt, get_data_dir, get_env_value, read_json, save_env_value
from encre.pluginapi.system import get_logger

logger = get_logger(__name__)


class PhotonDashboardAuthError(RuntimeError):
    """Error raised when Photon rejects a device-flow token for the Dashboard API.

    Distinguishes "Photon gave us a token that the project APIs do not accept"
    from a generic HTTP failure so callers can present a precise setup hint.
    """


# ---------------------------------------------------------------------------
# Module-wide constants: device-flow client identity, hosts, defaults.
# ---------------------------------------------------------------------------

# Hosted Photon allowlists device clients on the device-code endpoint -- an
# unregistered client_id is rejected with `400 {"error":"invalid_client"}`.
# Reuse Photon's published CLI device client until the Dashboard API registers
# Encre as its own client_id.
DEFAULT_CLIENT_ID = "photon-cli"
DEFAULT_SCOPE = "openid profile email"

DEFAULT_DASHBOARD_HOST = "https://app.photon.codes"
DEFAULT_SPECTRUM_HOST = "https://spectrum.photon.codes"

DEFAULT_PROJECT_NAME = "Encre Agent"

# Polling defaults per RFC 8628. Photon overrides them via `interval` /
# `expires_in` in the device-code response, and those values take precedence.
DEFAULT_POLL_INTERVAL = 5
DEFAULT_POLL_TIMEOUT = 1800

E164_RE = re.compile(r"^\+[1-9]\d{6,14}$")


# ---------------------------------------------------------------------------
# auth.json helpers -- shared with the rest of Encre.
# ---------------------------------------------------------------------------


def _auth_json_path() -> Path:
    """Resolve ``<data dir>/gateway/connectors/photon/auth.json`` for the
    currently active Encre profile.

    Returns:
        The ``Path`` to the encrypted ``auth.json`` credential store.
    """

    return Path(get_data_dir()) / "gateway" / "connectors" / "photon" / "auth.json"


def _load_auth() -> Dict[str, Any]:
    """Read the connector ``auth.json`` and return the parsed credential dict.

    A missing, undecryptable, or malformed file yields an empty dict.

    Returns:
        The decoded credential dict, or ``{}`` when nothing usable was read.
    """

    path = _auth_json_path()

    if not path.exists():
        return {}

    try:
        data = read_json(path, default={})
    except (OSError, ValueError) as exc:
        logger.warning("photon: could not read %s: %s", path, exc)
        return {}

    return data if isinstance(data, dict) else {}


def _save_auth(data: Dict[str, Any]) -> None:
    """Encrypt and atomically persist ``data`` to ``auth.json``.

    Args:
        data: The full credential dict to store (replaces the file).
    """

    path = _auth_json_path()
    makedirs(path.parent)
    write_text(path, encrypt(json.dumps(data, indent=2, sort_keys=True)))


def load_photon_token() -> Optional[str]:
    """Return the device-flow bearer token stored by ``login_device_flow``.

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

    legacy = auth.get("providers", {}).get("photon", {})
    if isinstance(legacy, dict) and legacy.get("access_token"):
        return str(legacy["access_token"])

    return None


def store_photon_token(token: str) -> None:
    """Persist a dashboard bearer token under ``credential_pool.photon``.

    Args:
        token: The device-flow bearer token to store.
    """

    auth = _load_auth()
    auth.setdefault("credential_pool", {})["photon"] = [{"access_token": token, "issued_at": int(time.time())}]
    _save_auth(auth)


def load_project_credentials() -> Tuple[Optional[str], Optional[str]]:
    """Return the runtime SDK creds ``(project_id, project_secret)``.

    Precedence: the env store (``PHOTON_PROJECT_ID`` /
    ``PHOTON_PROJECT_SECRET``), then ``auth.json`` for offline use. The id is
    the unified project id (dashboard id == Spectrum project id).

    Returns:
        A ``(project_id, project_secret)`` tuple with ``None`` for either slot
        when it is unavailable.
    """

    env_id = get_env_value("PHOTON_PROJECT_ID")
    env_sec = get_env_value("PHOTON_PROJECT_SECRET")

    if env_id and env_sec:
        return env_id, env_sec

    auth = _load_auth()
    proj = auth.get("credential_pool", {}).get("photon_project") or []

    if isinstance(proj, list) and proj and isinstance(proj[0], dict):
        entry = proj[0]
        # Records written without a spectrum id carry it under "project_id".
        sid = entry.get("spectrum_project_id") or entry.get("project_id")
        return (env_id or sid, env_sec or entry.get("project_secret"))

    return env_id, env_sec


def load_dashboard_project_id() -> Optional[str]:
    """Return the project id used for management API calls.

    The dashboard id and the Spectrum id are the same value, so the stored
    ``spectrum_project_id`` is preferred over legacy keys.

    Returns:
        The dashboard project id, or ``None`` when nothing is configured.
    """

    env_id = get_env_value("PHOTON_PROJECT_ID")
    if env_id:
        return env_id

    auth = _load_auth()
    proj = auth.get("credential_pool", {}).get("photon_project") or []

    if isinstance(proj, list) and proj and isinstance(proj[0], dict):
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
    """Persist project credentials to the env store (runtime) and auth.json.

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
    """Persist non-secret Photon user numbers for offline status output.

    No-op when neither phone number is supplied.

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
    """Write the SDK creds to the env store and expose them in ``os.environ``.

    Failures are logged, never raised: the auth.json copy still holds the
    credentials.

    Args:
        spectrum_project_id: Value written to ``PHOTON_PROJECT_ID``.
        project_secret: Value written to ``PHOTON_PROJECT_SECRET``.
    """

    try:
        save_env_value("PHOTON_PROJECT_ID", spectrum_project_id)
        save_env_value("PHOTON_PROJECT_SECRET", project_secret)
    except Exception as exc:
        logger.warning("photon: could not persist project creds: %s", exc)


# ---------------------------------------------------------------------------
# Device login flow (RFC 8628)
# ---------------------------------------------------------------------------


@dataclass
class DeviceCode:
    """RFC 8628 device-flow artifacts returned by ``/api/auth/device/code``.

    Attributes:
        device_code: Server-side code submitted to ``/api/auth/device/token``.
        user_code: Human code shown to the operator at ``verification_uri``.
        verification_uri: Base verification URL, always present.
        verification_uri_complete: Full verification URL with the code
            pre-filled; falls back to ``verification_uri`` when omitted.
        expires_in: Lifetime of both codes, in seconds.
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

    Attributes:
        source: Which response key or header the value came from.
        token: The cleaned bearer token string.
    """

    source: str
    token: str


def _dashboard_host() -> str:
    """Return the Dashboard API base URL (no trailing slash).

    ``PHOTON_API_HOST`` (the official Photon CLI override) replaces the default
    ``https://app.photon.codes`` so self-hosted Photon installs can point at
    their own endpoint.

    Returns:
        The trailing-slash-free Dashboard base URL.
    """

    return (get_env_value("PHOTON_API_HOST") or DEFAULT_DASHBOARD_HOST).rstrip("/")


def _spectrum_host() -> str:
    """Return the Spectrum Cloud API base URL (no trailing slash).

    ``PHOTON_SPECTRUM_HOST`` overrides the default ``spectrum.photon.codes``.

    Returns:
        The trailing-slash-free Spectrum Cloud base URL.
    """

    return (get_env_value("PHOTON_SPECTRUM_HOST") or DEFAULT_SPECTRUM_HOST).rstrip("/")


def _bearer(token: str) -> Dict[str, str]:
    """Build the ``Authorization: Bearer <token>`` header for Dashboard calls.

    Args:
        token: The device-flow bearer token to authenticate with.

    Returns:
        A single-key header mapping for ``httpx`` calls.
    """

    return {"Authorization": f"Bearer {token}"}


def _basic(project_id: str, project_secret: str) -> Dict[str, str]:
    """Build the ``Authorization: Basic <b64>`` header for Spectrum Cloud calls.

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

    Tries JSON keys ``error``, ``message``, and ``detail`` in order, then falls
    back to a ``sort_keys`` JSON dump capped at 500 characters, and finally to
    the raw ``resp.text``. Always returns a string and never raises.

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
    """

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
    ``authorization_pending`` keeps the interval, ``slow_down`` adds 5s, HTTP
    429 adds 10s, and ``access_denied`` / ``expired_token`` abort.

    The bearer token comes from the response body's top-level
    ``access_token`` (better-auth device-grant shape), with
    ``session.access_token`` and the ``set-auth-token`` header kept as
    fallbacks for API drift.

    Args:
        code: The device-code artifacts to poll with.
        client_id: Device client id registered with Photon.
        timeout: Absolute wait budget in seconds; defaults to ``code.expires_in``.
        interval: Poll interval override in seconds; defaults to ``code.interval``.
        on_pending: Callback invoked on each pending/slow-down response.

    Returns:
        The bearer token once the device flow completes.

    Raises:
        RuntimeError: If the flow is denied, expired, or the response carries
            no usable token candidate.
        TimeoutError: If the wait budget elapses without approval.
    """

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
        except httpx.RequestError as exc:
            logger.warning("photon: device-token poll failed: %s", exc)
            continue

        if resp.status_code == 200:
            body: Dict[str, Any] = {}
            try:
                decoded = resp.json() or {}
                body = decoded if isinstance(decoded, dict) else {}
            except (TypeError, ValueError):
                body = {}

            candidates = _device_response_token_candidates(body, headers=getattr(resp, "headers", {}))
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
                decoded = resp.json() or {}
                body = decoded if isinstance(decoded, dict) else {}
            except (TypeError, ValueError):
                body = {}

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
            "photon: device-token unexpected status %s: %s",
            resp.status_code,
            (resp.text or "")[:200],
        )

    raise TimeoutError("Photon device login timed out")


def _device_response_token_candidates(
    body: Dict[str, Any],
    *,
    headers: Optional[Any] = None,
) -> List[_DeviceTokenCandidate]:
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

    candidates: List[_DeviceTokenCandidate] = []
    seen: set[str] = set()

    def add(source: str, value: Any) -> None:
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

    Args:
        path: API path such as ``"/api/auth/get-session"``.
        token: The bearer token to send.

    Returns:
        The raw ``httpx.Response`` for the caller to inspect.
    """

    url = f"{_dashboard_host()}{path}"
    return httpx.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=30.0)


def validate_photon_token(token: str) -> Dict[str, Any]:
    """Verify a device-flow token is usable for dashboard project APIs.

    Validates against ``/api/auth/get-session`` and ``/api/projects/`` so we
    fail loudly at login instead of saving a token that 404s/401s downstream.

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


def _validated_dashboard_token(candidates: List[_DeviceTokenCandidate]) -> str:
    """Return the first candidate token that passes dashboard validation.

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
            target = code.verification_uri_complete or code.verification_uri
            webbrowser.open(target, new=2)
        except Exception:
            pass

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
    """

    url = f"{_dashboard_host()}/api/auth/get-session"
    resp = httpx.get(url, headers=_bearer(token), timeout=30.0)
    resp.raise_for_status()
    return resp.json() or {}


# ---------------------------------------------------------------------------
# Dashboard API: projects
# ---------------------------------------------------------------------------


def _unwrap_list(data: Any) -> List[Dict[str, Any]]:
    """Unwrap a list-shaped API response into ``List[Dict[str, Any]]``.

    Photon APIs return list endpoints either bare or nested under one of
    several envelope keys (``data``, ``projects``, ``users``, ``lines``,
    ``items``) at up to two levels deep. Returns an empty list when no list is
    found so callers can iterate without a guard.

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
    """GET ``/api/projects/`` -- return the caller's projects.

    Args:
        token: The bearer token to authenticate with.

    Returns:
        The list of project dicts visible to the token.
    """

    url = f"{_dashboard_host()}/api/projects/"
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
        if isinstance(proj, dict) and (proj.get("name") or "").strip().lower() == target:
            return proj
    return None


def create_project(
    token: str,
    *,
    name: str = DEFAULT_PROJECT_NAME,
    location: str = "United States",
) -> Dict[str, Any]:
    """POST ``/api/projects/`` and return the created project payload.

    Args:
        token: The bearer token to authenticate with.
        name: Name of the project to create.
        location: Deployment region label for the new project.

    Returns:
        The decoded project payload, including its ``id``.

    Raises:
        RuntimeError: If the API reports an error or no project id comes back.
    """

    url = f"{_dashboard_host()}/api/projects/"
    body: Dict[str, Any] = {
        "name": name,
        "location": location,
        "template": False,
        "observability": False,
    }

    resp = httpx.post(url, json=body, headers=_bearer(token), timeout=30.0)
    resp.raise_for_status()
    data = resp.json() or {}

    error = data.get("error") or data.get("message")
    if error:
        raise RuntimeError(f"Photon create-project failed: {error}")

    if not data.get("id"):
        raise RuntimeError("Photon create-project did not return a project id")

    return data


def regenerate_project_secret(token: str, project_id: str) -> str:
    """POST ``/api/projects/{id}/regenerate-secret`` -> the new project secret.

    Args:
        token: The bearer token to authenticate with.
        project_id: The project whose secret is rotated.

    Returns:
        The freshly generated project secret.

    Raises:
        RuntimeError: If the API reports an error or no ``projectSecret`` is
            returned.
    """

    url = f"{_dashboard_host()}/api/projects/{project_id}/regenerate-secret"
    resp = httpx.post(url, json={}, headers=_bearer(token), timeout=30.0)
    resp.raise_for_status()
    data = resp.json() or {}

    error = data.get("error") or data.get("message")
    if error:
        raise RuntimeError(f"Photon regenerate-secret failed: {error}")

    secret = data.get("projectSecret")
    if not secret:
        raise RuntimeError("Photon regenerate-secret returned no projectSecret")

    return str(secret)


# ---------------------------------------------------------------------------
# Spectrum API: users
# ---------------------------------------------------------------------------


def _normalize_phone(phone: str) -> str:
    """Reduce a phone string to ``+`` and digits for dedup comparison.

    Args:
        phone: The raw phone string as supplied by the caller or the API.

    Returns:
        Only the leading ``+`` and the digits of the input.
    """

    return re.sub(r"[^\d+]", "", phone or "")


def _spectrum_envelope_error(data: Any) -> Optional[str]:
    """Return Spectrum API's error message when it reports failure.

    Spectrum responses use the ``{"succeed": bool, "message": str}`` envelope;
    a ``succeed: false`` body is a failure even when HTTP status is 200.

    Args:
        data: The decoded JSON body of a Spectrum API call.

    Returns:
        The error message when ``succeed`` is explicitly ``False``, else ``None``.
    """

    if isinstance(data, dict) and data.get("succeed") is False:
        return str(data.get("message") or data.get("error") or "request failed")
    return None


def list_users(project_id: str, project_secret: str) -> List[Dict[str, Any]]:
    """GET Spectrum Cloud ``/projects/{id}/users/`` -> the project's users.

    Args:
        project_id: The Spectrum project id, used as the Basic username.
        project_secret: The Spectrum project secret, used as the Basic password.

    Returns:
        The list of ``SpectrumUser`` dicts in the project.
    """

    url = f"{_spectrum_host()}/projects/{project_id}/users/"
    resp = httpx.get(url, headers=_basic(project_id, project_secret), timeout=30.0)
    _raise_for_status(resp, "list-users")
    data = resp.json() or {}

    error = _spectrum_envelope_error(data)
    if error:
        raise RuntimeError(f"Photon list-users failed: {error}")

    return _unwrap_list(data)


def find_user_by_phone(
    project_id: str,
    project_secret: str,
    phone_number: str,
) -> Optional[Dict[str, Any]]:
    """Return an existing Spectrum user with the given phone number, or ``None``.

    Args:
        project_id: The Spectrum project id.
        project_secret: The Spectrum project secret.
        phone_number: The phone number to match, in any formatting.

    Returns:
        The matching user dict, or ``None`` if the number is unregistered.
    """

    target = _normalize_phone(phone_number)
    for user in list_users(project_id, project_secret):
        if isinstance(user, dict) and _normalize_phone(user.get("phoneNumber") or "") == target:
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
) -> Dict[str, Any]:
    """POST Spectrum Cloud ``/projects/{id}/users/`` and return the new user.

    Args:
        project_id: The Spectrum project id.
        project_secret: The Spectrum project secret.
        phone_number: The E.164 number to register as a shared user.
        first_name: Optional display first name.
        last_name: Optional display last name.
        email: Optional contact email.

    Returns:
        The created user dict.

    Raises:
        ValueError: If ``phone_number`` is not in E.164 form.
        RuntimeError: If the API errors or the response has no usable user
            object.
    """

    if not E164_RE.match(phone_number):
        raise ValueError(f"phone_number must be E.164 (e.g. +15551234567); got {phone_number!r}")

    url = f"{_spectrum_host()}/projects/{project_id}/users/"
    body: Dict[str, Any] = {"type": "shared", "phoneNumber": phone_number}
    if first_name:
        body["firstName"] = first_name
    if last_name:
        body["lastName"] = last_name
    if email:
        body["email"] = email

    resp = httpx.post(url, json=body, headers=_basic(project_id, project_secret), timeout=30.0)
    _raise_for_status(resp, "create-user")
    data = resp.json() or {}

    error = _spectrum_envelope_error(data)
    if error:
        raise RuntimeError(f"Photon create-user failed: {error}")

    user = data.get("data") if isinstance(data, dict) else None
    if not isinstance(user, dict):
        user = data.get("user") if isinstance(data, dict) else None
    if not isinstance(user, dict):
        user = data if isinstance(data, dict) else None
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
    column) -- the number to text to reach the agent, as opposed to the user's
    own ``phoneNumber``. On shared-number plans there is no dedicated entry in
    ``/lines``, so this per-user field is the source of truth.

    Args:
        user: The Spectrum user dict, or ``None``.

    Returns:
        The assigned number, or ``None`` when unset.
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
        if len(users) == 1 and isinstance(users[0], dict):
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
            except Exception as exc:
                logger.debug("photon: could not refresh iMessage line for status: %s", exc)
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
    only when it contains exactly one well-formed number.

    Returns:
        The inferred operator number, or ``None`` when it cannot be determined.
    """

    home = get_env_value("PHOTON_HOME_CHANNEL")
    if home:
        normalized = _normalize_phone(home)
        if E164_RE.match(normalized):
            return normalized

    allowed = get_env_value("PHOTON_ALLOWED_USERS")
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


# ---------------------------------------------------------------------------
# Dashboard API: iMessage lines (the assigned number inventory)
# ---------------------------------------------------------------------------


def list_lines(token: str, project_id: str) -> List[Dict[str, Any]]:
    """GET ``/api/projects/{id}/lines`` -> ``[{id, platform, phoneNumber, status}]``.

    Args:
        token: The bearer token to authenticate with.
        project_id: The project whose lines are listed.

    Returns:
        The list of provisioned line dicts.
    """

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
    """

    url = f"{_dashboard_host()}/api/projects/{project_id}/lines"
    resp = httpx.post(url, json={"platform": platform}, headers=_bearer(token), timeout=30.0)
    resp.raise_for_status()
    data = resp.json() or {}

    error = data.get("error") or data.get("message")
    if error:
        raise RuntimeError(f"Photon add-line failed: {error}")

    return data.get("line") or data


def get_imessage_line(
    token: str,
    project_id: str,
    *,
    create_if_missing: bool = True,
) -> Optional[Dict[str, Any]]:
    """Return the project's iMessage line (the number to text the agent).

    If none exists and ``create_if_missing`` is set, provision one.

    Args:
        token: The bearer token to authenticate with.
        project_id: The project to look up.
        create_if_missing: Whether to provision a line when none exists.

    Returns:
        The iMessage line dict, or ``None`` when unavailable.
    """

    for line in list_lines(token, project_id):
        if isinstance(line, dict) and (line.get("platform") or "").lower() == "imessage":
            return line

    if create_if_missing:
        try:
            return add_line(token, project_id, platform="imessage")
        except Exception as exc:
            logger.warning("photon: could not auto-provision iMessage line: %s", exc)
            return None

    return None

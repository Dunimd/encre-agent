# `core/encre_agent/gateway/relay/auth.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.gateway.relay` |
| Size | 299 lines |
| Tag | — |
| `__all__` | — |
| Source | [auth.py](../../../../core/encre_agent/gateway/relay/auth.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `sign` | function | `def sign(payload: str, secret: str) -> str` | HMAC-SHA256 hex digest -- the connector's ``sign`` (relayAuthToken.ts). | PUBLIC |
| `verify_signature` | function | `def verify_signature(payload: str, sig_hex: str, secrets: Sequence[str]) -> bool` | Check that *sig_hex* is a valid HMAC of *payload* under any *secret*. | PUBLIC |
| `make_token` | function | `def make_token(payload: str, secret: str, ttl_seconds: int=0) -> str` | Build a signed, optionally-expiring token -- the connector's ``makeToken``. | PUBLIC |
| `make_upgrade_token` | function | `def make_upgrade_token(gateway_id: str, secret: str, ttl_seconds: int=_DEFAULT_UPGRADE_TTL_SECONDS) -> str` | The WS-upgrade bearer token a gateway sends: ``payload = gateway_id``. | PUBLIC |
| `verify_token` | function | `def verify_token(token: str, secrets: Sequence[str]) -> Optional[str]` | Verify a token built by :func:`make_token`; return the payload or None. | PUBLIC |
| `verify_delivery_signature` | function | `def verify_delivery_signature(body_json: str, timestamp: Optional[str], signature: Optional[str], verify_keys: Sequence[str], max_skew_seconds: int=_DEFAULT_MAX_SKEW_SECONDS, *, now: Optional[int]=None) -> bool` | Verify a connector-to-gateway inbound delivery signature. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_DEFAULT_MAX_SKEW_SECONDS`, `_DEFAULT_UPGRADE_TTL_SECONDS`, `_hmac_hex`, `_delivery_payload`

## Module constants

| Name | Value |
|---|---|
| `DELIVERY_TS_HEADER` | `'x-relay-timestamp'` |
| `DELIVERY_SIG_HEADER` | `'x-relay-signature'` |
| `_DEFAULT_MAX_SKEW_SECONDS` | `300` |
| `_DEFAULT_UPGRADE_TTL_SECONDS` | `300` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_hmac_hex` | `def _hmac_hex(payload: str, secret: str) -> str` | HMAC-SHA256 hex digest of *payload* under *secret* (UTF-8). | INTERNAL |
| `sign` | `def sign(payload: str, secret: str) -> str` | HMAC-SHA256 hex digest -- the connector's ``sign`` (relayAuthToken.ts). | PUBLIC |
| `verify_signature` | `def verify_signature(payload: str, sig_hex: str, secrets: Sequence[str]) -> bool` | Check that *sig_hex* is a valid HMAC of *payload* under any *secret*. | PUBLIC |
| `make_token` | `def make_token(payload: str, secret: str, ttl_seconds: int=0) -> str` | Build a signed, optionally-expiring token -- the connector's ``makeToken``. | PUBLIC |
| `make_upgrade_token` | `def make_upgrade_token(gateway_id: str, secret: str, ttl_seconds: int=_DEFAULT_UPGRADE_TTL_SECONDS) -> str` | The WS-upgrade bearer token a gateway sends: ``payload = gateway_id``. | PUBLIC |
| `verify_token` | `def verify_token(token: str, secrets: Sequence[str]) -> Optional[str]` | Verify a token built by :func:`make_token`; return the payload or None. | PUBLIC |
| `_delivery_payload` | `def _delivery_payload(ts: int, body_json: str) -> str` | Signed material for an inbound delivery: ``f"{ts}.{body_json}"``. | INTERNAL |
| `verify_delivery_signature` | `def verify_delivery_signature(body_json: str, timestamp: Optional[str], signature: Optional[str], verify_keys: Sequence[str], max_skew_seconds: int=_DEFAULT_MAX_SKEW_SECONDS, *, now: Optional[int]=None) -> bool` | Verify a connector-to-gateway inbound delivery signature. | PUBLIC |

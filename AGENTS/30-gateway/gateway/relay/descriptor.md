# `core/encre_agent/gateway/relay/descriptor.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre_agent.gateway.relay` |
| Size | 198 lines |
| Tag | — |
| `__all__` | — |
| Source | [descriptor.py](../../../../core/encre_agent/gateway/relay/descriptor.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CapabilityDescriptor` | class | `class CapabilityDescriptor` | Immutable capability profile negotiated at relay handshake. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `CONTRACT_VERSION` | `1` |
| `DEFAULT_MAX_MESSAGE_LENGTH` | `4096` |

## Classes

### `CapabilityDescriptor`

Visibility: **PUBLIC** · Immutable capability profile negotiated at relay handshake.

| Field | Type | Default |
|---|---|---|
| `contract_version` | `int` | `` |
| `platform` | `str` | `` |
| `label` | `str` | `` |
| `max_message_length` | `int` | `` |
| `supports_draft_streaming` | `bool` | `` |
| `supports_edit` | `bool` | `` |
| `supports_threads` | `bool` | `` |
| `markdown_dialect` | `str` | `` |
| `len_unit` | `str` | `` |
| `emoji` | `str` | `'🔌'` |
| `platform_hint` | `str` | `''` |
| `pii_safe` | `bool` | `False` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_json` | `def to_json() -> str` | Serialize to a compact, stable JSON string for the handshake frame. | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialize to a dict for embedding in a larger frame. | PUBLIC |
| `from_json` | `@classmethod def from_json(raw: str) -> 'CapabilityDescriptor'` | Reconstruct from a JSON string; unknown keys are ignored (forward-compat). | PUBLIC |
| `from_dict` | `@classmethod def from_dict(d: dict[str, Any]) -> 'CapabilityDescriptor'` | Reconstruct from a dict; unknown keys are ignored, missing optionals are defaulted. | PUBLIC |

# `core/encre_agent/gateway/whatsapp_identity.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.gateway` |
| Size | 318 lines |
| Tag | — |
| `__all__` | — |
| Source | [whatsapp_identity.py](../../../core/encre_agent/gateway/whatsapp_identity.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `normalize_whatsapp_identifier` | function | `def normalize_whatsapp_identifier(value: str) -> str` | Strip WhatsApp JID/LID syntax down to its stable numeric identifier. | PUBLIC |
| `to_whatsapp_jid` | function | `def to_whatsapp_jid(value: str) -> str` | Normalize an *outbound* WhatsApp target to a bridge-safe JID. | PUBLIC |
| `expand_whatsapp_aliases` | function | `def expand_whatsapp_aliases(identifier: str) -> Set[str]` | Resolve WhatsApp phone/LID aliases via bridge session mapping files. | PUBLIC |
| `canonical_whatsapp_identifier` | function | `def canonical_whatsapp_identifier(identifier: str) -> str` | Return a stable WhatsApp sender identity across phone-JID/LID variants. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_SAFE_IDENTIFIER_RE` | `re.compile('^[A-Za-z0-9@.+\\-]+$')` |
| `_BARE_PHONE_RE` | `re.compile('^\\+?[\\d\\s().\\-]+$')` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `normalize_whatsapp_identifier` | `def normalize_whatsapp_identifier(value: str) -> str` | Strip WhatsApp JID/LID syntax down to its stable numeric identifier. | PUBLIC |
| `to_whatsapp_jid` | `def to_whatsapp_jid(value: str) -> str` | Normalize an *outbound* WhatsApp target to a bridge-safe JID. | PUBLIC |
| `expand_whatsapp_aliases` | `def expand_whatsapp_aliases(identifier: str) -> Set[str]` | Resolve WhatsApp phone/LID aliases via bridge session mapping files. | PUBLIC |
| `canonical_whatsapp_identifier` | `def canonical_whatsapp_identifier(identifier: str) -> str` | Return a stable WhatsApp sender identity across phone-JID/LID variants. | PUBLIC |

# `core/encre_agent/persona.py`

**Purpose** — Supply the product-layer persona implementations to the harness seams.

The harness owns only the injection points: `encre.kernel.services.set_persona_provider`
(agent identity files + user profile) and `encre.kernel.services.set_profile_provider`
(plugin SDK profile access). This module supplies the concrete encrypted implementations
from `encre_agent.soul.system` and `encre_agent.profile.system`, so the harness default remains
"no persona, nothing written to disk".

Registration happens when a product entry point is imported (`encre_agent.gateway.run` and
`encre_agent.server.session_manager`), before any `EncreAgent` is constructed.

| Field | Value |
|---|---|
| Package | `encre` |
| Tag | — |
| Source | [persona.py](../../core/encre_agent/persona.py) |

## Public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `install_persona_provider` | function | `def install_persona_provider() -> None` | Register the encrypted persona/profile factories with the harness (idempotent). | PUBLIC |

## Internal-only symbols

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `_build_persona` | function | `def _build_persona(memory_dir: str \| None=None) -> tuple[Any, Any]` | Construct and load the profile + soul systems for one agent. | INTERNAL |

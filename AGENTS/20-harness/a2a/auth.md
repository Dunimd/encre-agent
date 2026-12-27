# `harness/encre/a2a/auth.py`

**Purpose** — Authentication helpers for A2A clients and servers.

| Field | Value |
|---|---|
| Package | `harness.encre.a2a` |
| Size | 200 lines |
| Tag | — |
| `__all__` | A2ABearerAuth, A2AClientAuth, DEFAULT_A2A_CLIENT_TOKEN_ENV, DEFAULT_A2A_SERVER_TOKEN_ENV, build_server_auth |
| Source | [auth.py](../../../harness/encre/a2a/auth.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `A2ABearerAuth` | class | `class A2ABearerAuth` | Server-side bearer-token verifier (env token, static token or callable verifier). | PUBLIC |
| `A2AClientAuth` | class | `class A2AClientAuth` | Client auth facade delegated to `MCPAuthTokenProvider` (bearer env or OAuth2 client_credentials, refresh on 401). | PUBLIC |
| `build_server_auth` | function | `def build_server_auth(auth: Any) -> A2ABearerAuth \| None` | Normalize `create_a2a_app(auth=...)` input. | PUBLIC |
| `DEFAULT_A2A_CLIENT_TOKEN_ENV` | constant | `A2A_TOKEN` | Default client bearer env name. | PUBLIC |
| `DEFAULT_A2A_SERVER_TOKEN_ENV` | constant | `A2A_SERVER_TOKEN` | Default server bearer env name. | PUBLIC |

## Notes

- Secrets are read only from environment variables; an unset server secret fails closed (401).
- `MCPAuthTokenProvider` is reused rather than duplicated, so MCP and A2A share token caching and refresh semantics.
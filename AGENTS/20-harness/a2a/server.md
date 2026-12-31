# `harness/encre/a2a/server.py`

**Purpose** — Starlette A2A JSON-RPC + SSE server for Encre.

| Field | Value |
|---|---|
| Package | `harness.encre.a2a` |
| Size | 706 lines |
| Tag | — |
| `__all__` | AgentCard, create_agent_card, create_a2a_app |
| Source | [server.py](../../../harness/encre/a2a/server.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `create_a2a_app` | function | `def create_a2a_app(handler: TaskHandler \| None = None, *, card: AgentCard \| dict[str, Any], sdk_factory=None, store: A2ATaskStore \| None = None, auth: Any = None, extended_card: AgentCard \| dict[str, Any] \| None = None, push_sender: PushSender \| None = None, push_http_client: Any = None)` | Create a Starlette app speaking A2A JSON-RPC 2.0 and SSE. | PUBLIC |

## Routes and RPC methods

- `GET /.well-known/agent-card.json` (legacy `agent.json`): public Agent Card.
- `GET /.well-known/agent-card-extended.json`: authenticated extended Agent Card.
- `POST /` and `POST /rpc`: `message/send`, `message/stream`, `tasks/get`, `tasks/cancel`, `tasks/resubscribe`, `tasks/pushNotificationConfig/set`, `tasks/pushNotificationConfig/get`, `tasks/pushNotificationConfig/list`, `tasks/pushNotificationConfig/delete`, `agent/getAuthenticatedExtendedCard`.

## Behavior

- Uses `store` (default `InMemoryA2ATaskStore`) for tasks, SSE event logs and push configs; `FileA2ATaskStore` is durable across restarts.
- `auth` accepts `A2ABearerAuth`, dict, env-var name or callable verifier; unauthorized RPC/extended-card requests return HTTP 401 with `WWW-Authenticate: Bearer`.
- Non-terminal persisted tasks are marked `failed` on lifespan startup after a restart.
- Push notifications are scheduled on state transitions and delivered via `push_sender` or `send_push_notification`; failures are logged only.

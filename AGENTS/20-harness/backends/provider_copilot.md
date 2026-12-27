# `harness/encre/backends/provider_copilot.py`

**Purpose** — GitHub Copilot backend. Resolves a GitHub token (explicit, env, or
`gh auth token`), exchanges OAuth tokens for a short-lived Copilot API token,
and adds the mandatory Copilot headers. The model is supplied by the caller.

| Field | Value |
|---|---|
| Package | `encre` |
| `__all__` | GitHubCopilotBackend |
| Source | [provider_copilot.py](../../../harness/encre/backends/provider_copilot.py) |

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `GitHubCopilotBackend` | class | `class GitHubCopilotBackend(OpenAISSEBackend)` | Copilot subscription access. | PUBLIC |

Key members: `_resolve_github_token`, `_exchange_copilot_token`, `context_window_size`.

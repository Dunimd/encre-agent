# `harness/encre/pluginapi/web.py`

**Purpose** — Web search and network capability SDK facade.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 91 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 23 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [web.py](../../../harness/encre/pluginapi/web.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to the module that actually defines it (harness module `encre.*` or product
module `encre_agent.*`).

## Exports

| Name | Defined in |
|---|---|
| `EgressDenied` | `encre.capabilities.net` |
| `EncreSSRFGuard` | `encre.ssrf` |
| `EncreSearchManager` | `encre.search.manager` |
| `Response` | `encre.capabilities.net` |
| `check_url` | `encre.capabilities.net` |
| `egress_allowed` | `encre.capabilities.net` |
| `fetch_bytes` | `encre.capabilities.net` |
| `fetch_bytes_sync` | `encre.capabilities.net` |
| `fetch_json` | `encre.capabilities.net` |
| `fetch_json_sync` | `encre.capabilities.net` |
| `fetch_text` | `encre.capabilities.net` |
| `fetch_text_sync` | `encre.capabilities.net` |
| `listen` | `encre.capabilities.net` |
| `listener_allowed` | `encre.capabilities.net` |
| `post_bytes_sync` | `encre.capabilities.net` |
| `proxy_url` | `encre.capabilities.net` |
| `request` | `encre.capabilities.net` |
| `request_sync` | `encre.capabilities.net` |
| `system_proxies` | `encre.capabilities.net` |
| `use_egress_policy` | `encre.capabilities.net` |
| `use_listen_hosts` | `encre.capabilities.net` |
| `is_safe_url` | `encre.pluginapi.web (defined here)` |
| `redirect_target_from_response` | `encre.pluginapi.web (defined here)` |


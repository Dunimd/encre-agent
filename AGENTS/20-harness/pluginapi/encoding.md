# `harness/encre/pluginapi/encoding.py`

**Purpose** — Encoding detection and decoding SDK facade.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 13 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 3 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [encoding.py](../../../harness/encre/pluginapi/encoding.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to the module that actually defines it (harness module `encre.*` or product
module `encre_agent.*`).

## Exports

| Name | Defined in |
|---|---|
| `decode_bytes` | `encre.capabilities._encoding` |
| `encode_text` | `encre.capabilities._encoding` |
| `get_windows_acp` | `encre.capabilities._encoding` |


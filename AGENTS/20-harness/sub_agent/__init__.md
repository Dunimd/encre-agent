# `harness/encre/sub_agent/__init__.py`

**Purpose** — Sub-agent isolation helpers.

| Field | Value |
|---|---|
| Package | `harness.encre.sub_agent` |
| Size | 48 lines |
| Tag | — |
| `__all__` | CacheContext, WorktreeIsolation |
| Source | [__init__.py](../../../harness/encre/sub_agent/__init__.py) |

## Exposed / public API

_No public top-level classes or functions._ Re-exports `CacheContext` and
`WorktreeIsolation` from the sibling modules.  Delegation itself lives in
`encre.delegation.DelegationEngine`; this package has no runner or background
registry.

# `harness/encre/capabilities/ssh_error.py`

**Purpose** - Shared exception type for the SSH capability modules.

| Field | Value |
|---|---|
| Package | `encre.capabilities` |
| Source | [ssh_error.py](../../../harness/encre/capabilities/ssh_error.py) |
| Visibility | PUBLIC (re-exported by `encre.capabilities.ssh`) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SSHError` | class | `class SSHError(RuntimeError)` | Raised when an SSH operation fails before a result can be produced. | PUBLIC |
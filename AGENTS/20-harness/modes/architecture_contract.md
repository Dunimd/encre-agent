# `harness/encre/modes/architecture_contract.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.modes` |
| Size | 193 lines |
| Tag | — |
| `__all__` | is_contract_role, latest_contract_mtime, load_architecture_contract, save_architecture_contract, scrub_contract_mentions |
| Source | [architecture_contract.py](../../../harness/encre/modes/architecture_contract.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `save_architecture_contract` | function | `def save_architecture_contract(workspace: str, role: str, content: str, parent_task: str='') -> str \| None` | Persist an architect sub-agent's output as a contract artifact (`ARCHITECTURE.md`); unknown roles return `None`. Host-owned persistence runs under `encre.sandbox.guard.host_scope()` so it succeeds when called through the SDK from a plugin whose narrow guard roots exclude the workspace. | PUBLIC |
| `load_architecture_contract` | function | `def load_architecture_contract(workspace: str) -> str` | Return the persisted architecture contract blocks for the workspace. | PUBLIC |
| `is_contract_role` | function | `def is_contract_role(name: str) -> bool` | True for sub-agent roles whose output should be persisted as a contract. | PUBLIC |
| `latest_contract_mtime` | function | `def latest_contract_mtime(workspace: str) -> float` | Return the newest modification time across contract files (0 if none). | PUBLIC |
| `scrub_contract_mentions` | function | `def scrub_contract_mentions(text: str) -> str` | Remove stale contract-style sections from a compact summary. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_CONTRACT_DIR_REL`, `_MAX_CONTRACT_CHARS`, `_contract_dir`, `_load_file`

## Module constants

| Name | Value |
|---|---|
| `_CONTRACT_DIR_REL` | `os.path.join('.encre', 'contracts')` |
| `_ROLE_FILES` | `(('architect', 'ARCHITECTURE.md'),)` |
| `_MAX_CONTRACT_CHARS` | `12000` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_contract_dir` | `def _contract_dir(workspace: str) -> str` |  | INTERNAL |
| `_load_file` | `def _load_file(path: str) -> str` |  | INTERNAL |
| `save_architecture_contract` | `def save_architecture_contract(workspace: str, role: str, content: str, parent_task: str='') -> str \| None` | Persist an architect sub-agent's output as a contract artifact (`ARCHITECTURE.md`); runs under `guard.host_scope()`. | PUBLIC |
| `load_architecture_contract` | `def load_architecture_contract(workspace: str) -> str` | Return the persisted architecture contract blocks for the workspace. | PUBLIC |
| `is_contract_role` | `def is_contract_role(name: str) -> bool` | True for sub-agent roles whose output should be persisted as a contract. | PUBLIC |
| `latest_contract_mtime` | `def latest_contract_mtime(workspace: str) -> float` | Return the newest modification time across contract files (0 if none). | PUBLIC |
| `scrub_contract_mentions` | `def scrub_contract_mentions(text: str) -> str` | Remove stale contract-style sections from a compact summary. | PUBLIC |

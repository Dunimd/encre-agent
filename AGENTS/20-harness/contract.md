# `harness/encre/contract.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 62 lines |
| Tag | — |
| `__all__` | is_contract_role, latest_contract_mtime, load_architecture_contract, save_architecture_contract, scrub_contract_mentions |
| Source | [contract.py](../../harness/encre/contract.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `save_architecture_contract` | function | `def save_architecture_contract(workspace: str, role: str, content: str, parent_task: str='') -> str \| None` | Persist a planner/architect sub-agent's output as a contract artifact. | PUBLIC |
| `load_architecture_contract` | function | `def load_architecture_contract(workspace: str) -> str` | Return the persisted architecture contract blocks for the workspace. | PUBLIC |
| `is_contract_role` | function | `def is_contract_role(name: str) -> bool` | True for sub-agent roles whose output should be persisted as a contract. | PUBLIC |
| `latest_contract_mtime` | function | `def latest_contract_mtime(workspace: str) -> float` | Return the newest modification time across contract files (0 if none). | PUBLIC |
| `scrub_contract_mentions` | function | `def scrub_contract_mentions(text: str) -> str` | Remove stale contract-style sections from a compact summary. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_MODULE`

## Module constants

| Name | Value |
|---|---|

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `save_architecture_contract` | `def save_architecture_contract(workspace: str, role: str, content: str, parent_task: str='') -> str \| None` | Persist a planner/architect sub-agent's output as a contract artifact. | PUBLIC |
| `load_architecture_contract` | `def load_architecture_contract(workspace: str) -> str` | Return the persisted architecture contract blocks for the workspace. | PUBLIC |
| `is_contract_role` | `def is_contract_role(name: str) -> bool` | True for sub-agent roles whose output should be persisted as a contract. | PUBLIC |
| `latest_contract_mtime` | `def latest_contract_mtime(workspace: str) -> float` | Return the newest modification time across contract files (0 if none). | PUBLIC |
| `scrub_contract_mentions` | `def scrub_contract_mentions(text: str) -> str` | Remove stale contract-style sections from a compact summary. | PUBLIC |

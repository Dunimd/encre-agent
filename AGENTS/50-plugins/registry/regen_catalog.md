# `ea-cwh/tools/regen_catalog.py`

**Purpose** — Registry-repo tooling: merge `catalog.d/*.json` into the shipped
`catalog.json`. Stdlib-only (plus the repo's own `ea_cwh` reader) so both CI
workflows can run it without installing anything.

| Field | Value |
|---|---|
| Size | ~150 lines |
| Source | [regen_catalog.py](../../../ea-cwh/tools/regen_catalog.py) |

## Modules

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `merge` | function | `def merge(entries_dir: Path) -> dict` | Merge per-plugin entry files into one catalog document (sorted by name for diff stability). | PUBLIC |
| `check_pypi` | function | `def check_pypi(doc: dict, only: list[str] \| None=None) -> list[str]` | Verify each catalogued artifact is on PyPI and byte-identical. | PUBLIC |
| `main` | function | `def main(argv: list[str] \| None=None) -> int` | CLI entry point (`--entries`, `--out`, `--check-pypi`). | PUBLIC |

## Gates

1. `validate_catalog(doc)` must report no violations.
2. The merged catalog must contain **at least one** entry — an empty index is
   schema-valid but would ship a market that silently lists nothing, so both
   the PR gate and the publish workflow fail instead.
3. `--check-pypi` re-verifies the pinned `sha256` of every artifact against
   PyPI (all entries, or only the named ones for the PR gate).

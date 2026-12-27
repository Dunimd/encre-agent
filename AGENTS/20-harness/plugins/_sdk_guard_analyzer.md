# `harness/encre/plugins/_sdk_guard_analyzer.py`

**Purpose** — Stateful AST visitor implementing the plugin SDK source rules (split from `sdk_guard.py`).

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Tag | — |
| Source | [_sdk_guard_analyzer.py](../../../harness/encre/plugins/_sdk_guard_analyzer.py) |

`_Analyzer(ast.NodeVisitor)` tracks import/alias bindings, facade attributes, dynamic imports, callable aliases and relative imports; it is imported by `encre.plugins.sdk_guard` and is internal-only.

## Flagship hardening (2026-12-27)

- Relative `ImportFrom` nodes (`level > 0`) are validated by `_visit_relative_import_from` so `from . import subprocess` / `from .os import system` / relative internal packages cannot bypass strict rules, while aliases are still registered to catch later calls.

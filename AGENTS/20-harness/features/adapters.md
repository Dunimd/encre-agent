# `harness/encre/features/adapters.py`

**Purpose** — Lazy adapters for the feature packages.

| Field | Value |
|---|---|
| Package | `harness.encre.features` |
| Size | 219 lines |
| Tag | — |
| `__all__` | — |
| Source | [adapters.py](../../../harness/encre/features/adapters.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `source_of` | function | `def source_of(name: str) -> tuple[str, str] \| None` | Return ``(module, attribute)`` for ``name``, or ``None`` when unknown. | PUBLIC |
| `has` | function | `def has(name: str) -> bool` | Whether ``name`` is a declared adapter symbol (no import performed). | PUBLIC |

## Internal-only symbols

Do not import these across components: none

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `__getattr__` | `def __getattr__(name: str) -> Any` |  | INTERNAL |
| `__dir__` | `def __dir__() -> list[str]` |  | INTERNAL |
| `source_of` | `def source_of(name: str) -> tuple[str, str] \| None` | Return ``(module, attribute)`` for ``name``, or ``None`` when unknown. | PUBLIC |
| `has` | `def has(name: str) -> bool` | Whether ``name`` is a declared adapter symbol (no import performed). | PUBLIC |

## 2026-12-27 static lazy loader

`__getattr__` resolves declared symbols through `_load_module(module_path)`, which uses explicit `from <package> import <module>` branches for every module in `SOURCES` instead of `importlib.import_module`. The seam stays lazy (the first attribute access imports only the owning module) while static analyzers and architecture checks can see every module edge. `source_of`/`has` remain import-free.

| Internal function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_load_module` | `def _load_module(module_path: str) -> Any` | Import one declared feature module via explicit static branch. | INTERNAL |

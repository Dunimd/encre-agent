# `harness/encre/pluginapi/_resolver.py`

**Purpose** — Lazy attribute delegation shared by the SDK facade submodules.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 920 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | FacadeModule, SUBFACADE_NAMES, delegate_dir, install_facade, register_sources, registered_dir, registered_exports, resolve_export, resolve_from_sources, resolve_registered, wrap_function |
| Source | [_resolver.py](../../../harness/encre/pluginapi/_resolver.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `resolve_from_sources` | function | `def resolve_from_sources(name: str, sources: tuple[str, ...] \| list[str], cache: dict[str, Any] \| None=None) -> Any` | Resolve *name* against *sources*, returning the first match. | EXPOSED (frozen) |
| `delegate_dir` | function | `def delegate_dir(sources: list[str], cache: dict[str, Any] \| None=None, fallback: Any=None) -> list[str]` | Return the union of public attribute names across *sources*. | EXPOSED (frozen) |
| `FacadeModule` | class | `class FacadeModule` | Module subclass exposing only explicit ``__all__`` (plus facade submodule names). | PUBLIC |
| `wrap_function` | function | `def wrap_function(fn: Any) -> Any` | Wrap a callable so its ``__globals__`` holds no module objects. | PUBLIC |
| `resolve_export` | function | `def resolve_export(module_name: str, name: str, exports: dict[str, Any]) -> Any` | Resolve *name* strictly inside *exports* for facade *module_name*. | PUBLIC |
| `install_facade` | function | `def install_facade(ns: dict[str, Any], exports: dict[str, Any], public_names: Any) -> None` | Install explicit ``__all__``/``__getattr__``/``__dir__`` and safe module class. | PUBLIC |
| `register_sources` | function | `def register_sources(key: str, sources: tuple[str, ...]) -> None` | Record product-layer module candidates for an optional SDK group. | PUBLIC |
| `resolve_registered` | function | `def resolve_registered(key: str, name: str, cache: dict[str, Any] \| None=None) -> Any` | Resolve a public symbol from product-registered sources for group *key*. | PUBLIC |
| `registered_exports` | function | `def registered_exports(key: str) -> frozenset[str]` | Public non-module names available from registered sources for *key*. | PUBLIC |
| `registered_dir` | function | `def registered_dir(key: str, cache: dict[str, Any] \| None=None) -> list[str]` | Safe public directory listing for a registered SDK group. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `resolve_from_sources` | `def resolve_from_sources(name: str, sources: tuple[str, ...] \| list[str], cache: dict[str, Any] \| None=None) -> Any` | Resolve *name* against *sources*, returning the first match. | EXPOSED (frozen) |
| `delegate_dir` | `def delegate_dir(sources: list[str], cache: dict[str, Any] \| None=None, fallback: Any=None) -> list[str]` | Return the union of public attribute names across *sources*. | EXPOSED (frozen) |

## Flagship hardening (2026-12-27)

- `FacadeModule` is sealed and exposes only safe module dunders plus `__all__` and preloaded subfacade names; private names, modules and forbidden dunders raise `AttributeError`.
- Local facade exports are wrapped with native opaque-token dispatch (`wrap_function` calls Rust `pluginapi_bind` and exposes a `pluginapi_dispatcher` singleton from `encre.native_api`); wrappers have empty `__globals__`, no closure/`__defaults__`/`__kwdefaults__` leak, and cover sync/async/gen/asyncgen callables. Types are recursively sealed across their Encre-owned MRO/metaclass methods/properties without leaking internals. `_seal_type` is gated by `_sealable_type`: only classes whose `__module__` is `encre*`/`encre_agent*` are traversed and rewritten. Stdlib and third-party bases (`enum.Enum`, `abc.ABCMeta`, `typing` machinery, ...) are never mutated in place — rewriting `Enum.__new__` globally breaks every later `class X(enum.Enum)` construction (Python 3.14 checks function identity in `EnumType._find_new_`), which previously killed plugin warmup midway.
- `resolve_export` rejects private attributes and module objects; it supports `("@registered", key)` entries for product-backed optional exports via `register_sources`/`resolve_registered` and caches resolved values. Harness-only runs leave product-backed exports unavailable until the product layer registers its sources.
- `install_facade(ns, exports, public_names, *, subfacies=())` relocates local functions into an internal namespace before sealing and scrubs the public module namespace to an explicit allowlist.

## 2026-12-27 P1-1 class introspection hardening

`FacadeModule` now uses `_FacadeMeta` to reject class-level introspection dunders (`__mro__`, `__bases__`, `__base__`, `__subclasses__`, `__dict__`, `__weakref__`, `__class__`, `__init_subclass__`, `__subclasshook__`, `__instancecheck__`, `__subclasscheck__`, `__reduce__`, `__reduce_ex__`). `_seal_type` reads class metadata via `object.__getattribute__` so sealing still traverses the MRO/metaclass; the metaclass is relocated to the private implementation namespace alongside `FacadeModule` methods. Rust owns the target registry and dispatch; Python retains only export-table assembly and facade sealing. Regression: `test_pluginapi_security_flagship.py::test_facade_class_introspection_blocked`.

"""Explicit export-table machinery for the frozen ``encre.pluginapi`` facades.

Design rules:
- Every public facade resolves names exclusively from an explicit ``_EXPORTS``
  mapping (``name -> (source_module, attr_name)`` or ``(module, attr)`` candidates).
- Private names (leading ``_``), ``__builtins__``/``__dict__`` and module objects
  are never returned by ``getattr``.
- Exported Python functions are wrapped so their ``__globals__`` contain no
  module references at all, preventing ``fn.__globals__["os"]`` escapes.
"""

from __future__ import annotations

import importlib
import inspect
import logging
import sys
import types
from typing import Any

_LOGGER = logging.getLogger(__name__)

__all__ = [
    "FacadeModule",
    "SUBFACADE_NAMES",
    "delegate_dir",
    "install_facade",
    "register_sources",
    "registered_dir",
    "registered_exports",
    "resolve_export",
    "resolve_from_sources",
    "resolve_registered",
    "wrap_function",
]

_MISSING = object()

#: Module dunders safe to expose on a facade module object.  Deliberately only
#: ``__all__``, ``__dir__``, ``__name__``, ``__doc__`` and ``__package__`` are
#: exposed: ``__path__``/``__file__`` reveal filesystem layout while
#: ``__loader__``/``__spec__`` allow ``loader.get_data(...)`` arbitrary file
#: reads (and ``__dict__``/``__builtins__``/``__class__`` allow frame/module
#: escapes), so all of them are excluded.
_MODULE_SAFE_DUNDERS = frozenset({
    "__all__",
    "__dir__",
    "__name__",
    "__doc__",
    "__package__",
})

_FORBIDDEN_NAMES = frozenset({
    "os", "sys", "subprocess", "socket", "socketserver", "shutil", "httpx",
    "pathlib", "importlib", "builtins", "__builtins__", "sys.modules",
})

#: Backing product modules registered for optional SDK groups (informational;
#: explicit ``_EXPORTS`` tables already bind concrete source modules).
_REGISTERED_SOURCES: dict[str, tuple[str, ...]] = {}

#: The public facade submodule names (no private helper submodules).
SUBFACADE_NAMES: tuple[str, ...] = (
    "runtime",
    "encoding",
    "tools",
    "ui",
    "process",
    "fs",
    "system",
    "device",
    "web",
    "media",
    "memory",
    "native_glob",
    "orchestration",
    "git_policy",
    "plugin_manage",
    "gateway",
    "triggers",
    "skills",
)

#: Process-local cache of already-wrapped exported callables.
_RESOLVED_CACHE: dict[tuple[str, str], Any] = {}


class FacadeModule(types.ModuleType):
    """Module subclass exposing only explicit ``__all__`` (plus facade submodule names)."""

    def __getattribute__(self, name: str) -> Any:
        if isinstance(name, str):
            d = super().__getattribute__("__dict__")
            if name.startswith("_"):
                if name not in _MODULE_SAFE_DUNDERS:
                    raise AttributeError(f"module facade has no attribute {name!r}")
            elif name not in d.get("__all__", ()) and name not in d.get("_SUBFACADE_NAMES", ()):
                raise AttributeError(f"module facade has no attribute {name!r}")
        return super().__getattribute__(name)

    def __dir__(self) -> list[str]:
        d = super().__getattribute__("__dict__")
        names = {
            n for n in d.get("__all__", ())
            if isinstance(n, str) and n and not n.startswith("_")
        }
        names.update(
            n for n in d.get("_SUBFACADE_NAMES", ())
            if isinstance(n, str) and n and not n.startswith("_")
        )
        return sorted(names)


def _candidate_pairs(name: str, spec: Any) -> list[tuple[str, str]]:
    if isinstance(spec, str):
        return [(spec, name)]
    if isinstance(spec, tuple) and len(spec) == 2 and all(isinstance(x, str) for x in spec):
        return [(spec[0], spec[1])]
    pairs: list[tuple[str, str]] = []
    if isinstance(spec, (list, tuple)):
        for item in spec:
            if isinstance(item, str):
                pairs.append((item, name))
            elif isinstance(item, (list, tuple)) and len(item) == 2:
                pairs.append((str(item[0]), str(item[1])))
    return pairs


def wrap_function(fn: Any) -> Any:
    """Wrap a callable so its ``__globals__`` holds no module objects."""
    if isinstance(fn, types.BuiltinFunctionType):
        # Built-in functions expose no ``__globals__``; still wrap for signature hygiene.
        pass

    def _run_with_target(target: Any, *args: Any, **kwargs: Any) -> Any:
        return target(*args, **kwargs)

    # Build tiny bytecode bodies that reference ONLY their closure cell ``_t``.
    if inspect.isasyncgenfunction(fn):
        inner = "async def _w(*_a, **_k):\n        async for _i in _t(*_a, **_k):\n            yield _i"
    elif inspect.iscoroutinefunction(fn):
        inner = "async def _w(*_a, **_k):\n        return await _t(*_a, **_k)"
    elif inspect.isgeneratorfunction(fn):
        inner = "def _w(*_a, **_k):\n        for _i in _t(*_a, **_k):\n            yield _i"
    else:
        inner = "def _w(*_a, **_k):\n        return _t(*_a, **_k)"
    src = f"def _make(_t):\n    {inner}\n    return _w\n"
    compile_ns: dict[str, Any] = {"__builtins__": {}}
    exec(compile(src, "<encre-pluginapi-facade>", "exec"), compile_ns)
    wrapper = compile_ns["_make"](fn)
    del compile_ns["_make"]
    wrapper.__name__ = getattr(fn, "__name__", "_w")
    wrapper.__doc__ = getattr(fn, "__doc__", None)
    wrapper.__qualname__ = getattr(fn, "__qualname__", wrapper.__name__)
    wrapper.__module__ = "encre.pluginapi"
    try:
        wrapper.__signature__ = inspect.signature(fn)
    except (TypeError, ValueError) as exc:
        _LOGGER.debug("pluginapi: signature unavailable for %r: %s", fn, exc)
    return wrapper


def _clean_value(value: Any) -> Any:
    if isinstance(value, types.ModuleType):
        raise AttributeError("module objects are not exported by encre.pluginapi")
    if isinstance(value, (types.FunctionType, types.BuiltinFunctionType)):
        return wrap_function(value)
    return value


def resolve_export(module_name: str, name: str, exports: dict[str, Any]) -> Any:
    """Resolve *name* strictly inside *exports* for facade *module_name*."""
    if (
        not isinstance(name, str)
        or name.startswith("_")
        or name in _FORBIDDEN_NAMES
        or name not in exports
    ):
        raise AttributeError(f"module {module_name!r} has no attribute {name!r}")
    key = (module_name, name)
    if key in _RESOLVED_CACHE:
        return _RESOLVED_CACHE[key]
    last_exc: Exception | None = None
    missing_module: ModuleNotFoundError | None = None
    for mod_path, attr in _candidate_pairs(name, exports[name]):
        if attr.startswith("_"):
            raise AttributeError(
                f"module {module_name!r} export {name!r} maps to private attribute {attr!r}"
            )
        try:
            mod = importlib.import_module(mod_path)
        except ModuleNotFoundError as exc:
            last_exc = exc
            missing_module = exc
            continue
        except ImportError as exc:
            last_exc = exc
            continue
        value = object.__getattribute__(mod, "__dict__").get(attr, _MISSING)
        if value is _MISSING and not attr.startswith("_"):
            try:
                value = getattr(mod, attr)
            except AttributeError:
                value = _MISSING
        if value is _MISSING:
            continue
        if isinstance(value, types.ModuleType):
            continue
        cleaned = _clean_value(value)
        _RESOLVED_CACHE[key] = cleaned
        return cleaned
    if missing_module is not None and not (missing_module.name or "").startswith("encre."):
        raise ImportError(
            f"SDK facade {module_name}.{name} is an optional product bridge and requires "
            f"package {missing_module.name!r}, which is not installed in a harness-only setup"
        ) from missing_module
    raise AttributeError(
        f"module {module_name!r} has no attribute {name!r}"
    ) from last_exc


def install_facade(ns: dict[str, Any], exports: dict[str, Any], public_names: Any) -> None:
    """Install explicit ``__all__``/``__getattr__``/``__dir__`` and safe module class."""
    clean_all = tuple(
        sorted({n for n in public_names if isinstance(n, str) and n and not n.startswith("_")})
    )
    for n in clean_all:
        local = ns.get(n, _MISSING)
        if isinstance(local, (types.FunctionType, types.BuiltinFunctionType)):
            ns[n] = wrap_function(local)
    ns["__all__"] = list(clean_all)
    module_name = str(ns["__name__"])

    def _getattr(name: str) -> Any:
        return resolve_export(module_name, name, exports)

    extra_names = tuple(ns.get("_SUBFACADE_NAMES", ()))

    def _dir() -> list[str]:
        return sorted(set(clean_all) | set(extra_names))

    ns["__getattr__"] = _getattr
    ns["__dir__"] = _dir
    ns.pop("__class__", None)
    import sys

    sys.modules[module_name].__class__ = FacadeModule


def register_sources(key: str, sources: tuple[str, ...]) -> None:
    """Record product-layer module candidates for an optional SDK group."""
    merged = list(_REGISTERED_SOURCES.get(key, ()))
    for src in sources:
        if src not in merged:
            merged.append(src)
    _REGISTERED_SOURCES[key] = tuple(merged)


def resolve_from_sources(
    name: str,
    sources: tuple[str, ...] | list[str],
    cache: dict[str, Any] | None = None,
) -> Any:
    """Resolve a single public symbol from *sources* without leaking modules."""
    if not name or name.startswith("_") or name in _FORBIDDEN_NAMES:
        raise AttributeError(f"SDK facade has no attribute {name!r}")
    if cache is not None and name in cache:
        return cache[name]
    for src in sources:
        try:
            mod = importlib.import_module(src)
        except ImportError:
            continue
        value = object.__getattribute__(mod, "__dict__").get(name, _MISSING)
        if value is _MISSING:
            continue
        if isinstance(value, types.ModuleType):
            continue
        cleaned = _clean_value(value)
        if cache is not None:
            cache[name] = cleaned
        return cleaned
    raise AttributeError(f"SDK facade has no attribute {name!r}")


def resolve_registered(
    key: str,
    name: str,
    cache: dict[str, Any] | None = None,
) -> Any:
    """Resolve a public symbol from product-registered sources for group *key*."""
    if cache is not None and name in cache:
        return cache[name]
    value = resolve_from_sources(name, _REGISTERED_SOURCES.get(key, ()))
    if cache is not None:
        cache[name] = value
    return value


def registered_exports(key: str) -> frozenset[str]:
    """Public non-module names available from registered sources for *key*."""
    names: set[str] = set()
    for src in _REGISTERED_SOURCES.get(key, ()):
        try:
            mod = importlib.import_module(src)
        except ImportError:
            continue
        for name, value in object.__getattribute__(mod, "__dict__").items():
            if name.startswith("_") or name in _FORBIDDEN_NAMES or isinstance(value, types.ModuleType):
                continue
            names.add(name)
    return frozenset(names)


def registered_dir(key: str, cache: dict[str, Any] | None = None) -> list[str]:
    """Safe public directory listing for a registered SDK group."""
    names = {n for n in registered_exports(key) if not n.startswith("_")}
    if cache:
        names.update(n for n in cache if isinstance(n, str) and not n.startswith("_"))
    return sorted(names)


def delegate_dir(
    sources: list[str],
    cache: dict[str, Any] | None = None,
    fallback: Any = None,
) -> list[str]:
    """Compatibility directory listing over module namespaces (safe names only)."""
    names: set[str] = {
        n for n in (cache or {}) if isinstance(n, str) and not n.startswith("_")
    }
    for src in sources:
        try:
            mod = importlib.import_module(src)
        except ImportError:
            continue
        for name, value in object.__getattribute__(mod, "__dict__").items():
            if name.startswith("_") or name in _FORBIDDEN_NAMES or isinstance(value, types.ModuleType):
                continue
            names.add(name)
    if not names and callable(fallback):
        names.update(n for n in fallback() if isinstance(n, str) and not n.startswith("_"))
    return sorted(names)


sys.modules[__name__].__class__ = FacadeModule

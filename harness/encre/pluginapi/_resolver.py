"""Explicit export-table machinery for the frozen ``encre.pluginapi`` facades.

Design rules:
- Every public facade resolves names exclusively from an explicit ``_EXPORTS``
  mapping (``name -> (source_module, attr_name)`` or ``(module, attr)`` candidates).
- Private names (leading ``_``), ``__builtins__``/``__dict__`` and module objects
  are never returned by ``getattr``, and the facade module namespace itself is
  scrubbed after installation so ``object.__getattribute__(facade, "__dict__")``
  cannot reach implementation modules, the loader/spec or the interpreter
  builtins.
- Exported Python callables are wrapped by functions whose target is held in
  native memory (``encre.native_api.pluginapi_bind`` / ``pluginapi_dispatcher``):
  the wrapper has no ``__closure__``, its ``__globals__`` is an empty builtins
  map and its defaults carry only the native dispatch builtin plus an opaque
  integer token.  Classes reachable from the facade have their Python methods
  rewritten in place to the same leak-free wrappers, so
  ``ExportedClass.__init__.__globals__`` no longer exposes implementation
  modules or builtins.
- Responsibility boundary (R2): Rust owns the opaque target registry, token
  table and call dispatch (``pluginapi_bind`` / ``FacadeDispatcher`` /
  ``dispatch_facade``); Python retains only export-table assembly, descriptor
  wrapping and class/facade sealing orchestration — no second Python dispatch
  path exists.
"""

from __future__ import annotations

import types
from typing import Any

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
    "ssh",
)

#: Process-local cache of already-wrapped exported values.
_RESOLVED_CACHE: dict[tuple[str, str], Any] = {}

#: Classes whose Python methods already carry leak-free wrappers.
_SEALED_TYPES: set[type] = set()

#: Functions produced by :func:`wrap_function`.
_SAFE_WRAPPERS: set[Any] = set()

_WRAPPER_MARK = "_encre_facade_wrapper"


#: Class-level introspection dunders blocked on facade classes.  A facade
#: instance always has ``type(facade)``; without this guard the class object
#: would hand out ``__mro__[-1].__subclasses__()`` and reach host frames/
#: globals through ``object.__subclasses__`` rather than through the facade.
_FACADE_CLASS_BLOCKED = frozenset({
    "__mro__",
    "__bases__",
    "__base__",
    "__subclasses__",
    "__dict__",
    "__weakref__",
    "__class__",
    "__init_subclass__",
    "__subclasshook__",
    "__instancecheck__",
    "__subclasscheck__",
    "__reduce__",
    "__reduce_ex__",
})


class _FacadeMeta(type):
    """Metaclass that refuses class-introspection routes from facade values."""

    def __getattribute__(cls, name: str) -> Any:
        if isinstance(name, str) and name in _FACADE_CLASS_BLOCKED:
            raise AttributeError(f"facade class has no attribute {name!r}")
        return super().__getattribute__(name)


class FacadeModule(types.ModuleType, metaclass=_FacadeMeta):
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


# ---------------------------------------------------------------------------
# Leak-free callable wrappers (target lives in native memory)
# ---------------------------------------------------------------------------


def _native_bridge() -> tuple[Any, Any]:
    """Return ``(pluginapi_bind, pluginapi_dispatcher)`` from ``encre.native_api``."""
    from encre import native_api as _native

    return _native.pluginapi_bind, _native.pluginapi_dispatcher


def _is_wrapped(fn: Any) -> bool:
    try:
        return bool(object.__getattribute__(fn, "__dict__").get(_WRAPPER_MARK))
    except (AttributeError, TypeError):
        return False


def wrap_function(
    fn: Any,
    *,
    module: str = "encre.pluginapi",
    name: str | None = None,
    qualname: str | None = None,
    doc: Any = _MISSING,
    owner: type | None = None,
    attr_name: str | None = None,
) -> Any:
    """Wrap *fn* so Python introspection cannot reach its code, closure or globals.

    The real callable is registered in the native extension under an opaque
    integer token; the returned Python function only holds that token and the
    native dispatch builtin as keyword-only defaults.  Its ``__globals__`` is a
    private namespace containing an empty ``__builtins__`` mapping and it has
    no closure cells.
    """
    import inspect

    if _is_wrapped(fn):
        return fn
    bind, dispatch = _native_bridge()
    token = bind(fn)
    if inspect.isasyncgenfunction(fn):
        body = (
            "        async for _i in __encre_dispatch__(__encre_token__, _a, _k):\n"
            "            yield _i\n"
        )
        head = "async def _w(*_a, __encre_dispatch__=_dispatch, __encre_token__=_token, **_k):\n"
    elif inspect.iscoroutinefunction(fn):
        head = "async def _w(*_a, __encre_dispatch__=_dispatch, __encre_token__=_token, **_k):\n"
        body = "        return await __encre_dispatch__(__encre_token__, _a, _k)\n"
    elif inspect.isgeneratorfunction(fn):
        head = "def _w(*_a, __encre_dispatch__=_dispatch, __encre_token__=_token, **_k):\n"
        body = "        yield from __encre_dispatch__(__encre_token__, _a, _k)\n"
    else:
        head = "def _w(*_a, __encre_dispatch__=_dispatch, __encre_token__=_token, **_k):\n"
        body = "        return __encre_dispatch__(__encre_token__, _a, _k)\n"
    src = (
        "def _make(_dispatch, _token):\n"
        f"    {head}{body}"
        "    return _w\n"
    )
    compile_ns: dict[str, Any] = {"__builtins__": {}}
    exec(compile(src, "<encre-pluginapi-facade>", "exec"), compile_ns)
    maker = compile_ns.pop("_make")
    wrapper = maker(dispatch, token)
    # Function metadata only (all plain str/None/objects already public).
    wrapper.__name__ = name if name is not None else getattr(fn, "__name__", "_w")
    wrapper.__qualname__ = (
        qualname if qualname is not None else getattr(fn, "__qualname__", wrapper.__name__)
    )
    wrapper.__module__ = module
    if doc is _MISSING:
        wrapper.__doc__ = getattr(fn, "__doc__", None)
    else:
        wrapper.__doc__ = doc
    try:
        wrapper.__signature__ = inspect.signature(fn)
    except (TypeError, ValueError) as exc:
        import logging

        logging.getLogger(__name__).debug("pluginapi: signature unavailable for %r: %s", fn, exc)
    if getattr(fn, "__isabstractmethod__", False):
        wrapper.__isabstractmethod__ = True
    wrappers = _SAFE_WRAPPERS
    wrappers.add(wrapper)
    try:
        object.__getattribute__(wrapper, "__dict__")[_WRAPPER_MARK] = True
    except (AttributeError, TypeError):
        return wrapper
    if owner is not None:
        _install_class_member(owner, attr_name, wrapper)
    return wrapper


def _install_class_member(owner: type, attr_name: str | None, wrapper: Any) -> None:
    """Place *wrapper* on *owner* replacing the original Python function member."""
    if not attr_name:
        return
    try:
        setattr(owner, attr_name, wrapper)
    except (AttributeError, TypeError) as exc:
        import logging

        logging.getLogger(__name__).debug("pluginapi: cannot seal %r.%s: %s", owner, attr_name, exc)


def _relocate_function(fn: Any, impl_ns: dict[str, Any]) -> Any:
    """Return a copy of *fn* bound to a private globals mapping."""
    import types

    relocated = types.FunctionType(
        fn.__code__, impl_ns, fn.__name__, fn.__defaults__, fn.__closure__
    )
    relocated.__kwdefaults__ = fn.__kwdefaults__
    relocated.__annotations__ = fn.__annotations__
    relocated.__dict__.update(fn.__dict__)
    relocated.__qualname__ = fn.__qualname__
    relocated.__doc__ = fn.__doc__
    relocated.__module__ = fn.__module__
    return relocated


def _wrap_descriptor(value: Any, owner: type, attr_name: str) -> Any:
    """Return a leak-free replacement for a class-member descriptor, or ``None``."""
    import functools
    import types

    if isinstance(value, types.FunctionType):
        if _is_wrapped(value):
            return value
        return wrap_function(
            value,
            module=getattr(value, "__module__", "encre.pluginapi") or "encre.pluginapi",
            name=getattr(value, "__name__", attr_name),
            qualname=getattr(value, "__qualname__", attr_name),
            doc=getattr(value, "__doc__", None),
            owner=owner,
            attr_name=attr_name,
        )
    if isinstance(value, staticmethod):
        fn = value.__func__
        if isinstance(fn, types.FunctionType) and not _is_wrapped(fn):
            return staticmethod(
                wrap_function(
                    fn,
                    module=getattr(fn, "__module__", "encre.pluginapi") or "encre.pluginapi",
                    name=getattr(fn, "__name__", attr_name),
                    qualname=getattr(fn, "__qualname__", attr_name),
                    doc=getattr(fn, "__doc__", None),
                )
            )
        return None
    if isinstance(value, classmethod):
        fn = value.__func__
        if isinstance(fn, types.FunctionType) and not _is_wrapped(fn):
            return classmethod(
                wrap_function(
                    fn,
                    module=getattr(fn, "__module__", "encre.pluginapi") or "encre.pluginapi",
                    name=getattr(fn, "__name__", attr_name),
                    qualname=getattr(fn, "__qualname__", attr_name),
                    doc=getattr(fn, "__doc__", None),
                )
            )
        return None
    if isinstance(value, property):
        changed = False
        parts: list[Any] = []
        for accessor in (value.fget, value.fset, value.fdel):
            if isinstance(accessor, types.FunctionType) and not _is_wrapped(accessor):
                changed = True
                parts.append(
                    wrap_function(
                        accessor,
                        module=getattr(accessor, "__module__", "encre.pluginapi") or "encre.pluginapi",
                        name=getattr(accessor, "__name__", attr_name),
                        qualname=getattr(accessor, "__qualname__", attr_name),
                        doc=getattr(accessor, "__doc__", None),
                    )
                )
            else:
                parts.append(accessor)
        if changed:
            return property(parts[0], parts[1], parts[2], value.__doc__)
        return None
    if isinstance(value, functools.cached_property):
        fn = value.func
        if isinstance(fn, types.FunctionType) and not _is_wrapped(fn):
            sealed = functools.cached_property(
                wrap_function(
                    fn,
                    module=getattr(fn, "__module__", "encre.pluginapi") or "encre.pluginapi",
                    name=getattr(fn, "__name__", attr_name),
                    qualname=getattr(fn, "__qualname__", attr_name),
                    doc=getattr(fn, "__doc__", None),
                )
            )
            if getattr(value, "attrname", None):
                sealed.attrname = value.attrname
            sealed.__doc__ = value.__doc__
            return sealed
        return None
    return None


def _sealable_type(cls: type) -> bool:
    """Only rewrite methods owned by Encre's own host classes.

    Never mutate stdlib or third-party machinery (``enum.Enum``, ``typing``
    metaclasses, ``object``, ...) in place: sealing ``Enum.__new__`` breaks
    every later ``class X(enum.Enum)`` definition in the interpreter, because
    CPython's enum metaclass relies on function identity for ``__new__``.
    """
    module = getattr(cls, "__module__", "") or ""
    return module == "encre" or module.startswith("encre.") or module == "encre_agent" or module.startswith("encre_agent.")


def _seal_type(cls: Any) -> None:
    """Rewrite Python methods across *cls*'s MRO and metaclass closure in place.

    Only Encre-owned classes are traversed and sealed; stdlib bases stay
    untouched so interpreter protocol machinery keeps working.
    """
    if not isinstance(cls, type) or not _sealable_type(cls):
        return
    seen = _SEALED_TYPES
    stack: list[type] = [cls]
    while stack:
        current = stack.pop()
        if not isinstance(current, type) or current in seen or not _sealable_type(current):
            continue
        seen.add(current)
        meta = type(current)
        if meta is not type and meta not in seen and _sealable_type(meta):
            stack.append(meta)
        for base in object.__getattribute__(current, "__bases__"):
            if base is not object and base not in seen and _sealable_type(base):
                stack.append(base)
        try:
            members = list(object.__getattribute__(current, "__dict__").items())
        except (AttributeError, TypeError):
            continue
        for attr_name, value in members:
            if attr_name in ("__dict__", "__weakref__", "__doc__", "__module__", "__qualname__",
                             "__name__", "__slots__", "__annotations__", "__dataclass_fields__",
                             "__match_args__", "__parameters__", "__orig_bases__"):
                continue
            if isinstance(value, type):
                if value not in seen:
                    stack.append(value)
                continue
            try:
                replacement = _wrap_descriptor(value, current, attr_name)
            except Exception as exc:  # pragma: no cover - defensive
                import logging

                logging.getLogger(__name__).debug("pluginapi: descriptor seal failed %r.%s: %s", current, attr_name, exc)
                replacement = None
            if replacement is not None:
                try:
                    setattr(current, attr_name, replacement)
                except (AttributeError, TypeError) as exc:
                    import logging

                    logging.getLogger(__name__).debug("pluginapi: cannot replace %r.%s: %s", current, attr_name, exc)


def _seal_typing_value(value: Any, seen: set[int] | None = None) -> None:
    """Seal a typing alias and every typing class/origin reachable from it."""
    import types

    if seen is None:
        seen = set()
    if id(value) in seen or isinstance(value, types.ModuleType):
        return
    seen.add(id(value))
    if isinstance(value, type):
        _seal_type(value)
        return
    module = type(value).__module__ or ""
    if module == "typing" or module.startswith("typing.") or module == "collections.abc":
        _seal_type(type(value))
    try:
        origin = getattr(value, "__origin__")
    except Exception:
        origin = None
    if origin is not None:
        if isinstance(origin, type):
            _seal_type(origin)
        elif type(origin).__module__ == "typing" or str(type(origin).__module__).startswith("typing."):
            _seal_typing_value(origin, seen)
    args = getattr(value, "__args__", ())
    if isinstance(args, tuple):
        for arg in args[:32]:
            if isinstance(arg, type):
                _seal_type(arg)
            elif (type(arg).__module__ or "").startswith("typing"):
                _seal_typing_value(arg, seen)
    d = getattr(value, "__dict__", None)
    if isinstance(d, dict):
        for item in list(d.values())[:64]:
            if isinstance(item, type):
                _seal_type(item)
            elif (type(item).__module__ or "").startswith("typing"):
                _seal_typing_value(item, seen)


def _clean_value(value: Any) -> Any:
    import functools
    import types

    if isinstance(value, types.ModuleType):
        raise AttributeError("module objects are not exported by encre.pluginapi")
    if isinstance(value, (types.FunctionType, types.BuiltinFunctionType)):
        return wrap_function(value)
    if isinstance(value, types.MethodType):
        return wrap_function(value)
    if isinstance(value, functools.partial):
        return wrap_function(value)
    if callable(value) and not isinstance(value, type):
        # C-extension callables / descriptors that are callable (never typing
        # generic aliases, which are type annotations rather than callables
        # plugins invoke).
        module = type(value).__module__ or ""
        if module not in ("typing", "collections.abc", "types") and not module.startswith("typing."):
            return wrap_function(value)
        _seal_typing_value(value)
        return value
    if isinstance(value, type):
        _seal_type(value)
        return value
    if (type(value).__module__ or "").startswith("typing"):
        _seal_typing_value(value)
        return value
    if isinstance(
        value,
        (str, bytes, int, float, bool, complex, type(None), tuple, list, frozenset, set, dict),
    ):
        return value
    # Non-primitive singleton / configuration objects exposed by a facade:
    # seal their class hierarchy so attribute chains cannot reach functions
    # with live module globals.
    _seal_type(type(value))
    return value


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


def resolve_export(module_name: str, name: str, exports: dict[str, Any]) -> Any:
    """Resolve *name* strictly inside *exports* for facade *module_name*."""
    import importlib
    import types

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
    spec = exports[name]
    if isinstance(spec, tuple) and len(spec) == 3 and spec[0] == "@registered":
        value = resolve_registered(spec[1], spec[2])
        _RESOLVED_CACHE[key] = value
        return value
    last_exc: Exception | None = None
    missing_module: ModuleNotFoundError | None = None
    for mod_path, attr in _candidate_pairs(name, exports[name]):
        if mod_path == "@registered":
            try:
                value = resolve_registered(attr, name)
            except AttributeError as exc:
                last_exc = exc
                continue
            _RESOLVED_CACHE[key] = value
            return value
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


def install_facade(
    ns: dict[str, Any],
    exports: dict[str, Any],
    public_names: Any,
    *,
    subfacies: tuple[str, ...] = (),
) -> None:
    """Install explicit ``__all__``/``__getattr__``/``__dir__`` and scrub the namespace."""
    import importlib
    import sys
    import types

    module_name = str(ns["__name__"])
    # Facade-local functions execute with a private copy of the pre-scrub
    # globals so private helpers and imports keep working after the public
    # module dict is scrubbed.  The rebound originals are held only by the
    # native target table (wrappers expose neither globals nor closure).
    impl_ns = dict(ns)
    rebound: dict[str, Any] = {}
    for key, val in list(ns.items()):
        if isinstance(val, types.FunctionType) and val.__globals__ is ns:
            rebound[key] = _relocate_function(val, impl_ns)
    impl_ns.update(rebound)
    ns.update(rebound)
    for method_name in ("__getattribute__", "__dir__"):
        method = object.__getattribute__(FacadeModule, "__dict__").get(method_name)
        if isinstance(method, types.FunctionType) and method.__globals__ is ns:
            setattr(FacadeModule, method_name, _relocate_function(method, impl_ns))
    meta_cls = type(FacadeModule)
    if meta_cls is not type:
        meta_getattribute = object.__getattribute__(meta_cls, "__dict__").get("__getattribute__")
        if (
            isinstance(meta_getattribute, types.FunctionType)
            and meta_getattribute.__globals__ is ns
        ):
            setattr(meta_cls, "__getattribute__", _relocate_function(meta_getattribute, impl_ns))
    _seal_type(FacadeModule)
    clean_all = tuple(
        sorted({n for n in public_names if isinstance(n, str) and n and not n.startswith("_")})
    )
    for n in clean_all:
        local = ns.get(n, _MISSING)
        if local is _MISSING:
            continue
        # Facade-local helpers/accessors/constants defined in this facade
        # file: wrap or clean them and seed the resolution cache so attribute
        # access does not re-enter this facade's own ``__getattr__``
        # recursively.
        if isinstance(local, (types.FunctionType, types.BuiltinFunctionType)):
            cleaned_local = wrap_function(local, module=module_name)
        else:
            cleaned_local = _clean_value(local)
        _RESOLVED_CACHE[(module_name, n)] = cleaned_local
    ns["__all__"] = list(clean_all)
    sub_names = tuple(subfacies)

    def _getattr(name: str, _resolve_export: Any = resolve_export) -> Any:
        if sub_names and isinstance(name, str) and name in sub_names:
            # Facade submodule objects are themselves hardened FacadeModule
            # instances; import lazily through sys.modules so no loader/spec
            # access happens on this module.
            loaded = sys.modules.get(f"{module_name}.{name}")
            if loaded is not None:
                return loaded
            return importlib.import_module(f"{module_name}.{name}")
        return _resolve_export(module_name, name, exports)

    safe_getattr = wrap_function(_getattr)
    safe_dir = wrap_function(lambda: sorted(set(clean_all) | set(sub_names)))
    ns["__getattr__"] = safe_getattr
    ns["__dir__"] = safe_dir
    if sub_names:
        ns["_SUBFACADE_NAMES"] = sub_names
    else:
        ns.pop("_SUBFACADE_NAMES", None)
    ns.pop("__class__", None)
    sys.modules[module_name].__class__ = FacadeModule
    # Scrub every implementation detail from the module dict: only public
    # strings/metadata plus the safe wrappers and the explicit string export
    # table remain reachable via ``object.__getattribute__(mod, "__dict__")``.
    keep = {
        "__name__",
        "__doc__",
        "__package__",
        "__all__",
        "__getattr__",
        "__dir__",
        "_EXPORTS",
        "_SUBFACADE_NAMES",
    }
    for key in list(ns):
        if key not in keep:
            ns.pop(key, None)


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
    import importlib
    import types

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
    import importlib
    import types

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
    import importlib
    import types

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


# Replace the resolver's own module dict with the same hardened facade
# machinery used by every SDK submodule: exported helpers resolve through
# leak-free native wrappers, ``FacadeModule`` methods are sealed, and the live
# module namespace is scrubbed down to public metadata only.  Originals run
# against a private globals copy held exclusively by the native target table.
_EXPORTS = {_n: (__name__, _n) for _n in __all__}
install_facade(globals(), _EXPORTS, __all__)

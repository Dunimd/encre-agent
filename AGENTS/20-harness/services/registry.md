# `harness/encre/services/`

Capability seams for the agent loop. A seam is a named capability with one
interface, one built-in provider and any number of consumers.

## `registry.py`

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `ServiceRegistry` | `class ServiceRegistry()` | Provider table keyed by dotted seam name | PUBLIC |
| `ServiceRegistry.register` | `def register(name: str, provider: Any, *, builtin: bool=False) -> Any` | Register/replace a provider; returns it | PUBLIC |
| `ServiceRegistry.resolve` | `def resolve(name: str, default: Any=None) -> Any` | Current provider or `default` | PUBLIC |
| `ServiceRegistry.require` | `def require(name: str) -> Any` | Current provider or `KeyError` | PUBLIC |
| `ServiceRegistry.has` | `def has(name: str) -> bool` | Whether the seam is registered | PUBLIC |
| `ServiceRegistry.names` | `def names() -> list[str]` | Every seam name, sorted | PUBLIC |
| `ServiceRegistry.builtin_names` | `def builtin_names() -> list[str]` | Seams still served by their built-in | PUBLIC |
| `ServiceRegistry.snapshot` | `def snapshot() -> dict[str, Any]` | Shallow copy of the table | PUBLIC |
| `ServiceRegistry.ref` | `def ref(name: str) -> ServiceRef` | Live handle resolving on every attribute read | PUBLIC |
| `ServiceRegistry.replace` | `def replace(name: str, provider: Any) -> Callable[[], None]` | Replace and return an undo | PUBLIC |
| `ServiceRegistry.subscribe` | `def subscribe(listener: Callable[[str, Any], None]) -> Callable[[], None]` | Observe replacements | PUBLIC |
| `ServiceRef` | `class ServiceRef(registry, name)` | Live read-through reference to a seam | PUBLIC |
| `ServiceRef.target` | `def target() -> Any` | The provider currently serving the seam | PUBLIC |
| `ServiceRef.service_name` | `str` property | Seam name | PUBLIC |
| `ServiceRegistry._normalise` | `def _normalise(name: str) -> str` | Validate/normalise a seam name | INTERNAL |

`ServiceRef` forwards `__getattr__` and `__setattr__` to the current
provider, which is why the loop can keep its historical attribute names
(`loop.compact_engine`, `loop._ctx_compiler`, ...) and still pick up a
mid-session swap.

## `__init__.py`

Re-exports `ServiceRegistry`, `ServiceRef` and `SEAMS` (the tuple of built-in
seam names registered by `loop/wiring.py`).

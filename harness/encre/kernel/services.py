# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

__doc__ = """Process-wide service locator owned by the kernel.

Shared registries used to live in :mod:`encre.agent` -- the *surface* layer.
The loop imported them from there, which made the kernel depend on the agent
facade and made standalone embedding awkward.  This module owns that state
instead.  ``encre.agent`` delegates to it (and keeps its historical accessor
names as aliases), and the loop imports from here.

Design rules
============
* **One slot per service.**  A registry is created lazily and shared by every
  agent in the process, matching the previous semantics.
* **Discovery is explicit.**  :func:`shared_plugin_registry_raw` never scans;
  :func:`shared_plugin_registry` scans exactly once under a lock.  Callers that
  must not block (deferred construction) use the raw accessor.
* **Resettable for tests.**  :func:`reset_shared_services` clears the slots; it
  is the supported way for a test to isolate itself from process-wide state.
"""


import threading
from collections.abc import Callable
from typing import Any, Protocol

__all__ = [
    "create_persona",
    "create_profile",
    "create_summary_db",
    "get_store",
    "host_scoped_call",
    "install_shared_plugin_registry",
    "protect_secret",
    "reset_shared_services",
    "set_persona_provider",
    "set_plugin_registry_factory",
    "set_profile_provider",
    "set_secret_codec",
    "set_skill_registry_factory",
    "set_store",
    "set_summary_db_provider",
    "shared_plugin_registry",
    "shared_plugin_registry_raw",
    "shared_skill_registry_raw",
    "unprotect_secret",
]

_LOCK = threading.Lock()
_PLUGIN_DISCOVERY_LOCK = threading.Lock()
_PLUGINS_DISCOVERED = False
_SHARED_PLUGIN_REGISTRY: Any | None = None
_SHARED_SKILL_REGISTRY: Any | None = None
_PLUGIN_REGISTRY_FACTORY: Callable[[], Any] | None = None
_SKILL_REGISTRY_FACTORY: Callable[[], Any] | None = None
_PERSONA_PROVIDER: Any | None = None
_PROFILE_PROVIDER: Any | None = None
_STORE: Any | None = None


class SecretCodec(Protocol):
    """Structural contract for per-field secret protection codecs."""

    def protect(self, value: str) -> str:
        """Return the protected representation of ``value``."""
        ...

    def unprotect(self, value: str) -> str:
        """Recover the plaintext of a protected ``value``."""
        ...


_SECRET_CODEC: SecretCodec | None = None
_SUMMARY_DB_PROVIDER: Any | None = None
_GATEWAY_HOOK_PROVIDER: Any | None = None


def set_skill_registry_factory(factory: Callable[[], Any] | None) -> None:
    """Register (or clear) the factory building the default skill registry.

    :mod:`encre.skills.registry` self-registers the default factory on import;
    embedders and tests may override or clear it.  Factories survive
    :func:`reset_shared_services` (which clears only cached instances).
    """
    global _SKILL_REGISTRY_FACTORY
    with _LOCK:
        _SKILL_REGISTRY_FACTORY = factory


def set_plugin_registry_factory(factory: Callable[[], Any] | None) -> None:
    """Register (or clear) the factory building the default plugin registry.

    :mod:`encre.plugins.registry` self-registers the default factory on import.
    """
    global _PLUGIN_REGISTRY_FACTORY
    with _LOCK:
        _PLUGIN_REGISTRY_FACTORY = factory


def shared_skill_registry_raw() -> Any:
    """Return the shared skill registry **without** loading any skills.

    The populated variant lives in :func:`encre.agent._get_shared_skill_registry`
    because registering built-in skills is an agent-surface concern; the kernel
    only needs the stable object identity.  The registry itself is built by the
    factory registered via :func:`set_skill_registry_factory`.
    """
    global _SHARED_SKILL_REGISTRY
    with _LOCK:
        if _SHARED_SKILL_REGISTRY is None:
            if _SKILL_REGISTRY_FACTORY is None:
                raise RuntimeError(
                    "skill registry is not available: no skill registry factory registered"
                )
            _SHARED_SKILL_REGISTRY = _SKILL_REGISTRY_FACTORY()
        return _SHARED_SKILL_REGISTRY


def shared_plugin_registry_raw() -> Any:
    """Return the shared plugin registry without triggering discovery.

    The registry itself is built by the factory registered via
    :func:`set_plugin_registry_factory` (self-registered by
    :mod:`encre.plugins.registry` on import).
    """
    global _SHARED_PLUGIN_REGISTRY
    with _LOCK:
        if _SHARED_PLUGIN_REGISTRY is None:
            if _PLUGIN_REGISTRY_FACTORY is None:
                raise RuntimeError(
                    "plugin registry is not available: no plugin registry factory registered"
                )
            _SHARED_PLUGIN_REGISTRY = _PLUGIN_REGISTRY_FACTORY()
        return _SHARED_PLUGIN_REGISTRY


def shared_plugin_registry() -> Any:
    """Return the shared plugin registry, running discovery exactly once."""
    registry = shared_plugin_registry_raw()
    ensure_plugins_discovered(registry)
    return registry


def ensure_plugins_discovered(registry: Any) -> None:
    """Run ``registry.discover_all()`` exactly once per process.

    Separated from :func:`shared_plugin_registry` so a caller that owns a
    custom registry (an embedder or a test) can use the same process-wide
    once-only guard without replacing the shared slot.
    """
    global _PLUGINS_DISCOVERED
    if _PLUGINS_DISCOVERED:
        return
    with _PLUGIN_DISCOVERY_LOCK:
        if not _PLUGINS_DISCOVERED:
            # Agent construction must not block on slow third-party plugin
            # activation: discovery registers and activates built-ins
            # synchronously, and streams the rest in the background pool.
            try:
                registry.discover_all(wait=False)
            except TypeError:
                registry.discover_all()
            _PLUGINS_DISCOVERED = True


def host_scoped_call(operation: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Run a trusted host-owned operation with the active guard scope suspended."""
    from encre.sandbox.guard import host_scope

    with host_scope():
        return operation(*args, **kwargs)


def install_shared_plugin_registry(registry: Any, *, discovered: bool = True) -> None:
    """Install ``registry`` as the process-wide plugin registry.

    Embedders and tests use this to substitute a registry without triggering
    filesystem/entry-point discovery.  Passing ``discovered=True`` (the
    default) records that the caller has already populated it.
    """
    global _SHARED_PLUGIN_REGISTRY, _PLUGINS_DISCOVERED
    with _LOCK:
        _SHARED_PLUGIN_REGISTRY = registry
        _PLUGINS_DISCOVERED = bool(discovered)


def reset_shared_services() -> None:
    """Clear every shared slot (test isolation; not for production use)."""
    global _SHARED_PLUGIN_REGISTRY, _SHARED_SKILL_REGISTRY, _PLUGINS_DISCOVERED
    global _STORE, _SECRET_CODEC, _SUMMARY_DB_PROVIDER
    with _LOCK:
        _SHARED_PLUGIN_REGISTRY = None
        _SHARED_SKILL_REGISTRY = None
        _PLUGINS_DISCOVERED = False
        _STORE = None
        _SECRET_CODEC = None
        _SUMMARY_DB_PROVIDER = None


def set_store(store: Any | None) -> None:
    """Install the host storage implementation (or reset to the default).

    The harness ships an in-memory store and writes nothing to disk.  A host
    calls this once at startup with a durable implementation (the product uses
    the encrypted ``FileStore``); :func:`get_store` then returns it everywhere.

    Args:
        store: An :class:`~encre.contracts.ports.StorePort` implementation, or
            ``None`` to fall back to a fresh in-memory store.
    """
    global _STORE
    with _LOCK:
        _STORE = store


def get_store() -> Any:
    """Return the active store, creating the in-memory default on first use.

    Returns:
        The host store when one was installed, otherwise the process-local
        :class:`~encre.storage.memory.MemoryStore` (nothing touches disk).
    """
    global _STORE
    with _LOCK:
        if _STORE is None:
            from encre.storage.memory import MemoryStore

            _STORE = MemoryStore()
        return _STORE


def set_secret_codec(codec: SecretCodec | None) -> None:
    """Install the host codec used for individual secret values.

    Whole files are already encrypted by the store, but a few values (provider
    API keys inside config JSON) are also protected individually so a config
    fragment copied elsewhere does not leak them.  The harness default is the
    identity codec: nothing is persisted to disk by default, so there is
    nothing to protect.  The product registers an AES-256-GCM codec together
    with its file store.
    """
    global _SECRET_CODEC
    with _LOCK:
        _SECRET_CODEC = codec


def protect_secret(value: str) -> str:
    """Protect one secret value with the host codec (identity by default)."""
    with _LOCK:
        codec = _SECRET_CODEC
    if codec is None or not value:
        return value
    return codec.protect(value)


def unprotect_secret(value: str) -> str:
    """Recover one secret value; returns *value* unchanged when it cannot.

    Hosts must be tolerant here: values written before the codec existed are
    plaintext, and a rotated key makes old ciphertext unrecoverable.  Both
    cases return the input so the surrounding config still loads.
    """
    with _LOCK:
        codec = _SECRET_CODEC
    if codec is None or not value:
        return value
    try:
        return codec.unprotect(value)
    except Exception:
        return value


def set_summary_db_provider(factory: Any | None) -> None:
    """Install the host factory for the per-session SQLite summary sidecar.

    The sidecar is a local-file-store optimization: it needs a real directory
    and encrypts its column values.  The harness owns no such directory, so no
    factory is registered by default and the sidecar stays disabled.
    """
    global _SUMMARY_DB_PROVIDER
    with _LOCK:
        _SUMMARY_DB_PROVIDER = factory


def create_summary_db(session_dir: str) -> Any | None:
    """Create the host summary DB for *session_dir*, or ``None`` if unavailable."""
    with _LOCK:
        factory = _SUMMARY_DB_PROVIDER
    if factory is None:
        return None
    return factory(session_dir)


def set_gateway_hook_provider(provider: Any | None) -> None:
    """Register (or clear) the host gateway-hook registry factory.

    Evolution-side code emits gateway hook events (``memory:verdict`` and
    friends) but the registry itself belongs to the product gateway.  The
    kernel keeps only this injection seam so the harness never imports the
    product layer: the host calls this once with a zero-argument callable
    returning the registry, or ``None`` to clear it.

    Args:
        provider: Callable returning the hook registry, or ``None``.
    """
    global _GATEWAY_HOOK_PROVIDER
    with _LOCK:
        _GATEWAY_HOOK_PROVIDER = provider


def get_gateway_hook_registry() -> Any | None:
    """Return the host hook registry, or ``None`` when no host registered one."""
    with _LOCK:
        provider = _GATEWAY_HOOK_PROVIDER
    if provider is None:
        return None
    return provider()


def set_persona_provider(provider: Any | None) -> None:
    """Register (or clear) the host persona factory.

    The persona systems (agent identity files and the user profile) persist
    encrypted data, so they belong to the product layer.  The kernel keeps
    only this injection seam: the host calls this function once at startup
    with a callable ``(memory_dir: str | None) -> (profile_system, soul_system)``.
    Without a registered provider the agent runs without a persona and
    writes nothing to disk.

    Args:
        provider: Factory returning ``(profile_system, soul_system)``, or
            ``None`` to clear the registration.
    """
    global _PERSONA_PROVIDER
    with _LOCK:
        _PERSONA_PROVIDER = provider


def set_profile_provider(provider: Any | None) -> None:
    """Register (or clear) the host user-profile factory.

    Args:
        provider: Callable ``(memory_dir: str) -> profile_system``, or ``None``
            to clear the registration.
    """
    global _PROFILE_PROVIDER
    with _LOCK:
        _PROFILE_PROVIDER = provider


def create_profile(memory_dir: str) -> Any:
    """Build the host user-profile system through the injected factory.

    Raises:
        RuntimeError: When no provider is registered (bare harness).
    """
    provider = _PROFILE_PROVIDER
    if provider is None:
        raise RuntimeError(
            "user profile is not available: the embedding application did not "
            "register a profile provider"
        )
    return provider(memory_dir)


def create_persona(memory_dir: str | None = None) -> tuple[Any | None, Any | None]:
    """Build the persona systems through the injected host provider.

    Args:
        memory_dir: Directory the host should use for profile storage.  The
            provider decides how to interpret it (the product uses
            ``<data_root>/memory``).

    Returns:
        ``(profile_system, soul_system)``.  When no provider is registered
        both entries are ``None`` and the agent runs without persistence.
    """
    provider = _PERSONA_PROVIDER
    if provider is None:
        return (None, None)
    built = provider(memory_dir)
    if not isinstance(built, tuple) or len(built) != 2:
        raise TypeError("persona provider must return (profile_system, soul_system)")
    return built

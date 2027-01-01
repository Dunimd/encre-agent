# plugins — module index

| File | Purpose |
|---|---|
| [registry_support.md](registry_support.md) | Registry support types: version resolution, builtin check, hybrid plugin. |
| [__init__.md](__init__.md) | 0 classes, 0 functions |
| [_deps.md](_deps.md) | Shared dependency-constraint helpers for the plugin registry. |
| [_worker.md](_worker.md) | Subprocess worker for :class:`~encre.plugins.transport.ProcessTransport`. |
| [activation.md](activation.md) | Activation lifecycle collaborator for :class:`PluginRegistry`. |
| [audit.md](audit.md) | Runtime audit logging for plugin tool calls. |
| [auth.md](auth.md) | Declarative plugin login/credential storage, status probe and CLI materialisation. |
| [bootstrap.md](bootstrap.md) | Declarative runtime requirement bootstrap for plugins (CLI detection/download/install). |
| [context.md](context.md) | The ``encre.*`` plugin API context. |
| [discovery.md](discovery.md) | Plugin discovery / loading collaborator for :class:`PluginRegistry`. |
| [discovery_cache.md](discovery_cache.md) | Persisted EA discovery snapshot with lazy plugin shells. |
| [ea_scan.md](ea_scan.md) | Automatic discovery of bundled EA extension packages. |
| [guard.md](guard.md) | Plugin isolation helpers: call third-party code without letting it kill the app. |
| [host.md](host.md) | Plugin host capability object. |
| [hot_reload.md](hot_reload.md) | Hot-reload for plugin directories. |
| [integrity.md](integrity.md) | Plugin integrity verification. |
| [manifest.md](manifest.md) | ``encre-plugin.json`` declarative manifest support. |
| [manifest_cache.md](manifest_cache.md) | Disk cache for parsed ``pyproject.toml`` manifests. |
| [cli_grants.md](cli_grants.md) | CLI command → plugin sandbox grant resolver. |
| [cli_readiness.md](cli_readiness.md) | CLI plugin install + login readiness gate (bootstrap, auth prompt, resume). |
| [options.md](options.md) | Persisted per-plugin capability switches. |
| [packaging.md](packaging.md) | Unified install pipeline: convert anything into a standard EA plugin package. |
| [package_deps.md](package_deps.md) | Automatic third-party dependency installation for plugin packages (Python / Node / Rust). |
| [registry.md](registry.md) | 1 classes, 2 functions |
| [resources.md](resources.md) | Tool / resource aggregation collaborator for :class:`PluginRegistry`. |
| [signing.md](signing.md) | Ed25519 signing for plugin packages. |
| [state.md](state.md) | Per-plugin persistent state store and private data directory. |
| [tool_meta.md](tool_meta.md) | Authoritative tool UI metadata: built-in catalog + plugins, one list out. |
| [transport.md](transport.md) | Distributed plugin transport layer. |
| [types.md](types.md) | 4 classes, 0 functions |
| [_context_api.md](_context_api.md) | 19 classes, 2 functions |
| [_discovery_common.md](_discovery_common.md) | 3 classes, 3 functions |
| [_discovery_ea.md](_discovery_ea.md) | 1 classes, 0 functions |
| [_discovery_loader.md](_discovery_loader.md) | 1 classes, 0 functions |
| [_ea_loader.md](_ea_loader.md) | Explicit, ``sys.path``-free loader for EA plugin packages. |
| [_packaging_spec.md](_packaging_spec.md) | 1 classes, 6 functions |
| [_packaging_write.md](_packaging_write.md) | 1 classes, 13 functions |
| [_packaging_zip.md](_packaging_zip.md) | 0 classes, 18 functions |
| [_sdk_guard_analyzer.md](_sdk_guard_analyzer.md) | Stateful AST visitor implementing the plugin SDK source rules. |
| [_sdk_guard_ast.md](_sdk_guard_ast.md) | Pure rule tables, data types and helpers for :mod:`encre.plugins.sdk_guard`. |
| [_transport_core.md](_transport_core.md) | 8 classes, 15 functions |
| [_transport_native.md](_transport_native.md) | Native-sandbox child process helpers for `encre.plugins.transport`. |
| [_trust_store.md](_trust_store.md) | HMAC-authenticated host trust ledger for deployed bundled EA packages. |
| [_worker_io_policy.md](_worker_io_policy.md) | Filesystem policy helpers for the subprocess worker audit hook. |
| [sdk_guard.md](sdk_guard.md) | Plugin SDK conformance: plugins use the SDK, never the internals. |

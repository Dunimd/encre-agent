# Public API & Snapshot Gate

The top-level `encre` namespace is the curated, snapshot-gated surface of the
harness. Internal modules may change freely; anything exported via
`encre.__all__` is frozen until the snapshot is refreshed deliberately.

The published `encre-harness` distribution (`harness/`) owns this surface. The
product (`core/encre_agent`, `cli/`, `ea-cwh/`) installs it as a dependency and
imports both the curated top-level names (`from encre import ...`) and harness
submodules directly (`encre.agent`, `encre.kernel.services`,
`encre.backends.provider_*`, `encre.pluginapi.*`, ...). What the architecture
gate does forbid for product code is bypassing the kernel seam: no direct
`encre._native` import (`product_kernel_imports()` in
`harness/tools/arch_check.py`).

## Public surface

`encre.__all__` (in `harness/encre/__init__.py`) is a curated literal list.
The current snapshot in `harness/tools/api_snapshot.json` records **76**
exported symbols — entry points (`Agent`, `AgentConfig`, tools, sessions,
events, errors, ports) and the primary extension points. Additional alias names
(375 entries) stay in `_LAZY_IMPORTS` so existing `from encre import X` keeps
working; every name resolves lazily through `encre.__getattr__`.

The `encre._internal` module no longer exists; the legacy lazy-access shim was
replaced by the curated `__all__` list. The submodule `config_store` is served
by `_LAZY_SUBMODULES` in `encre.__init__`.

## Kernel access

The compiled `encre._native` extension is **base internal** and is not part of
the public surface. Product code reaches Rust only through `encre.native_api`, which re-exports the compiled extension's
names (`SandboxSession`, `apply_diff`, `bash_analyze_command`, ...); the list is
the module's `__all__`. Representative seam functions:

| Public name | Purpose |
|---|---|
| `plugin_ui_allowed(plugin_id, surface, detail="")` | Fail-closed plugin UI permission gate |
| `hkdf_sha256_extract(salt, ikm)` | RFC 5869 HKDF Extract |
| `hkdf_sha256_expand(prk, info, length=32)` | RFC 5869 HKDF Expand |
| `build_secret()` | Build-time injected vendor secret, or `None` |

A kernel capability the product needs but this seam lacks is a base gap to fix
in `harness/encre/native_api.py` — never a reason to import the extension.

Product-owned modules are not part of the base surface: `encre_agent.crypto`
(`encrypt` / `decrypt` / `ensure_keyfile`) and `encre_agent.migration`
(`export_all` / `import_all`) belong to `encre-agent` and are imported from
their own module paths.

Core aliases keep the plan's names while pointing at the canonical type:

| Public name | Canonical implementation |
|---|---|
| `Agent` / `Tool` / `Session` / `Plugin` / `Event` | `EncreAgent` / `EncreTool` / `EncreSession` / `EncrePlugin` / `EventEnvelope` |
| `Backend` | `encre.backends.base.BaseBackend` |
| `Phase` | `encre.loop.phase_api.LoopPhase` |
| `Skill` | `encre.skills.types.BundledSkillDefinition` |
| `Command` | `encre.slash_commands.SlashCommandDef` |
| `Hook` | `encre.hooks.file_loader.HookEntry` |
| `Store` | `encre.storage.memory.MemoryStore` |
| `Policy` | `encre.contracts.ports.PolicyPort` |
| `ErrorKind` | `encre.errors.ErrorCode` |
| `SubAgentSpec` | `encre.config.SubAgentConfig` |
| `run` / `stream` | module-level helpers in `encre.agent` |
| `tool` | decorator in `encre.tools.base` |
| `delegate` | `encre.delegation.delegate` |

`pluginapi/` stays frozen and is aligned with this surface.

## Snapshot gate

`harness/tools/api_snapshot.json` records every exported name with its kind and
a deterministic parameter-shape signature (scalar defaults only; opaque object
defaults collapse to `<default>` so set/repr ordering cannot cause false drift).

```powershell
python harness/tools/api_snapshot.py            # verify; exit 1 on drift
python harness/tools/api_snapshot.py --update   # rewrite after an approved change
```

The check runs in CI (`.github/workflows/build-binary.yml`, step "Public API
snapshot") on every platform. A failing gate means one of:

1. **Added export** — either keep it internal or add it to the surface with
   documentation.
2. **Removed export** — verify no consumer remains, then confirm the removal is
   a major-version change (semver, plan §7.2).
3. **Signature change** — update the snapshot and attach the migration note to
   the same PR.

## Rules

- Prefer the top-level `encre` surface for stable capability access; plugins
  use `encre.pluginapi` only (enforced by `sdk_guard` in `arch_check.py`).
- Product code must never import `encre._internal` (removed) or
  `encre._native` directly; kernel access goes through `encre.native_api`. The
  former `encre.native` compatibility forwarder has been removed; its names now
  live only in `encre.native_api`.
- Deprecation window: at least one minor release before deletion.
- Never hand-edit the JSON snapshot; always regenerate with `--update`.
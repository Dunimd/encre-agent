# Migration — replace, never stack

Encre Agent must stay a single flagship implementation per capability. Adding a second
implementation is a defect, not a feature. This page is the required protocol whenever a new
implementation supersedes an existing one.

## Hard rules

1. **One canonical owner.** Decide the target module/API that becomes the only implementation
   before writing code.
2. **Same-change replacement.** The new implementation and the removal of the old one land in
   the same change. No intermediate "both work" state.
3. **Full call-site migration.** Every consumer is migrated, not adapted with a wrapper:
   harness, gateway handlers/protocol, bundled plugins, desktop main/preload/renderer, SDK,
   CLI, config, persisted data, docs, tests.
4. **No residue.** Old symbols, routes, IPC channels, WS messages, config keys, env vars,
   files, aliases, re-exports, compatibility shims, and dead branches are deleted.
5. **No shims without approval.** Deprecation shims, feature flags, or dual-write paths are
   allowed only when the user explicitly requests a transition window.
6. **Converge duplicates.** Two existing implementations of the same concern are consolidated
   into one; do not wrap both behind an abstraction.

## Migration protocol

1. Name the canonical target (module, class, event, channel, route, config key).
2. Inventory every reference with `rg` (see table below).
3. Migrate consumers layer by layer, keeping the build green at each step.
4. Delete the old implementation and its tests/docs in the same change.
5. Migrate persisted state/config if the old shape was serialized; add a one-shot migration
   only if old data must survive, then delete the migration once applied.
6. Update the matching `AGENTS/` pages and the parent `_modules.md` index.
7. Verify residue, build, typecheck, and version bump for breaking changes.

## Residue check

| Layer | Search |
|---|---|
| Python | `rg -n "OldSymbol\|old_module\|old_config_key" core harness cli ea-cwh core/ea_tools` |
| Rust | `rg -n "old_fn\|old_module" native` + `cargo check -p encre -p encre-py` |
| Desktop | `rg -n "old:channel\|OldComponent\|oldEvent" desktop` + `npm run typecheck` |
| Plugins | `rg -n "old_manifest_field\|old_helper" core/ea_tools` |
| Docs | `rg -n "OldSymbol\|old/path" AGENTS docs` |
| Build | `python build.py` (or the affected stages) must pass |

## Definition of done

- Exactly one implementation exists for the capability.
- `rg` finds zero references to the old name/path/channel/key anywhere in the repo.
- Build and typecheck pass with 0 errors and 0 warnings.
- Affected `AGENTS/` pages, `_modules.md` indexes, and version numbers are updated.
- The change description states what was replaced and what was deleted.

## Forbidden patterns

- `try: new() except: old()` fallbacks.
- Keeping the old module "for compatibility" without an explicit user request.
- Re-exporting the old symbol from the new module to avoid updating imports.
- Feature flags that keep both implementations alive indefinitely.
- Copy-pasting the old logic into the new module and leaving the original in place.

# Build & Release —build.py, CI, Versioning

## `build.py` (the only root script)

```powershell
python build.py                 # full pipeline
python build.py plugins         # deploy bundled plugins only
python build.py sign            # sign bundled packages + refresh the runtime trust root
python build.py version-check   # verify internal versions match version.json (exit 1 on drift)
python build.py cli             # build/cli/encre-plugin[.exe]
python build.py vendor          # dist/vendor/ (official plugin wheels + catalog.d)
python build.py mirror          # regenerate the split-repository mirrors and push them
python build.py clean           # remove build artifacts
```

Flags: `--locales/-L <list>` (default: all registry locales), `--filter <pattern>`
(repeatable, for vendor builds), `--publish-vendor` (network: PyPI upload + registry PR),
`--no-push` (mirror only: refresh the checkouts without pushing).

## Split repositories (`mirror`)

This repository is the single source of truth. Two source trees also ship as
standalone repositories, published as read-only mirrors:

| Mirror | Source trees | Destination |
|---|---|---|
| `encre-agent-harness` | `harness/` (at root) + `native/` (at `native/`) | `repos/encre-agent-harness` |
| `encre-agent-plugins` | `core/ea_tools/` (at root) | `repos/encre-agent-plugins` |

`mirror_repos()` wipes each checkout except `.git`, re-copies the source trees
(`MIRROR_EXCLUDE` drops caches, `*.pyd`, `*.sig`, `target/`, `data/`,
`*.egg-info`), copies the mirror-only `.gitignore` from `.github/mirror/<name>/`
plus the root `LICENSE`, then commits `sync: <name> from <sha>` and pushes to
**every configured remote** —GitHub (`origin`) and Gitee (`gitee`), both set up
by CI (`MIRROR_ROOT` overrides `repos/`). It runs **before**
`ensure_build_python()` / `check_prerequisites()`, so any interpreter can execute
it. `.github/workflows/mirror.yml` clones both targets and attaches both remotes,
then runs `python build.py mirror` on a `master` push touching the mirrored
paths; it needs the `MIRROR_GITHUB_TOKEN` + `MIRROR_GITEE_TOKEN` secrets and the
optional `MIRROR_GITEE_USER` variable. Never edit `repos/` by hand: it is
regenerated, and it is git-ignored.

`build()` stage order (source of truth: `build.py`):

0. `write_versions()` —stamp every internal version location from the root `version.json`
   file, so every artifact built below carries one version.
0b. `sign_plugins()` —sign bundled plugin packages before deployment, so each
   `encre-plugin.sig` sidecar is copied with its package.
1. `install_deps()` —Python/Node build deps.
2. `deploy_plugins()` —deploy bundled EA packages to the shared install dir.
3. Compile Rust: `cd native && cargo build --release -p encre-py`; copy the produced
   `_native` binary to `harness/encre/`; delete stray `_native*` from `core/encre_agent/`
   (hard-fails if the binary is missing).
4. `build_wheels()` —build `encre-harness` first, then `encre-agent` (product; depends on the harness wheel).
   Both wheels install into the shared `encre` namespace. `harness/pyproject.toml` lists
   `_native.pyd` / `_native.pyi` as package data so a plain wheel install still has the kernel;
   `encre/modes/spec` is shipped only by `encre-harness` (the core duplicate was removed), so the
   agent wheel must never re-introduce it.
5. `build_server()` —PyInstaller bundle of `encre_agent.server.app` →`build/server/encre-server/`.
6. `build_cli()` —PyInstaller `encre-plugin`.
7. `build_vendor()` —official tools/skills →wheels + `catalog.d` entries in `dist/vendor/`
   (parallel per package).
8. `build_frontend(locales)` —install desktop deps, esbuild front-end.
9. Stamp `desktop/node_modules/node-pty/build/Release/.forge-meta` to skip Electron rebuild.
10. `npx electron-builder --publish never` (+ `--x64`/`--arm64` from `TARGET_ARCH`).
11. Copy installers from `desktop/release/` to the repo root.
12. Optional `publish_vendor_registry()` (only network step).

Env: `TARGET_ARCH` (`x64`/`arm64`), `ENCRE_EA_SECRET` (baked into the native extension at
compile time), `ENCRE_EXA_API_KEY` (the only supported Exa search key variable; required by
the full build and baked into the packaged server's `_internal/encre/search/_build_baked.py`),
`PYO3_USE_ABI3_FORWARD_COMPATIBILITY=1` (set internally).

Prerequisite checks: Python ≥.14, Node, Rust, and platform toolchain; `check_prerequisites()`
installs deps for the `build` command.

## CI — `.github/workflows/ci.yml` (blocking gates)

Triggers: `push` to `master` and `pull_request` touching `backend/tests/**`, `harness/**`,
`core/**`, `sdk/**`, `native/**`, `pyproject.toml`, `build.py`, `.github/workflows/**`;
plus `workflow_dispatch` (`concurrency` cancels superseded runs per ref). Every step is a
merge blocker:

| Job | Runner | Gates |
|---|---|---|
| `harness` | `ubuntu-latest`, Python matrix **3.11 / 3.12 / 3.13 / 3.14** | harness standalone `pytest tests` (product layer absent) → install `core` → `ruff check --config pyproject.toml harness/encre core harness/tools harness/evals sdk backend/tests harness/tests build.py` → `mypy --config-file pyproject.toml harness/encre/contracts harness/encre/kernel` → `harness/tools/arch_check.py`, `complexity_check.py`, `async_block_check.py`, `doc_check.py`, `concurrency_audit.py`, `api_snapshot.py` → `harness/evals/run_evals.py` → full root `pytest` → runtime benchmark threshold gate (`harness/benchmarks/bench_runtime.py --check --json ...`, Python 3.14 only; missing/skipped/errored benchmarks fail closed, record uploaded as `runtime-bench-<run>`) |
| `ts-sdk` | `ubuntu-latest`, Node 22, Python 3.12 | `npm run build --prefix sdk`, `node sdk/check.mjs --list`, then `pytest harness/tests/test_sdk_checker_core.py` (non-vacuous plugin frontend gate) |
| `native` | `ubuntu-latest` + `windows-latest` | `cargo test -p encre --lib`, `cargo test -p encre --test ssrf_guard`, `cargo test -p encre --test bash_safety_guard`, `cargo check -p encre-py` (in `native/`) |

## CI — `.github/workflows/benchmark-core.yml`

Manual-only (`workflow_dispatch`) benchmark pipeline; never runs on untrusted PRs.
Inputs select the benchmark (`swebench` / `terminal-bench`), instance limits, dataset
source, and optional offline `fixture_mode`. Runs on `ubuntu-latest` with Python 3.11 and
writes artifacts under `artifacts/swebench` / `artifacts/terminal-bench`.

## CI —`.github/workflows/build-binary.yml`

Triggers: `push` to `master`, `release: published`, `workflow_dispatch`.

Matrix (5 runners, `fail-fast: false`), one installer per platform with **all locales**:

| Runner | Target | Arch |
|---|---|---|
| `ubuntu-latest` | `linux-x64` | x64 |
| `ubuntu-24.04-arm` | `linux-arm64` | arm64 |
| `windows-latest` | `windows-x64` | x64 |
| `macos-15-intel` | `macos-x64` | x64 |
| `macos-latest` | `macos-arm64` | arm64 |

Steps: checkout →Python **3.14** →Node **20** →Rust stable →`python build.py`
→upload artifacts:

| Artifact | Path |
|---|---|
| `encre-<target>` | `*Setup*.exe`, `*Setup*.pkg`, `*Setup*.deb`, `*Setup*.rpm` |
| `encre-wheels-<target>` | `dist/wheels/*.whl` |
| `encre-server-<target>` | `build/server/encre-server/` |
| `encre-cli-<target>` | `build/cli/encre-plugin*` |

Required secrets: `ENCRE_EA_SECRET`, `ENCRE_EXA_API_KEY` (never printed).

## Versioning

The **single source** is the root `version.json` file (standard JSON with one
`"version"` key, currently `{"version": "0.5.1"}`).
`write_versions()` stamps it into `_VERSION_TARGETS`; `check_versions()` recomputes the same
edits and reports every drifted file/line (`python build.py version-check` exits non-zero).
`ea-cwh` is not a target and keeps its calendar version.

| Artifact | Scheme | File(s) stamped from `version.json` |
|---|---|---|
| Desktop | SemVer | `desktop/package.json`, `desktop/renderer/src/settings/settings.ts` (`APP_VERSION`) |
| Harness / product | SemVer | `harness/pyproject.toml` (`encre-harness`), `core/pyproject.toml` (`encre-agent`), `harness/encre/contracts/version.py` (`HARNESS_VERSION`) |
| Rust crates | SemVer | `native/crates/encre-core/Cargo.toml`, `native/crates/encre-py/Cargo.toml` |
| `ea-plugin-cli` | SemVer | `cli/pyproject.toml`, `cli/ea_plugin_cli/__init__.py` (`__version__`) |
| Plugin UI SDK | SemVer | `sdk/package.json`, `sdk/src/contract.ts`, `desktop/renderer/src/plugin_sdk/contract.ts`, `cli/ea_plugin_cli/sdk_dist/index.js`, `cli/ea_plugin_cli/sdk_dist/contract.d.ts` (`PLUGIN_SDK_VERSION`) |
| Help site | SemVer | `docs/help/package.json` |
| `ea-cwh` | Calendar | `ea-cwh/pyproject.toml` (not stamped from `version.json`) |

Other stamped constants in `_VERSION_TARGETS`: `harness/encre/policy_version.py`
(policy artifact versions), `harness/encre/improve/verification.py` (`VERIFIER_VERSION`),
`harness/encre/contracts/tools.py` (tool spec `version`), `harness/encre/plugins/types.py`
(`engines["encre"]`), and the `encre-harness==` pin inside `core/pyproject.toml`.

## Plugin signing —`sign_plugins()`

`python build.py sign` (also stage 0b of the full build) signs every immediate
`core/ea_tools/*` directory that ships `encre-plugin.json` or `pyproject.toml`:

- The Ed25519 private key comes from `ENCRE_SIGNING_KEY_FILE` (default
  `~/.encre/signing/ea-plugin-ed25519.pem`) and is generated on first use by
  `encre.plugins.signing.load_or_create_private_key`.
- `signing.sign_package` writes an `encre-plugin.sig` sidecar
  (`alg`, `key_id`, `digest`, `signature`) into each package.
- The matching public key is merged into the bundled trust root
  `harness/encre/plugins/trust/plugin_keys.json` (`{"keys": {}}` in a clean tree).

At runtime `integrity.verify_integrity` verifies the sidecar through
`signing.load_trusted_keys()`, which merges that bundled trust root with the JSON file named
by `ENCRE_TRUSTED_PLUGIN_KEYS`. Digest and signature algorithms live only in
`harness/encre/plugins/signing.py`.

## Release gotchas

- Rust compiles **before** wheel/server packaging; manual builds must keep that order.
- `write_versions()` runs first and `sign_plugins()` before `deploy_plugins()`; signing after
  deployment would leave the installed copies unsigned.
- Bump the root `version.json` only, then run `python build.py version-check` before committing.
- The native extension is mandatory: builds abort rather than ship without it.
- `_native` ownership is the harness distribution; the core tree is scrubbed.
- Installer filenames may start with `EA Setup` or `Encre Setup`; both are copied to root.
- Generated trees (`build/`, `dist/`, `node_modules/`, `desktop/dist/`), caches, and
  `docs/help/node_modules` are never hand-edited.

## Core hardening (2026-12-27)

- Documentation gate (2027-01-01): `harness/tools/doc_check.py` fails CI when any per-source `AGENTS/*/*.md` page links to a missing/escaping source or its `| Size | N lines |` row disagrees with the actual source line count (`--fix` rewrites stale rows in place; covered by `harness/tests/test_doc_check.py`, 5 tests).
- Architecture gates (2027-01-01): `arch_check.py` adds the shrink-only `LEGACY_PART_SLICES` rule (`legacy_part_slices()` / report key `legacy_part_slices`): the allowlist is now empty after all 54 former slices were refactored, so any `*_part*.py` module fails the gate. `complexity_check.py` adds the G4 function-complexity ratchet: Ruff `C901`/`PLR0912`/`PLR0915` thresholds come from root `pyproject.toml` (`max-complexity = 25`, `max-branches = 25`, `max-statements = 120`); `harness/tools/complexity_baseline.json` freezes 79 existing `path:rule:qualname -> metric` offenders, rejecting new offenders and any metric increase while allowing reductions (`--write-baseline` refreshes deliberately; wired into the Python CI job).
- Architecture gates (2026-12-27): `arch_check.py` adds `wheel_namespace_violations()` / report key `wheel_namespace` (J.2 cross-wheel `encre` namespace isolation), recognizes literal dynamic imports for package edges, removes the `observe.py`/`tool_host.py` seam-owner exemptions in favor of `capabilities/os_probe.py`, and keeps `files_over_800_lines` at 28 after splitting `sdk_guard.py` (385 lines) and moving `_Analyzer` to `_sdk_guard_analyzer.py` (505 lines). Deterministic non-target package SCCs are now zero (events/utils/storage/capabilities cycles broken by lazy imports and canonical `RetryObservation`); `silent_excepts` is 0.
- Harness extras include `otlp` and `a2a`; `_native` is built and deployed in CI before installing harness (`harness/pyproject.toml` package-data still ships `_native.pyd` / `_native.so` / `_native.pyi`).
- API snapshot was refreshed (`76 public symbols`, `EncreConfig` SSH fields) and remains the drift gate.

## 2026-12-27 CI + benchmark workflow hardening

CI push/PR path filters now include `cli/**`, `ea-cwh/**` and `desktop/**`; the Python ruff gate also covers `cli` and `ea-cwh`. `.github/workflows/benchmark-core.yml` no longer interpolates `inputs.*` directly into `run:` shell: all user inputs flow through step `env` variables (and run-info metadata reads `os.environ`), eliminating expression/script injection. `tb_version` is now forwarded via `--tb-version` to `terminal_bench_agent.py` and recorded in its trajectory payload (and in `run-info.json`); `EncreTerminalBenchAgent` accepts `tb_version` / `ENCRE_TB_VERSION`.

## 2026-12-27 CI job additions

- `desktop` job: Node 22, `npm ci --prefix desktop --ignore-scripts`, then `npm run typecheck --prefix desktop` (main + renderer strict typecheck).
- `plugin-repo` job: Python 3.12, installs `pytest`/`pytest-asyncio`, and runs `backend/tests/test_ea_cwh.py` + `backend/tests/test_plugin_cli.py` separately from the harness matrix.
- Path filters already include `desktop/**`, `ea-cwh/**`, and `cli/**`, so both jobs trigger on their sources.

## Native extension shadow copies

`build.py` (`build_native`) and `desktop/build.js` both deploy the release artifact to `harness/encre/_native.pyd` / `.so` and then best-effort delete stale ABI-tagged siblings such as `_native.cp314-win_amd64.pyd`. Python prefers those suffixes, so a leftover copy would silently shadow the freshly built extension; a running process can hold one, in which case both scripts warn and the instance must be closed and the build re-run.

- Architecture gates (2026-12-30): `forbidden_package_edges()` now enforces the one-way SDK boundary (harness core and `core/encre_agent` never import `encre.pluginapi`; only SDK facades and concrete plugins do) and `imports_of()` reads sources as UTF-8 with BOM tolerance. The base plugin guard parses SDK facade export tables statically instead of importing the SDK, and host-backed facade sources/namespaces are registered through `encre.contracts.host_extensions`.

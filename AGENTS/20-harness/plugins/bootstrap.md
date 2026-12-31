# `harness/encre/plugins/bootstrap.py`

**Purpose** — Declarative environment provisioning for plugins (CLI installation is one case, arbitrary `"always"` setup steps run even without `requires_bins`), plus live CLI status/version probing.

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Size | 547 lines |
| Tag | — |
| `__all__` | — |
| Source | [bootstrap.py](../../../harness/encre/plugins/bootstrap.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `RequirementReport` | class | `class RequirementReport` | Outcome of one `ensure_plugin_requirements` pass (`ok`, `resolved`, `missing`, `installed`, `ran`, `errors`). | PUBLIC |
| `current_platform_key` | function | `def current_platform_key() -> str` | Artifact platform key for this host (`win32-x64`, `darwin-arm64`, `linux-x64`, ...). | PUBLIC |
| `installable_bins` | function | `def installable_bins(manifest: Any) -> list[str]` | `requires_bins` names the plugin can install by itself (downloadable `binaries` entry or matching `bootstrap` step). | PUBLIC |
| `find_bin` | function | `def find_bin(name: str, *, pkg_dir: str = '', data_dir: Path \| None = None) -> str` | Locate an executable on PATH or in the package / plugin-data `bin/` directories. | PUBLIC |
| `clear_bin_status_cache` | function | `def clear_bin_status_cache() -> None` | Drop cached CLI version probes (called after a provisioning install). | PUBLIC |
| `bin_status` | function | `def bin_status(name: str, *, pkg_dir: str = '', data_dir: Path \| None = None, env: dict[str, str] \| None = None, probe: Any = None) -> dict[str, Any]` | Live `{"installed": bool, "version": str}` for one required CLI; custom `probe` overrides the default `<resolved> --version`. | PUBLIC |
| `bin_status_map` | function | `def bin_status_map(manifest: Any) -> dict[str, dict[str, Any]]` | Status map for every executable in `manifest.requires_bins`, resolving probes from `manifest.bin_probes` / `binaries[].probe`. | PUBLIC |
| `step_command` | function | `def step_command(step: dict[str, Any]) -> tuple[Any, str]` | Normalise a provisioning/auth step's `command` (argv list or string); reused by `encre.plugins.auth`. | PUBLIC |
| `host_platform` | function | `def host_platform() -> str` | Coarse host platform (`win32` / `darwin` / `linux`). | PUBLIC |
| `step_platform_ok` | function | `def step_platform_ok(step: dict[str, Any]) -> bool` | Check a step's optional `platforms` / `platform` filter against the current host. | PUBLIC |
| `ensure_plugin_requirements` | function | `def ensure_plugin_requirements(manifest: Any, *, run_commands: bool \| None = None) -> RequirementReport` | Provision the declared environment: resolve/download CLI requirements and run trusted manifest provisioning steps (including `when: "always"` steps with no `requires_bins`). | PUBLIC |

## Behaviour

- Detection order per `manifest.requires_bins` entry: PATH → package `bin/` → plugin data `bin/`.
- Missing executables are installed from `manifest.binaries` (platform artifact with
  `urls` + `sha256`, downloaded into the plugin data `bin/` directory and hash-verified).
- `manifest.bootstrap` is the general environment-provisioning step list: in addition to
  `when: "bin_missing:<bin>"`, steps may use `when: "always"` (or no `when`) to initialise an
  arbitrary environment; those steps run on activation even when the manifest declares no
  `requires_bins`.  Optional `platforms` / `platform` filter against `win32` / `darwin` /
  `linux`, `command` (argv list or string), optional `timeout`.  Only trusted tiers
  (`mandatory` / `system-default`) execute steps; untrusted `tier="user"` packages never do.
- `manifest.bin_probes` customises version detection per required bin: a command string,
  argv list, or `{"command": ..., "pattern": "regex"}`.  `{bin}` in argv (or a leading bare
  bin name) resolves to the detected executable; `pattern`'s first capture group (or whole
  match) becomes the version, otherwise the first semver-like token / successful first output
  line is used.  Default probe is `<resolved> --version`.
- After a step succeeds, `_refresh_process_path` merges the persisted Windows PATH into the
  running process so a freshly installed CLI resolves without restarting the app.
- On Windows, list commands whose executable resolves to a `.cmd`/`.bat` shim (e.g. `npm`)
  are wrapped with `cmd /c` before spawning because `CreateProcess` cannot run batch files.
- `manifest.env` is merged into the child environment of bootstrap commands and, for trusted tiers (`mandatory` / `system-default`), injected into matching CLI terminal commands through `CliGrantDecision.env`.
- Never raises: failures are recorded in `RequirementReport.errors` and logged.
- `installable_bins(manifest)` is the single predicate for "auto-installed CLI": a bin is
  self-installable when `binaries` names it or a bootstrap step targets it (`bin_missing:<bin>` /
  `always`). The registry snapshot exposes it as `auto_install_bins`.
- Scheduled off the activation path by `activation._schedule_requirement_bootstrap`; when a
  step ran or a binary was installed, activation clears the version cache and calls
  `_notify_plugins_changed()` so `bin_status` in the frontend refreshes.

## Classes

### `RequirementReport`

Visibility: **PUBLIC**

| Field | Type | Default |
|---|---|---|
| `ok` | `bool` | `True` |
| `resolved` | `list[str]` | `field(default_factory=list)` |
| `missing` | `list[str]` | `field(default_factory=list)` |
| `installed` | `list[str]` | `field(default_factory=list)` |
| `ran` | `list[list[str]]` | `field(default_factory=list)` |
| `errors` | `list[str]` | `field(default_factory=list)` |

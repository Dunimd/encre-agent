# `harness/encre/plugins/package_deps.py`

**Purpose** — Automatic third-party dependency installation for plugin packages (Python / Node / Rust).

| Field | Value |
|---|---|
| Package | `harness.encre.plugins` |
| Source | [package_deps.py](../../../harness/encre/plugins/package_deps.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PackageDependencyError` | class | `class PackageDependencyError(RuntimeError)` | Raised when a package's declared third-party deps fail to install. | PUBLIC |
| `PackageDependencies` | class | `@dataclass class PackageDependencies` | Declarations discovered inside one plugin package directory. | PUBLIC |
| `DependencyReport` | class | `@dataclass class DependencyReport` | Outcome of one `install_package_dependencies` pass. | PUBLIC |
| `scan_package_dependencies` | function | `def scan_package_dependencies(pkg_dir: str \| Path) -> PackageDependencies` | Discover Python (`pyproject.toml` dependencies + `requirements*.txt`), Node (`package.json`) and Rust (`Cargo.toml`) dependency manifests without importing package code. | PUBLIC |
| `install_package_dependencies` | function | `def install_package_dependencies(pkg_dir: str \| Path, plugin_name: str='', *, timeout: float=900.0, force: bool=False) -> DependencyReport` | Install missing declared dependencies: pip (with `--user` for non-venv system interpreters), npm (`--no-package-lock`), cargo fetch. Per-plugin marker stored under `plugin_data/<plugin>/package_dependencies.json`. | PUBLIC |

## Behaviour

- Host distributions (`encre-harness`, `encre-agent`, `encre`, `ea-plugin-cli`) are skipped; only third-party requirements are installed.
- Explicit installs (`_finalize_install`, market upload/unpack path) call this before discovery/activation with `force=True`; a failure rejects and rolls back the install.
- Already-deployed packages self-heal on activation through `activation._schedule_requirement_bootstrap` (off the activation path).
- `node_modules` is excluded from the signed package digest and bundled-package deployment copy; wheel installs preserve `Requires-Dist` metadata into the generated `pyproject.toml`.

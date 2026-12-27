# `core/encre_agent/bundled_plugins.py`

**Purpose** — Locate the plugin packages shipped with Encre Agent and register the locator
with the harness.

The harness (`harness/encre/plugins/ea_scan.py`) owns plugin deployment *mechanics* but
deliberately hardcodes no product directory. This product module resolves where `ea_tools/`
lives for the running mode and installs the locator through
`encre.plugins.ea_scan.set_bundled_source_provider`.

Run modes:

- frozen application — `<bundle>/ea_tools` (PyInstaller data under `sys._MEIPASS`);
- source checkout — `<repo>/core/ea_tools`;
- pip-installed product — no shipped tree, locator returns `None` and discovery falls back
  to entry points plus the install directory.

Registration happens once, when `encre_agent.gateway.run` is imported — the module every product
entry path (server, gateway) goes through.

| Field | Value |
|---|---|
| Package | `encre` |
| Tag | — |
| Source | [bundled_plugins.py](../../core/encre_agent/bundled_plugins.py) |

## Public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `bundled_plugin_source` | function | `def bundled_plugin_source() -> Path \| None` | Return the directory holding the shipped plugin packages, if any. | PUBLIC |
| `install_bundled_plugin_source` | function | `def install_bundled_plugin_source() -> None` | Register `bundled_plugin_source` with the harness (idempotent). | PUBLIC |

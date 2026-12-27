# `harness/encre/capabilities/os_probe.py`

**Purpose** — Read-only Windows desktop metadata probes and the single owner for `ctypes` calls used by business modules.

| Field | Value |
|---|---|
| Package | `harness.encre.capabilities` |
| `__all__` | foreground_window_title, resolve_shortcut_target |
| Source | [os_probe.py](../../../harness/encre/capabilities/os_probe.py) |

| Symbol | Signature | Purpose |
|---|---|---|
| `foreground_window_title` | `def foreground_window_title() -> str` | Active window title via `user32.GetForegroundWindow` / `GetWindowTextW`; empty on failure/non-Windows. |
| `resolve_shortcut_target` | `def resolve_shortcut_target(lnk_path: str) -> str` | Resolve a `.lnk` via COM `IShellLinkW`; calls `IPersistFile::Load` (vtable slot 5, `STGM_READ=0`) and `GetPath` (slot 3, `SLGP_RAWPATH=4`); empty if unresolved/non-Windows. |

## Flagship hardening (2026-12-27)

- `encre.memdir.observe` and `encre.improve.evolution.tool_host` delegate here; `arch_check.SEAM_OWNER_EXTRA` no longer whitelists those business modules.
- `CoUninitialize` failures are logged at debug level (no silent except handlers).

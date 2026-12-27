# `harness/encre/pluginapi/ssh.py`

**Purpose** - Sandbox-aware SSH/SFTP capability SDK facade.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Source | [ssh.py](../../../harness/encre/pluginapi/ssh.py) |

Exports are registered through `_EXPORTS` and installed with `install_facade`;
`encre.pluginapi.ssh` is the only SSH surface plugins may import (raw SSH/socket
libraries remain forbidden by `sdk_guard`). Backing module:
`encre.capabilities.ssh`.

| Export | Backing |
|---|---|
| `SSHError` | `encre.capabilities.ssh:SSHError` |
| `ssh_settings` | `encre.capabilities.ssh:ssh_settings` |
| `ssh_host_profiles` | `encre.capabilities.ssh:ssh_host_profiles` |
| `ssh_config_hosts` | `encre.capabilities.ssh:ssh_config_hosts` |
| `ssh_exec` | `encre.capabilities.ssh:ssh_exec` |
| `ssh_script` | `encre.capabilities.ssh:ssh_script` |
| `ssh_ping` | `encre.capabilities.ssh:ssh_ping` |
| `ssh_upload` | `encre.capabilities.ssh:ssh_upload` |
| `ssh_download` | `encre.capabilities.ssh:ssh_download` |
| `ssh_ls` | `encre.capabilities.ssh:ssh_ls` |
| `ssh_stat` | `encre.capabilities.ssh:ssh_stat` |
| `ssh_mkdir` | `encre.capabilities.ssh:ssh_mkdir` |
| `ssh_remove` | `encre.capabilities.ssh:ssh_remove` |
| `ssh_rename` | `encre.capabilities.ssh:ssh_rename` |
| `ssh_scan` | `encre.capabilities.ssh:ssh_scan` |

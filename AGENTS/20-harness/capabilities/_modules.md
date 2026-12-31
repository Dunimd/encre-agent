# capabilities — module index

| File | Purpose |
|---|---|
| [__init__.md](__init__.md) | 0 classes, 0 functions |
| [document_manager.md](document_manager.md) | 2 classes, 3 functions |
| [_encoding.md](_encoding.md) | 0 classes, 3 functions |
| [_loop_context.md](_loop_context.md) | Shared active/parent loop binding context (lower layer than ``tools``). |
| [fs.md](fs.md) | Filesystem seam: the only way the agent writes to disk. |
| [fs_dir.md](fs_dir.md) | Directory, copy/move and temp-file primitives of the filesystem seam. |
| [fs_guard.md](fs_guard.md) | Writable-root guard helpers, protected subtrees and shared WinAPI CreateFile classifier. |
| [host.md](host.md) | Host seam: the only place the project asks the machine who it is. |
| [mail.md](mail.md) | Mail capability seam (SMTP send / IMAP fetch) for plugins and tools. |
| [os_probe.md](os_probe.md) | Read-only Windows desktop metadata probes; single owner for ctypes calls. |
| [net.md](net.md) | Network seam: the only way the agent reaches the network. |
| [process](process/_modules.md) | `process/` |
| [search](search/_modules.md) | `search/` |
| [ssh.md](ssh.md) | Native async SSH/SFTP service backed by `asyncssh`; applies persisted SSH settings, saved profiles, local `~/.ssh/config` aliases, SFTP path management, and host/port scanning. |
| [ssh_config.md](ssh_config.md) | Local OpenSSH config parsing and alias resolution helpers for the SSH capability. |
| [ssh_error.md](ssh_error.md) | Shared `SSHError` exception type for the SSH capability modules. |
| [ssh_fs.md](ssh_fs.md) | Local filesystem helpers for the SSH capability. |
| [ssh_scan.md](ssh_scan.md) | Bounded TCP endpoint and SSH banner scanning for the SSH capability. |

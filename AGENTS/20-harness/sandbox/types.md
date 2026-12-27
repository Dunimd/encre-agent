# `harness/encre/sandbox/types.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.sandbox` |
| Size | 180 lines |
| Tag | — |
| `__all__` | — |
| Source | [types.py](../../../harness/encre/sandbox/types.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SandboxMode` | class | `class SandboxMode` | Execution mode for sandboxed operations. | PUBLIC |
| `NetworkPolicy` | class | `class NetworkPolicy` | Network access policy. | PUBLIC |
| `FileProtection` | class | `class FileProtection` | Level of file-system protection inside the sandbox. | PUBLIC |
| `CGroupLimit` | class | `class CGroupLimit` | Resource limits expressed via cgroups inside container. | PUBLIC |
| `SeccompProfile` | class | `class SeccompProfile` | Seccomp filtering profile. | PUBLIC |
| `NetworkConfig` | class | `class NetworkConfig` | Fine-grained network access policy. | PUBLIC |
| `ResourceConfig` | class | `class ResourceConfig` | CPU / memory / process limits. | PUBLIC |
| `FileProtectionConfig` | class | `class FileProtectionConfig` | File-system isolation policy. | PUBLIC |
| `SeccompConfig` | class | `class SeccompConfig` | Linux seccomp-BPF syscall filtering. | PUBLIC |
| `EnvConfig` | class | `class EnvConfig` | Environment variable policy for sandboxed execution. | PUBLIC |
| `SandboxConfig` | class | `class SandboxConfig` | Comprehensive sandbox configuration. | PUBLIC |
| `SandboxResult` | class | `class SandboxResult` | Result of a sandboxed execution. | PUBLIC |

## Classes

### `SandboxMode` (str, Enum)

Visibility: **PUBLIC** · Execution mode for sandboxed operations.

### `NetworkPolicy` (str, Enum)

Visibility: **PUBLIC** · Network access policy.

### `FileProtection` (str, Enum)

Visibility: **PUBLIC** · Level of file-system protection inside the sandbox.

### `CGroupLimit` (str, Enum)

Visibility: **PUBLIC** · Resource limits expressed via cgroups inside container.

### `SeccompProfile` (str, Enum)

Visibility: **PUBLIC** · Seccomp filtering profile.

### `NetworkConfig`

Visibility: **PUBLIC** · Fine-grained network access policy.

| Field | Type | Default |
|---|---|---|
| `policy` | `NetworkPolicy` | `NetworkPolicy.NONE` |
| `allowed_domains` | `list[str]` | `field(default_factory=list)` |
| `allowed_ports` | `list[int]` | `field(default_factory=list)` |
| `blocked_ports` | `list[int]` | `field(default_factory=list)` |
| `dns_only` | `bool` | `True` |

### `ResourceConfig`

Visibility: **PUBLIC** · CPU / memory / process limits.

| Field | Type | Default |
|---|---|---|
| `memory_limit` | `str` | `'512m'` |
| `cpu_limit` | `float` | `1.0` |
| `pids_limit` | `int` | `64` |
| `no_new_privileges` | `bool` | `True` |
| `address_space_increase` | `int` | `0` |
| `oom_score_adj` | `int` | `1000` |
| `disk_quota_mb` | `int` | `1024` |

### `FileProtectionConfig`

Visibility: **PUBLIC** · File-system isolation policy.

| Field | Type | Default |
|---|---|---|
| `read_only_root` | `bool` | `True` |
| `workspace_mode` | `str` | `'rw'` |
| `allowed_paths` | `list[str]` | `field(default_factory=list)` |
| `blocked_paths` | `list[str]` | `field(default_factory=list)` |
| `symlink_protection` | `bool` | `True` |
| `mount_protection` | `bool` | `True` |
| `tmpfs_exec` | `bool` | `True` |
| `no_suid` | `bool` | `True` |

### `SeccompConfig`

Visibility: **PUBLIC** · Linux seccomp-BPF syscall filtering.

| Field | Type | Default |
|---|---|---|
| `profile` | `SeccompProfile` | `SeccompProfile.UNPRIVILEGED` |
| `extra_blocked_syscalls` | `list[str]` | `field(default_factory=list)` |
| `extra_allowed_syscalls` | `list[str]` | `field(default_factory=list)` |

### `EnvConfig`

Visibility: **PUBLIC** · Environment variable policy for sandboxed execution.

| Field | Type | Default |
|---|---|---|
| `inherit_env` | `bool` | `False` |
| `allow_env_patterns` | `list[str]` | `field(default_factory=list)` |
| `env_vars` | `dict[str, str]` | `field(default_factory=dict)` |
| `deny_secret_patterns` | `list[str]` | `field(default_factory=list)` |

### `SandboxConfig`

Visibility: **PUBLIC** · Comprehensive sandbox configuration.

| Field | Type | Default |
|---|---|---|
| `mode` | `SandboxMode` | `SandboxMode.NONE` |
| `image` | `str` | `'python:3.11-slim'` |
| `workspace_mount` | `str` | `'/workspace'` |
| `workspace_container_path` | `str` | `'/workspace'` |
| `path_isolation` | `bool` | `True` |
| `path_sandbox_dir` | `str` | `''` |
| `network` | `NetworkConfig` | `field(default_factory=NetworkConfig)` |
| `resource` | `ResourceConfig` | `field(default_factory=ResourceConfig)` |
| `file_protection` | `FileProtectionConfig` | `field(default_factory=FileProtectionConfig)` |
| `seccomp` | `SeccompConfig` | `field(default_factory=SeccompConfig)` |
| `env` | `EnvConfig` | `field(default_factory=EnvConfig)` |
| `timeout` | `int` | `120` |
| `disable_sudo` | `bool` | `True` |
| `disable_network_tooling` | `bool` | `True` |
| `disable_interactive` | `bool` | `True` |
| `command_pattern_blocklist` | `list[str]` | `field(default_factory=list)` |
| `max_command_length` | `int` | `4096` |
| `max_output_bytes` | `int` | `2 * 1024 * 1024` |
| `container_labels` | `dict[str, str]` | `field(default_factory=dict)` |
| `extra_mounts` | `dict[str, str]` | `field(default_factory=dict)` |
| `extra_docker_opts` | `list[str]` | `field(default_factory=list)` |

### `SandboxResult`

Visibility: **PUBLIC** · Result of a sandboxed execution.

| Field | Type | Default |
|---|---|---|
| `stdout` | `str` | `` |
| `stderr` | `str` | `` |
| `exit_code` | `int` | `` |
| `timed_out` | `bool` | `False` |
| `duration_ms` | `float` | `0.0` |
| `sandbox_violation` | `str` | `''` |
| `killed` | `bool` | `False` |
| `output_truncated` | `bool` | `False` |
| `pid` | `int` | `0` |
| `security_events` | `list[dict]` | `field(default_factory=list)` |

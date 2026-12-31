# `harness/encre/safety/_safety_rules_part.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.safety` |
| Size | 713 lines |
| Tag | — |
| `__all__` | — |
| Source | [_safety_rules_part.py](../../../harness/encre/safety/_safety_rules_part.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DangerLevel` | class | `class DangerLevel` |  | PUBLIC |
| `BashAnalysis` | class | `class BashAnalysis` | Result of static analysis on a bash command. | PUBLIC |
| `derive_permission_rule` | function | `def derive_permission_rule(tool_name: str, tool_input: dict[str, Any] \| None, effect: str, rule_spec: str='') -> PermissionRule` | Build a scoped ``PermissionRule`` instead of a whole-tool wildcard. | PUBLIC |
| `match_permission_rule` | function | `def match_permission_rule(rule: PermissionRule, tool_name: str, tool_input: dict[str, Any] \| None) -> bool` | Match a ``PermissionRule`` against one tool invocation. | PUBLIC |
| `redact_text` | function | `def redact_text(text: str) -> tuple[str, int]` | Canonical credential redaction: structured patterns (including quoted JSON keys, escaped quotes, and prefixed env var names) plus a context-gated high-entropy pass; returns `(redacted_text, replacement_count)`. | PUBLIC |
| `mask_secrets` | function | `def mask_secrets(text: str) -> str` | Return *text* with credential-shaped values replaced by markers; delegates to `redact_text`. | PUBLIC |
| `contains_secret` | function | `def contains_secret(text: str) -> bool` | Return True when *text* contains a credential-shaped value; delegates to `redact_text`. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_BASH_RULE_TOOLS`, `_primary_arg_text`, `_BASH_FLAG_SUBSTITUTION`, `_BASH_FLAG_REDIRECT`, `_BASH_FLAG_PIPE`, `_BASH_FLAG_CHAINED`, `_BASH_FLAG_NETWORK`, `_BASH_FLAG_FILE_WRITE`, `_BASH_FLAG_SYS_MOD`, `_BASH_FLAG_PRIV_ESC`, `_BASH_FLAG_ENCODED`, `_BASH_FLAG_HOMOGLYPH`, `_BASH_SIGNAL_PATH_VAR_MANIP`, `_BASH_SIGNAL_IFS_MANIP`, `_BASH_SIGNAL_IFS_REFERENCE`, `_BASH_SIGNAL_BACKSLASH_FRAGMENT`, `_BASH_SIGNAL_BRACE_EXPANSION`, `_BASH_SHLEX_OK`, `_BASH_SHLEX_UNBALANCED_QUOTE`, `_BASH_SHLEX_INJECTION`, `_runtime_guard_policy_for`

## Module constants

| Name | Value |
|---|---|
| `_BASH_RULE_TOOLS` | `frozenset({'bash', 'terminal', 'shell', 'powershell', 'sh'})` |
| `_DANGER_CATEGORY_LABEL` | `{'fs': 'filesystem destruction', 'priv-esc': 'privilege escalation', 'shell': '…` |
| `_DANGER_SEVERITY_LEVEL` | `{'critical': DangerLevel.CRITICAL, 'high': DangerLevel.HIGH, 'medium': DangerLe…` |
| `_DANGER_SEVERITY_ORDER` | `{'safe': 0, 'low': 1, 'medium': 2, 'high': 3, 'critical': 4}` |
| `_CAPABILITY_KEYS` | `frozenset({'network', 'file', 'bash_io', 'docker', 'browser', 'workflow', 'git'…` |
| `_BASH_FLAG_SUBSTITUTION` | `1 << 0` |
| `_BASH_FLAG_REDIRECT` | `1 << 1` |
| `_BASH_FLAG_PIPE` | `1 << 2` |
| `_BASH_FLAG_CHAINED` | `1 << 3` |
| `_BASH_FLAG_NETWORK` | `1 << 4` |
| `_BASH_FLAG_FILE_WRITE` | `1 << 5` |
| `_BASH_FLAG_SYS_MOD` | `1 << 6` |
| `_BASH_FLAG_PRIV_ESC` | `1 << 7` |
| `_BASH_FLAG_ENCODED` | `1 << 8` |
| `_BASH_FLAG_HOMOGLYPH` | `1 << 9` |
| `_BASH_SIGNAL_PATH_VAR_MANIP` | `1 << 0` |
| `_BASH_SIGNAL_IFS_MANIP` | `1 << 1` |
| `_BASH_SIGNAL_IFS_REFERENCE` | `1 << 2` |
| `_BASH_SIGNAL_BACKSLASH_FRAGMENT` | `1 << 3` |
| `_BASH_SIGNAL_BRACE_EXPANSION` | `1 << 4` |
| `_BASH_SHLEX_OK` | `0` |
| `_BASH_SHLEX_UNBALANCED_QUOTE` | `1` |
| `_BASH_SHLEX_INJECTION` | `2` |
| `_BASH_DANGER_LEVELS` | `(DangerLevel.SAFE, DangerLevel.LOW, DangerLevel.MEDIUM, DangerLevel.HIGH, Dange…` |

## Classes

### `DangerLevel` (Enum)

Visibility: **PUBLIC**

### `BashAnalysis`

Visibility: **PUBLIC** · Result of static analysis on a bash command.

| Field | Type | Default |
|---|---|---|
| `command` | `str` | ```` |
| `danger_level` | `DangerLevel` | `DangerLevel.SAFE` |
| `injection_detected` | `bool` | `False` |
| `injection_details` | `list[str]` | `field(default_factory=list)` |
| `contains_substitution` | `bool` | `False` |
| `contains_redirect` | `bool` | `False` |
| `contains_pipe` | `bool` | `False` |
| `contains_chained_command` | `bool` | `False` |
| `contains_network_access` | `bool` | `False` |
| `contains_file_write` | `bool` | `False` |
| `contains_system_modification` | `bool` | `False` |
| `contains_privilege_escalation` | `bool` | `False` |
| `contains_encoded_content` | `bool` | `False` |
| `contains_unicode_homoglyph` | `bool` | `False` |
| `write_targets` | `list[str]` | `field(default_factory=list)` |
| `network_targets` | `list[str]` | `field(default_factory=list)` |
| `subcommands` | `list[str]` | `field(default_factory=list)` |
| `shlex_error_type` | `str` | `''` |
| `danger_hits` | `list[dict[str, str]]` | `field(default_factory=list)` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `derive_permission_rule` | `def derive_permission_rule(tool_name: str, tool_input: dict[str, Any] \| None, effect: str, rule_spec: str='') -> PermissionRule` | Build a scoped ``PermissionRule`` instead of a whole-tool wildcard. | PUBLIC |
| `match_permission_rule` | `def match_permission_rule(rule: PermissionRule, tool_name: str, tool_input: dict[str, Any] \| None) -> bool` | Match a ``PermissionRule`` against one tool invocation. | PUBLIC |

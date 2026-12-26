from __future__ import annotations
import fnmatch
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any
from encre.config import PermissionRule
from encre.sandbox.types import NetworkPolicy, SandboxConfig

_BASH_RULE_TOOLS = frozenset({"bash", "terminal", "shell", "powershell", "sh"})


def _primary_arg_text(tool_name: str, tool_input: dict[str, Any] | None) -> str:
    """Extract the primary scope argument for rule matching."""
    if not isinstance(tool_input, dict) or not tool_input:
        return ""
    low = str(tool_name or "").lower()
    if low in _BASH_RULE_TOOLS:
        return str(tool_input.get("command") or "")
    for key in ("file_path", "path", "url", "pattern", "query", "command"):
        val = tool_input.get(key)
        if isinstance(val, str) and val:
            return val
    for val in tool_input.values():
        if isinstance(val, str) and val:
            return val
    return ""


def derive_permission_rule(
    tool_name: str,
    tool_input: dict[str, Any] | None,
    effect: str,
    rule_spec: str = "",
) -> PermissionRule:
    """Build a scoped ``PermissionRule`` instead of a whole-tool wildcard.

    Accepts explicit specs like ``Bash(npm test:*)`` / ``bash(rm -rf *)`` /
    ``file_write(src/*)`` and derives a scoped pattern from the primary argument
    (command prefix or exact target) when no explicit spec is given.
    """
    spec = str(rule_spec or "").strip()
    if "(" in spec and spec.endswith(")"):
        label, _, rest = spec.partition("(")
        return PermissionRule(
            tool=label.strip() or tool_name,
            pattern=rest[:-1],
            effect=effect,
        )
    if spec and spec not in ("*", tool_name):
        return PermissionRule(tool=tool_name, pattern=spec, effect=effect)

    low = str(tool_name or "").lower()
    if low in _BASH_RULE_TOOLS:
        cmd = str((tool_input or {}).get("command") or "").strip()
        tokens = cmd.split()
        prefix = " ".join(tokens[:2]) if tokens else ""
        return PermissionRule(
            tool="Bash" if tool_name.lower() in ("bash", "shell") else tool_name,
            pattern=f"{prefix}:*" if prefix else "*",
            effect=effect,
        )
    arg = _primary_arg_text(tool_name, tool_input)
    return PermissionRule(
        tool=tool_name,
        pattern=arg if arg else "*",
        effect=effect,
    )


def match_permission_rule(
    rule: PermissionRule, tool_name: str, tool_input: dict[str, Any] | None
) -> bool:
    """Match a ``PermissionRule`` against one tool invocation."""
    if not fnmatch.fnmatchcase(
        str(tool_name or "").lower(), str(rule.tool or "*").lower()
    ):
        return False
    pat = str(rule.pattern or "*").strip()
    if "(" in pat and pat.endswith(")"):
        _label, _, rest = pat.partition("(")
        pat = rest[:-1]
    if pat in ("", "*"):
        return True
    arg_text = _primary_arg_text(tool_name, tool_input)
    if pat.endswith(":*"):
        prefix = pat[:-2]
        if not prefix:
            return True
        return (
            arg_text == prefix
            or arg_text.startswith(prefix + " ")
            or arg_text.startswith(prefix + ":")
            or (prefix.endswith(("/", "\\")) and arg_text.startswith(prefix))
            or fnmatch.fnmatchcase(arg_text, pat)
        )
    return arg_text == pat or fnmatch.fnmatchcase(arg_text, pat)


class DangerLevel(Enum):
    SAFE = auto()        # Read-only, no side effects
    LOW = auto()         # Writes to project directory only
    MEDIUM = auto()      # Writes outside project, network access
    HIGH = auto()        # System modification, privilege escalation
    CRITICAL = auto()    # Data destruction, reverse shells, kernel access


@dataclass
class BashAnalysis:
    """Result of static analysis on a bash command."""
    command: str
    danger_level: DangerLevel = DangerLevel.SAFE
    injection_detected: bool = False
    injection_details: list[str] = field(default_factory=list)
    contains_substitution: bool = False
    contains_redirect: bool = False
    contains_pipe: bool = False
    contains_chained_command: bool = False
    contains_network_access: bool = False
    contains_file_write: bool = False
    contains_system_modification: bool = False
    contains_privilege_escalation: bool = False
    contains_encoded_content: bool = False
    contains_unicode_homoglyph: bool = False
    write_targets: list[str] = field(default_factory=list)
    network_targets: list[str] = field(default_factory=list)
    subcommands: list[str] = field(default_factory=list)
    shlex_error_type: str = ""  # "", "unbalanced_quote", "injection_detected"
    #: Blacklist verdicts from the Rust engine: ``{severity, category, pattern}``.
    #: Populated by :func:`_dangerous_matches`; the source of the danger level.
    danger_hits: list[dict[str, str]] = field(default_factory=list)


_DANGER_CATEGORY_LABEL: dict[str, str] = {
    "fs": "filesystem destruction",
    "priv-esc": "privilege escalation",
    "shell": "reverse shell / interactive shell",
    "remote-exec": "remote code piped into an interpreter",
    "exfil": "data exfiltration",
    "network": "network or firewall change",
    "obfuscation": "encoded or obfuscated execution",
    "system": "system service or kernel change",
    "package": "destructive package operation",
    "persistence": "persistence or boot modification",
    "power": "power state change",
    "resource": "resource exhaustion",
    "disclosure": "sensitive file read",
}


_DANGER_SEVERITY_LEVEL: dict[str, DangerLevel] = {
    "critical": DangerLevel.CRITICAL,
    "high": DangerLevel.HIGH,
    "medium": DangerLevel.MEDIUM,
    "low": DangerLevel.LOW,
    "safe": DangerLevel.SAFE,
}


_DANGER_SEVERITY_ORDER: dict[str, int] = {
    "safe": 0, "low": 1, "medium": 2, "high": 3, "critical": 4,
}


_CAPABILITY_KEYS: frozenset[str] = frozenset({
    "network", "file", "bash_io", "docker", "browser",
    "workflow", "git", "deploy", "desktop", "database", "misc", "mcp",
})


_BASH_FLAG_SUBSTITUTION = 1 << 0


_BASH_FLAG_REDIRECT = 1 << 1


_BASH_FLAG_PIPE = 1 << 2


_BASH_FLAG_CHAINED = 1 << 3


_BASH_FLAG_NETWORK = 1 << 4


_BASH_FLAG_FILE_WRITE = 1 << 5


_BASH_FLAG_SYS_MOD = 1 << 6


_BASH_FLAG_PRIV_ESC = 1 << 7


_BASH_FLAG_ENCODED = 1 << 8


_BASH_FLAG_HOMOGLYPH = 1 << 9


_BASH_SIGNAL_PATH_VAR_MANIP = 1 << 0


_BASH_SIGNAL_IFS_MANIP = 1 << 1


_BASH_SIGNAL_IFS_REFERENCE = 1 << 2


_BASH_SIGNAL_BACKSLASH_FRAGMENT = 1 << 3


_BASH_SIGNAL_BRACE_EXPANSION = 1 << 4


_BASH_SHLEX_OK = 0


_BASH_SHLEX_UNBALANCED_QUOTE = 1


_BASH_SHLEX_INJECTION = 2


_BASH_DANGER_LEVELS: tuple[DangerLevel, ...] = (
    DangerLevel.SAFE, DangerLevel.LOW, DangerLevel.MEDIUM,
    DangerLevel.HIGH, DangerLevel.CRITICAL,
)


def _runtime_guard_policy_for(workspace: str, config: SandboxConfig) -> Any:
    """Build the runtime guard policy spec for *workspace* without activating it.

    Constructing an :class:`~encre.safety.engine.EncreSafetyEngine` must never
    install a process-wide network deny policy or rewrite global filesystem
    roots.  Activation happens only when a caller explicitly enters
    :meth:`EncreSafetyEngine.runtime_guard_scope` (ContextVar-local, restored
    on exit).
    """
    from encre.paths import data_root
    from encre.sandbox.guard import GuardPolicy

    roots = [workspace, str(data_root())]
    import tempfile

    scratch = tempfile.gettempdir()
    if scratch:
        roots.append(scratch)

    policy = config.network.policy
    if policy == NetworkPolicy.HOST:
        patterns: dict[str, str] = {}
        default = "allow"
    elif policy == NetworkPolicy.LIMITED:
        patterns = {domain: "allow" for domain in config.network.allowed_domains}
        default = "deny"
    else:
        patterns = {}
        default = "deny"

    return GuardPolicy(
        writable_roots=tuple(roots),
        network_patterns=tuple(patterns.items()),
        network_default=default,
        listen_hosts=("127.0.0.1", "::1", "localhost"),
    )

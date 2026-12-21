#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import Any

from encre.config import EncreConfig
from encre.safety.autosafety import EncreAutoSafetyClassifier
from encre.safety.injection import screen_tool_output
from encre.sandbox.container import EncreContainerSandbox
from encre.sandbox.types import (
    EnvConfig,
    FileProtectionConfig,
    NetworkConfig,
    NetworkPolicy,
    ResourceConfig,
    SandboxConfig,
    SandboxMode,
    SandboxResult,
    SeccompConfig,
    SeccompProfile,
)
from encre.ssrf import EncreSSRFGuard
from encre.utils.types import (
    PermissionAllow,
    PermissionAsk,
    PermissionDecision,
    PermissionDeny,
)

logger = logging.getLogger(__name__)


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


#: Readable name for a verdict, so a blocked command explains itself to the
#: model and the user instead of surfacing a raw regex.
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

#: ``severity`` strings used by ``dangerous_commands.txt`` -> DangerLevel, plus
#: the ordering the worst-of-N comparison walks.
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


#: The shipped blacklist is loaded once per process. ``analyze_bash_command`` is
#: a module function that callers reach without constructing an
#: :class:`EncreSafetyEngine`, so it cannot assume the engine already holds the
#: table -- an empty table would silently classify everything as safe.
_DANGER_TABLE_LOADED = False

#: Data-root subdirectories that form the agent's own control surface.  The
#: model must never be able to rewrite the settings, rules, hooks, system
#: prompts or installed plugins that govern it, so these are registered as
#: write-protected paths inside the Rust permission engine.  Session files,
#: logs, telemetry and sandbox scratch space stay writable.
_PROTECTED_DATA_DIRS: tuple[str, ...] = (
    "config",
    "safety",
    "skills",
    "hooks",
    "prompts",
    "plugins",
    "agents",
)

#: Guards :func:`_register_protected_paths` so registration happens once.
_PROTECTED_PATHS_REGISTERED = False

#: Capability names recognised by the policy table.  A ``permission_settings``
#: key in this set is a capability policy; anything else is a per-tool policy.
_CAPABILITY_KEYS: frozenset[str] = frozenset({
    "network", "file", "bash_io", "docker", "browser",
    "workflow", "git", "deploy", "desktop", "database", "misc", "mcp",
})


def _register_protected_paths() -> None:
    """Declare the agent's control surface off-limits to model writes.

    Registration is process-wide and idempotent; the Rust engine extends its
    immune-path floor with these prefixes, so ``file_write`` / ``file_edit`` /
    shell redirection into the agent's own configuration is refused in every
    permission mode, including bypass and auto.
    """
    global _PROTECTED_PATHS_REGISTERED
    if _PROTECTED_PATHS_REGISTERED:
        return
    _PROTECTED_PATHS_REGISTERED = True
    from encre import native as _native
    from encre.paths import get_data_dir

    for name in _PROTECTED_DATA_DIRS:
        try:
            _native.permission_register_protected_path(
                str(get_data_dir(name, ensure=False))
            )
        except Exception:
            logger.debug("protected path registration failed: %s", name, exc_info=True)
    # Built-in plugins ship inside the harness and must never be modified by
    # the model; the host may only reload them after an upgrade.
    try:
        import encre.builtin_plugins as _builtin_plugins

        root = str(getattr(_builtin_plugins, "__file__", "") or "")
        if root:
            _native.permission_register_protected_path(
                str(Path(root).parent)
            )
    except Exception:
        logger.debug("built-in plugin protection failed", exc_info=True)


def _ensure_danger_table() -> None:
    """Push ``dangerous_commands.txt`` into the engine if nothing has yet."""
    global _DANGER_TABLE_LOADED
    if _DANGER_TABLE_LOADED:
        return
    _DANGER_TABLE_LOADED = True
    from pathlib import Path

    from encre import native as _native
    path = Path(__file__).parent / "dangerous_commands.txt"
    if path.exists():
        try:
            _native.permission_set_dangerous_patterns(path.read_text(encoding="utf-8"))
        except Exception as exc:  # pragma: no cover - native is mandatory
            logger.warning("dangerous-command table unavailable: %s", exc)


# ═══════════════════════════════════════════════════════════════════════════
# Immune paths -- always-deny for destructive ops even in bypass mode
# ═══════════════════════════════════════════════════════════════════════════

# Immune-path enforcement lives entirely in the Rust permission engine
# (``IMMUNE_PATH_FRAGMENTS`` / ``WRITE_TOOLS`` in permission.rs): the table,
# the target-path extraction and the matching are all native, and the floor
# is evaluated inside the engine's decision pipeline.  Python performs no
# permission logic of its own -- the compiled extension is a mandatory
# runtime component and every helper below is a direct native call.


def matches_immune_path(raw_path: str) -> str | None:
    """Return the matched immune fragment, or ``None`` if the path is clean.

    Direct native call into the Rust permission engine -- no Python fallback;
    the compiled extension is a mandatory runtime component.
    """
    from encre import native as _native
    hit = _native.permission_check_immune_path(raw_path or "")
    return str(hit) if hit else None


# ═══════════════════════════════════════════════════════════════════════════
# Bash command analysis -- kernel in Encre Agent Core (Rust)
# ═══════════════════════════════════════════════════════════════════════════

#: Structural flag bits returned by the native kernel (see bash_safety.rs).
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

#: Evasion / manipulation signal bits returned by the native kernel.
_BASH_SIGNAL_PATH_VAR_MANIP = 1 << 0
_BASH_SIGNAL_IFS_MANIP = 1 << 1
_BASH_SIGNAL_IFS_REFERENCE = 1 << 2
_BASH_SIGNAL_BACKSLASH_FRAGMENT = 1 << 3
_BASH_SIGNAL_BRACE_EXPANSION = 1 << 4

#: shlex failure kinds returned by the native kernel.
_BASH_SHLEX_OK = 0
_BASH_SHLEX_UNBALANCED_QUOTE = 1
_BASH_SHLEX_INJECTION = 2

#: Native danger-level int -> :class:`DangerLevel`.
_BASH_DANGER_LEVELS: tuple[DangerLevel, ...] = (
    DangerLevel.SAFE, DangerLevel.LOW, DangerLevel.MEDIUM,
    DangerLevel.HIGH, DangerLevel.CRITICAL,
)


def analyze_bash_command(command: str) -> BashAnalysis:
    """Perform multi-layer static analysis of a shell command.

    Layers 1-5 (shlex tokenization, unicode homoglyph detection, regex
    pattern matching, subcommand extraction and danger-level classification)
    run inside Encre Agent Core's Rust kernel; this wrapper only composes
    the human-readable detail strings and fills the :class:`BashAnalysis`
    dataclass.
    """
    # The blacklist table must be loaded before the kernel consults the
    # permission engine (process-wide, loaded once).
    _ensure_danger_table()
    from encre import native

    v = native.bash_analyze_command(command)

    analysis = BashAnalysis(command=command)
    flags: int = v["flags"]
    signals: int = v["signals"]

    analysis.danger_level = _BASH_DANGER_LEVELS[v["danger_level"]]
    analysis.injection_detected = bool(v["injection_detected"])
    analysis.subcommands = list(v["subcommands"])
    analysis.contains_substitution = bool(flags & _BASH_FLAG_SUBSTITUTION)
    analysis.contains_redirect = bool(flags & _BASH_FLAG_REDIRECT)
    analysis.contains_pipe = bool(flags & _BASH_FLAG_PIPE)
    analysis.contains_chained_command = bool(flags & _BASH_FLAG_CHAINED)
    analysis.contains_network_access = bool(flags & _BASH_FLAG_NETWORK)
    analysis.contains_file_write = bool(flags & _BASH_FLAG_FILE_WRITE)
    analysis.contains_system_modification = bool(flags & _BASH_FLAG_SYS_MOD)
    analysis.contains_privilege_escalation = bool(flags & _BASH_FLAG_PRIV_ESC)
    analysis.contains_encoded_content = bool(flags & _BASH_FLAG_ENCODED)
    analysis.contains_unicode_homoglyph = bool(flags & _BASH_FLAG_HOMOGLYPH)

    # ── Layer 1: shlex failure ──
    shlex_error = v["shlex_error"]
    if shlex_error == _BASH_SHLEX_UNBALANCED_QUOTE:
        analysis.shlex_error_type = "unbalanced_quote"
    elif shlex_error == _BASH_SHLEX_INJECTION:
        analysis.shlex_error_type = "injection_detected"
    if shlex_error != _BASH_SHLEX_OK:
        analysis.injection_details.append(
            f"shlex: {analysis.shlex_error_type}: {v['shlex_error_msg']}"
        )

    # ── Layer 2: unicode homoglyphs ──
    for codepoint, position, is_format in v["homoglyphs"]:
        kind = "format" if is_format else "Control"
        analysis.injection_details.append(
            f"Unicode {kind} character U+{codepoint:04X} at position {position}"
        )

    # CR differential: a lone \r (not part of CRLF) hides content from
    # human reviewers while bash executes it.
    lone_cr = list(v["lone_cr"])
    if lone_cr:
        analysis.injection_details.append(
            f"lone carriage return (CR) at position(s) {lone_cr[:3]}"
            " -- log/display differential"
        )

    # ── Blacklist verdicts (single source of truth: the permission engine) ──
    for pattern, severity, category in v["danger_hits"]:
        analysis.danger_hits.append({
            "severity": severity,
            "category": category,
            "pattern": pattern,
        })
        analysis.injection_details.append(
            f"{_DANGER_CATEGORY_LABEL.get(category, category or 'dangerous command')} "
            f"[{severity}]"
        )

    # ── Variable manipulation / evasion signals ──
    if signals & _BASH_SIGNAL_PATH_VAR_MANIP:
        analysis.injection_details.append("PATH variable manipulation")
    if signals & _BASH_SIGNAL_IFS_MANIP:
        analysis.injection_details.append("IFS manipulation attempt")
    if signals & _BASH_SIGNAL_IFS_REFERENCE:
        analysis.injection_details.append(
            "${IFS}/$IFS reference -- whitespace-substitute token evasion"
        )
    if signals & _BASH_SIGNAL_BACKSLASH_FRAGMENT:
        analysis.injection_details.append(
            "backslash command-name fragmentation (e.g. c\\at) -- evades token regex"
        )
    if signals & _BASH_SIGNAL_BRACE_EXPANSION:
        analysis.injection_details.append(
            "brace expansion {a,b} -- may evade single-token pattern checks"
        )

    return analysis


def _activate_runtime_guard(workspace: str, config: SandboxConfig) -> Any:
    """Turn the sandbox config into the process-wide runtime guard.

    The container sandbox isolates the *commands* it runs; everything the
    agent does in-process (tool bodies, plugins, libraries) would otherwise
    keep the host's full reach.  :mod:`encre.sandbox.guard` closes that gap:
    an audit hook that denies disk/network/process/device use unless the call
    stack contains a capability seam frame or a module declared in its grant
    table.  Proxying that denial through the same config the container gets
    keeps one policy for both layers.
    """
    from encre.sandbox import guard

    from encre.paths import data_root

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

    installed = guard.activate(
        writable_roots=roots,
        network_patterns=patterns,
        network_default=default,
    )
    logger.info(
        "[safety] runtime guard active: roots={} network={} domains={}",
        len(roots),
        default,
        len(patterns),
    )
    return installed


class EncreSafetyEngine:
    """Centralised safety gate for tool execution.

    Coordinates three independent protection layers:

    1. **Bash static analysis** (:func:`analyze_bash_command`) -- a 5-layer
       regex + tokenisation scanner that classifies shell commands by danger
       level (SAFE / LOW / MEDIUM / HIGH / CRITICAL) and flags injection
       vectors (command substitution, unicode homoglyphs, reverse shells,
       fork bombs, privilege escalation, data exfiltration, etc.).
    2. **Immune-path hard deny** -- writes/deletes targeting system-sensitive
       paths (``.git/``, ``~/.ssh/``, shell init files) are always blocked,
       even when the user has granted global bypass permission.  Read access
       to these paths is untouched.
    3. **Rust native permission engine** -- the single authoritative source
       for tool-authorization decisions.  Python delegates to the native
       extension for the actual allow/deny/ask verdict, using an in-memory
       policy table and dangerous-command pattern list.

    When sandbox mode is enabled the engine also spins up a container
    (:class:`~encre.sandbox.container.EncreContainerSandbox`) for tools
    that require OS isolation, and applies a :class:`~encre.ssrf.EncreSSRFGuard`
    to outbound URLs to prevent server-side request forgery.

    Attributes
    ----------
    config : EncreConfig
        Agent configuration; provides permission policies, sandbox settings,
        and sensitive-pattern lists.
    sandbox : EncreContainerSandbox | None
        Container sandbox instance when sandboxing is enabled, else ``None``.
    _ssrf_guard : EncreSSRFGuard
        URL-validator that blocks requests to internal/metadata endpoints.
    """
    def __init__(
        self,
        config: EncreConfig,
        sandbox_enabled: bool | None = None,
        sandbox_config: SandboxConfig | None = None,
        workspace: str = "",
        auto_classifier: EncreAutoSafetyClassifier | None = None,
    ) -> None:
        self.config = config

        # Push the blacklist into the Rust engine so it is defined in exactly
        # one place, with its section tags intact.  The engine is a mandatory
        # runtime component, so this is a direct native call.
        #
        # ``dangerous_command_patterns`` is the documented way for an operator
        # to extend the list (docs/SECURITY.md); those extras are appended as
        # [universal] rules so they apply under every shell, and the whole
        # table still reaches the engine in a single push.
        patterns_path = Path(__file__).parent / "dangerous_commands.txt"
        table_text = patterns_path.read_text(encoding="utf-8") if patterns_path.exists() else ""
        extra = [
            str(pattern).strip()
            for pattern in (getattr(config, "dangerous_command_patterns", None) or [])
            if str(pattern).strip()
        ]
        if extra:
            table_text = f"{table_text}\n[universal]\n" + "\n".join(extra)
        if table_text.strip():
            from encre import native as _native
            _native.permission_set_dangerous_patterns(table_text)
        # The engine push is authoritative (it folds the operator extras in), so
        # the lazy default load in _ensure_danger_table must not run after it.
        global _DANGER_TABLE_LOADED
        _DANGER_TABLE_LOADED = True

        # Self-protection: the agent's config, rules, hooks, prompts and
        # installed plugins become write-protected inside the Rust engine.
        _register_protected_paths()

        # Honor the config-level sandbox switch when the caller does not
        # pass an explicit override.  Note the sandbox instance itself is
        # inert until ``mode`` is CONTAINER/HYBRID (see
        # ``require_container_sandbox``), so a plain default config keeps
        # host execution.
        self.sandbox_enabled = (
            bool(sandbox_enabled) if sandbox_enabled is not None
            else bool(getattr(config, "sandbox_enabled", False))
        )
        if self.sandbox_enabled and workspace:
            # Build a comprehensive sandbox config from the EncreConfig
            sc = sandbox_config or SandboxConfig()

            # Inherit network policy from config if applicable
            if sc.network.policy == NetworkPolicy.NONE and config.sandbox_enabled:
                # Strict default: no network, read-only, capped resources
                sc.network = NetworkConfig(policy=NetworkPolicy.NONE)
                sc.file_protection = FileProtectionConfig(
                    read_only_root=True,
                    workspace_mode="rw",
                    symlink_protection=True,
                    mount_protection=True,
                    no_suid=True,
                )
                sc.resource = ResourceConfig(
                    memory_limit="512m",
                    cpu_limit=1.0,
                    pids_limit=64,
                    no_new_privileges=True,
                )
                sc.seccomp = SeccompConfig(profile=SeccompProfile.UNPRIVILEGED)
                sc.env = EnvConfig(inherit_env=False, env_vars={})
                sc.disable_sudo = True
                sc.disable_network_tooling = True
                sc.disable_interactive = True

            self.sandbox = EncreContainerSandbox(workspace, sc)
            self._runtime_guard_policy = _activate_runtime_guard(workspace, sc)
        else:
            self.sandbox = None
            self._runtime_guard_policy = None
        self._ssrf_guard = EncreSSRFGuard()
        self._auto_classifier = auto_classifier
        # A classifier injected by the caller is authoritative and never
        # replaced.  For the auto permission mode one is built lazily from the
        # session's active model instead (see ``_get_auto_classifier``).
        self._auto_classifier_explicit = auto_classifier is not None
        self._auto_classifier_key: tuple[str, str, str, str] | None = None
        # Cached ``(identity_key, payload)`` for the per-call policy context.
        self._policy_payload_cache: tuple[tuple[int, int], str] | None = None
        # Install the structured rule table so direct ``permission_check``
        # consumers (which pass no per-call payload) honour ``permissions.rules``
        # from the first call onwards.
        rules, default_effect = config.get_permission_rules()
        self.set_permission_rules(rules, default_effect)

    def native_sandbox_provides_fs_isolation(self) -> bool:
        """Return True when the Rust native sandbox enforces real confinement.

        All three platforms are driven by the same ``SandboxPolicy`` in
        ``native/crates/encre-core/src/sandbox.rs``:

          * Linux   -> Landlock + user/net/ipc namespaces + seccomp.
          * macOS   -> sandbox_init(3) Seatbelt profile.
          * Windows -> AppContainer ACL + Job Object (no capability = no net).

        The answer comes from the native capability probe, so a platform that
        silently degrades (missing Landlock, unavailable AppContainer) reports
        ``False`` and keeps the Docker layer in place.
        """
        from encre import native as _native

        if not getattr(_native, "_HAS_NATIVE", False):
            return False
        try:
            caps = _native.sandbox_capabilities()
        except Exception:
            return False
        return bool(caps.get("fs")) and bool(caps.get("net_outbound_block"))

    def require_container_sandbox(self, tool_name: str) -> bool:
        """Check if a tool call should be routed through the container sandbox.

        Only ``bash`` commands are sandboxed (file operations use path
        isolation instead).  The sandbox must be enabled, available, and
        configured with a mode that supports container isolation.

        Unified sandbox awareness: the Rust ``sandbox_execute`` already applies
        OS-native confinement to every bash command (Landlock on Linux,
        sandbox_init on macOS, AppContainer + Job Object on Windows).  When
        that native isolation is available AND the configured network policy
        is ``NONE`` (the native path's no-network guarantee), a Docker
        container layer on top would be redundant -- it adds startup overhead
        without strengthening FS or network isolation.  We therefore do NOT
        force a container in that case, even when the mode is
        CONTAINER/HYBRID.  A non-NONE network policy, or a platform that
        honestly reports missing filesystem/network confinement, still routes
        to Docker.
        """
        if tool_name not in ("bash",):
            return False
        if not self.sandbox_enabled or self.sandbox is None:
            return False

        mode = getattr(self.sandbox.config, "mode", None)
        network = getattr(self.sandbox.config, "network", None)
        net_policy = getattr(network, "policy", None)

        if (
            mode in (SandboxMode.CONTAINER, SandboxMode.HYBRID)
            and self.native_sandbox_provides_fs_isolation()
            and net_policy == NetworkPolicy.NONE
        ):
            # Native path already provides FS isolation + no network -- skip Docker.
            return False

        # Check the sandbox mode: CONTAINER or HYBRID trigger container isolation
        if mode is not None:
            return mode in (SandboxMode.CONTAINER, SandboxMode.HYBRID)
        # Legacy/default: sandbox IS container mode
        return True

    def execute_in_sandbox(self, command: str, timeout: int | None = None) -> SandboxResult:
        if self.sandbox is None:
            raise RuntimeError("Sandbox not available")
        return self.sandbox.execute(command, timeout)

    def analyze_bash(self, command: str) -> BashAnalysis:
        """Expose bash static analysis for pre-execution review."""
        return analyze_bash_command(command)

    def is_bash_safe(self, command: str) -> tuple[bool, str]:
        """Quick check: is this bash command safe to run without sandbox?"""
        analysis = analyze_bash_command(command)
        if analysis.danger_level in (DangerLevel.CRITICAL, DangerLevel.HIGH):
            return False, "; ".join(analysis.injection_details)
        if analysis.injection_detected and analysis.danger_level == DangerLevel.MEDIUM:
            return False, "; ".join(analysis.injection_details)
        if analysis.contains_unicode_homoglyph:
            return False, "Unicode homoglyph/zero-width characters detected"
        return True, ""

    def _permission_mode(self) -> str:
        """Return the active permission mode, defaulting to ``default``."""
        return str(getattr(self.config, "permission_mode", "") or "default")

    def _dangerous_rule(self, tool_name: str, tool_input: dict[str, Any]) -> str:
        """Return the dangerous-command rule this call hits, or ``""``.

        Direct native call -- the blacklist is a hard floor that no permission
        mode can silence, so it is consulted before the AI classifier and
        before the policy table.
        """
        from encre import native as _native
        payload = json.dumps(tool_input or {}, ensure_ascii=False)
        return str(_native.permission_check_dangerous(tool_name, payload) or "")

    async def check_tool_permission(self, tool_name: str, tool_input: dict[str, Any]) -> PermissionDecision:
        """Unified permission entry point for every non-read-only tool call.

        Dispatches on the active mode so that every call site agrees on the
        same semantics:

        * ``custom``  -- the user-managed per-tool / per-capability policy
          table decides (resolved inside the Rust engine).
        * ``default`` -- manual approval; a blacklisted subcommand comes back
          as ``Ask`` so the frontend can prompt.
        * ``auto``    -- handed to :meth:`check_yolo_permission`; the AI
          classifier decides and the user is never prompted.
        * ``bypass``  -- full access; never prompts.  Only the dangerous-
          command blacklist and the immune-path floor still refuse a call.

        The policy table is deliberately *not* applied outside ``custom``: the
        settings panel describes those rules as custom-mode-only, and the Rust
        engine mirrors that by ignoring them for the preset modes.
        """
        # Domain-level fetch policy is a hard floor: like the dangerous-command
        # blacklist it survives bypass, because a host-configured refusal (or
        # default-deny posture) must not be downgraded by the session's mode.
        # Zero overhead while no policy is configured (legacy behaviour).
        domain_denied = self._check_fetch_domain_policy(tool_input)
        if domain_denied:
            return PermissionDeny(reason=domain_denied)

        device_denied = self._check_device_permission(tool_name, tool_input)
        if device_denied:
            return PermissionDeny(reason=device_denied)

        firmiana_denied = self._check_firmiana_scope(tool_name)
        if firmiana_denied:
            return PermissionDeny(reason=firmiana_denied)

        if self._permission_mode() == "auto":
            return await self.check_yolo_permission(tool_name, tool_input)

        decision = await self._engine_check(tool_name, tool_input)

        if self._permission_mode() == "bypass" and decision.behavior == "ask":
            # Full access never prompts.  A blacklisted subcommand is refused
            # instead; any other ``Ask`` can only come from a preset policy
            # that must stay inert in this mode, so it degrades to allow.
            rule = self._dangerous_rule(tool_name, tool_input)
            if rule:
                return PermissionDeny(
                    reason=f"Blocked by dangerous-command rule: {rule}"
                )
            return PermissionAllow(reason=getattr(decision, "reason", ""))

        return decision

    async def _engine_check(self, tool_name: str, tool_input: dict[str, Any]) -> PermissionDecision:
        # The Rust permission engine is the single source of truth for
        # authorization.  Direct native call -- the mode travels with the
        # call so the policy table is consulted exactly when this session is
        # in custom mode, never based on a process-wide slot another session
        # may have overwritten.  No Python fallback exists: the compiled
        # extension is a mandatory runtime component.  The decision dict
        # returned by Rust is mapped onto the PermissionAllow / PermissionDeny
        # / PermissionAsk dataclasses so the agent loop and the WS protocol
        # keep working unchanged.
        from encre import native as _native
        payload = json.dumps(tool_input or {}, ensure_ascii=False)
        decision = _native.permission_check_mode(
            tool_name, payload, self._permission_mode(), self._policy_payload()
        )
        behavior = decision.get("behavior")
        reason = str(decision.get("reason") or "")
        rule = str(decision.get("rule") or "")

        # NOTE: immune-path enforcement (.git/.claude/.ssh/shell-init) lives
        # inside the Rust decision pipeline as an always-on hard floor (step
        # 0b), so a Deny for a protected path arrives here directly.  Python
        # no longer post-filters; the engine is the single source of truth.

        if behavior == "deny":
            return PermissionDeny(reason=reason)
        if behavior == "ask":
            return PermissionAsk(reason=reason, rule=rule)
        return PermissionAllow()

    async def check_readonly_permission(
        self, tool_name: str, tool_input: dict[str, Any]
    ) -> PermissionDecision:
        """Permission check for tools that declare themselves read-only.

        Read-only tools never trigger a user prompt, but an explicit deny
        policy, an immune-path target, or a dangerous command smuggled into a
        ``command`` argument must still be enforced.  Engine asks degrade to
        allow here (a read-only operation is not worth prompting for); only a
        hard deny survives.
        """
        device_denied = self._check_device_permission(tool_name, tool_input)
        if device_denied:
            return PermissionDeny(reason=device_denied)
        firmiana_denied = self._check_firmiana_scope(tool_name)
        if firmiana_denied:
            return PermissionDeny(reason=firmiana_denied)
        decision = await self._engine_check(tool_name, tool_input)
        # Read-only calls no longer downgrade an approval request to allow:
        # a dangerous command smuggled into a read-only tool must still reach
        # the user (or the configured policy) instead of being auto-approved.
        return decision

    def _check_device_permission(self, tool_name: str, tool_input: dict[str, Any]) -> str:
        """Hard-floor device permission check shared by device/computer tools.

        Reads the engine's own config snapshot when available so a settings
        toggle is enforced on the very next tool call regardless of the active
        permission mode (including bypass).
        """
        try:
            from encre.device.permissions import device_tool_denial

            return device_tool_denial(tool_name, tool_input, getattr(self, "config", None))
        except Exception:
            logger.debug("[safety] device permission check failed", exc_info=True)
            return ""

    def _check_firmiana_scope(self, tool_name: str) -> str:
        """Enforce Firmiana's user-granted capability scopes per tool family."""
        try:
            from encre.tools.runtime import get_session_id

            from encre.improve.autonomy.bus import (
                FIRMIANA_SESSION_ID,
                get_firmiana_authority,
            )

            if get_session_id() != FIRMIANA_SESSION_ID:
                return ""
            authority = get_firmiana_authority()
            name = str(tool_name or "").lower()
            scope = ""
            if "browser" in name:
                scope = "browser"
            elif any(token in name for token in ("computer", "desktop", "screen")):
                scope = "computer"
            elif name.startswith("file_") or name in {
                "read_file",
                "write_file",
                "edit_file",
            }:
                scope = "files"
            elif "memory" in name:
                scope = "memory"
            if scope and not authority.is_granted(scope):
                return (
                    f"Firmiana scope '{scope}' is not authorized for tool "
                    f"'{tool_name}'; ask the user to grant it"
                )
        except Exception:
            logger.debug("[safety] Firmiana scope check failed", exc_info=True)
        return ""

    def check_immune_path(self, tool_name: str, tool_input: dict[str, Any]) -> str | None:
        """Return an immune-path fragment the tool call would mutate, or None.

        Direct native call -- extraction and matching live in the Rust
        permission engine.  Pure path matching: the caller (the executor gate
        or ``check_tool_permission``) decides whether an immune hit warrants
        a hard deny based on whether the operation is destructive.
        """
        from encre import native as _native
        payload = json.dumps(tool_input or {}, ensure_ascii=False)
        hit = _native.permission_check_immune(tool_name, payload)
        return str(hit) if hit else None

    def record_permission_decision(self, tool_name: str, allowed: bool) -> None:
        """Persist the user's answer to a previous ``Ask`` decision.

        Direct native call -- the decision table lives in the Rust engine.
        """
        from encre import native as _native
        _native.permission_record_decision(tool_name, "allow" if allowed else "deny")

    def set_policies(self, tools: dict[str, str], capabilities: dict[str, str]) -> None:
        """Replace the process-wide policy table in the Rust engine.

        The pushed table acts as the **base layer** of every session's
        authorization context: :meth:`_policy_payload` merges it under the
        session's own config-derived entries, and a global ``deny`` always
        wins over a session verdict.  Hosts that manage policies through
        ``EncreConfig`` instead can ignore this method entirely -- the config
        stays the single source of truth for the loop-driven path.
        """
        from encre import native as _native
        payload = json.dumps(
            {"tools": tools, "capabilities": capabilities},
            ensure_ascii=False,
        )
        _native.permission_set_policies(payload)
        self.invalidate_policy_cache()

    def get_policies(self) -> dict[str, dict[str, str]]:
        """Return the process-wide policy table as ``{"tools", "capabilities"}``.

        Thin native read used by diagnostics and host-side checks; it reflects
        the last ``set_policies`` push, not the config the loop authorizes with.
        """
        from encre import native as _native
        raw = _native.permission_get_policies()
        parsed = json.loads(raw) if raw else {}
        tools = parsed.get("tools", {}) if isinstance(parsed, dict) else {}
        capabilities = parsed.get("capabilities", {}) if isinstance(parsed, dict) else {}
        return {"tools": tools, "capabilities": capabilities}

    def invalidate_policy_cache(self) -> None:
        """Drop the cached per-call policy payload after a settings change.

        ``EncreConfig`` stays the single source of truth for the policy table
        and the structured rules; the engine only serialises it for the Rust
        decision.  Replacing ``config.permissions`` or
        ``config.permission_settings`` invalidates the cache implicitly through
        the object-identity key, so a caller that mutates the dict in place --
        as the settings panel does -- calls this explicitly.
        """
        self._policy_payload_cache = None

    def set_permission_rules(self, rules: list[Any], default_effect: str) -> None:
        """Install the process-wide structured rule table inside Rust.

        Only used by hosts that authorize calls without passing a per-call
        policy payload; ``_engine_check`` always passes one, so this is the
        fallback for direct ``permission_check`` consumers.  ``default_effect``
        outside ``allow`` / ``deny`` means "no rule decided" and defers to the
        remaining engine layers.
        """
        from encre import native as _native
        payload = json.dumps(
            {
                "rules": [
                    rule.to_dict() if hasattr(rule, "to_dict") else rule
                    for rule in rules
                ],
                "default_effect": default_effect,
            },
            ensure_ascii=False,
        )
        _native.permission_set_rules(payload)

    def _policy_payload(self) -> str:
        """Serialise this session's policy context for the Rust decision.

        The payload carries the tool/capability table and the structured rule
        list for *this* session, so two sessions sharing one process can no
        longer overwrite each other's authorization context through a global
        native slot.  The process-wide table pushed via :meth:`set_policies`
        is merged in as the **base layer** so the documented settings-panel
        path stays effective: session-config entries override it, while a
        global ``deny`` always wins (a host-level refusal must not be
        downgraded by a session's own config).  Cached on the identity of the
        two config objects; :meth:`invalidate_policy_cache` refreshes the
        merged view after a ``set_policies`` push.
        """
        settings = getattr(self.config, "permission_settings", None) or {}
        key = (id(getattr(self.config, "permissions", None)), id(settings))
        cached = self._policy_payload_cache
        if cached is not None and cached[0] == key:
            return cached[1]
        rules, default_effect = self.config.get_permission_rules()
        tools: dict[str, str] = {}
        capabilities: dict[str, str] = {}
        for name, value in settings.items():
            # Anything outside the four known verdicts is ignored so a stale
            # settings file cannot install an unrecognised policy.
            if value not in ("default", "allow", "deny", "ask"):
                continue
            if name in _CAPABILITY_KEYS:
                capabilities[name] = value
            else:
                tools[name] = value
        # Merge the process-wide table (set_policies) as the base layer so a
        # host-pushed policy actually reaches permission_check_mode: the Rust
        # engine bypasses its global tables entirely whenever a per-call
        # payload is present, so without this merge set_policies silently
        # no-oped for the primary authorization path.
        try:
            from encre import native as _native
            raw = _native.permission_get_policies()
            global_policies = json.loads(raw) if raw else {}
        except Exception:
            logger.debug("global policy table read failed", exc_info=True)
            global_policies = {}
        if isinstance(global_policies, dict):
            global_tools = global_policies.get("tools") or {}
            global_capabilities = global_policies.get("capabilities") or {}
            if isinstance(global_tools, dict):
                for name, value in global_tools.items():
                    if value in ("allow", "deny", "ask") and name not in tools:
                        tools[name] = value
            if isinstance(global_capabilities, dict):
                for name, value in global_capabilities.items():
                    if value in ("allow", "deny", "ask") and name not in capabilities:
                        capabilities[name] = value
            # A host-level deny always wins over a session's own verdict.
            for table, global_table in (
                (tools, global_tools),
                (capabilities, global_capabilities),
            ):
                for name, value in global_table.items():
                    if value == "deny":
                        table[name] = "deny"
        payload = json.dumps(
            {
                "tools": tools,
                "capabilities": capabilities,
                "rules": [
                    rule.to_dict() if hasattr(rule, "to_dict") else rule
                    for rule in rules
                ],
                "default_effect": default_effect,
            },
            ensure_ascii=False,
        )
        self._policy_payload_cache = (key, payload)
        return payload

    def _get_auto_classifier(self) -> EncreAutoSafetyClassifier | None:
        """Return the classifier that reviews tool calls in auto mode.

        The classifier is built lazily from the session's active model so it
        follows the model the user selected (switching models rebuilds it) and
        is reused between calls so the static pre-filter and the verdict cache
        stay warm.  Returns ``None`` when no model is configured, in which case
        auto mode falls back to the static engine.
        """
        if self._auto_classifier_explicit:
            return self._auto_classifier
        # Use classifier_model if configured; otherwise fall back to the
        # session's active model so the classifier follows model switches.
        classifier_model = getattr(self.config, "classifier_model", "") or ""
        if classifier_model:
            key = (
                classifier_model,
                str(self.config.backend_type or ""),
                str(self.config.api_key or ""),
                str(self.config.base_url or ""),
            )
        else:
            try:
                active = self.config.get_active_model()
            except Exception:
                active = None
            model_id = str(getattr(active, "model_id", "") or "")
            if active is None or (not model_id and not self.config.model):
                return None
            key = (
                model_id or str(self.config.model or ""),
                str(getattr(active, "backend_type", "") or self.config.backend_type or ""),
                str(getattr(active, "api_key", "") or self.config.api_key or ""),
                str(getattr(active, "base_url", "") or self.config.base_url or ""),
            )
        if self._auto_classifier is None or self._auto_classifier_key != key:
            self._auto_classifier = EncreAutoSafetyClassifier(
                backend_type=key[1],
                api_key=key[2],
                base_url=key[3],
                model=key[0],
            )
            self._auto_classifier_key = key
        return self._auto_classifier

    async def check_yolo_permission(
        self,
        tool_name: str,
        tool_input: dict[str, Any],
        conversation_context: str = "",
        tool: Any = None,
    ) -> PermissionDecision:
        """Auto approval: the AI classifier decides, the user is never asked.

        The classifier reviews the tool call (plus the recent conversation
        when it is available) and grants it unless it judges the call high
        risk or malicious, in which case the call is denied.  The dangerous-
        command blacklist is a hard floor the classifier cannot override, and
        here it refuses the call outright instead of prompting, because auto
        approval exists precisely to keep the user out of the loop.

        Two hard floors are enforced before the classifier runs and can never
        be overridden by it, both resolved inside the Rust permission engine:
        the dangerous-command blacklist and the immune-path floor
        (.git/.claude/.ssh/shell-init writes are refused in every mode,
        including auto).
        """
        rule = self._dangerous_rule(tool_name, tool_input)
        if rule:
            return PermissionDeny(
                reason=f"Blocked by dangerous-command rule: {rule}"
            )

        immune = self.check_immune_path(tool_name, tool_input)
        if immune:
            return PermissionDeny(
                reason=(
                    f"Refused: target path '{immune}' is immune "
                    f"(system-sensitive: .git/.claude/.ssh/shell-init). "
                    f"Cannot be modified by the agent, even in auto mode."
                )
            )

        classifier = self._get_auto_classifier()
        if classifier is None:
            # No model to review with -- fall back to the static engine and
            # downgrade any residual prompt, since auto approval never asks.
            decision = await self._engine_check(tool_name, tool_input)
            if decision.behavior == "ask":
                return PermissionAllow(reason=getattr(decision, "reason", ""))
            return decision

        from encre.safety.autosafety import AutoDecision

        if conversation_context:
            result = await classifier.classify_with_context(
                tool_name, tool_input, conversation_context, tool=tool,
            )
        else:
            result = await classifier.classify(tool_name, tool_input, tool=tool)

        if result.decision in (AutoDecision.HIGH_RISK, AutoDecision.BLOCK):
            return PermissionDeny(
                reason=result.reasoning or f"Auto classifier rejected {tool_name}."
            )
        if result.decision == AutoDecision.ASK_USER and result.confidence <= 0.0:
            # Sentinel from the classifier's exception fallback: the AI
            # reviewer was unreachable and static analysis could not clear
            # the call.  Fall back to the native engine and prefer Deny for
            # anything dangerous-looking; auto approval never asks the user.
            decision = await self._engine_check(tool_name, tool_input)
            if self._is_dangerous(tool_name, tool_input):
                return PermissionDeny(
                    reason=(
                        "Auto classifier unavailable and the call matches "
                        "dangerous patterns; refusing (fail-closed)."
                    )
                )
            if decision.behavior == "deny":
                return decision
            if decision.behavior == "allow":
                return PermissionAllow(reason=getattr(decision, "reason", ""))
            return PermissionDeny(
                reason=(
                    "Auto classifier unavailable and the native engine "
                    "requires approval for this call; refusing (fail-closed)."
                )
            )
        # SAFE / LOW_RISK / ASK_USER: the AI has reviewed the call and grants
        # it.  Auto approval never falls back to prompting the user.
        return PermissionAllow(reason=result.reasoning)

    def _check_fetch_domain_policy(self, tool_input: dict[str, Any]) -> str:
        """Enforce ``fetch_domain_policy`` against every URL in the input.

        Scans string values of the tool input (depth-limited) for http(s)
        URLs and evaluates each host through the SSRF guard's domain policy.
        Only URLs *starting* with the scheme are considered so unrelated text
        fields can never trigger a false denial.

        Returns:
            A deny reason string, or ``""`` when no policy is configured or
            every URL passes.
        """
        policy = getattr(self.config, "fetch_domain_policy", None) or {}
        default = getattr(self.config, "fetch_domain_default", "allow")
        if not isinstance(policy, dict) or (not policy and default != "deny"):
            return ""
        self._ssrf_guard.set_domain_policy(policy, default)
        for url in self._iter_tool_urls(tool_input, depth=0):
            allowed, reason = self._ssrf_guard.check_domain(url)
            if not allowed:
                return reason or "blocked by fetch domain policy"
        return ""

    def _iter_tool_urls(self, value: Any, depth: int):
        """Yield http(s) URLs found in *value* (dict/list/string, depth-limited)."""
        if depth > 6:
            return
        if isinstance(value, dict):
            for item in value.values():
                yield from self._iter_tool_urls(item, depth + 1)
        elif isinstance(value, (list, tuple)):
            for item in value:
                yield from self._iter_tool_urls(item, depth + 1)
        elif isinstance(value, str) and (
            value.startswith("http://") or value.startswith("https://")
        ):
            # Take the token up to the first delimiter so trailing prose or
            # quoting around a URL does not corrupt the host parse.
            yield value.split(maxsplit=1)[0].strip("\"'<>")

    def _is_dangerous(self, tool_name: str, tool_input: dict[str, Any]) -> bool:
        if tool_name == "bash":
            command = tool_input.get("command", "")
            if not command:
                return False
            safe, _ = self.is_bash_safe(command)
            return not safe
        # Non-bash tools carry no shell payload here; the native engine's
        # dangerous-pattern table (which covers any tool with a command/cmd
        # argument) is the single source of truth for command screening.
        return False

    def validate_tool_output(self, tool_name: str, output: str) -> str:
        """Bound and screen a tool result before it reaches the model.

        The length is capped at ``tool_result_max_chars`` and the remaining
        text passes through the indirect prompt-injection screen
        (:func:`encre.safety.injection.screen_tool_output`), which always
        fences the payload as untrusted data.
        """
        if len(output) > self.config.tool_result_max_chars:
            output = output[: self.config.tool_result_max_chars] + "\n... (truncated)"
        screened, _signals = screen_tool_output(tool_name, output)
        return screened

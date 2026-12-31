# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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


import contextlib as contextlib


import fnmatch as fnmatch


import json




import threading


from dataclasses import dataclass  # noqa: F401
from dataclasses import field  # noqa: F401


from enum import Enum  # noqa: F401
from enum import auto  # noqa: F401


from pathlib import Path


from typing import Any  # noqa: F401


from encre.config import PermissionRule
from encre.config import EncreConfig  # noqa: F401


from encre.safety.autosafety import EncreAutoSafetyClassifier  # noqa: F401


from encre.safety.injection import screen_tool_output  # noqa: F401


from encre.contracts.decisions import PolicyDecision  # noqa: F401


from encre.ssrf import EncreSSRFGuard


from encre.utils.types import PermissionAllow, PermissionAsk, PermissionDeny
from encre.utils.types import PermissionDecision  # noqa: F401


from ._safety_rules_part import derive_permission_rule as derive_permission_rule, match_permission_rule as match_permission_rule, DangerLevel as DangerLevel, BashAnalysis as BashAnalysis, _DANGER_CATEGORY_LABEL as _DANGER_CATEGORY_LABEL, _BASH_FLAG_SUBSTITUTION as _BASH_FLAG_SUBSTITUTION, _BASH_FLAG_REDIRECT as _BASH_FLAG_REDIRECT, _BASH_FLAG_PIPE as _BASH_FLAG_PIPE, _BASH_FLAG_CHAINED as _BASH_FLAG_CHAINED, _BASH_FLAG_NETWORK as _BASH_FLAG_NETWORK, _BASH_FLAG_FILE_WRITE as _BASH_FLAG_FILE_WRITE, _BASH_FLAG_SYS_MOD as _BASH_FLAG_SYS_MOD, _BASH_FLAG_PRIV_ESC as _BASH_FLAG_PRIV_ESC, _BASH_FLAG_ENCODED as _BASH_FLAG_ENCODED, _BASH_FLAG_HOMOGLYPH as _BASH_FLAG_HOMOGLYPH, _BASH_SIGNAL_PATH_VAR_MANIP as _BASH_SIGNAL_PATH_VAR_MANIP, _BASH_SIGNAL_IFS_MANIP as _BASH_SIGNAL_IFS_MANIP, _BASH_SIGNAL_IFS_REFERENCE as _BASH_SIGNAL_IFS_REFERENCE, _BASH_SIGNAL_BACKSLASH_FRAGMENT as _BASH_SIGNAL_BACKSLASH_FRAGMENT, _BASH_SIGNAL_BRACE_EXPANSION as _BASH_SIGNAL_BRACE_EXPANSION, _BASH_SHLEX_OK as _BASH_SHLEX_OK, _BASH_SHLEX_UNBALANCED_QUOTE as _BASH_SHLEX_UNBALANCED_QUOTE, _BASH_SHLEX_INJECTION as _BASH_SHLEX_INJECTION, _BASH_DANGER_LEVELS as _BASH_DANGER_LEVELS, _runtime_guard_policy_for as _runtime_guard_policy_for
from ._safety_rules_part import _BASH_RULE_TOOLS as _BASH_RULE_TOOLS  # noqa: F401
from ._safety_rules_part import _primary_arg_text as _primary_arg_text  # noqa: F401
from ._safety_rules_part import _DANGER_SEVERITY_LEVEL as _DANGER_SEVERITY_LEVEL  # noqa: F401
from ._safety_rules_part import _DANGER_SEVERITY_ORDER as _DANGER_SEVERITY_ORDER  # noqa: F401
from ._safety_rules_part import _CAPABILITY_KEYS as _CAPABILITY_KEYS  # noqa: F401
from ._safety_rules_part import analyze_shell_command as analyze_shell_command  # noqa: F401
from ._safety_rules_part import contains_secret as contains_secret  # noqa: F401
from ._safety_rules_part import host_allowed as host_allowed  # noqa: F401
from ._safety_rules_part import mask_secrets as mask_secrets  # noqa: F401
from ._safety_rules_part import redact_text as redact_text  # noqa: F401

from ._safety_methods_part import _EncreSafetyMethodsMixin as _EncreSafetyMethodsMixin, _EncreSafetyOutputMixin as _EncreSafetyOutputMixin
from encre.logging_config import get_logger


logger = get_logger(__name__)


_DANGER_TABLE_LOADED = False
_DANGER_TABLE_PUSHED_TEXT: str | None = None
_DANGER_TABLE_LOCK = threading.Lock()


_PROTECTED_DATA_DIRS: tuple[str, ...] = (
    "config",
    "safety",
    "skills",
    "hooks",
    "prompts",
    "plugins",
    "agents",
)


_PROTECTED_PATHS_REGISTERED = False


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
    from encre import native_api as _native
    from encre.storage.io import local_path

    for name in _PROTECTED_DATA_DIRS:
        try:
            resolved = local_path(name)
            if resolved is not None:
                _native.permission_register_protected_path(str(resolved))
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

    from encre import native_api as _native
    path = Path(__file__).parent / "dangerous_commands.txt"
    if path.exists():
        try:
            _native.permission_set_dangerous_patterns(path.read_text(encoding="utf-8"))
        except Exception as exc:  # pragma: no cover - native is mandatory
            logger.warning("dangerous-command table unavailable: %s", exc)


def matches_immune_path(raw_path: str) -> str | None:
    """Return the matched immune fragment, or ``None`` if the path is clean.

    Direct native call into the Rust permission engine -- no Python fallback;
    the compiled extension is a mandatory runtime component.
    """
    from encre import native_api as _native
    hit = _native.permission_check_immune_path(raw_path or "")
    return str(hit) if hit else None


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
    from encre import native_api as native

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


class EncreSafetyEngine(_EncreSafetyMethodsMixin, _EncreSafetyOutputMixin):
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

    When sandbox mode is enabled the engine also compiles this session's
    runtime guard policy (process-internal audit guard, activated only inside
    :meth:`runtime_guard_scope`), and applies a
    :class:`~encre.ssrf.EncreSSRFGuard` to outbound URLs to prevent
    server-side request forgery.  OS-level confinement itself is applied by
    the single Rust ``SandboxPolicy`` at spawn time
    (``encre.capabilities.process.sandbox``, selected by ``SandboxPosture``);
    there is no Python container sandbox.

    Attributes
    ----------
    config : EncreConfig
        Agent configuration; provides permission policies, sandbox settings,
        and sensitive-pattern lists.
    _runtime_guard_policy : GuardPolicy | None
        Runtime guard policy spec when sandboxing is enabled, else ``None``.
    _ssrf_guard : EncreSSRFGuard
        URL-validator that blocks requests to internal/metadata endpoints.
    """

    def __init__(
        self,
        config: EncreConfig,
        sandbox_enabled: bool | None = None,
        workspace: str = "",
        auto_classifier: EncreAutoSafetyClassifier | None = None,
    ) -> None:
        self.config = config
        self._scoped_rules_lock = threading.Lock()
        self._session_scoped_rules: dict[str, list[PermissionRule]] = {}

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
            from encre import native_api as _native
            # The native dangerous-pattern table is process-wide and compiling
            # it is expensive. Every resumed session constructs a new agent
            # with the same table, so only push when the effective text changes.
            global _DANGER_TABLE_PUSHED_TEXT
            with _DANGER_TABLE_LOCK:
                if table_text != _DANGER_TABLE_PUSHED_TEXT:
                    _native.permission_set_dangerous_patterns(table_text)
                    _DANGER_TABLE_PUSHED_TEXT = table_text
        # The engine push is authoritative (it folds the operator extras in), so
        # the lazy default load in _ensure_danger_table must not run after it.
        global _DANGER_TABLE_LOADED
        _DANGER_TABLE_LOADED = True

        # Self-protection: the agent's config, rules, hooks, prompts and
        # installed plugins become write-protected inside the Rust engine.
        _register_protected_paths()

        # Honor the config-level sandbox switch when the caller does not
        # pass an explicit override.  OS confinement itself is applied by the
        # Rust ``SandboxPolicy`` at spawn time (capabilities.process.sandbox);
        # the engine only compiles the in-process runtime guard policy spec.
        self.sandbox_enabled = (
            bool(sandbox_enabled) if sandbox_enabled is not None
            else bool(getattr(config, "sandbox_enabled", False))
        )
        # Policy spec only: never mounted process-wide in __init__.
        self._runtime_guard_policy = (
            _runtime_guard_policy_for(workspace, config)
            if self.sandbox_enabled and workspace
            else None
        )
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

    def analyze_bash(self, command: str) -> BashAnalysis:
        """Expose bash static analysis for pre-execution review."""
        return analyze_bash_command(command)

    def is_bash_safe(self, command: str) -> tuple[bool, str]:
        """Quick check: is this bash command safe to run without sandbox?"""
        analysis = analyze_bash_command(command)
        if analysis.danger_level in (DangerLevel.CRITICAL, DangerLevel.HIGH):
            details = "; ".join(analysis.injection_details) or "dangerous shell pattern"
            return False, f"bash {analysis.danger_level.name.lower()}-risk command: {details}"
        if analysis.injection_detected and analysis.danger_level == DangerLevel.MEDIUM:
            details = "; ".join(analysis.injection_details) or "injection vector"
            return False, f"bash medium-risk command: {details}"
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
        from encre import native_api as _native
        payload = json.dumps(tool_input or {}, ensure_ascii=False)
        return str(_native.permission_check_dangerous(tool_name, payload) or "")

    async def check_tool_permission(self, tool_name: str, tool_input: dict[str, Any]) -> PolicyDecision:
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

        session_policy_denied = self._check_session_tool_policy(tool_name)
        if session_policy_denied:
            return PermissionDeny(reason=session_policy_denied)

        # Explicit ``deny`` rules (persistent config ``permissions.rules`` and
        # session-scoped rules) survive EVERY mode -- including ``bypass``,
        # ``dont_ask`` and ``auto`` -- and a config deny beats any session allow.
        explicit_deny = self._explicit_deny_decision(tool_name, tool_input)
        if explicit_deny is not None:
            return explicit_deny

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
            return PermissionAllow(
                reason=getattr(decision, "reason", ""),
                policy_id="permission.mode.bypass",
            )

        # Scoped allow rules (user "remember" or config ``permissions.rules``)
        # satisfy a residual ``ask`` without widening to a bare-tool wildcard
        # and without ever overriding the dangerous-command hard floor.
        if decision.behavior == "ask":
            allow_decision = self._explicit_allow_decision(tool_name, tool_input)
            if allow_decision is not None and not self._dangerous_rule(tool_name, tool_input):
                return allow_decision

        return decision

    def _current_rule_session_key(self, session_id: str = "") -> str:
        sid = str(session_id or "")
        if sid:
            return sid
        try:
            from encre.tools.runtime import get_session_id

            sid = str(get_session_id() or "")
        except Exception:
            sid = ""
        return sid or "__default__"

    def _all_scoped_rules(self, session_id: str = "") -> list[PermissionRule]:
        rules: list[PermissionRule] = []
        try:
            cfg_rules, _ = self.config.get_permission_rules()
            rules.extend(r for r in cfg_rules if isinstance(r, PermissionRule))
        except Exception:
            logger.debug("config permission rules read failed", exc_info=True)
        with self._scoped_rules_lock:
            session_rules = self._session_scoped_rules.get(
                self._current_rule_session_key(session_id), []
            )
            rules.extend(session_rules)
        return rules

    def _explicit_deny_decision(
        self, tool_name: str, tool_input: dict[str, Any]
    ) -> PermissionDeny | None:
        for r in self._all_scoped_rules():
            if r.effect == "deny" and match_permission_rule(r, tool_name, tool_input):
                label = f"{r.tool}({r.pattern})"
                return PermissionDeny(
                    reason=f"Blocked by explicit permission rule: {label}",
                    rule=label,
                    policy_id="permission.explicit.deny",
                )
        return None

    def _explicit_allow_decision(
        self, tool_name: str, tool_input: dict[str, Any]
    ) -> PermissionAllow | None:
        # Session-scoped rules are appended after config rules; check them
        # first so a user's fresh in-session choice takes precedence among
        # allow entries (deny already won above).
        rules = self._all_scoped_rules()
        for r in reversed(rules):
            if r.effect == "allow" and match_permission_rule(r, tool_name, tool_input):
                label = f"{r.tool}({r.pattern})"
                return PermissionAllow(
                    reason=f"Allowed by scoped permission rule: {label}",
                    rule=label,
                    policy_id="permission.explicit.allow",
                )
        return None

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
        from encre import native_api as _native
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
        session_policy_denied = self._check_session_tool_policy(tool_name)
        if session_policy_denied:
            return PermissionDeny(reason=session_policy_denied)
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
            logger.debug("device permission check failed", exc_info=True)
            return ""

    def _check_session_tool_policy(self, tool_name: str) -> str:
        """Ask the host layer's session tool policy for a denial reason.

        The base owns no product scope table: the host registers a
        ``session.tool_policy`` provider on ``encre.contracts.host_hooks``
        (session id + tool name -> reason or "").  With no provider the check
        allows the call.
        """
        try:
            from encre.contracts.host_hooks import call_host_hook
            from encre.tools.runtime import get_session_id

            reason = call_host_hook(
                "session.tool_policy",
                str(get_session_id() or ""),
                str(tool_name or ""),
                default="",
            )
            return str(reason or "")
        except Exception:
            logger.debug("session tool policy check failed", exc_info=True)
            return ""

    def check_immune_path(self, tool_name: str, tool_input: dict[str, Any]) -> str | None:
        """Return an immune-path fragment the tool call would mutate, or None.

        Direct native call -- extraction and matching live in the Rust
        permission engine.  Pure path matching: the caller (the executor gate
        or ``check_tool_permission``) decides whether an immune hit warrants
        a hard deny based on whether the operation is destructive.
        """
        from encre import native_api as _native
        payload = json.dumps(tool_input or {}, ensure_ascii=False)
        hit = _native.permission_check_immune(tool_name, payload)
        return str(hit) if hit else None

    def record_permission_decision(
        self,
        tool_name: str,
        allowed: bool,
        *,
        rule: str = "",
        args: dict[str, Any] | None = None,
        session_id: str = "",
    ) -> PermissionRule:
        """Remember the user's answer to a previous ``Ask`` decision.

        Stored as a **session-scoped**, primary-argument-scoped rule (e.g.
        ``Bash(npm test:*)`` or ``file_write(<exact path>)``) rather than a
        process-global bare-tool wildcard, so a remembered approval never
        leaks into another session or authorizes unrelated commands.

        Returns the stored :class:`PermissionRule`.
        """
        scoped = derive_permission_rule(
            tool_name,
            args if isinstance(args, dict) else {},
            "allow" if allowed else "deny",
            rule,
        )
        key = self._current_rule_session_key(session_id)
        with self._scoped_rules_lock:
            bucket = self._session_scoped_rules.setdefault(key, [])
            # Upsert by (tool, pattern) so re-remembering the same scope updates
            # it instead of growing unbounded duplicates.
            updated: list[PermissionRule] = []
            replaced = False
            for existing in bucket:
                if (
                    existing.tool.lower() == scoped.tool.lower()
                    and existing.pattern == scoped.pattern
                ):
                    if not replaced:
                        updated.append(scoped)
                        replaced = True
                else:
                    updated.append(existing)
            if not replaced:
                updated.append(scoped)
            self._session_scoped_rules[key] = updated[-256:]
        return scoped

    def session_permission_rules(
        self, session_id: str = ""
    ) -> list[PermissionRule]:
        """Return this session's remembered scoped rules (copy)."""
        with self._scoped_rules_lock:
            return list(
                self._session_scoped_rules.get(
                    self._current_rule_session_key(session_id), []
                )
            )

    def clear_session_permission_rules(self, session_id: str = "") -> None:
        """Drop remembered scoped rules for one session."""
        with self._scoped_rules_lock:
            self._session_scoped_rules.pop(self._current_rule_session_key(session_id), None)

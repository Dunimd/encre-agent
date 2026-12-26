from __future__ import annotations
import contextlib
import json
import logging
from typing import Any
from encre.safety.autosafety import EncreAutoSafetyClassifier
from encre.safety.injection import screen_tool_output
from encre.sandbox.types import NetworkPolicy, SandboxMode, SandboxResult
from encre.utils.types import PermissionAllow, PermissionDecision, PermissionDeny
from ._safety_rules_part import (
    _CAPABILITY_KEYS,
)

logger = logging.getLogger('encre.safety.engine')


class _EncreSafetyMethodsMixin:
    @contextlib.contextmanager
    def runtime_guard_scope(self) -> Any:
        """Explicitly enter this engine's sandbox policy as a ContextVar scope.

        Only affects code executed inside the ``with`` block (and child tasks
        inheriting its context); process-global roots and network policy stay
        untouched and there is no global residue on exit or destruction.
        """
        from encre.sandbox import guard

        policy = self._runtime_guard_policy
        if policy is None:
            yield None
            return
        with guard.use_policy(
            writable_roots=list(policy.writable_roots),
            network_patterns=policy.as_network_map(),
            network_default=policy.network_default,
            listen_hosts=list(policy.listen_hosts),
        ) as active:
            yield active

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
        from encre import native_api as _native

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

    def set_policies(self, tools: dict[str, str], capabilities: dict[str, str]) -> None:
        """Replace the process-wide policy table in the Rust engine.

        The pushed table acts as the **base layer** of every session's
        authorization context: :meth:`_policy_payload` merges it under the
        session's own config-derived entries, and a global ``deny`` always
        wins over a session verdict.  Hosts that manage policies through
        ``EncreConfig`` instead can ignore this method entirely -- the config
        stays the single source of truth for the loop-driven path.
        """
        from encre import native_api as _native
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
        from encre import native_api as _native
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
        """Install structured rules on both this config and the native table.

        Also updates ``config.permissions`` (replacing the object so identity
        keyed caches invalidate) so the rules reach ``check_tool_permission``
        via ``_policy_payload`` as well as direct ``permission_check`` callers
        that pass no per-call payload.  ``default_effect`` outside ``allow`` /
        ``ask`` / ``deny`` defers in the native table and maps to ``ask`` in
        ``config.permissions``.
        """
        from encre import native_api as _native
        from encre.config import PermissionRule, PermissionsConfig

        normalized_rules: list[PermissionRule] = []
        for rule in rules or []:
            if isinstance(rule, PermissionRule):
                normalized_rules.append(rule)
            elif isinstance(rule, dict):
                normalized_rules.append(PermissionRule.from_dict(rule))
        config_effect = (
            default_effect if default_effect in ("allow", "ask", "deny") else "ask"
        )
        config = getattr(self, "config", None)
        if config is not None and hasattr(config, "permissions"):
            old = config.permissions
            old_rules = old.rules if isinstance(old, PermissionsConfig) else []
            old_effect = old.default_effect if isinstance(old, PermissionsConfig) else "ask"
            old_dicts = [
                r.to_dict() if isinstance(r, PermissionRule) else r for r in old_rules
            ]
            new_dicts = [r.to_dict() for r in normalized_rules]
            if (
                new_dicts != old_dicts
                or config_effect != old_effect
                or not isinstance(old, PermissionsConfig)
            ):
                fallback_net = PermissionsConfig().network
                config.permissions = PermissionsConfig(
                    default_effect=config_effect,
                    rules=list(normalized_rules),
                    extra_paths=list(getattr(old, "extra_paths", []) or []),
                    network=getattr(old, "network", None) or fallback_net,
                )
        self.invalidate_policy_cache()
        payload = json.dumps(
            {
                "rules": [
                    rule.to_dict() if hasattr(rule, "to_dict") else rule
                    for rule in (rules or [])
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
            from encre import native_api as _native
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


class _EncreSafetyOutputMixin:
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

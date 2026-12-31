#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

__doc__ = """Canonical native kernel entry point for the Encre harness.

This module is the *only* place inside the Python runtime that loads the
compiled ``encre._native`` Rust extension and re-exports its symbols.  Harness
and product code import from :mod:`encre.native_api` (or ``encre.pluginapi``
for plugins).

If the compiled extension is missing, importing this module still succeeds:
every symbol resolves to a stub that raises ``RuntimeError`` on call, and
:func:`native_available` returns ``False``.
"""


try:
    import encre._native as _native
except ImportError:
    # The compiled extension is optional at import time: downstream modules
    # (code search, tokenizer fallbacks, ...) must stay importable on
    # machines without the built binary.  Every re-export below resolves to
    # a clear RuntimeError stub instead of hard-failing the whole package.
    _native = None

_NATIVE_MISSING_MSG = (
    "Native function '{name}' is unavailable: the encre._native binary is not "
    "installed. Build it with `cd native && cargo build --release` and copy "
    "target/release/_native.{{dll,so,pyd}} next to the encre package."
)
_NATIVE_STALE_MSG = (
    "Native function '{name}' is missing from the loaded encre._native binary. "
    "The binary is stale: rebuild with `cd native && cargo build --release -p encre-py` "
    "and copy target/release/_native.{{dll,so,pyd}} next to the encre package."
)

#: True when the compiled Rust extension loaded successfully.
_HAS_NATIVE = _native is not None


def _missing_native(name: str, message: str = _NATIVE_MISSING_MSG):
    def _raiser(*_args, **_kwargs):
        raise RuntimeError(message.format(name=name))

    return _raiser


def _reexport(name: str):
    """Return the native symbol, or a raising stub when it is unavailable."""
    if _native is None:
        return _missing_native(name)
    symbol = getattr(_native, name, None)
    if symbol is None:
        return _missing_native(name, _NATIVE_STALE_MSG)
    return symbol


appcontainer_available = _reexport("appcontainer_available")
apply_diff = _reexport("apply_diff")
bash_analyze_command = _reexport("bash_analyze_command")
build_content_length_header = _reexport("build_content_length_header")
build_lsp_request = _reexport("build_lsp_request")
compute_diff = _reexport("compute_diff")
diff_ops = _reexport("diff_ops")
unified_diff = _reexport("unified_diff")
count_message_tokens = _reexport("count_message_tokens")
cosine_similarity = _reexport("cosine_similarity")
count_tokens = _reexport("count_tokens")
ea_build_secret = _reexport("ea_build_secret")
execute_shell = _reexport("execute_shell")
glob = _reexport("glob")
grep = _reexport("grep")
hkdf_sha256_expand = _reexport("hkdf_sha256_expand")
hkdf_sha256_extract = _reexport("hkdf_sha256_extract")
path_guard_validate = _reexport("path_guard_validate")
pluginapi_bind = _reexport("pluginapi_bind")
pluginapi_dispatcher = _reexport("pluginapi_dispatcher")
resolve_session_files = _reexport("resolve_session_files")
resolve_workspace = _reexport("resolve_workspace")
ledger_scan_events = _reexport("ledger_scan_events")
memmath_build_idf = _reexport("memmath_build_idf")
memmath_cosine_similarity = _reexport("memmath_cosine_similarity")
memmath_df_add = _reexport("memmath_df_add")
memmath_df_remove = _reexport("memmath_df_remove")
memmath_info_density = _reexport("memmath_info_density")
memmath_jaccard_similarity = _reexport("memmath_jaccard_similarity")
memmath_token_coverage = _reexport("memmath_token_coverage")
memmath_tokenize = _reexport("memmath_tokenize")
memmath_tf_idf_vectorize = _reexport("memmath_tf_idf_vectorize")
parse_diagnostics = _reexport("parse_diagnostics")
parse_lsp_message = _reexport("parse_lsp_message")
permission_check = _reexport("permission_check")
permission_check_mode = _reexport("permission_check_mode")
permission_check_dangerous = _reexport("permission_check_dangerous")
permission_dangerous_verdict = _reexport("permission_dangerous_verdict")
permission_dangerous_matches = _reexport("permission_dangerous_matches")
permission_check_immune = _reexport("permission_check_immune")
permission_check_immune_path = _reexport("permission_check_immune_path")
permission_clamp_mode = _reexport("permission_clamp_mode")
permission_clear_protected_paths = _reexport("permission_clear_protected_paths")
permission_register_protected_path = _reexport("permission_register_protected_path")
permission_capability_policy = _reexport("permission_capability_policy")
permission_add_plugin_policy = _reexport("permission_add_plugin_policy")
permission_remove_plugin_policies = _reexport("permission_remove_plugin_policies")
permission_plugin_vote = _reexport("permission_plugin_vote")
permission_get_plugin_policies = _reexport("permission_get_plugin_policies")
permission_set_plugin_resources = _reexport("permission_set_plugin_resources")
permission_remove_plugin_resources = _reexport("permission_remove_plugin_resources")
permission_check_plugin_resource = _reexport("permission_check_plugin_resource")
permission_check_plugin_ui = _reexport("permission_check_plugin_ui")
permission_get_plugin_resources = _reexport("permission_get_plugin_resources")
permission_register_plugin_tool = _reexport("permission_register_plugin_tool")
permission_remove_plugin_ui = _reexport("permission_remove_plugin_ui")
permission_set_plugin_tools_active = _reexport("permission_set_plugin_tools_active")
permission_set_plugin_ui = _reexport("permission_set_plugin_ui")
permission_plugin_tool_owner = _reexport("permission_plugin_tool_owner")
permission_get_policies = _reexport("permission_get_policies")
permission_get_learned_policies = _reexport("permission_get_learned_policies")
permission_record_decision = _reexport("permission_record_decision")
permission_set_dangerous_patterns = _reexport("permission_set_dangerous_patterns")
permission_set_learned_policies = _reexport("permission_set_learned_policies")
permission_set_mode = _reexport("permission_set_mode")
permission_set_policies = _reexport("permission_set_policies")
permission_set_rules = _reexport("permission_set_rules")
permission_get_rules = _reexport("permission_get_rules")
permission_set_tool_danger_levels = _reexport("permission_set_tool_danger_levels")
permission_static_verdict = _reexport("permission_static_verdict")
plugin_sandbox_prepare_env = _reexport("plugin_sandbox_prepare_env")
plugin_sandbox_resolve_limits = _reexport("plugin_sandbox_resolve_limits")
read_file = _reexport("read_file")
rate_limit_active_tools = _reexport("rate_limit_active_tools")
rate_limit_backoff = _reexport("rate_limit_backoff")
rate_limit_check = _reexport("rate_limit_check")
rate_limit_release_slot = _reexport("rate_limit_release_slot")
rate_limit_reset = _reexport("rate_limit_reset")
rate_limit_try_slot = _reexport("rate_limit_try_slot")
sandbox_capabilities = _reexport("sandbox_capabilities")
sandbox_guard_arm_runtime = _reexport("sandbox_guard_arm_runtime")
sandbox_guard_bind_thread = _reexport("sandbox_guard_bind_thread")
sandbox_guard_bind_view = _reexport("sandbox_guard_bind_view")
sandbox_guard_check_listen = _reexport("sandbox_guard_check_listen")
sandbox_guard_check_net = _reexport("sandbox_guard_check_net")
sandbox_guard_create_task = _reexport("sandbox_guard_create_task")
sandbox_guard_current_fields = _reexport("sandbox_guard_current_fields")
sandbox_guard_current_view = _reexport("sandbox_guard_current_view")
sandbox_guard_deactivate = _reexport("sandbox_guard_deactivate")
sandbox_guard_depth = _reexport("sandbox_guard_depth")
sandbox_guard_pool_submit = _reexport("sandbox_guard_pool_submit")
sandbox_guard_pop = _reexport("sandbox_guard_pop")
sandbox_guard_push = _reexport("sandbox_guard_push")
sandbox_guard_reset_vacant = _reexport("sandbox_guard_reset_vacant")
sandbox_guard_resume_host = _reexport("sandbox_guard_resume_host")
sandbox_guard_suspend_host = _reexport("sandbox_guard_suspend_host")
sandbox_guard_thread_start = _reexport("sandbox_guard_thread_start")
sandbox_guard_trust_arm = _reexport("sandbox_guard_trust_arm")
sandbox_guard_trust_lookup = _reexport("sandbox_guard_trust_lookup")
sandbox_guard_trust_record = _reexport("sandbox_guard_trust_record")
GuardScope = _reexport("GuardScope")
sandbox_execute = _reexport("sandbox_execute")
sandbox_read_file = _reexport("sandbox_read_file")
sandbox_write_file = _reexport("sandbox_write_file")
search_codebase = _reexport("search_codebase")
# Native pyclass: the Rust module registers it as ``PySandboxSession``
# (m.add_class::<PySandboxSession>() with no #[pyclass(name)] rename), so the
# symbol lookup must use that exact name; it is aliased to ``SandboxSession``
# for the Python side.  A wrong name here would silently fall back to the
# raiser function and surface later as "'function' object has no attribute
# 'spawn'" in spawn_confined.
SandboxSession = _reexport("PySandboxSession")


def _with_default_args(fn, *defaults_by_pos):
    """Wrap *fn* so missing positional args fall back to per-position defaults.

    ``defaults_by_pos[i]`` is the default for argument index ``i``; ``None``
    entries mean "no default for this position".
    """
    def _wrapped(*args, **kwargs):
        padded = list(args)
        for i, d in enumerate(defaults_by_pos):
            if len(padded) <= i and d is not None:
                padded.append(d)
        return fn(*padded, **kwargs)
    return _wrapped


if _native is not None:
    # The Rust symbol requires an explicit path; tests and callers expect a
    # default of the current directory when none is supplied.  (_missing_native
    # stubs only exist when _native is None, so no double-wrap is possible.)
    search_codebase = _with_default_args(search_codebase, None, ".")
simd_contains = _reexport("simd_contains")
simd_find_all = _reexport("simd_find_all")
simd_memmem = _reexport("simd_memmem")
ssrf_blocked_ranges = _reexport("ssrf_blocked_ranges")
ssrf_check_host = _reexport("ssrf_check_host")
ssrf_check_url = _reexport("ssrf_check_url")
ssrf_clear_dns_cache = _reexport("ssrf_clear_dns_cache")
ssrf_is_blocked_ip = _reexport("ssrf_is_blocked_ip")
ssrf_resolve_hostname = _reexport("ssrf_resolve_hostname")
strip_binary_payloads = _reexport("strip_binary_payloads")
text_similarity = _reexport("text_similarity")
tool_budget_plan = _reexport("tool_budget_plan")
tool_ledger_query = _reexport("tool_ledger_query")
tool_ledger_record = _reexport("tool_ledger_record")
tool_ledger_snapshot = _reexport("tool_ledger_snapshot")
write_file = _reexport("write_file")
set_log_sink = _reexport("set_log_sink")
set_log_level = _reexport("set_log_level")

# Backward-compatible alias
glob_pattern = glob


def native_available() -> bool:
    """Return whether the compiled Rust extension is loaded and usable."""
    return _native is not None


_ea_build_secret = _reexport("ea_build_secret")
_hkdf_sha256_expand = _reexport("hkdf_sha256_expand")
_hkdf_sha256_extract = _reexport("hkdf_sha256_extract")
_permission_check_plugin_ui = _reexport("permission_check_plugin_ui")


def plugin_ui_allowed(plugin_id: str, surface: str, detail: str = "") -> bool:
    """Return whether ``plugin_id`` may expose ``surface`` to the UI.

    This is the fail-closed plugin UI gate: an unknown plugin, an unknown
    surface, or an unavailable kernel all yield ``False``.
    """
    try:
        return bool(_permission_check_plugin_ui(plugin_id, surface, detail))
    except Exception:
        return False



def build_secret() -> str | None:
    """Return the build-time injected vendor secret, if the build has one."""
    try:
        value = _ea_build_secret()
    except Exception:
        return None
    return value or None


__all__ = [
    "SandboxSession",
    "appcontainer_available",
    "apply_diff",
    "bash_analyze_command",
    "build_content_length_header",
    "build_lsp_request",
    "build_secret",
    "compute_diff",
    "cosine_similarity",
    "count_message_tokens",
    "count_tokens",
    "diff_ops",
    "ea_build_secret",
    "execute_shell",
    "glob",
    "glob_pattern",
    "grep",
    "hkdf_sha256_expand",
    "hkdf_sha256_extract",
    "ledger_scan_events",
    "memmath_build_idf",
    "memmath_cosine_similarity",
    "memmath_df_add",
    "memmath_df_remove",
    "memmath_info_density",
    "memmath_jaccard_similarity",
    "memmath_tf_idf_vectorize",
    "memmath_token_coverage",
    "memmath_tokenize",
    "native_available",
    "parse_diagnostics",
    "parse_lsp_message",
    "path_guard_validate",
    "permission_add_plugin_policy",
    "permission_capability_policy",
    "permission_check",
    "permission_check_dangerous",
    "permission_check_immune",
    "permission_check_immune_path",
    "permission_check_mode",
    "permission_check_plugin_resource",
    "permission_check_plugin_ui",
    "permission_clamp_mode",
    "permission_clear_protected_paths",
    "permission_dangerous_matches",
    "permission_dangerous_verdict",
    "permission_get_learned_policies",
    "permission_get_plugin_policies",
    "permission_get_plugin_resources",
    "permission_get_policies",
    "permission_get_rules",
    "permission_plugin_tool_owner",
    "permission_plugin_vote",
    "permission_record_decision",
    "permission_register_plugin_tool",
    "permission_register_protected_path",
    "permission_remove_plugin_policies",
    "permission_remove_plugin_resources",
    "permission_remove_plugin_ui",
    "permission_set_dangerous_patterns",
    "permission_set_learned_policies",
    "permission_set_mode",
    "permission_set_plugin_resources",
    "permission_set_plugin_tools_active",
    "permission_set_plugin_ui",
    "permission_set_policies",
    "permission_set_rules",
    "permission_set_tool_danger_levels",
    "permission_static_verdict",
    "pluginapi_bind",
    "pluginapi_dispatcher",
    "plugin_sandbox_prepare_env",
    "plugin_sandbox_resolve_limits",
    "plugin_ui_allowed",
    "rate_limit_active_tools",
    "rate_limit_backoff",
    "rate_limit_check",
    "rate_limit_release_slot",
    "rate_limit_reset",
    "rate_limit_try_slot",
    "read_file",
    "resolve_session_files",
    "resolve_workspace",
    "sandbox_capabilities",
    "GuardScope",
    "sandbox_guard_arm_runtime",
    "sandbox_guard_bind_thread",
    "sandbox_guard_bind_view",
    "sandbox_guard_check_listen",
    "sandbox_guard_check_net",
    "sandbox_guard_create_task",
    "sandbox_guard_current_fields",
    "sandbox_guard_current_view",
    "sandbox_guard_deactivate",
    "sandbox_guard_depth",
    "sandbox_guard_pool_submit",
    "sandbox_guard_pop",
    "sandbox_guard_push",
    "sandbox_guard_reset_vacant",
    "sandbox_guard_resume_host",
    "sandbox_guard_suspend_host",
    "sandbox_guard_thread_start",
    "sandbox_guard_trust_arm",
    "sandbox_guard_trust_lookup",
    "sandbox_guard_trust_record",
    "sandbox_execute",
    "sandbox_read_file",
    "sandbox_write_file",
    "search_codebase",
    "set_log_level",
    "set_log_sink",
    "simd_contains",
    "simd_find_all",
    "simd_memmem",
    "ssrf_blocked_ranges",
    "ssrf_check_host",
    "ssrf_check_url",
    "ssrf_clear_dns_cache",
    "ssrf_is_blocked_ip",
    "ssrf_resolve_hostname",
    "strip_binary_payloads",
    "text_similarity",
    "tool_budget_plan",
    "tool_ledger_query",
    "tool_ledger_record",
    "tool_ledger_snapshot",
    "unified_diff",
    "write_file",
]

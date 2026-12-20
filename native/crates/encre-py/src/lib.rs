//! Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
//!
//! This file is part of Encre Agent.
//! The Encre Agent project belongs to the Dunimd Team.
//!
//! Licensed under the Apache License, Version 2.0 (the "License");
//! You may not use this file except in compliance with the License.
//! You may obtain a copy of the License at
//!
//!     http://www.apache.org/licenses/LICENSE-2.0
//!
//! Unless required by applicable law or agreed to in writing, software
//! distributed under the License is distributed on an "AS IS" BASIS,
//! WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
//! See the License for the specific language governing permissions and
//! limitations under the License.
//!
//! DISCLAIMER: Users must comply with applicable AI regulations.
//! Non-compliance may result in service termination or legal liability.

//! PyO3 bindings exposing the `encre` native core to Python as `_native`.
//!
//! Each `#[pyfunction]` is a thin wrapper that forwards to a function in the
//! `encre` crate and converts the result into Python objects. The helpers at
//! the top of the file translate Rust result structs into dictionaries at the
//! FFI boundary; the rest of the file groups the wrappers by subsystem
//! (file/search/diff, sandbox/shell, embeddings, Landlock, LSP, permissions,
//! plugin sandboxing, tokenization, path guarding, memory math, and the
//! ledger).
use pyo3::prelude::*;
use pyo3::types::PyDict;
use pyo3::types::PyList;
use encre::diff;
use encre::embedding;
use encre::fs;
use encre::ledger;
use encre::lsp_proto;
use encre::memmath;
use encre::permission;
use encre::ratelimit;
use encre::sandbox;
use encre::search;
use encre::shell;
use encre::simd_search;
use encre::ssrf;
use encre::tokenizer;
use encre::tool_ledger;

// ---------------------------------------------------------------------------
// Helpers — convert Rust result structs into Python dicts for the FFI boundary
// ---------------------------------------------------------------------------

/// Convert search results into a list of Python dicts, each carrying the file
/// path, line number, matching line content, relevance score, and the numbered
/// context lines before and after the match.
fn search_results_to_py(py: Python, results: &[search::SearchResult]) -> PyResult<Vec<PyObject>> {
    let mut out = Vec::with_capacity(results.len());
    for r in results {
        let d = PyDict::new(py);

        let before_py = PyList::empty(py);
        for (ln, lc) in &r.context_before {
            let pair = PyList::empty(py);
            pair.append(ln)?;
            pair.append(lc)?;
            before_py.append(pair)?;
        }

        let after_py = PyList::empty(py);
        for (ln, lc) in &r.context_after {
            let pair = PyList::empty(py);
            pair.append(ln)?;
            pair.append(lc)?;
            after_py.append(pair)?;
        }

        d.set_item("file_path", &r.file_path)?;
        d.set_item("line_number", r.line_number)?;
        d.set_item("line_content", &r.line_content)?;
        d.set_item("score", r.score)?;
        d.set_item("context_before", before_py)?;
        d.set_item("context_after", after_py)?;
        out.push(d.into());
    }
    Ok(out)
}

/// Convert a sandbox command result into a Python dict with `stdout`,
/// `stderr`, and `exit_code` keys.
fn sandbox_result_to_py(py: Python, r: &sandbox::SandboxResult) -> PyResult<PyObject> {
    let d = PyDict::new(py);
    d.set_item("stdout", &r.stdout)?;
    d.set_item("stderr", &r.stderr)?;
    d.set_item("exit_code", r.exit_code)?;
    Ok(d.into())
}

/// Map a filesystem error string to the correct Python exception class.
///
/// - `"File not found: …"` → `FileNotFoundError`
/// - `"Permission denied: …"` → `PermissionError`
/// - Everything else → `RuntimeError`
fn map_fs_error(msg: String) -> PyErr {
    if msg.starts_with("File not found:") {
        PyErr::new::<pyo3::exceptions::PyFileNotFoundError, _>(msg)
    } else if msg.starts_with("Permission denied:") || msg.contains("Permission denied") {
        PyErr::new::<pyo3::exceptions::PyPermissionError, _>(msg)
    } else {
        PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(msg)
    }
}

/// Convert a shell command result into a Python dict with `stdout`, `stderr`,
/// and `exit_code` keys.
fn shell_result_to_py(py: Python, r: &shell::ShellResult) -> PyResult<PyObject> {
    let d = PyDict::new(py);
    d.set_item("stdout", &r.stdout)?;
    d.set_item("stderr", &r.stderr)?;
    d.set_item("exit_code", r.exit_code)?;
    Ok(d.into())
}

/// Convert LSP diagnostics into a list of Python dicts, each with a nested
/// `range` dict (start/end line-character pairs) plus `severity`, `message`,
/// and `source`.
fn lsp_diagnostics_to_py(py: Python, diags: &[lsp_proto::LspDiagnostic]) -> PyResult<Vec<PyObject>> {
    let mut out = Vec::with_capacity(diags.len());
    for diag in diags {
        let d = PyDict::new(py);

        let range = PyDict::new(py);
        {
            let start = PyDict::new(py);
            start.set_item("line", diag.range.start.line)?;
            start.set_item("character", diag.range.start.character)?;
            range.set_item("start", start)?;

            let end = PyDict::new(py);
            end.set_item("line", diag.range.end.line)?;
            end.set_item("character", diag.range.end.character)?;
            range.set_item("end", end)?;
        }
        d.set_item("range", range)?;
        d.set_item("severity", diag.severity)?;
        d.set_item("message", &diag.message)?;
        d.set_item("source", &diag.source)?;
        out.push(d.into());
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// Core file / search / diff / sandbox / shell functions
// ---------------------------------------------------------------------------

/// Vendor application secret injected at build time via GitHub Actions
/// (`ENCRE_EA_SECRET`).  Returns `None` in builds compiled without the
/// secret (local development), in which case Python falls back to the
/// runtime environment variable.
#[pyfunction]
fn ea_build_secret() -> Option<String> {
    option_env!("ENCRE_EA_SECRET")
        .filter(|s| !s.is_empty())
        .map(|s| s.to_string())
}

#[pyfunction]
fn search_codebase(py: Python, query: &str, path: Option<&str>) -> PyResult<Vec<PyObject>> {
    let p = path.unwrap_or(".");
    let results = search::search_codebase(query, p);
    search_results_to_py(py, &results)
}

#[pyfunction]
#[pyo3(signature = (path, offset=0, limit=0))]
fn read_file(path: &str, offset: usize, limit: usize) -> PyResult<String> {
    fs::read_file(path, offset, limit)
        .map_err(|e| map_fs_error(e))
}

#[pyfunction]
fn write_file(path: &str, content: &str) -> PyResult<bool> {
    fs::write_file(path, content).map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(e))
}

#[pyfunction]
#[pyo3(signature = (pattern, path, case_insensitive=false, glob_filter=None, multiline=false, head_limit=None, context_before=0, context_after=0))]
fn grep(
    py: Python,
    pattern: &str,
    path: &str,
    case_insensitive: bool,
    glob_filter: Option<&str>,
    multiline: bool,
    head_limit: Option<usize>,
    context_before: usize,
    context_after: usize,
) -> PyResult<Vec<PyObject>> {
    let mut re_builder = regex::RegexBuilder::new(pattern);
    re_builder.multi_line(true);
    if case_insensitive {
        re_builder.case_insensitive(true);
    }
    if multiline {
        re_builder.dot_matches_new_line(true);
    }
    re_builder.build().map_err(|e| {
        PyErr::new::<pyo3::exceptions::PySyntaxError, _>(format!("Invalid regex: {}", e))
    })?;

    let results = search::grep(pattern, path, case_insensitive, glob_filter, multiline, head_limit, context_before, context_after);
    search_results_to_py(py, &results)
}

#[pyfunction]
fn glob(pattern: &str, path: Option<&str>) -> PyResult<Vec<String>> {
    let p = path.unwrap_or(".");
    Ok(search::glob(pattern, p))
}

#[pyfunction]
fn count_tokens(text: &str) -> usize {
    tokenizer::count_tokens(text)
}

#[pyfunction]
fn compute_diff(old: &str, new: &str) -> String {
    diff::compute_diff(old, new)
}

/// The line operations of one diff, in order.
///
/// Each tuple is ``(tag, old_start, old_end, new_start, new_end)`` with
/// half-open line indices and ``tag`` one of ``equal`` / ``delete`` /
/// ``insert`` / ``replace``.  Presentation layers (context / JSON / HTML /
/// statistics) format these ranges instead of running their own LCS.
#[pyfunction]
fn diff_ops(old: &str, new: &str) -> Vec<(String, usize, usize, usize, usize)> {
    diff::diff_ops(old, new)
}

/// Standard unified diff (``---`` / ``+++`` headers and ``@@`` hunks).
#[pyfunction]
#[pyo3(signature = (old, new, name_old="a", name_new="b", context=3))]
fn unified_diff(old: &str, new: &str, name_old: &str, name_new: &str, context: usize) -> String {
    diff::unified_diff(old, new, name_old, name_new, context)
}

#[pyfunction]
fn apply_diff(content: &str, diff_str: &str) -> PyResult<String> {
    diff::apply_diff(content, diff_str)
        .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(e))
}

#[pyfunction]
#[pyo3(signature = (command, timeout=30, workspace=None))]
fn sandbox_execute(
    py: Python,
    command: &str,
    timeout: u64,
    workspace: Option<&str>,
) -> PyResult<PyObject> {
    let result = sandbox::sandbox_execute(command, timeout, workspace)
        .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(e))?;
    sandbox_result_to_py(py, &result)
}

#[pyfunction]
fn sandbox_read_file(path: &str) -> PyResult<String> {
    sandbox::sandbox_read_file(path)
        .map_err(|e| map_fs_error(e))
}

#[pyfunction]
fn sandbox_write_file(path: &str, content: &str) -> PyResult<bool> {
    sandbox::sandbox_write_file(path, content)
        .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(e))
}

#[pyfunction]
fn execute_shell(py: Python, command: &str, cwd: Option<&str>, timeout: Option<u64>) -> PyResult<PyObject> {
    let t = timeout.unwrap_or(30);
    let result = shell::execute_shell(command, cwd, t)
        .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(e))?;
    shell_result_to_py(py, &result)
}

// ---------------------------------------------------------------------------
// Similarity scoring (embedding.rs)
// ---------------------------------------------------------------------------

/// Compute cosine similarity between two f32 slices.
#[pyfunction]
fn cosine_similarity(a: Vec<f32>, b: Vec<f32>) -> f32 {
    embedding::cosine_similarity(&a, &b)
}

/// Compute Jaccard text similarity on whitespace-delimited tokens.
#[pyfunction]
fn text_similarity(a: &str, b: &str) -> f32 {
    embedding::text_similarity(a, b)
}

// ---------------------------------------------------------------------------
// simd_search.rs bindings
// ---------------------------------------------------------------------------

/// SIMD-accelerated substring check.
#[pyfunction]
fn simd_contains(haystack: &str, needle: &str) -> bool {
    simd_search::simd_contains(haystack, needle)
}

/// SIMD-accelerated find-all match positions (byte offsets).
#[pyfunction]
fn simd_find_all(haystack: &str, needle: &str) -> Vec<usize> {
    simd_search::simd_find_all(haystack, needle)
}

/// SIMD-accelerated byte-level memmem.
#[pyfunction]
fn simd_memmem(haystack: Vec<u8>, needle: Vec<u8>) -> Option<usize> {
    simd_search::simd_memmem(&haystack, &needle)
}

// ---------------------------------------------------------------------------
// sandbox.rs bindings — capability probes
// ---------------------------------------------------------------------------

/// Convert a `SandboxCapabilities` report into a Python dict.
fn capabilities_to_py(py: Python, caps: &sandbox::SandboxCapabilities) -> PyResult<PyObject> {
    let d = PyDict::new(py);
    d.set_item("isolation", &caps.isolation)?;
    d.set_item("fs", caps.fs)?;
    d.set_item("net_outbound_block", caps.net_outbound_block)?;
    d.set_item("net_inbound_block", caps.net_inbound_block)?;
    d.set_item("process_limit", caps.process_limit)?;
    d.set_item("memory_limit", caps.memory_limit)?;
    d.set_item("cpu_limit", caps.cpu_limit)?;
    d.set_item("privilege_restriction", caps.privilege_restriction)?;
    d.set_item("ipc_isolation", caps.ipc_isolation)?;
    d.set_item("device_isolation", caps.device_isolation)?;
    d.set_item("ui_isolation", caps.ui_isolation)?;
    d.set_item("env_scrubbed", caps.env_scrubbed)?;
    d.set_item("syscall_filter", caps.syscall_filter)?;
    d.set_item("persistence_blocked", caps.persistence_blocked)?;
    d.set_item("mechanisms", caps.mechanisms.clone())?;
    Ok(d.into())
}

/// Report which sandbox controls are active on this platform.
#[pyfunction]
fn sandbox_capabilities(py: Python) -> PyResult<PyObject> {
    capabilities_to_py(py, &sandbox::sandbox_capabilities())
}

/// Whether Windows AppContainers are available (false on other platforms).
#[pyfunction]
fn appcontainer_available() -> bool {
    sandbox::appcontainer_available()
}

// ---------------------------------------------------------------------------
// ssrf.rs bindings — outbound URL / hostname validation
// ---------------------------------------------------------------------------

/// Validate a URL; returns ``(allowed, reason, host)``.
#[pyfunction]
fn ssrf_check_url(
    url: &str,
    allow_hostnames: Vec<String>,
    allow_suffixes: Vec<String>,
    allow_v4: Vec<String>,
    allow_v6: Vec<String>,
) -> (bool, String, String) {
    let verdict = ssrf::check_url(
        url,
        &allow_hostnames,
        &allow_suffixes,
        &allow_v4,
        &allow_v6,
    );
    (verdict.allowed, verdict.reason, verdict.host)
}

/// Validate a bare hostname; returns ``(allowed, reason)``.
#[pyfunction]
fn ssrf_check_host(
    host: &str,
    allow_hostnames: Vec<String>,
    allow_suffixes: Vec<String>,
    allow_v4: Vec<String>,
    allow_v6: Vec<String>,
) -> (bool, String) {
    let verdict = ssrf::check_hostname(
        host,
        &allow_hostnames,
        &allow_suffixes,
        &allow_v4,
        &allow_v6,
    );
    (verdict.allowed, verdict.reason)
}

/// Whether an IP literal is a non-public destination.
#[pyfunction]
fn ssrf_is_blocked_ip(ip: &str, allow_v4: Vec<String>, allow_v6: Vec<String>) -> bool {
    ssrf::is_blocked_ip(ip, &allow_v4, &allow_v6)
}

/// Resolve a hostname to its addresses (IP literals pass through).
#[pyfunction]
fn ssrf_resolve_hostname(host: &str) -> Vec<String> {
    ssrf::resolve_host(host)
        .into_iter()
        .map(|addr| addr.to_string())
        .collect()
}

/// Drop the DNS resolution cache.
#[pyfunction]
fn ssrf_clear_dns_cache() {
    ssrf::clear_dns_cache();
}

/// The compiled-in blocked ranges and suffixes, for documentation and UI.
#[pyfunction]
fn ssrf_blocked_ranges(py: Python) -> PyResult<PyObject> {
    let d = PyDict::new(py);
    d.set_item("v4", ssrf::BLOCKED_V4.to_vec())?;
    d.set_item("v6", ssrf::BLOCKED_V6.to_vec())?;
    d.set_item("suffixes", ssrf::BLOCKED_SUFFIXES.to_vec())?;
    Ok(d.into())
}

// ---------------------------------------------------------------------------
// ratelimit.rs bindings — sliding-window tool budgets
// ---------------------------------------------------------------------------

/// Record one call and return ``(allowed, retry_after, remaining_today)``.
#[pyfunction]
fn rate_limit_check(
    scope: &str,
    tool: &str,
    per_minute: u32,
    per_hour: u32,
    per_day: u32,
) -> (bool, f64, i64) {
    ratelimit::check(scope, tool, per_minute, per_hour, per_day)
}

/// Forget every window and concurrency counter for *scope*.
#[pyfunction]
fn rate_limit_reset(scope: &str) {
    ratelimit::reset(scope);
}

/// Tool names seen in the last day for *scope*, sorted.
#[pyfunction]
fn rate_limit_active_tools(scope: &str) -> Vec<String> {
    ratelimit::active_tools(scope)
}

/// Take a concurrency slot when one is free.
#[pyfunction]
fn rate_limit_try_slot(scope: &str, max_concurrent: u32) -> bool {
    ratelimit::try_acquire_slot(scope, max_concurrent)
}

/// Release one concurrency slot.
#[pyfunction]
fn rate_limit_release_slot(scope: &str) {
    ratelimit::release_slot(scope);
}

/// Exponential retry delay with jitter for *attempts*.
#[pyfunction]
fn rate_limit_backoff(attempts: u32) -> f64 {
    ratelimit::backoff(attempts)
}

// ---------------------------------------------------------------------------
// lsp_proto.rs bindings
// ---------------------------------------------------------------------------

/// Parse a raw JSON-RPC 2.0 message string into a dict.
#[pyfunction]
fn parse_lsp_message(raw: &str) -> PyResult<String> {
    // Return the parsed message as a JSON string; Python can json.loads it.
    let msg = lsp_proto::parse_lsp_message(raw)
        .map_err(|e| PyErr::new::<pyo3::exceptions::PyValueError, _>(e))?;
    serde_json::to_string(&msg)
        .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(e.to_string()))
}

/// Extract diagnostics from a publishDiagnostics notification params.
#[pyfunction]
fn parse_diagnostics(py: Python, raw: &str) -> PyResult<Vec<PyObject>> {
    let diags = lsp_proto::parse_diagnostics(raw)
        .map_err(|e| PyErr::new::<pyo3::exceptions::PyValueError, _>(e))?;
    lsp_diagnostics_to_py(py, &diags)
}

/// Build a JSON-RPC 2.0 request string.
#[pyfunction]
fn build_lsp_request(id: u64, method: &str, params: &str) -> PyResult<String> {
    let params_val: serde_json::Value = serde_json::from_str(params)
        .map_err(|e| PyErr::new::<pyo3::exceptions::PyValueError, _>(e.to_string()))?;
    Ok(lsp_proto::build_lsp_request(id, method, params_val))
}

/// Build an LSP Content-Length header for the given body.
#[pyfunction]
fn build_content_length_header(content: &str) -> String {
    lsp_proto::build_content_length_header(content)
}

// ---------------------------------------------------------------------------
// permission.rs bindings
// ---------------------------------------------------------------------------

/// Run the unified permission check.  Returns a dict of the form
/// ``{"behavior": "allow"|"deny"|"ask", "reason": str?, "rule": str?}``.
#[pyfunction]
fn permission_check(py: Python, tool_name: &str, args: &str) -> PyResult<PyObject> {
    let d = permission::permission_check(tool_name, args);
    decision_to_dict(py, d)
}

/// Run the unified permission check with an explicit permission mode.
///
/// Preferred over [`permission_check`]: the mode is passed with every
/// call, so the user-managed policy table is consulted exactly when the
/// calling session is in ``custom`` mode, regardless of what other sessions
/// pushed into the process-wide mode slot.
///
/// ``policy_json`` optionally carries the calling session's whole policy
/// context (``tools`` / ``capabilities`` / ``rules`` / ``default_effect``).
/// Passing ``None`` keeps the process-wide tables, so existing callers are
/// unaffected; a multi-session host passes its own context per call instead of
/// mutating a global table another session may be reading.
#[pyfunction]
#[pyo3(signature = (tool_name, args, mode, policy_json=None))]
fn permission_check_mode(
    py: Python,
    tool_name: &str,
    args: &str,
    mode: &str,
    policy_json: Option<&str>,
) -> PyResult<PyObject> {
    let overrides = match policy_json {
        Some(raw) if !raw.trim().is_empty() => Some(
            serde_json::from_str::<permission::PolicyOverrides>(raw)
                .map_err(|e| PyErr::new::<pyo3::exceptions::PyValueError, _>(e.to_string()))?,
        ),
        _ => None,
    };
    let d = permission::permission_check_mode(tool_name, args, mode, overrides.as_ref());
    decision_to_dict(py, d)
}

/// Replace the process-wide structured rule table.
///
/// ``rules_json`` is ``{"rules": [{"tool", "pattern", "effect"}],
/// "default_effect": "ask"}``.  Returns the number of installed rules.  A
/// session that passes its own ``policy_json`` to [`permission_check_mode`]
/// bypasses this table entirely.
#[pyfunction]
fn permission_set_rules(rules_json: &str) -> PyResult<usize> {
    Ok(permission::permission_set_rules(rules_json))
}

/// Return the process-wide structured rule table as a JSON string.
#[pyfunction]
fn permission_get_rules() -> PyResult<String> {
    Ok(permission::permission_get_rules())
}

/// Convert a Rust permission decision into the dict the Python layer expects.
fn decision_to_dict(py: Python, d: permission::PermissionDecision) -> PyResult<PyObject> {
    let out = PyDict::new(py);
    out.set_item("behavior", d.behavior_str())?;
    match d {
        permission::PermissionDecision::Allow => {}
        permission::PermissionDecision::Deny { reason } => {
            out.set_item("reason", reason)?;
        }
        permission::PermissionDecision::Ask { reason, rule } => {
            out.set_item("reason", reason)?;
            out.set_item("rule", rule)?;
        }
    }
    Ok(out.into())
}

/// Replace the active permission policy table.  ``policies_json`` is a JSON
/// string ``{"tools": {...}, "capabilities": {...}}`` where each value is
/// one of ``"allow" | "deny" | "ask" | "default"``.
#[pyfunction]
fn permission_set_policies(policies_json: &str) -> PyResult<()> {
    let state: permission::PolicyState = serde_json::from_str(policies_json)
        .map_err(|e| PyErr::new::<pyo3::exceptions::PyValueError, _>(e.to_string()))?;
    permission::permission_set_policies(state);
    Ok(())
}

/// Return the active permission policy table as a JSON string.
#[pyfunction]
fn permission_get_policies() -> PyResult<String> {
    let state = permission::permission_get_policies();
    serde_json::to_string(&state)
        .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(e.to_string()))
}

/// Replace the tightening-only learned-policy layer.  ``policies_json`` is a
/// JSON array of learned entries; only ``deny`` / ``ask`` entries are kept
/// (anything else, notably ``allow``, is dropped so the layer can never grant
/// access).  Learned entries are combined with the dangerous-command blacklist
/// as a hard floor and can only tighten a decision.
#[pyfunction]
fn permission_set_learned_policies(policies_json: &str) -> PyResult<()> {
    let entries: Vec<permission::LearnedPolicy> = serde_json::from_str(policies_json)
        .map_err(|e| PyErr::new::<pyo3::exceptions::PyValueError, _>(e.to_string()))?;
    permission::permission_set_learned_policies(entries);
    Ok(())
}

/// Return the learned-policy layer as a JSON array.
#[pyfunction]
fn permission_get_learned_policies() -> PyResult<String> {
    let entries = permission::permission_get_learned_policies();
    serde_json::to_string(&entries)
        .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(e.to_string()))
}

/// Persist the user's answer to a previous ``Ask`` decision so it doesn't
/// have to be asked again for the same tool.
#[pyfunction]
fn permission_record_decision(tool_name: &str, policy: &str) -> PyResult<()> {
    permission::permission_record_decision(tool_name, policy);
    Ok(())
}

/// Set the active session permission mode (``default`` | ``auto`` | ``bypass``
/// | ``custom`` | ...).  The user-managed policy table is only consulted in
/// ``custom`` mode; the preset modes ignore it.
#[pyfunction]
fn permission_set_mode(mode: &str) -> PyResult<()> {
    permission::permission_set_mode(mode);
    Ok(())
}

/// Replace the dangerous-command pattern table with the given rule text
/// (same format as ``dangerous_commands.txt``).  Called by Python at startup
/// so the rules always come from the package directory.
#[pyfunction]
fn permission_set_dangerous_patterns(text: &str) -> PyResult<()> {
    permission::permission_set_dangerous_patterns(text);
    Ok(())
}

/// Pure dangerous-command check for the bash tool family.  Returns the
/// matched rule string when a subcommand hits the blacklist, else ``None``.
#[pyfunction]
fn permission_check_dangerous(tool_name: &str, args: &str) -> PyResult<Option<String>> {
    Ok(permission::permission_check_dangerous(tool_name, args))
}

/// Blacklist verdict with classification: ``{"pattern", "severity",
/// "category"}`` when a subcommand hits, else ``None``.
///
/// This is what lets ``dangerous_commands.txt`` be the only definition of
/// danger -- the Python side reads severity/category off the engine instead of
/// carrying a second blacklist of its own.
#[pyfunction]
#[pyo3(signature = (tool_name, args, all_sections=false))]
fn permission_dangerous_matches(
    py: Python,
    tool_name: &str,
    args: &str,
    all_sections: bool,
) -> PyResult<Vec<Py<PyDict>>> {
    permission::permission_dangerous_matches(tool_name, args, all_sections)
        .into_iter()
        .map(|(pattern, severity, category)| {
            let d = PyDict::new(py);
            d.set_item("pattern", pattern)?;
            d.set_item("severity", severity)?;
            d.set_item("category", category)?;
            Ok(d.into())
        })
        .collect()
}

/// Blacklist verdict with classification: ``{"pattern", "severity",
/// "category"}`` for the first hit, else ``None``.
#[pyfunction]
fn permission_dangerous_verdict(
    py: Python,
    tool_name: &str,
    args: &str,
) -> PyResult<Option<Py<PyDict>>> {
    let Some((pattern, severity, category)) =
        permission::permission_dangerous_verdict(tool_name, args)
    else {
        return Ok(None);
    };
    let out = PyDict::new(py);
    out.set_item("pattern", pattern)?;
    out.set_item("severity", severity)?;
    out.set_item("category", category)?;
    Ok(Some(out.into()))
}

/// Merge dynamic per-tool danger levels for plugin tools into the permission
/// engine.  ``levels`` maps a plugin tool name to ``"safe" | "high" |
/// "critical"``; any other value is ignored.
#[pyfunction]
fn permission_set_tool_danger_levels(levels: std::collections::HashMap<String, String>) -> PyResult<()> {
    permission::permission_set_tool_danger_levels(levels);
    Ok(())
}

/// Immune-path check for one tool call.  Extracts candidate target paths
/// from the JSON ``args`` (path fields, patch markers, shell redirect / mv /
/// cp / rm / sed -i targets) and matches each against the immune set
/// (.git/.claude/.ssh/shell-init).  Only the write-tool family is inspected.
/// Returns the matched fragment when the call must be refused, else ``None``.
#[pyfunction]
fn permission_check_immune(tool_name: &str, args: &str) -> PyResult<Option<String>> {
    Ok(permission::permission_check_immune(tool_name, args))
}

/// Immune-path check for a single path string.  Returns the matched immune
/// fragment when the path is protected, else ``None``.
#[pyfunction]
fn permission_check_immune_path(path: &str) -> PyResult<Option<String>> {
    Ok(permission::permission_check_immune_path(path))
}

/// Resolve the effective user-managed policy for one capability key across
/// all configuration sources.  Returns ``"allow" | "deny" | "ask" |
/// "default"``.  Used by the plugin layer as the authorization oracle for
/// surface registration gating.
#[pyfunction]
fn permission_capability_policy(capability: &str) -> PyResult<String> {
    Ok(permission::permission_capability_policy(capability))
}

/// Register declarative permission rules for a plugin.  ``rules`` is a JSON
/// mapping ``{"<tool|prefix*>": "allow" | "deny"}``; malformed entries are
/// skipped.  Returns the number of accepted rules.  Call again with the same
/// plugin name to replace that plugin's rule set.
#[pyfunction]
fn permission_add_plugin_policy(plugin: &str, rules: &str) -> PyResult<usize> {
    Ok(permission::permission_add_plugin_policy(plugin, rules))
}

/// Remove every rule contributed by *plugin* (deactivate / uninstall).
/// Returns the number of rules dropped.
#[pyfunction]
fn permission_remove_plugin_policies(plugin: &str) -> PyResult<usize> {
    Ok(permission::permission_remove_plugin_policies(plugin))
}

/// Plugin-policy verdict for one tool, computed inside the engine: deny
/// beats allow, exact rule beats wildcard.  Returns ``True`` / ``False`` /
/// ``None`` (no rule applies).
#[pyfunction]
fn permission_plugin_vote(tool_name: &str) -> PyResult<Option<bool>> {
    Ok(permission::permission_plugin_vote(tool_name))
}

/// Dump the current plugin policy table as a JSON object
/// ``{"<plugin>": {"<tool|*>": "allow" | "deny"}}``.
#[pyfunction]
fn permission_get_plugin_policies() -> PyResult<String> {
    Ok(permission::permission_get_plugin_policies())
}

/// Register the manifest-declared resource grants of a plugin (replaces any
/// previous grants).  ``resources_json`` shape:
/// ``{"network": [hosts], "file_read": [globs], "file_write": [globs],
/// "system_info": true | false | [keys]}``.  Returns the number of
/// recognised kinds.
#[pyfunction]
fn permission_set_plugin_resources(plugin: &str, resources_json: &str) -> PyResult<usize> {
    Ok(permission::permission_set_plugin_resources(
        plugin,
        resources_json,
    ))
}

/// Drop the resource grants of *plugin* (deactivate / uninstall).  Returns
/// true when an entry existed.
#[pyfunction]
fn permission_remove_plugin_resources(plugin: &str) -> PyResult<bool> {
    Ok(permission::permission_remove_plugin_resources(plugin))
}

/// Arbitrate one resource access for *plugin*: kind is ``"network"`` (URL /
/// host), ``"file_read"`` / ``"file_write"`` (path) or ``"system_info"``
/// (key).  Returns ``"allow"`` or ``"deny"``; unknown kinds and unknown
/// plugins always deny (fail-closed).
#[pyfunction]
fn permission_check_plugin_resource(plugin: &str, kind: &str, target: &str) -> PyResult<String> {
    Ok(permission::permission_check_plugin_resource(
        plugin, kind, target,
    ))
}

/// Dump the current resource grant table as a JSON object
/// ``{"<plugin>": {"network": [...], "file_read": [...], "file_write":
/// [...], "system_info": true | [keys] | false}}``.
#[pyfunction]
fn permission_get_plugin_resources() -> PyResult<String> {
    Ok(permission::permission_get_plugin_resources())
}

/// Record *tool* as owned by *plugin* and mark it active.  Returns true on
/// success (both names non-empty).
#[pyfunction]
fn permission_register_plugin_tool(tool: &str, plugin: &str) -> PyResult<bool> {
    Ok(permission::permission_register_plugin_tool(tool, plugin))
}

/// Flip every tool owned by *plugin* to *active* (deactivate = false,
/// re-activate = true).  Returns the number of affected tools.
#[pyfunction]
fn permission_set_plugin_tools_active(plugin: &str, active: bool) -> PyResult<usize> {
    Ok(permission::permission_set_plugin_tools_active(plugin, active))
}

/// Return the owning plugin of *tool* (``""`` = host tool or unknown).
#[pyfunction]
fn permission_plugin_tool_owner(tool: &str) -> PyResult<String> {
    Ok(permission::permission_plugin_tool_owner(tool))
}

/// Record the frontend surface grants for *plugin* (trusted = bundled /
/// mandatory: unset fields default to allow; third-party defaults to deny).
#[pyfunction]
fn permission_set_plugin_ui(plugin: &str, payload: &str, trusted: bool) -> PyResult<bool> {
    Ok(permission::permission_set_plugin_ui(plugin, payload, trusted))
}

/// Remove the frontend grants of *plugin* (deactivate / uninstall undo).
#[pyfunction]
fn permission_remove_plugin_ui(plugin: &str) -> PyResult<bool> {
    Ok(permission::permission_remove_plugin_ui(plugin))
}

/// Arbitrate one frontend surface: face = "providers" | "tool_meta" |
/// "contribution" (kind = contribution kind).  Fail-closed.
#[pyfunction]
fn permission_check_plugin_ui(plugin: &str, face: &str, kind: &str) -> PyResult<bool> {
    Ok(permission::permission_check_plugin_ui(plugin, face, kind))
}

/// Build the sanitised environment for a plugin worker process.  Sensitive
/// variables (TOKEN/KEY/SECRET/PASSWORD/CREDENTIAL) are stripped from the
/// parent environment; *extra* entries are applied last and unfiltered.
#[pyfunction]
fn plugin_sandbox_prepare_env(
    extra: std::collections::HashMap<String, String>,
) -> PyResult<std::collections::HashMap<String, String>> {
    Ok(encre::plugin_sandbox::plugin_sandbox_prepare_env(extra))
}

/// Resolve manifest resource limits into concrete per-OS values.
///
/// Returns ``(memory_bytes, cpu_rate, cpu_fraction)``: the Job memory cap /
/// POSIX ``RLIMIT_AS`` value (0 = unlimited), the Windows CPU rate
/// (1..=10000, 0 = unlimited) and the normalised core fraction for the
/// software watchdog (0.0 = unlimited).
#[pyfunction]
fn plugin_sandbox_resolve_limits(
    memory_mb: Option<f64>,
    cpu: Option<f64>,
) -> PyResult<(u64, u64, f64)> {
    let limits = encre::plugin_sandbox::plugin_sandbox_resolve_limits(memory_mb, cpu);
    Ok((limits.memory_bytes, limits.cpu_rate, limits.cpu_fraction))
}

/// Model-free safety verdict for one tool call.
///
/// Returns ``(tier, confidence, reason)`` where tier is one of ``safe``,
/// ``low``, ``medium``, ``high``, ``critical``, ``block`` or ``unknown``.
#[pyfunction]
fn permission_static_verdict(tool_name: &str, args: &str) -> (String, f64, String) {
    let verdict = permission::permission_static_verdict(tool_name, args);
    (verdict.tier.to_string(), verdict.confidence, verdict.reason)
}

/// Declare an absolute path the model must never write to.
#[pyfunction]
fn permission_register_protected_path(path: &str) -> bool {
    permission::permission_register_protected_path(path)
}

/// Drop every registered protected path; returns how many were removed.
#[pyfunction]
fn permission_clear_protected_paths() -> usize {
    permission::permission_clear_protected_paths()
}

/// Clamp *requested* so a child agent never exceeds *parent*.
#[pyfunction]
fn permission_clamp_mode(parent: &str, requested: &str) -> String {
    permission::permission_clamp_mode(parent, requested)
}

// ---------------------------------------------------------------------------
// SandboxSession — persistent sandboxed subprocess (confinement owned by Rust)
// ---------------------------------------------------------------------------

/// A long-lived sandboxed child process with piped stdio.
///
/// All OS-level confinement (Landlock on Linux, sandbox_init(3) on macOS,
/// a kill-on-close Job Object on Windows) is applied INSIDE this Rust type at
/// spawn time.  Python only drives the pipes; there is no privilege decision
/// left on the Python side for a child to bypass.
#[pyclass]
struct PySandboxSession {
    /// Mutex so blocking waits can run with the GIL released.
    inner: std::sync::Mutex<sandbox::SandboxSession>,
    /// Pipe buffers cloned out of the session at spawn: a blocking drain
    /// waits on these handles instead of the session lock, so `kill` and
    /// `is_running` stay reachable while a silent child is being drained.
    stdout_buf: sandbox::PipeBuffer,
    stderr_buf: sandbox::PipeBuffer,
}

#[pymethods]
impl PySandboxSession {
    /// Spawn *argv* under the platform sandbox.
    ///
    /// Returns ``(session, isolation_level)`` where the level is one of
    /// ``"appcontainer"``, ``"landlock"``,
    /// ``"sandbox_init"``, ``"job_object"`` or ``"none"`` (reported honestly:
    /// spawn never claims isolation it did not get).
    #[staticmethod]
    fn spawn(
        py: Python<'_>,
        argv: Vec<String>,
        cwd: Option<String>,
        workspace: Option<String>,
    ) -> PyResult<(PySandboxSession, String)> {
        let (session, level) = py
            .allow_threads(|| {
                sandbox::SandboxSession::spawn(
                    &argv,
                    cwd.as_deref(),
                    workspace.as_deref(),
                )
            })
            .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(e))?;
        Ok((
            PySandboxSession {
                stdout_buf: session.stdout_buffer(),
                stderr_buf: session.stderr_buffer(),
                inner: std::sync::Mutex::new(session),
            },
            level.to_string(),
        ))
    }

    /// Spawn *argv* under the platform sandbox with an explicit environment
    /// and a policy:
    ///   - `workspace` -> workspace confinement policy;
    ///   - non-empty `read_paths` / `write_paths` -> plugin worker policy
    ///     (read-only runtime/package, read-write state, no network);
    ///   - all empty -> trusted policy with no filesystem confinement.
    #[staticmethod]
    fn spawn_confined(
        py: Python<'_>,
        argv: Vec<String>,
        cwd: Option<String>,
        env: std::collections::HashMap<String, String>,
        workspace: Option<String>,
        read_paths: Vec<String>,
        write_paths: Vec<String>,
    ) -> PyResult<(PySandboxSession, String)> {
        let policy = if !read_paths.is_empty() || !write_paths.is_empty() {
            encre::sandbox::SandboxPolicy::plugin(&read_paths, &write_paths)
        } else if let Some(ws) = workspace {
            encre::sandbox::SandboxPolicy::workspace(&ws)
        } else {
            encre::sandbox::SandboxPolicy::none()
        };
        let (session, level) = py
            .allow_threads(|| {
                sandbox::SandboxSession::spawn_with_env(
                    &argv,
                    cwd.as_deref(),
                    Some(&env),
                    &policy,
                )
            })
            .map_err(|e| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(e))?;
        Ok((
            PySandboxSession {
                stdout_buf: session.stdout_buffer(),
                stderr_buf: session.stderr_buffer(),
                inner: std::sync::Mutex::new(session),
            },
            level.to_string(),
        ))
    }

    /// The honest isolation level reported at spawn time.
    fn isolation_level(&self) -> String {
        match self.inner.lock() {
            Ok(s) => s.isolation_level().to_string(),
            Err(_) => "none".to_string(),
        }
    }

    /// Which confinement controls actually took effect (dict).
    fn capabilities(&self, py: Python<'_>) -> PyResult<PyObject> {
        match self.inner.lock() {
            Ok(s) => capabilities_to_py(py, s.capabilities()),
            Err(_) => capabilities_to_py(py, &sandbox::SandboxCapabilities::default()),
        }
    }

    /// The confined child's OS process id.
    fn pid(&self) -> PyResult<u32> {
        Ok(self
            .inner
            .lock()
            .map_err(|_| pyo3::exceptions::PyRuntimeError::new_err("session poisoned"))?
            .pid())
    }

    /// Write bytes to the child's stdin; returns the byte count written.
    /// Releases the GIL so a full pipe cannot freeze the caller's loop.
    fn write_stdin(&self, py: Python<'_>, data: Vec<u8>) -> PyResult<usize> {
        py.allow_threads(move || {
            self.inner
                .lock()
                .map_err(|_| pyo3::exceptions::PyRuntimeError::new_err("session poisoned"))?
                .write_stdin(&data)
                .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e))
        })
    }

    /// Close the child's stdin (end-of-input for shells).
    fn close_stdin(&self) -> PyResult<()> {
        self.inner
            .lock()
            .map_err(|_| pyo3::exceptions::PyRuntimeError::new_err("session poisoned"))?
            .close_stdin();
        Ok(())
    }

    /// Drain pending stdout bytes (waits up to *timeout_ms* for data).
    /// Blocks with the GIL released on the buffer's own condvar, never on
    /// the session lock.
    fn drain_stdout<'py>(
        &self,
        py: Python<'py>,
        max_bytes: usize,
        timeout_ms: u64,
    ) -> PyResult<Bound<'py, pyo3::types::PyBytes>> {
        let buf = std::sync::Arc::clone(&self.stdout_buf);
        let bytes = py.allow_threads(move || sandbox::drain_buffer(&buf, max_bytes, timeout_ms));
        Ok(pyo3::types::PyBytes::new(py, &bytes))
    }

    /// Drain pending stderr bytes (waits up to *timeout_ms* for data).
    /// Blocks with the GIL released on the buffer's own condvar, never on
    /// the session lock.
    fn drain_stderr<'py>(
        &self,
        py: Python<'py>,
        max_bytes: usize,
        timeout_ms: u64,
    ) -> PyResult<Bound<'py, pyo3::types::PyBytes>> {
        let buf = std::sync::Arc::clone(&self.stderr_buf);
        let bytes = py.allow_threads(move || sandbox::drain_buffer(&buf, max_bytes, timeout_ms));
        Ok(pyo3::types::PyBytes::new(py, &bytes))
    }

    /// Wait for exit up to *timeout_ms*: exit code, or ``None`` on timeout.
    /// Blocks with the GIL released.
    fn wait(&self, py: Python<'_>, timeout_ms: u64) -> PyResult<Option<i32>> {
        py.allow_threads(|| {
            self.inner
                .lock()
                .map_err(|_| pyo3::exceptions::PyRuntimeError::new_err("session poisoned"))
                .map(|mut s| s.wait(timeout_ms))
        })
    }

    /// Whether the child has exited.
    /// Releases the GIL: if another thread holds the session lock this must
    /// never freeze the caller's event loop (the Python terminal manager
    /// probes liveness from the loop thread).
    fn is_running(&self, py: Python<'_>) -> PyResult<bool> {
        py.allow_threads(|| {
            self.inner
                .lock()
                .map_err(|_| pyo3::exceptions::PyRuntimeError::new_err("session poisoned"))
                .map(|mut s| s.is_running())
        })
    }

    /// Kill the whole process tree.  On Windows the retained Job Object
    /// handle reaps surviving descendants when the session is dropped.
    fn kill(&self, py: Python<'_>) -> PyResult<()> {
        py.allow_threads(|| {
            self.inner
                .lock()
                .map_err(|_| pyo3::exceptions::PyRuntimeError::new_err("session poisoned"))
                .map(|mut s| s.kill())
        })
    }
}

// ---------------------------------------------------------------------------
// crypto_kernel.rs — HKDF-SHA256 for the machine-binding key derivation
// ---------------------------------------------------------------------------

/// RFC 5869 Extract step: `PRK = HMAC-Hash(salt, IKM)`.
#[pyfunction]
fn hkdf_sha256_extract(salt: &[u8], ikm: &[u8]) -> Vec<u8> {
    encre::crypto_kernel::hkdf_sha256_extract(salt, ikm)
}

/// RFC 5869 Expand step: derive `length` output bytes from the PRK.
#[pyfunction]
fn hkdf_sha256_expand(prk: &[u8], info: &[u8], length: usize) -> PyResult<Vec<u8>> {
    encre::crypto_kernel::hkdf_sha256_expand(prk, info, length)
        .map_err(pyo3::exceptions::PyRuntimeError::new_err)
}

// ---------------------------------------------------------------------------
// token_batch.rs — batched token accounting for chat message lists
// ---------------------------------------------------------------------------

/// Replace inline binary payloads with a marker; returns `(text, count)`.
#[pyfunction]
fn strip_binary_payloads(text: &str) -> (String, usize) {
    encre::token_batch::strip_binary_payloads(text)
}

/// Estimate the total token count for a JSON-serialised chat message list.
#[pyfunction]
fn count_message_tokens(messages_json: &str) -> usize {
    encre::token_batch::count_message_tokens(messages_json)
}

// ---------------------------------------------------------------------------
// path_guard.rs — path containment kernels for file tools / sandbox remap
// ---------------------------------------------------------------------------

/// Resolve *file_path* relative to the workspace directory; empty string
/// when the path escapes the workspace.
#[pyfunction]
fn resolve_workspace(file_path: &str, workspace: &str) -> String {
    encre::path_guard::resolve_workspace(file_path, workspace)
}

/// Resolve *file_path* into the session files directory; empty string when
/// unsafe, absolute paths pass through unchanged.
#[pyfunction]
fn resolve_session_files(file_path: &str, files_dir: &str) -> String {
    encre::path_guard::resolve_session_files(file_path, files_dir)
}

/// Full path-guard verdict: ``(kind, detail, resolved)`` where kind is
/// `0` allowed, `2` traversal, `4` outside workspace, `5` protected write
/// target (`1` required / `3` invalid are folded into the caller contract).
#[pyfunction]
fn path_guard_validate(
    path: &str,
    tool: &str,
    for_write: bool,
    workspace_roots: Vec<String>,
    extra_paths: Vec<String>,
) -> (u8, String, String) {
    encre::path_guard::validate_path(path, tool, for_write, workspace_roots, extra_paths)
}

// ---------------------------------------------------------------------------
// bash_safety.rs — bash command static-analysis kernel
// ---------------------------------------------------------------------------

/// Full static analysis of one shell command.  Returns a dict with:
/// ``danger_level`` (0 safe..4 critical), ``injection_detected``, ``flags``
/// bitmap, ``signals`` bitmap, ``subcommands``, ``shlex_error`` (0/1/2),
/// ``shlex_error_msg``, ``homoglyphs`` (codepoint, position, is_format),
/// ``lone_cr`` positions and ``danger_hits`` (severity, category, pattern).
#[pyfunction]
fn bash_analyze_command(py: Python, command: &str) -> PyResult<PyObject> {
    use pyo3::IntoPyObjectExt as _;

    let v = encre::bash_safety::analyze_bash_command(command);
    let d = PyDict::new(py);
    d.set_item("danger_level", v.danger_level)?;
    d.set_item("injection_detected", v.injection_detected)?;
    d.set_item("flags", v.flags)?;
    d.set_item("signals", v.signals)?;
    d.set_item("subcommands", v.subcommands)?;
    d.set_item("shlex_error", v.shlex_error)?;
    d.set_item("shlex_error_msg", &v.shlex_error_msg)?;

    let homoglyphs = PyList::empty(py);
    for (cp, pos, is_format) in &v.homoglyphs {
        homoglyphs.append((*cp, *pos, *is_format))?;
    }
    d.set_item("homoglyphs", homoglyphs)?;

    let lone_cr: Vec<u64> = v.lone_cr.iter().map(|&p| p as u64).collect();
    d.set_item("lone_cr", lone_cr)?;

    let hits = PyList::empty(py);
    for (pattern, severity, category) in &v.danger_hits {
        hits.append((pattern, severity, category))?;
    }
    d.set_item("danger_hits", hits)?;

    Ok(d.into_py_any(py)?)
}

// ---------------------------------------------------------------------------
// memmath.rs — memory math kernels for the harness memdir
// ---------------------------------------------------------------------------

/// Tokenize text for distributional statistics (bigram / lexicon aware).
#[pyfunction]
fn memmath_tokenize(text: &str, lexicon: Vec<String>) -> Vec<String> {
    memmath::tokenize(text, &lexicon)
}

/// Smoothed inverse-document-frequency weights for a corpus.
#[pyfunction]
fn memmath_build_idf(corpus: Vec<String>, lexicon: Vec<String>) -> std::collections::HashMap<String, f64> {
    memmath::build_idf(&corpus, &lexicon)
}

/// TF-IDF term vector for one document, restricted to the vocabulary.
#[pyfunction]
fn memmath_tf_idf_vectorize(
    doc: &str,
    idf: std::collections::HashMap<String, f64>,
    vocabulary: std::collections::HashSet<String>,
    lexicon: Vec<String>,
) -> std::collections::HashMap<String, f64> {
    memmath::tf_idf_vectorize(&doc, &idf, &vocabulary, &lexicon)
}

/// Cosine similarity between two sparse term vectors.
#[pyfunction]
fn memmath_cosine_similarity(
    a: std::collections::HashMap<String, f64>,
    b: std::collections::HashMap<String, f64>,
) -> f64 {
    memmath::sparse_cosine_similarity(&a, &b)
}

/// Jaccard similarity of the token sets of two texts.
#[pyfunction]
fn memmath_jaccard_similarity(a: &str, b: &str, lexicon: Vec<String>) -> f64 {
    memmath::jaccard_similarity(a, b, &lexicon)
}

/// Fold one message's distinct tokens into the DF table (+1 each).
#[pyfunction]
fn memmath_df_add(
    df: std::collections::HashMap<String, i64>,
    tokens: Vec<String>,
) -> std::collections::HashMap<String, i64> {
    memmath::df_add(&df, &tokens)
}

/// Remove an evicted message's counts from the DF table.
#[pyfunction]
fn memmath_df_remove(
    df: std::collections::HashMap<String, i64>,
    counts: std::collections::HashMap<String, i64>,
) -> std::collections::HashMap<String, i64> {
    memmath::df_remove(&df, &counts)
}

/// Information density: normalized mean self-information of message tokens.
#[pyfunction]
fn memmath_info_density(
    tokens: Vec<String>,
    df: std::collections::HashMap<String, i64>,
    history_len: usize,
) -> f64 {
    memmath::info_density(&tokens, &df, history_len)
}

/// Fraction of the matched text's tokens restated by the candidate text.
#[pyfunction]
fn memmath_token_coverage(candidate_text: &str, matched_text: &str, lexicon: Vec<String>) -> f64 {
    memmath::token_coverage(candidate_text, matched_text, &lexicon)
}

// ---------------------------------------------------------------------------
// ledger.rs — JSONL ledger scan for the event backbone replay
// ---------------------------------------------------------------------------

/// Convert a parsed JSON value into plain Python objects.
fn json_value_to_py(py: Python, value: &serde_json::Value) -> PyResult<PyObject> {
    use pyo3::IntoPyObjectExt as _;
    Ok(match value {
        serde_json::Value::Null => py.None(),
        serde_json::Value::Bool(b) => b.into_py_any(py)?,
        serde_json::Value::Number(n) => {
            if let Some(i) = n.as_i64() {
                i.into_py_any(py)?
            } else if let Some(u) = n.as_u64() {
                u.into_py_any(py)?
            } else {
                n.as_f64().unwrap_or(0.0).into_py_any(py)?
            }
        }
        serde_json::Value::String(s) => s.into_py_any(py)?,
        serde_json::Value::Array(items) => {
            let list = PyList::empty(py);
            for item in items {
                list.append(json_value_to_py(py, item)?)?;
            }
            list.into()
        }
        serde_json::Value::Object(map) => {
            let dict = PyDict::new(py);
            for (key, item) in map {
                dict.set_item(key, json_value_to_py(py, item)?)?;
            }
            dict.into()
        }
    })
}

/// Parse and filter decrypted JSONL ledger lines.
///
/// Returns ``(records, failed)``: ``records`` is aligned with *lines*
/// (``None`` for skipped lines), ``failed`` lists indices the strict parser
/// rejected so Python can re-parse them with ``json.loads`` tolerance.
#[pyfunction]
#[pyo3(signature = (lines, session_id=None, event_types=None))]
fn ledger_scan_events(
    py: Python,
    lines: Vec<String>,
    session_id: Option<&str>,
    event_types: Option<Vec<String>>,
) -> PyResult<(Vec<Option<PyObject>>, Vec<usize>)> {
    let (records, failed) = ledger::scan_lines(&lines, session_id, event_types.as_deref());
    let mut out = Vec::with_capacity(records.len());
    for record in &records {
        out.push(match record {
            Some(value) => Some(json_value_to_py(py, value)?),
            None => None,
        });
    }
    Ok((out, failed))
}

// ---------------------------------------------------------------------------
// Tool execution ledger
// ---------------------------------------------------------------------------

/// Record one tool result in the native ledger and return its sequence number.
#[pyfunction]
#[pyo3(signature = (session="", tool="", chars=0, truncated=0))]
fn tool_ledger_record(session: &str, tool: &str, chars: usize, truncated: usize) -> PyResult<u64> {
    Ok(tool_ledger::tool_ledger_record(
        session, tool, chars, truncated,
    ))
}

/// Return a JSON array of ledger entries, newest first (empty session = all).
#[pyfunction]
#[pyo3(signature = (session="", limit=100))]
fn tool_ledger_query(session: &str, limit: usize) -> PyResult<String> {
    Ok(tool_ledger::tool_ledger_query(session, limit))
}

/// Return the aggregated per-session / per-tool ledger snapshot as JSON.
#[pyfunction]
fn tool_ledger_snapshot() -> PyResult<String> {
    Ok(tool_ledger::tool_ledger_snapshot())
}

/// Decide the per-message character budget of one turn from one JSON request.
#[pyfunction]
fn tool_budget_plan(request_json: &str) -> PyResult<String> {
    Ok(tool_ledger::tool_budget_plan(request_json))
}

// ---------------------------------------------------------------------------
// Module registration
// ---------------------------------------------------------------------------

/// Register every `#[pyfunction]` and the [`PySandboxSession`] type on the
/// `_native` module, grouped by subsystem.
#[pymodule]
fn _native(_py: Python, m: &Bound<'_, PyModule>) -> PyResult<()> {
    // Core file / search / diff / sandbox / shell functions
    m.add_function(wrap_pyfunction!(search_codebase, m)?)?;
    m.add_function(wrap_pyfunction!(read_file, m)?)?;
    m.add_function(wrap_pyfunction!(write_file, m)?)?;
    m.add_function(wrap_pyfunction!(grep, m)?)?;
    m.add_function(wrap_pyfunction!(glob, m)?)?;
    m.add_function(wrap_pyfunction!(count_tokens, m)?)?;
    m.add_function(wrap_pyfunction!(compute_diff, m)?)?;
    m.add_function(wrap_pyfunction!(diff_ops, m)?)?;
    m.add_function(wrap_pyfunction!(unified_diff, m)?)?;
    m.add_function(wrap_pyfunction!(apply_diff, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_execute, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_read_file, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_write_file, m)?)?;
    m.add_function(wrap_pyfunction!(execute_shell, m)?)?;
    m.add_class::<PySandboxSession>()?;

    // Similarity scoring
    m.add_function(wrap_pyfunction!(cosine_similarity, m)?)?;
    m.add_function(wrap_pyfunction!(text_similarity, m)?)?;

    // SIMD search
    m.add_function(wrap_pyfunction!(simd_contains, m)?)?;
    m.add_function(wrap_pyfunction!(simd_find_all, m)?)?;
    m.add_function(wrap_pyfunction!(simd_memmem, m)?)?;

    // Sandbox capability probes
    m.add_function(wrap_pyfunction!(sandbox_capabilities, m)?)?;
    m.add_function(wrap_pyfunction!(appcontainer_available, m)?)?;

    // SSRF egress guard
    m.add_function(wrap_pyfunction!(ssrf_check_url, m)?)?;
    m.add_function(wrap_pyfunction!(ssrf_check_host, m)?)?;
    m.add_function(wrap_pyfunction!(ssrf_is_blocked_ip, m)?)?;
    m.add_function(wrap_pyfunction!(ssrf_resolve_hostname, m)?)?;
    m.add_function(wrap_pyfunction!(ssrf_clear_dns_cache, m)?)?;
    m.add_function(wrap_pyfunction!(ssrf_blocked_ranges, m)?)?;

    // Sliding-window rate limiter
    m.add_function(wrap_pyfunction!(rate_limit_check, m)?)?;
    m.add_function(wrap_pyfunction!(rate_limit_reset, m)?)?;
    m.add_function(wrap_pyfunction!(rate_limit_active_tools, m)?)?;
    m.add_function(wrap_pyfunction!(rate_limit_try_slot, m)?)?;
    m.add_function(wrap_pyfunction!(rate_limit_release_slot, m)?)?;
    m.add_function(wrap_pyfunction!(rate_limit_backoff, m)?)?;

    // LSP protocol helpers
    m.add_function(wrap_pyfunction!(parse_lsp_message, m)?)?;
    m.add_function(wrap_pyfunction!(parse_diagnostics, m)?)?;
    m.add_function(wrap_pyfunction!(build_lsp_request, m)?)?;
    m.add_function(wrap_pyfunction!(build_content_length_header, m)?)?;

    // Permission system
    m.add_function(wrap_pyfunction!(permission_check, m)?)?;
    m.add_function(wrap_pyfunction!(permission_check_mode, m)?)?;
    m.add_function(wrap_pyfunction!(permission_set_rules, m)?)?;
    m.add_function(wrap_pyfunction!(permission_get_rules, m)?)?;
    m.add_function(wrap_pyfunction!(permission_set_policies, m)?)?;
    m.add_function(wrap_pyfunction!(permission_get_policies, m)?)?;
    m.add_function(wrap_pyfunction!(permission_set_learned_policies, m)?)?;
    m.add_function(wrap_pyfunction!(permission_get_learned_policies, m)?)?;
    m.add_function(wrap_pyfunction!(permission_record_decision, m)?)?;
    m.add_function(wrap_pyfunction!(permission_set_mode, m)?)?;
    m.add_function(wrap_pyfunction!(permission_set_dangerous_patterns, m)?)?;
    m.add_function(wrap_pyfunction!(permission_set_tool_danger_levels, m)?)?;
    m.add_function(wrap_pyfunction!(permission_check_dangerous, m)?)?;
    m.add_function(wrap_pyfunction!(permission_dangerous_verdict, m)?)?;
    m.add_function(wrap_pyfunction!(permission_dangerous_matches, m)?)?;
    m.add_function(wrap_pyfunction!(permission_check_immune, m)?)?;
    m.add_function(wrap_pyfunction!(permission_check_immune_path, m)?)?;
    m.add_function(wrap_pyfunction!(permission_static_verdict, m)?)?;
    m.add_function(wrap_pyfunction!(permission_register_protected_path, m)?)?;
    m.add_function(wrap_pyfunction!(permission_clear_protected_paths, m)?)?;
    m.add_function(wrap_pyfunction!(permission_clamp_mode, m)?)?;
    m.add_function(wrap_pyfunction!(permission_capability_policy, m)?)?;
    m.add_function(wrap_pyfunction!(permission_add_plugin_policy, m)?)?;
    m.add_function(wrap_pyfunction!(permission_remove_plugin_policies, m)?)?;
    m.add_function(wrap_pyfunction!(permission_plugin_vote, m)?)?;
    m.add_function(wrap_pyfunction!(permission_get_plugin_policies, m)?)?;
    m.add_function(wrap_pyfunction!(permission_set_plugin_resources, m)?)?;
    m.add_function(wrap_pyfunction!(permission_remove_plugin_resources, m)?)?;
    m.add_function(wrap_pyfunction!(permission_check_plugin_resource, m)?)?;
    m.add_function(wrap_pyfunction!(permission_get_plugin_resources, m)?)?;
    m.add_function(wrap_pyfunction!(permission_register_plugin_tool, m)?)?;
    m.add_function(wrap_pyfunction!(permission_set_plugin_tools_active, m)?)?;
    m.add_function(wrap_pyfunction!(permission_plugin_tool_owner, m)?)?;
    m.add_function(wrap_pyfunction!(permission_set_plugin_ui, m)?)?;
    m.add_function(wrap_pyfunction!(permission_remove_plugin_ui, m)?)?;
    m.add_function(wrap_pyfunction!(permission_check_plugin_ui, m)?)?;
    m.add_function(wrap_pyfunction!(plugin_sandbox_prepare_env, m)?)?;
    m.add_function(wrap_pyfunction!(plugin_sandbox_resolve_limits, m)?)?;

    // Memory-math kernels and ledger scan
    m.add_function(wrap_pyfunction!(memmath_tokenize, m)?)?;
    m.add_function(wrap_pyfunction!(memmath_build_idf, m)?)?;
    m.add_function(wrap_pyfunction!(memmath_tf_idf_vectorize, m)?)?;
    m.add_function(wrap_pyfunction!(memmath_cosine_similarity, m)?)?;
    m.add_function(wrap_pyfunction!(memmath_jaccard_similarity, m)?)?;
    m.add_function(wrap_pyfunction!(memmath_df_add, m)?)?;
    m.add_function(wrap_pyfunction!(memmath_df_remove, m)?)?;
    m.add_function(wrap_pyfunction!(memmath_info_density, m)?)?;
    m.add_function(wrap_pyfunction!(memmath_token_coverage, m)?)?;
    m.add_function(wrap_pyfunction!(ledger_scan_events, m)?)?;
    m.add_function(wrap_pyfunction!(hkdf_sha256_extract, m)?)?;
    m.add_function(wrap_pyfunction!(hkdf_sha256_expand, m)?)?;
    m.add_function(wrap_pyfunction!(strip_binary_payloads, m)?)?;
    m.add_function(wrap_pyfunction!(count_message_tokens, m)?)?;
    m.add_function(wrap_pyfunction!(resolve_workspace, m)?)?;
    m.add_function(wrap_pyfunction!(resolve_session_files, m)?)?;
    m.add_function(wrap_pyfunction!(path_guard_validate, m)?)?;
    m.add_function(wrap_pyfunction!(bash_analyze_command, m)?)?;
    m.add_function(wrap_pyfunction!(ea_build_secret, m)?)?;

    // Tool execution ledger and tool-result budget policy
    m.add_function(wrap_pyfunction!(tool_ledger_record, m)?)?;
    m.add_function(wrap_pyfunction!(tool_ledger_query, m)?)?;
    m.add_function(wrap_pyfunction!(tool_ledger_snapshot, m)?)?;
    m.add_function(wrap_pyfunction!(tool_budget_plan, m)?)?;


    Ok(())
}

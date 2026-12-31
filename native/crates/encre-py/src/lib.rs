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
use pyo3::IntoPyObjectExt;
use pyo3::types::PyDict;
use pyo3::types::PyList;
use pyo3::types::PyTuple;
use pyo3::types::PyFrozenSet;
use std::collections::{HashMap, HashSet};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Mutex, OnceLock};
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
    d.set_item("process_spawn_blocked", caps.process_spawn_blocked)?;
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
#[pyo3(signature = (extra, allow=None))]
fn plugin_sandbox_prepare_env(
    extra: std::collections::HashMap<String, String>,
    allow: Option<Vec<String>>,
) -> PyResult<std::collections::HashMap<String, String>> {
    Ok(encre::plugin_sandbox::plugin_sandbox_prepare_env(
        extra,
        allow.as_deref().unwrap_or(&[]),
    ))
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

    /// Single native confinement entry point for every confined child.
    ///
    /// Policy selection:
    ///   - non-empty `read_paths` / `write_paths` -> plugin worker policy;
    ///   - otherwise `workspace` -> workspace policy;
    ///   - all empty -> trusted policy with no filesystem confinement.
    ///
    /// When `grants_json` is provided the policy is widened/shrunk by the
    /// plugin's effective resource grants (network, network_listen, file_read,
    /// file_write, process_spawn, environment) through the shared Rust policy
    /// builder.  `limits_json` may carry `memory_bytes` / `cpu_rate` resolved
    /// from the manifest.
    #[staticmethod]
    #[pyo3(signature = (argv, cwd=None, env=None, workspace=None, read_paths=None, write_paths=None, grants_json=None, limits_json=None))]
    fn spawn_confined(
        py: Python<'_>,
        argv: Vec<String>,
        cwd: Option<String>,
        env: Option<std::collections::HashMap<String, String>>,
        workspace: Option<String>,
        read_paths: Option<Vec<String>>,
        write_paths: Option<Vec<String>>,
        grants_json: Option<String>,
        limits_json: Option<String>,
    ) -> PyResult<(PySandboxSession, String)> {
        let read_paths = read_paths.unwrap_or_default();
        let write_paths = write_paths.unwrap_or_default();
        let grants = match grants_json.as_deref() {
            Some(raw) => encre::sandbox::SandboxGrants::from_json(raw)
                .map_err(|e| PyErr::new::<pyo3::exceptions::PyValueError, _>(e))?,
            None => encre::sandbox::SandboxGrants::default(),
        };
        let has_grants = grants_json.is_some();
        let argv0 = argv.first().map(|s| s.as_str());
        let mut policy = if !read_paths.is_empty() || !write_paths.is_empty() {
            if has_grants {
                encre::sandbox::SandboxPolicy::plugin_with_grants(
                    &read_paths,
                    &write_paths,
                    &grants,
                    argv0,
                )
            } else {
                encre::sandbox::SandboxPolicy::plugin(&read_paths, &write_paths)
            }
        } else if let Some(ws) = workspace.as_deref() {
            if has_grants {
                encre::sandbox::SandboxPolicy::workspace_with_grants(ws, &grants, argv0)
            } else {
                encre::sandbox::SandboxPolicy::workspace(ws)
            }
        } else {
            encre::sandbox::SandboxPolicy::none()
        };
        if let Some(raw) = limits_json.as_deref() {
            let value: serde_json::Value = serde_json::from_str(raw)
                .map_err(|e| PyErr::new::<pyo3::exceptions::PyValueError, _>(format!("invalid sandbox limits: {e}")))?;
            if let Some(memory) = value.get("memory_bytes").and_then(|v| v.as_u64()) {
                if memory > 0 {
                    policy.resources.memory_bytes = memory;
                }
            }
            if let Some(rate) = value.get("cpu_rate").and_then(|v| v.as_u64()) {
                if rate > 0 {
                    policy.resources.cpu_rate = rate.clamp(1, 10_000);
                }
            }
        }
        let (session, level) = py
            .allow_threads(|| {
                sandbox::SandboxSession::spawn_with_env(
                    &argv,
                    cwd.as_deref(),
                    env.as_ref(),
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

// ---------------------------------------------------------------------------
// Plugin facade indirection
//
// ``encre.pluginapi`` wrappers never hold the real callable in a Python
// closure, default or global.  ``pluginapi_bind`` keeps it in native memory and
// returns an opaque numeric token; the wrapper only calls
// ``pluginapi_dispatch(token, args, kwargs)``.  Introspection of the wrapper
// (``__closure__``, ``__defaults__``, ``__globals__``) therefore yields no
// module, function or builtins object.
// ---------------------------------------------------------------------------

static FACADE_TARGETS: OnceLock<Mutex<HashMap<u64, Py<PyAny>>>> = OnceLock::new();
static FACADE_NEXT_TOKEN: AtomicU64 = AtomicU64::new(1);

/// Store *target* behind an opaque token and return that token.
#[pyfunction]
fn pluginapi_bind(target: Py<PyAny>) -> u64 {
    let token = FACADE_NEXT_TOKEN.fetch_add(1, Ordering::Relaxed);
    let table = FACADE_TARGETS.get_or_init(|| Mutex::new(HashMap::new()));
    if let Ok(mut guard) = table.lock() {
        guard.insert(token, target);
    }
    token
}

/// Invoke the callable bound to *token* with positional *args* and optional *kwargs*.
fn dispatch_facade(
    py: Python<'_>,
    token: u64,
    args: &Bound<'_, PyTuple>,
    kwargs: Option<&Bound<'_, PyDict>>,
) -> PyResult<Py<PyAny>> {
    let target: Py<PyAny> = {
        let table = FACADE_TARGETS.get_or_init(|| Mutex::new(HashMap::new()));
        let guard = table
            .lock()
            .map_err(|_| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>("pluginapi target table poisoned"))?;
        guard
            .get(&token)
            .map(|obj| obj.clone_ref(py))
            .ok_or_else(|| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>("unknown pluginapi token"))?
    };
    let result = target.bind(py).call(args, kwargs)?;
    Ok(result.unbind())
}

/// Callable handle resolving tokenised plugin facade targets.
///
/// A PyO3 pyclass singleton (never a module-level function) is exported as
/// ``pluginapi_dispatcher`` so wrapper defaults hold an opaque object without
/// a ``__self__`` module reference or else anything exposing the ``_native``
/// module dictionary to introspection.
#[pyclass(module = "encre._native", frozen)]
struct FacadeDispatcher;

#[pymethods]
impl FacadeDispatcher {
    #[pyo3(signature = (token, args, kwargs=None))]
    fn __call__(
        &self,
        py: Python<'_>,
        token: u64,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        dispatch_facade(py, token, args, kwargs)
    }
}

// ---------------------------------------------------------------------------
// Native sandbox-guard policy state
//
// The guard policy stack is owned by this Rust extension.  Python never holds
// the mutable state: lookups are keyed by the running asyncio task (or OS
// thread) and protected by a frame-bound ownership check for every push/pop/
// bind/exit/deactivate operation.  A hidden ContextVar carries only an
// authenticated policy hint used to propagate policy into child asyncio tasks.
// Nested scopes are intersected monotonically in Rust and can never widen.
// ---------------------------------------------------------------------------

#[derive(Clone)]
struct GuardPolicyData {
    writable_roots: Vec<String>,
    network_patterns: Vec<(String, String)>,
    network_default: String,
    listen_hosts: Vec<String>,
    allowed_commands: Vec<String>,
    plugin_root: String,
}

struct GuardEntry {
    token: u64,
    manual: bool,
    inherited: bool,
    push_frame: Option<Py<PyAny>>,
    owner_frame: Option<Py<PyAny>>,
    policy: GuardPolicyData,
    view: Option<Py<PyAny>>,
    stack: Option<Py<PyAny>>,
}

struct GuardState {
    entries: Vec<GuardEntry>,
    base_len: usize,
}

#[derive(Clone, Copy, PartialEq, Eq, Hash)]
struct GuardKey {
    kind: u8,
    id: u64,
}

struct GuardScopeState {
    token: u64,
    stack: Py<PyAny>,
}

struct GuardHostSuspension {
    key: GuardKey,
    entries: Vec<GuardEntry>,
    base_len: usize,
}

static GUARD_STATES: OnceLock<Mutex<HashMap<GuardKey, GuardState>>> = OnceLock::new();
static GUARD_HOST_SUSPENSIONS: OnceLock<Mutex<HashMap<u64, GuardHostSuspension>>> = OnceLock::new();
static GUARD_HINT_VAR: OnceLock<Py<PyAny>> = OnceLock::new();
static GUARD_HINT_SECRET: OnceLock<u64> = OnceLock::new();
static GUARD_ASYNCIO_FNS: OnceLock<Py<PyAny>> = OnceLock::new();
static GUARD_TOKEN_COUNTER: AtomicU64 = AtomicU64::new(1);
static GUARD_TOKEN_SEED: OnceLock<u64> = OnceLock::new();
static GUARD_THREAD_COUNTER: AtomicU64 = AtomicU64::new(1);
thread_local! {
    static GUARD_THREAD_KEY: u64 = GUARD_THREAD_COUNTER.fetch_add(1, Ordering::Relaxed);
}

fn guard_next_token() -> u64 {
    let seed = *GUARD_TOKEN_SEED.get_or_init(|| {
        let nanos = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_nanos() as u64)
            .unwrap_or(0x9E37_79B9_7F4A_7C15);
        nanos ^ ((std::process::id() as u64).rotate_left(17))
    });
    let n = GUARD_TOKEN_COUNTER.fetch_add(1, Ordering::Relaxed);
    seed.wrapping_add(n.wrapping_mul(0x9E37_79B9_7F4A_7C15)) | 1
}

fn guard_hint_secret() -> u64 {
    *GUARD_HINT_SECRET.get_or_init(|| {
        guard_next_token() ^ 0xA5A5_5A5A_C3C3_3C3C
    })
}

fn guard_states() -> &'static Mutex<HashMap<GuardKey, GuardState>> {
    GUARD_STATES.get_or_init(|| Mutex::new(HashMap::new()))
}

fn guard_host_suspensions() -> &'static Mutex<HashMap<u64, GuardHostSuspension>> {
    GUARD_HOST_SUSPENSIONS.get_or_init(|| Mutex::new(HashMap::new()))
}

fn guard_ctx_var(py: Python<'_>, name: &str) -> PyResult<Py<PyAny>> {
    let contextvars = py.import("contextvars")?;
    let kwargs = PyDict::new(py);
    kwargs.set_item("default", py.None())?;
    let var = contextvars
        .getattr("ContextVar")?
        .call((name,), Some(&kwargs))?;
    Ok(var.unbind())
}

fn guard_hint_var(py: Python<'_>) -> PyResult<Py<PyAny>> {
    if let Some(var) = GUARD_HINT_VAR.get() {
        return Ok(var.clone_ref(py));
    }
    let opaque = guard_hint_secret().wrapping_mul(0x9E37_79B9_7F4A_7C15);
    let name = format!("_encre_ctx_{opaque:016x}");
    let var = guard_ctx_var(py, &name)?;
    let _ = GUARD_HINT_VAR.set(var.clone_ref(py));
    Ok(var)
}

fn guard_ffi_caller_frame(py: Python<'_>) -> PyResult<Py<PyAny>> {
    unsafe {
        let ptr = pyo3::ffi::PyEval_GetFrame();
        if ptr.is_null() {
            return Err(PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(
                "guard: no active Python frame",
            ));
        }
        Ok(Py::from_borrowed_ptr(py, ptr as *mut pyo3::ffi::PyObject))
    }
}

fn guard_current_key(py: Python<'_>) -> PyResult<(GuardKey, Option<Py<PyAny>>)> {
    let fns = if let Some(cached) = GUARD_ASYNCIO_FNS.get() {
        cached.clone_ref(py)
    } else {
        let asyncio = py.import("_asyncio")?;
        let get_loop = asyncio.getattr("_get_running_loop")?.unbind();
        let current_task = asyncio.getattr("current_task")?.unbind();
        let owned = py_tuple(py, vec![get_loop.into_any(), current_task.into_any()])?;
        let _ = GUARD_ASYNCIO_FNS.set(owned.clone_ref(py));
        owned
    };
    let t = fns.bind(py).downcast::<PyTuple>()?;
    if let Ok(loop_obj) = t.get_item(0)?.call0() {
        if !loop_obj.is_none() {
            if let Ok(task) = t.get_item(1)?.call1((loop_obj,)) {
                if !task.is_none() {
                    let key = GuardKey {
                        kind: 1,
                        id: task.as_ptr() as usize as u64,
                    };
                    return Ok((key, Some(task.unbind())));
                }
            }
        }
    }
    let thread_id = GUARD_THREAD_KEY.with(|key| *key);
    Ok((
        GuardKey {
            kind: 0,
            id: thread_id,
        },
        None,
    ))
}

fn guard_violation_error(py: Python<'_>, message: &str) -> PyErr {
    let class = if let Some(runtime) = GUARD_RUNTIME.get() {
        runtime.violation_cls.clone_ref(py)
    } else {
        match py
            .import("encre.sandbox.guard")
            .and_then(|module| module.getattr("SandboxViolation"))
        {
            Ok(class) => class.unbind(),
            Err(err) => return err,
        }
    };
    let instance = match class.bind(py).call1((message,)) {
        Ok(instance) => instance,
        Err(err) => return err,
    };
    PyErr::from_value(instance)
}

fn guard_clone_entry(py: Python<'_>, entry: &GuardEntry) -> GuardEntry {
    GuardEntry {
        token: entry.token,
        manual: entry.manual,
        inherited: entry.inherited,
        push_frame: entry.push_frame.as_ref().map(|f| f.clone_ref(py)),
        owner_frame: entry.owner_frame.as_ref().map(|f| f.clone_ref(py)),
        policy: entry.policy.clone(),
        view: entry.view.as_ref().map(|v| v.clone_ref(py)),
        stack: entry.stack.as_ref().map(|s| s.clone_ref(py)),
    }
}

fn guard_clone_entries(py: Python<'_>, entries: &[GuardEntry]) -> Vec<GuardEntry> {
    entries.iter().map(|e| guard_clone_entry(py, e)).collect()
}

fn py_tuple(py: Python<'_>, items: Vec<Py<PyAny>>) -> PyResult<Py<PyAny>> {
    Ok(PyTuple::new(py, items)?.unbind().into_any())
}

fn fields_to_py(py: Python<'_>, policy: &GuardPolicyData) -> PyResult<Py<PyAny>> {
    py_tuple(
        py,
        vec![
            policy.writable_roots.clone().into_py_any(py)?,
            policy.network_patterns.clone().into_py_any(py)?,
            policy.network_default.clone().into_py_any(py)?,
            policy.listen_hosts.clone().into_py_any(py)?,
            policy.allowed_commands.clone().into_py_any(py)?,
            policy.plugin_root.clone().into_py_any(py)?,
        ],
    )
}

fn fields_to_dict(py: Python<'_>, policy: &GuardPolicyData) -> PyResult<Py<PyAny>> {
    let out = PyDict::new(py);
    out.set_item("writable_roots", policy.writable_roots.clone())?;
    out.set_item("network_patterns", policy.network_patterns.clone())?;
    out.set_item("network_default", policy.network_default.clone())?;
    out.set_item("listen_hosts", policy.listen_hosts.clone())?;
    out.set_item("allowed_commands", policy.allowed_commands.clone())?;
    out.set_item("plugin_root", policy.plugin_root.clone())?;
    Ok(out.into_any().unbind())
}

fn guard_policy_view(py: Python<'_>, policy: &GuardPolicyData) -> PyResult<Py<PyAny>> {
    let guard_mod = py.import("encre.sandbox.guard")?;
    let fields = fields_to_dict(py, policy)?;
    Ok(guard_mod
        .getattr("_policy_from_fields")?
        .call1((fields,))?
        .unbind())
}

/// Opaque policy hint carried in a process-private context variable.
#[pyclass(module = "encre._native", name = "_GuardHint", frozen)]
struct GuardHintToken {
    policies: Vec<GuardPolicyData>,
}

fn guard_set_hint(py: Python<'_>, entries: &[GuardEntry]) -> PyResult<()> {
    let var = guard_hint_var(py)?;
    if entries.is_empty() {
        var.bind(py).call_method1("set", (py.None(),))?;
        return Ok(());
    }
    let token = GuardHintToken {
        policies: entries.iter().map(|entry| entry.policy.clone()).collect(),
    };
    let value = Py::new(py, token)?.into_any();
    var.bind(py).call_method1("set", (value,))?;
    Ok(())
}

fn guard_read_hint(py: Python<'_>) -> PyResult<Vec<GuardEntry>> {
    let var = guard_hint_var(py)?;
    let value = var.bind(py).call_method0("get")?.unbind();
    if value.is_none(py) {
        return Ok(Vec::new());
    }
    let policies = match value.bind(py).downcast::<GuardHintToken>() {
        Ok(token) => token.borrow().policies.clone(),
        Err(_) => return Ok(Vec::new()),
    };
    let mut out: Vec<GuardEntry> = Vec::with_capacity(policies.len());
    for policy in policies {
        let view = guard_policy_view(py, &policy)?;
        out.push(GuardEntry {
            token: 0,
            manual: false,
            inherited: true,
            push_frame: None,
            owner_frame: None,
            policy,
            view: Some(view),
            stack: None,
        });
    }
    Ok(out)
}

fn guard_state_read(py: Python<'_>) -> PyResult<(GuardKey, Vec<GuardEntry>, usize)> {
    let (key, current_task) = guard_current_key(py)?;
    {
        let states = guard_states()
            .lock()
            .map_err(|_| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>("guard state lock poisoned"))?;
        if let Some(state) = states.get(&key) {
            return Ok((key, guard_clone_entries(py, &state.entries), state.base_len));
        }
    }
    let inherited = guard_read_hint(py)?;
    if inherited.is_empty() && key.kind == 1 {
        if let (Some(task), Some(runtime)) = (current_task.as_ref(), GUARD_RUNTIME.get()) {
            if let Some(managed) = &runtime.task_class {
                let is_managed =
                    task.bind(py).get_type().as_ptr() == managed.bind(py).as_ptr();
                if !is_managed {
                    let mut allowed_preexisting = false;
                    if let Ok(mut refs) = runtime.preexisting_tasks.lock() {
                        refs.retain(|weak| match weak.bind(py).call0() {
                            Ok(obj) if !obj.is_none() => {
                                if obj.as_ptr() == task.bind(py).as_ptr() {
                                    allowed_preexisting = true;
                                }
                                true
                            }
                            _ => false,
                        });
                    }
                    if !allowed_preexisting {
                        return Err(guard_violation_error(
                            py,
                            "sandbox guard: unmanaged asyncio task",
                        ));
                    }
                }
            }
        }
    }
    let base_len = inherited.len();
    Ok((key, inherited, base_len))
}

fn guard_state_write(
    py: Python<'_>,
    key: GuardKey,
    base_len: usize,
    entries: &[GuardEntry],
) -> PyResult<()> {
    guard_set_hint(py, entries)?;
    let mut states = guard_states()
        .lock()
        .map_err(|_| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>("guard state lock poisoned"))?;
    if entries.len() > base_len {
        states.insert(
            key,
            GuardState {
                entries: guard_clone_entries(py, entries),
                base_len,
            },
        );
    } else {
        states.remove(&key);
    }
    Ok(())
}

fn frame_matches(py: Python<'_>, caller: &Py<PyAny>, frame: &Option<Py<PyAny>>) -> bool {
    frame
        .as_ref()
        .map(|stored| stored.bind(py).as_ptr() == caller.bind(py).as_ptr())
        .unwrap_or(false)
}

fn glob_match(pattern: &str, text: &str) -> bool {
    let p: Vec<char> = pattern.chars().collect();
    let t: Vec<char> = text.chars().collect();
    let (mut i, mut j) = (0usize, 0usize);
    let mut star: Option<usize> = None;
    let mut mark = 0usize;
    while j < t.len() {
        if i < p.len() && (p[i] == '?' || p[i] == t[j]) {
            i += 1;
            j += 1;
        } else if i < p.len() && p[i] == '*' {
            star = Some(i);
            mark = j;
            i += 1;
        } else if let Some(s) = star {
            i = s + 1;
            mark += 1;
            j = mark;
        } else {
            return false;
        }
    }
    while i < p.len() && p[i] == '*' {
        i += 1;
    }
    i == p.len()
}

fn norm_guard_path(py: Python<'_>, path: &str) -> PyResult<String> {
    let os = py.import("os")?;
    let path_mod = os.getattr("path")?;
    let abs = path_mod.getattr("abspath")?.call1((path,))?;
    let norm = path_mod.getattr("normcase")?.call1((abs,))?;
    let mut text: String = norm.extract()?;
    text = text.replace('\\', "/");
    while text.len() > 1 && text.ends_with('/') {
        if text.len() == 3 && text.as_bytes()[1] == b':' {
            break;
        }
        text.pop();
    }
    Ok(text)
}

fn path_within(child: &str, parent: &str) -> bool {
    let p = parent.trim_end_matches('/');
    if p.is_empty() {
        return child.starts_with('/');
    }
    child == p || child.starts_with(&format!("{p}/"))
}

fn narrow_guard_policy(
    py: Python<'_>,
    outer: Option<&GuardPolicyData>,
    mut req: GuardPolicyData,
) -> PyResult<GuardPolicyData> {
    req.network_default = if req.network_default == "allow" {
        "allow".to_string()
    } else {
        "deny".to_string()
    };
    let Some(outer) = outer else {
        if req.writable_roots.is_empty() && !req.plugin_root.is_empty() {
            req.writable_roots.push(req.plugin_root.clone());
        }
        return Ok(req);
    };

    let roots = if req.writable_roots.is_empty() {
        outer.writable_roots.clone()
    } else {
        let mut outer_norm = Vec::with_capacity(outer.writable_roots.len());
        for root in &outer.writable_roots {
            outer_norm.push(norm_guard_path(py, root)?);
        }
        let mut narrowed: Vec<String> = Vec::new();
        for root in &req.writable_roots {
            let rn = norm_guard_path(py, root)?;
            for (idx, on) in outer_norm.iter().enumerate() {
                let chosen = if path_within(&rn, on) {
                    Some(root.clone())
                } else if path_within(on, &rn) {
                    Some(outer.writable_roots[idx].clone())
                } else {
                    None
                };
                if let Some(item) = chosen {
                    if !narrowed.contains(&item) {
                        narrowed.push(item);
                    }
                }
            }
        }
        narrowed
    };

    let plugin_root = if req.plugin_root.is_empty() {
        outer.plugin_root.clone()
    } else if outer.plugin_root.is_empty() {
        req.plugin_root.clone()
    } else {
        let inner_norm = norm_guard_path(py, &req.plugin_root)?;
        let outer_norm = norm_guard_path(py, &outer.plugin_root)?;
        if path_within(&inner_norm, &outer_norm) {
            req.plugin_root.clone()
        } else {
            outer.plugin_root.clone()
        }
    };

    let outer_wildcard = outer.allowed_commands.iter().any(|c| c == "*");
    let req_wildcard = req.allowed_commands.iter().any(|c| c == "*");
    let mut commands: Vec<String> = Vec::new();
    if outer_wildcard && req_wildcard {
        commands.push("*".to_string());
    } else if outer_wildcard {
        commands = req.allowed_commands.clone();
    } else if req_wildcard {
        commands = outer.allowed_commands.clone();
    } else if !outer.allowed_commands.is_empty() {
        let outer_lower: Vec<String> = outer
            .allowed_commands
            .iter()
            .map(|c| c.to_lowercase())
            .collect();
        for cmd in &req.allowed_commands {
            let lower = cmd.to_lowercase();
            if outer_lower.iter().any(|prefix| lower.starts_with(prefix)) && !commands.contains(cmd) {
                commands.push(cmd.clone());
            }
        }
    }

    let mut patterns: Vec<(String, String)> = Vec::new();
    for (pattern, verdict) in &req.network_patterns {
        if verdict == "allow" {
            let lower_pat = pattern.to_lowercase();
            let blocked = outer
                .network_patterns
                .iter()
                .any(|(op, ov)| ov == "deny" && glob_match(&op.to_lowercase(), &lower_pat));
            let allowed = !blocked
                && (outer.network_default == "allow"
                    || outer.network_patterns.iter().any(|(op, ov)| {
                        ov == "allow" && glob_match(&op.to_lowercase(), &lower_pat)
                    }));
            if !allowed {
                continue;
            }
        }
        if !patterns.iter().any(|(p, v)| p == pattern && v == verdict) {
            patterns.push((pattern.clone(), verdict.clone()));
        }
    }

    let listen_hosts: Vec<String> = req
        .listen_hosts
        .iter()
        .filter(|host| {
            outer
                .listen_hosts
                .iter()
                .any(|allowed| allowed.eq_ignore_ascii_case(host))
        })
        .cloned()
        .collect();

    Ok(GuardPolicyData {
        writable_roots: roots,
        network_patterns: patterns,
        network_default: if outer.network_default == "allow" && req.network_default == "allow" {
            "allow".to_string()
        } else {
            "deny".to_string()
        },
        listen_hosts,
        allowed_commands: commands,
        plugin_root,
    })
}

/// Push a new guard scope, intersecting it with the active outer scope.
///
/// The calling Python frame owns the scope.  Manual scopes (``manual=True``)
/// are additionally owned by the caller's caller frame, which is the only
/// frame allowed to pop them via ``sandbox_guard_deactivate``.
#[pyfunction]
#[pyo3(signature = (writable_roots, network_patterns, network_default, listen_hosts, allowed_commands, plugin_root, manual=false))]
fn sandbox_guard_push(
    py: Python<'_>,
    writable_roots: Vec<String>,
    network_patterns: Vec<(String, String)>,
    network_default: String,
    listen_hosts: Vec<String>,
    allowed_commands: Vec<String>,
    plugin_root: String,
    manual: bool,
) -> PyResult<Py<PyAny>> {
    let caller = guard_ffi_caller_frame(py)?;
    let (key, mut entries, base_len) = guard_state_read(py)?;
    let req = GuardPolicyData {
        writable_roots,
        network_patterns,
        network_default,
        listen_hosts,
        allowed_commands,
        plugin_root,
    };
    let effective = narrow_guard_policy(py, entries.last().map(|e| &e.policy), req)?;
    let token = guard_next_token();
    let (push_frame, owner_frame) = if manual {
        let parent = caller.bind(py).getattr("f_back")?;
        if parent.is_none() {
            return Err(PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(
                "guard manual activate requires a caller frame",
            ));
        }
        (
            Some(caller.clone_ref(py)),
            Some(parent.unbind()),
        )
    } else {
        (
            Some(caller.clone_ref(py)),
            Some(caller.clone_ref(py)),
        )
    };
    entries.push(GuardEntry {
        token,
        manual,
        inherited: false,
        push_frame,
        owner_frame,
        policy: effective.clone(),
        view: None,
        stack: None,
    });
    guard_state_write(py, key, base_len, &entries)?;
    let out = fields_to_dict(py, &effective)?;
    out.bind(py).downcast::<PyDict>()?.set_item("token", token)?;
    Ok(out)
}

/// Bind the immutable Python ``GuardPolicy`` view (and optional local scope
/// stack) to the top scope owned by the current calling frame.
#[pyfunction]
#[pyo3(signature = (token, view, stack=None))]
fn sandbox_guard_bind_view(
    py: Python<'_>,
    token: u64,
    view: Py<PyAny>,
    stack: Option<Py<PyAny>>,
) -> PyResult<bool> {
    let caller = guard_ffi_caller_frame(py)?;
    let (key, mut entries, base_len) = guard_state_read(py)?;
    let Some(top) = entries.last_mut() else {
        return Ok(false);
    };
    if top.inherited || top.token != token || !frame_matches(py, &caller, &top.push_frame) {
        return Ok(false);
    }
    top.view = Some(view.clone_ref(py));
    top.stack = stack;
    guard_state_write(py, key, base_len, &entries)?;
    Ok(true)
}

/// Return the current immutable policy view (``None`` outside any scope).
#[pyfunction]
fn sandbox_guard_current_view(py: Python<'_>) -> PyResult<Py<PyAny>> {
    let (_, entries, _) = guard_state_read(py)?;
    Ok(entries
        .last()
        .and_then(|entry| entry.view.as_ref().map(|v| v.clone_ref(py)))
        .unwrap_or_else(|| py.None().into_any()))
}

/// Return the authoritative current policy fields as an immutable tuple.
#[pyfunction]
fn sandbox_guard_current_fields(py: Python<'_>) -> PyResult<Py<PyAny>> {
    let (_, entries, _) = guard_state_read(py)?;
    match entries.last() {
        Some(entry) => fields_to_py(py, &entry.policy),
        None => Ok(py.None().into_any()),
    }
}

/// Pop the scope identified by *token* from its owning frame only.
#[pyfunction]
fn sandbox_guard_pop(py: Python<'_>, token: u64) -> PyResult<Py<PyAny>> {
    let caller = guard_ffi_caller_frame(py)?;
    let (key, mut entries, base_len) = guard_state_read(py)?;
    let Some(top) = entries.last() else {
        return Err(PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(
            "guard scope pop refused: no active scope",
        ));
    };
    if top.inherited || top.token != token || !frame_matches(py, &caller, &top.push_frame) {
        return Err(PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(
            "guard scope pop refused: not owned by caller",
        ));
    }
    let entry = entries.pop().expect("checked top");
    guard_state_write(py, key, base_len, &entries)?;
    Ok(entry.stack.unwrap_or_else(|| py.None().into_any()))
}

/// Deactivate the innermost manual ``activate()`` scope, but only when called
/// from the exact frame that called ``activate()``.
#[pyfunction]
fn sandbox_guard_deactivate(py: Python<'_>) -> PyResult<()> {
    let caller = guard_ffi_caller_frame(py)?;
    let (key, mut entries, base_len) = guard_state_read(py)?;
    let can_pop = entries
        .last()
        .map(|top| {
            top.manual
                && !top.inherited
                && frame_matches(py, &caller, &top.owner_frame)
        })
        .unwrap_or(false);
    if !can_pop {
        return Ok(());
    }
    let entry = entries.pop().expect("checked top");
    guard_state_write(py, key, base_len, &entries)?;
    if let Some(stack) = entry.stack {
        stack.bind(py).call_method0("close")?;
    }
    Ok(())
}

/// Clear the hidden context hint only when no scope is active in this context.
#[pyfunction]
fn sandbox_guard_reset_vacant(py: Python<'_>) -> PyResult<bool> {
    let (key, entries, _) = guard_state_read(py)?;
    if !entries.is_empty() {
        return Ok(false);
    }
    let var = guard_hint_var(py)?;
    var.bind(py).call_method1("set", (py.None(),))?;
    guard_states()
        .lock()
        .map_err(|_| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>("guard state lock poisoned"))?
        .remove(&key);
    Ok(true)
}

/// Active guard scope depth in the current context (diagnostics/tests).
#[pyfunction]
fn sandbox_guard_depth(py: Python<'_>) -> PyResult<usize> {
    Ok(guard_state_read(py)?.1.len())
}

fn guard_host_scope_caller_allowed(py: Python<'_>) -> PyResult<()> {
    let mut current = guard_ffi_caller_frame(py)?;
    loop {
        let module = {
            let bound = current.bind(py);
            let globals = bound.getattr("f_globals")?;
            globals
                .get_item("__name__")
                .ok()
                .and_then(|value| value.extract::<String>().ok())
                .unwrap_or_default()
        };
        if module == "contextlib" || module == "encre.sandbox.guard" {
            let back = current.bind(py).getattr("f_back")?.unbind();
            if back.is_none(py) {
                break;
            }
            current = back;
            continue;
        }
        if module.starts_with("encre.")
            && !module.starts_with("encre.pluginapi")
            && !module.starts_with("encre.plugins")
        {
            return Ok(());
        }
        break;
    }
    Err(PyErr::new::<pyo3::exceptions::PyPermissionError, _>(
        "guard host scope refused: caller is not a trusted host module",
    ))
}

/// Suspend the current context's native guard scopes for host-owned work.
///
/// Only trusted host modules may call this (via ``guard.host_scope``).  The
/// active state and propagation hint are cleared so child tasks created while
/// suspended inherit no plugin policy; :func:`sandbox_guard_resume_host`
/// restores the saved entries and hint.
#[pyfunction]
fn sandbox_guard_suspend_host(py: Python<'_>) -> PyResult<u64> {
    guard_host_scope_caller_allowed(py)?;
    let (key, entries, base_len) = guard_state_read(py)?;
    if entries.is_empty() {
        return Ok(0);
    }
    let token = guard_next_token();
    guard_host_suspensions()
        .lock()
        .map_err(|_| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>("guard host suspension lock poisoned"))?
        .insert(
            token,
            GuardHostSuspension {
                key,
                entries,
                base_len,
            },
        );
    if let Err(err) = guard_state_write(py, key, 0, &[]) {
        if let Ok(mut map) = guard_host_suspensions().lock() {
            map.remove(&token);
        }
        return Err(err);
    }
    Ok(token)
}

/// Restore the native guard scopes saved by :func:`sandbox_guard_suspend_host`.
#[pyfunction]
fn sandbox_guard_resume_host(py: Python<'_>, token: u64) -> PyResult<()> {
    if token == 0 {
        return Ok(());
    }
    guard_host_scope_caller_allowed(py)?;
    let suspension = guard_host_suspensions()
        .lock()
        .map_err(|_| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>("guard host suspension lock poisoned"))?
        .remove(&token);
    let Some(suspension) = suspension else {
        return Err(PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(
            "guard host resume refused: unknown or already-resumed token",
        ));
    };
    let (key, _, _) = guard_state_read(py)?;
    if key != suspension.key {
        return Err(PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(
            "guard host resume refused: execution context changed",
        ));
    }
    guard_state_write(py, key, suspension.base_len, &suspension.entries)
}

fn guard_domain_matches(pattern: &str, host: &str) -> bool {
    if pattern == "*" {
        return true;
    }
    if let Some(domain) = pattern.strip_prefix("*.") {
        return host == domain || host.ends_with(&format!(".{domain}"));
    }
    host == pattern
}

/// Decide egress for raw socket destinations from authoritative native policy.
#[pyfunction]
fn sandbox_guard_check_net(py: Python<'_>, host: String, port: i64) -> PyResult<bool> {
    let (_, entries, _) = guard_state_read(py)?;
    let Some(top) = entries.last() else {
        return Ok(false);
    };
    if port != 0 && !(0 < port && port < 65536) {
        return Ok(false);
    }
    if !host.is_empty() {
        let looks_ip = host.parse::<std::net::IpAddr>().is_ok();
        if looks_ip {
            if ssrf::is_blocked_ip(&host, &[], &[]) {
                return Ok(false);
            }
        } else {
            let verdict = ssrf::check_hostname(&host, &[], &[], &[], &[]);
            if !verdict.allowed {
                return Ok(false);
            }
        }
    } else {
        return Ok(false);
    }
    let lower = host.to_lowercase();
    let hostname = lower.trim_end_matches('.');
    let mut matched_allow = false;
    for (pattern, verdict) in &top.policy.network_patterns {
        let pat = pattern.to_lowercase();
        if guard_domain_matches(&pat, hostname) {
            if verdict == "deny" {
                return Ok(false);
            }
            if verdict == "allow" {
                matched_allow = true;
            }
        }
    }
    if matched_allow {
        return Ok(true);
    }
    Ok(top.policy.network_default == "allow")
}

/// Decide whether an inbound listener may bind *host* under native policy.
#[pyfunction]
fn sandbox_guard_check_listen(py: Python<'_>, host: String) -> PyResult<bool> {
    let (_, entries, _) = guard_state_read(py)?;
    let Some(top) = entries.last() else {
        return Ok(false);
    };
    Ok(top
        .policy
        .listen_hosts
        .iter()
        .any(|allowed| allowed.eq_ignore_ascii_case(&host)))
}

/// Native context manager returned by :func:`encre.sandbox.guard.use_policy`.
///
/// ``__enter__`` / ``__exit__`` run as C methods bound to the hosting Python
/// frame: another frame cannot pop or close the scope.
#[pyclass(name = "GuardScope")]
struct PyGuardScope {
    config: Mutex<Option<GuardPolicyData>>,
    state: Mutex<Option<GuardScopeState>>,
}

#[pymethods]
impl PyGuardScope {
    #[new]
    #[pyo3(signature = (writable_roots, network_patterns, network_default, listen_hosts, allowed_commands, plugin_root))]
    fn new(
        writable_roots: Vec<String>,
        network_patterns: Vec<(String, String)>,
        network_default: String,
        listen_hosts: Vec<String>,
        allowed_commands: Vec<String>,
        plugin_root: String,
    ) -> Self {
        PyGuardScope {
            config: Mutex::new(Some(GuardPolicyData {
                writable_roots,
                network_patterns,
                network_default,
                listen_hosts,
                allowed_commands,
                plugin_root,
            })),
            state: Mutex::new(None),
        }
    }

    fn __enter__(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        let config = self
            .config
            .lock()
            .map_err(|_| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>("guard scope lock poisoned"))?
            .take()
            .ok_or_else(|| {
                PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(
                    "guard scope is single-use and was already entered",
                )
            })?;
        let caller = guard_ffi_caller_frame(py)?;
        let (key, mut entries, base_len) = guard_state_read(py)?;
        let effective = narrow_guard_policy(py, entries.last().map(|e| &e.policy), config)?;
        let view = guard_policy_view(py, &effective)?;
        let token = guard_next_token();
        entries.push(GuardEntry {
            token,
            manual: false,
            inherited: false,
            push_frame: Some(caller.clone_ref(py)),
            owner_frame: Some(caller.clone_ref(py)),
            policy: effective.clone(),
            view: Some(view.clone_ref(py)),
            stack: None,
        });
        guard_state_write(py, key, base_len, &entries)?;
        let guard_mod = py.import("encre.sandbox.guard")?;
        let stack_result = guard_mod
            .getattr("_enter_local_scope")?
            .call1((view.clone_ref(py),));
        let stack = match stack_result {
            Ok(value) if !value.is_none() => value.unbind(),
            Ok(_) => {
                entries.pop();
                let _ = guard_state_write(py, key, base_len, &entries);
                return Err(PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(
                    "guard local scope helper returned no stack",
                ));
            }
            Err(error) => {
                entries.pop();
                let _ = guard_state_write(py, key, base_len, &entries);
                return Err(error);
            }
        };
        if let Some(top) = entries.last_mut() {
            top.stack = Some(stack.clone_ref(py));
        }
        if let Err(error) = guard_state_write(py, key, base_len, &entries) {
            entries.pop();
            let _ = guard_state_write(py, key, base_len, &entries);
            let _ = stack.bind(py).call_method0("close");
            return Err(error);
        }
        *self
            .state
            .lock()
            .map_err(|_| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>("guard scope lock poisoned"))? =
            Some(GuardScopeState {
                token,
                stack: stack.clone_ref(py),
            });
        Ok(view)
    }

    #[pyo3(signature = (_exc_type=None, _exc_value=None, _traceback=None))]
    fn __exit__(
        &self,
        py: Python<'_>,
        _exc_type: Option<Py<PyAny>>,
        _exc_value: Option<Py<PyAny>>,
        _traceback: Option<Py<PyAny>>,
    ) -> PyResult<bool> {
        let Some(scope_state) = self
            .state
            .lock()
            .map_err(|_| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>("guard scope lock poisoned"))?
            .take()
        else {
            return Ok(false);
        };
        let caller = guard_ffi_caller_frame(py)?;
        let (key, entries, base_len) = guard_state_read(py)?;
        let Some(pos) = entries
            .iter()
            .position(|entry| !entry.inherited && entry.token == scope_state.token)
        else {
            let _ = scope_state.stack.bind(py).call_method0("close");
            return Ok(false);
        };
        if !frame_matches(py, &caller, &entries[pos].push_frame) {
            *self
                .state
                .lock()
                .map_err(|_| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>("guard scope lock poisoned"))? =
                Some(scope_state);
            return Err(PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(
                "guard scope exit refused: not owned by calling frame",
            ));
        }
        let mut stacks: Vec<Py<PyAny>> = Vec::new();
        for entry in entries[pos..].iter() {
            if let Some(stack) = &entry.stack {
                stacks.push(stack.clone_ref(py));
            }
        }
        let own_ptr = scope_state.stack.bind(py).as_ptr();
        if !stacks.iter().any(|stack| stack.bind(py).as_ptr() == own_ptr) {
            stacks.push(scope_state.stack.clone_ref(py));
        }
        let remaining = guard_clone_entries(py, &entries[..pos]);
        let new_base = base_len.min(remaining.len());
        if let Err(error) = guard_state_write(py, key, new_base, &remaining) {
            for stack in stacks.into_iter().rev() {
                let _ = stack.bind(py).call_method0("close");
            }
            return Err(error);
        }
        let mut first_error: Option<PyErr> = None;
        for stack in stacks.into_iter().rev() {
            if let Err(error) = stack.bind(py).call_method0("close") {
                if first_error.is_none() {
                    first_error = Some(error);
                }
            }
        }
        if let Some(error) = first_error {
            return Err(error);
        }
        Ok(false)
    }
}


#[derive(Clone, Copy)]
struct GuardTrustArm {
    record: usize,
    snapshot_modules: usize,
    snapshot_frozen: usize,
    register_verified: usize,
    proxy_exec: usize,
}

struct TrustedGuardModule {
    module: Py<PyAny>,
    origin: String,
    ids: HashSet<u64>,
    _codes: Vec<Py<PyAny>>,
}

static GUARD_TRUSTED_MODULES: OnceLock<Mutex<HashMap<String, TrustedGuardModule>>> = OnceLock::new();
static GUARD_TRUST_ARM: OnceLock<GuardTrustArm> = OnceLock::new();

fn guard_trust_map() -> &'static Mutex<HashMap<String, TrustedGuardModule>> {
    GUARD_TRUSTED_MODULES.get_or_init(|| Mutex::new(HashMap::new()))
}

fn guard_frame_code_ptr(frame: &Bound<'_, PyAny>) -> PyResult<Option<usize>> {
    let code = frame.getattr("f_code")?;
    if code.is_none() {
        Ok(None)
    } else {
        Ok(Some(code.as_ptr() as usize))
    }
}

fn guard_frame_back<'py>(
    frame: &Bound<'py, PyAny>,
) -> PyResult<Option<Bound<'py, PyAny>>> {
    let back = frame.getattr("f_back")?;
    if back.is_none() {
        Ok(None)
    } else {
        Ok(Some(back))
    }
}

fn guard_object_code_ptr(obj: &Bound<'_, PyAny>) -> PyResult<usize> {
    Ok(obj.getattr("__code__")?.as_ptr() as usize)
}

fn guard_trust_loader_frame_verified(
    py: Python<'_>,
    frame: &Bound<'_, PyAny>,
) -> PyResult<bool> {
    let globals = frame.getattr("f_globals")?;
    let name: String = match globals.get_item("__name__") {
        Ok(value) => value.extract().unwrap_or_default(),
        Err(_) => String::new(),
    };
    if name != "encre.plugins._ea_loader" {
        return Ok(false);
    }
    let sys = py.import("sys")?;
    let modules = sys.getattr("modules")?;
    let module_obj = modules.get_item("encre.plugins._ea_loader")?;
    if module_obj.is_none() {
        return Ok(false);
    }
    let mod_dict = module_obj.getattr("__dict__")?;
    if mod_dict.as_ptr() != globals.as_ptr() {
        return Ok(false);
    }
    let Some(code_ptr) = guard_frame_code_ptr(frame)? else {
        return Ok(false);
    };
    let map = guard_trust_map()
        .lock()
        .map_err(|_| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>("guard trust lock poisoned"))?;
    Ok(map
        .get("encre.plugins._ea_loader")
        .map(|entry| entry.ids.contains(&(code_ptr as u64)))
        .unwrap_or(false))
}

/// One-time snapshot of the trusted-module registry and guard code identities.
#[pyfunction]
fn sandbox_guard_trust_arm(
    py: Python<'_>,
    guard_module: Py<PyAny>,
    entries: Vec<(String, Py<PyAny>, String, Vec<Py<PyAny>>)>,
) -> PyResult<()> {
    if GUARD_TRUST_ARM.get().is_some() {
        return Ok(());
    }
    let gm = guard_module.bind(py);
    let record = guard_object_code_ptr(&gm.getattr("_record_trusted_module")?)?;
    let snapshot_modules = guard_object_code_ptr(&gm.getattr("_snapshot_trusted_modules")?)?;
    let snapshot_frozen = guard_object_code_ptr(&gm.getattr("_snapshot_frozen_modules")?)?;
    let register_verified = guard_object_code_ptr(&gm.getattr("_register_verified_module")?)?;
    let proxy_exec = guard_object_code_ptr(
        &gm.getattr("_TrustedLoaderProxy")?.getattr("exec_module")?,
    )?;
    let arm = GuardTrustArm {
        record,
        snapshot_modules,
        snapshot_frozen,
        register_verified,
        proxy_exec,
    };
    {
        let mut map = guard_trust_map()
            .lock()
            .map_err(|_| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>("guard trust lock poisoned"))?;
        for (name, module, origin, codes) in entries {
            let mut ids: HashSet<u64> = HashSet::new();
            for code in &codes {
                ids.insert(code.bind(py).as_ptr() as u64);
            }
            match map.get(&name) {
                Some(existing) if existing.module.as_ptr() != module.as_ptr() => continue,
                _ => {}
            }
            map.insert(
                name,
                TrustedGuardModule {
                    module,
                    origin,
                    ids,
                    _codes: codes,
                },
            );
        }
    }
    let _ = GUARD_TRUST_ARM.set(arm);
    Ok(())
}

/// Register a genuine module loaded by trusted import machinery.
#[pyfunction]
fn sandbox_guard_trust_record(
    py: Python<'_>,
    name: String,
    module: Py<PyAny>,
    origin: String,
    codes: Vec<Py<PyAny>>,
) -> PyResult<bool> {
    let Some(arm) = GUARD_TRUST_ARM.get() else {
        return Ok(true);
    };
    let caller = guard_ffi_caller_frame(py)?;
    if guard_frame_code_ptr(caller.bind(py))? != Some(arm.record) {
        return Ok(false);
    }
    let Some(caller_frame) = guard_frame_back(caller.bind(py))? else {
        return Ok(false);
    };
    let Some(caller_code) = guard_frame_code_ptr(&caller_frame)? else {
        return Ok(false);
    };
    let allowed = if caller_code == arm.snapshot_modules
        || caller_code == arm.snapshot_frozen
        || caller_code == arm.proxy_exec
    {
        true
    } else if caller_code == arm.register_verified {
        match guard_frame_back(&caller_frame)? {
            Some(external) => guard_trust_loader_frame_verified(py, &external)?,
            None => false,
        }
    } else {
        false
    };
    if !allowed {
        return Ok(false);
    }
    let mut ids: HashSet<u64> = HashSet::new();
    for code in &codes {
        ids.insert(code.bind(py).as_ptr() as u64);
    }
    let mut map = guard_trust_map()
        .lock()
        .map_err(|_| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>("guard trust lock poisoned"))?;
    if let Some(existing) = map.get(&name) {
        if existing.module.as_ptr() != module.as_ptr() {
            return Ok(false);
        }
    }
    map.insert(
        name,
        TrustedGuardModule {
            module,
            origin,
            ids,
            _codes: codes,
        },
    );
    Ok(true)
}

/// Return the frozen set of trusted code-object ids for *(name, module, origin)*.
#[pyfunction]
fn sandbox_guard_trust_lookup(
    py: Python<'_>,
    name: String,
    module: Py<PyAny>,
    origin: String,
) -> PyResult<Py<PyAny>> {
    let map = guard_trust_map()
        .lock()
        .map_err(|_| PyErr::new::<pyo3::exceptions::PyRuntimeError, _>("guard trust lock poisoned"))?;
    let Some(entry) = map.get(&name) else {
        return Ok(py.None().into_any());
    };
    if entry.module.as_ptr() != module.as_ptr() || entry.origin != origin {
        return Ok(py.None().into_any());
    }
    let set = PyFrozenSet::new(py, entry.ids.iter().copied())?;
    Ok(set.into_any().unbind())
}

// ---------------------------------------------------------------------------
// Native guard propagation runtime
//
// Original threading / executor / asyncio entry points live in Rust so they
// never appear as restorable module globals in Python.  Every guarded callable
// re-installs the captured policy fields at the boundary and Python's audit
// hook supplies the managed-thread binder.
// ---------------------------------------------------------------------------

struct GuardRuntime {
    thread_start: Py<PyAny>,
    pool_submit: Py<PyAny>,
    create_task: Option<Py<PyAny>>,
    sync_runner: Py<PyAny>,
    async_runner: Py<PyAny>,
    task_class: Option<Py<PyAny>>,
    violation_cls: Py<PyAny>,
    preexisting_tasks: Mutex<Vec<Py<PyAny>>>,
}

static GUARD_RUNTIME: OnceLock<GuardRuntime> = OnceLock::new();

fn guard_runtime() -> PyResult<&'static GuardRuntime> {
    GUARD_RUNTIME.get().ok_or_else(|| {
        PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(
            "sandbox guard runtime is not armed",
        )
    })
}

fn guard_call_with_self(
    py: Python<'_>,
    func: &Py<PyAny>,
    self_obj: &Py<PyAny>,
    args: &Bound<'_, PyTuple>,
    kwargs: Option<&Bound<'_, PyDict>>,
) -> PyResult<Py<PyAny>> {
    let mut items: Vec<Py<PyAny>> = Vec::with_capacity(args.len() + 1);
    items.push(self_obj.clone_ref(py));
    for item in args.iter() {
        items.push(item.unbind());
    }
    let full = PyTuple::new(py, items)?;
    let result = func.bind(py).call(&full, kwargs)?;
    Ok(result.unbind())
}

/// Callable wrapper that re-establishes a native guard scope before invoking
/// the wrapped target.  Used across worker threads and asyncio tasks.
#[pyclass(module = "encre._native")]
struct GuardedPolicyCallable {
    func: Py<PyAny>,
    policy: GuardPolicyData,
}

#[pymethods]
impl GuardedPolicyCallable {
    #[pyo3(signature = (*args, **kwargs))]
    fn __call__(
        &self,
        py: Python<'_>,
        args: &Bound<'_, PyTuple>,
        kwargs: Option<&Bound<'_, PyDict>>,
    ) -> PyResult<Py<PyAny>> {
        let runtime = guard_runtime()?;
        let fields = fields_to_py(py, &self.policy)?;
        let args_obj = args.clone().into_any().unbind();
        let kwargs_obj: Py<PyAny> = match kwargs {
            Some(dict) => dict.clone().into_any().unbind(),
            None => PyDict::new(py).into_any().unbind(),
        };
        let result = runtime.sync_runner.bind(py).call1((
            fields,
            self.func.clone_ref(py),
            args_obj,
            kwargs_obj,
        ))?;
        Ok(result.unbind())
    }
}

fn guard_bind_thread_inner(py: Python<'_>, thread: &Py<PyAny>) -> PyResult<bool> {
    let (_, entries, _) = guard_state_read(py)?;
    let Some(entry) = entries.last() else {
        return Ok(true);
    };
    let policy = entry.policy.clone();
    let t = thread.bind(py);
    let already = t
        .getattr("_encre_sandbox_policy_bound")
        .ok()
        .map(|v| v.is_truthy().unwrap_or(false))
        .unwrap_or(false);
    if already {
        return Ok(true);
    }
    let run = t.getattr("run")?;
    let callable = Py::new(
        py,
        GuardedPolicyCallable {
            func: run.unbind(),
            policy,
        },
    )?
    .into_any();
    t.setattr("run", callable)?;
    t.setattr("_encre_sandbox_policy_bound", true)?;
    Ok(true)
}

/// Arm the process-wide propagation runtime exactly once.
#[pyfunction]
#[pyo3(signature = (thread_start, pool_submit, create_task, sync_runner, async_runner, task_class, violation_class, preexisting_tasks))]
fn sandbox_guard_arm_runtime(
    thread_start: Py<PyAny>,
    pool_submit: Py<PyAny>,
    create_task: Option<Py<PyAny>>,
    sync_runner: Py<PyAny>,
    async_runner: Py<PyAny>,
    task_class: Option<Py<PyAny>>,
    violation_class: Py<PyAny>,
    preexisting_tasks: Vec<Py<PyAny>>,
) -> PyResult<bool> {
    Ok(GUARD_RUNTIME
        .set(GuardRuntime {
            thread_start,
            pool_submit,
            create_task,
            sync_runner,
            async_runner,
            task_class,
            violation_cls: violation_class,
            preexisting_tasks: Mutex::new(preexisting_tasks),
        })
        .is_ok())
}

/// Bind a managed thread target to the active policy (audit-hook entry).
#[pyfunction]
fn sandbox_guard_bind_thread(py: Python<'_>, thread: Py<PyAny>) -> PyResult<bool> {
    if GUARD_RUNTIME.get().is_none() {
        return Ok(false);
    }
    guard_bind_thread_inner(py, &thread)
}

/// Safe `threading.Thread.start` dispatcher backed by stored Rust original.
#[pyfunction]
#[pyo3(signature = (thread, args, kwargs=None))]
fn sandbox_guard_thread_start(
    py: Python<'_>,
    thread: Py<PyAny>,
    args: &Bound<'_, PyTuple>,
    kwargs: Option<&Bound<'_, PyDict>>,
) -> PyResult<Py<PyAny>> {
    let runtime = guard_runtime()?;
    let active = !guard_state_read(py)?.1.is_empty();
    if active && !guard_bind_thread_inner(py, &thread)? {
        return Err(PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(
            "sandbox guard refused unmanaged thread",
        ));
    }
    guard_call_with_self(py, &runtime.thread_start, &thread, args, kwargs)
}

/// Safe `concurrent.futures.ThreadPoolExecutor.submit` dispatcher.
#[pyfunction]
#[pyo3(signature = (executor, func, args, kwargs=None))]
fn sandbox_guard_pool_submit(
    py: Python<'_>,
    executor: Py<PyAny>,
    func: Py<PyAny>,
    args: &Bound<'_, PyTuple>,
    kwargs: Option<&Bound<'_, PyDict>>,
) -> PyResult<Py<PyAny>> {
    let runtime = guard_runtime()?;
    let (_, entries, _) = guard_state_read(py)?;
    let target: Py<PyAny> = match entries.last() {
        Some(entry) if func.bind(py).is_callable() => Py::new(
            py,
            GuardedPolicyCallable {
                func: func.clone_ref(py),
                policy: entry.policy.clone(),
            },
        )?
        .into_any(),
        _ => func,
    };
    let mut items: Vec<Py<PyAny>> = Vec::with_capacity(args.len() + 2);
    items.push(executor);
    items.push(target);
    for item in args.iter() {
        items.push(item.unbind());
    }
    let full = PyTuple::new(py, items)?;
    let result = runtime.pool_submit.bind(py).call(&full, kwargs)?;
    Ok(result.unbind())
}

/// Safe `asyncio.BaseEventLoop.create_task` dispatcher.
#[pyfunction]
#[pyo3(signature = (loop_obj, coro, kwargs=None))]
fn sandbox_guard_create_task(
    py: Python<'_>,
    loop_obj: Py<PyAny>,
    coro: Py<PyAny>,
    kwargs: Option<&Bound<'_, PyDict>>,
) -> PyResult<Py<PyAny>> {
    let runtime = guard_runtime()?;
    let Some(original) = &runtime.create_task else {
        return Err(PyErr::new::<pyo3::exceptions::PyRuntimeError, _>(
            "sandbox guard create_task runtime unavailable",
        ));
    };
    let (_, entries, _) = guard_state_read(py)?;
    let target: Py<PyAny> = match entries.last() {
        Some(entry) => {
            let fields = fields_to_py(py, &entry.policy)?;
            runtime
                .async_runner
                .bind(py)
                .call1((fields, coro))?
                .unbind()
        }
        None => coro,
    };
    let full = PyTuple::new(py, vec![loop_obj, target])?;
    let result = original.bind(py).call(&full, kwargs)?;
    Ok(result.unbind())
}

/// Register every `#[pyfunction]` and the [`PySandboxSession`] type on the
/// `_native` module, grouped by subsystem.
/// Install (or clear) the host callback that receives canonical Rust log
/// records: ``sink(level, target, module, line, message)``.
#[pyfunction]
#[pyo3(signature = (sink=None))]
fn set_log_sink(sink: Option<Py<PyAny>>) -> PyResult<()> {
    match sink {
        Some(callable) => {
            let callback: encre::logging::LogSink = std::sync::Arc::new(move |record| {
                Python::with_gil(|py| {
                    let _ = callable.call1(
                        py,
                        (
                            record.level.as_str(),
                            record.target.clone(),
                            record.module.clone(),
                            record.line,
                            record.message.clone(),
                        ),
                    );
                });
            });
            encre::logging::set_log_sink(Some(callback));
        }
        None => encre::logging::set_log_sink(None),
    }
    Ok(())
}

/// Override the minimum level for native log records.
#[pyfunction]
fn set_log_level(level: &str) -> PyResult<()> {
    encre::logging::set_log_level(encre::logging::Level::parse(level));
    Ok(())
}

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
    m.add_function(wrap_pyfunction!(set_log_sink, m)?)?;
    m.add_function(wrap_pyfunction!(set_log_level, m)?)?;

    // Tool execution ledger and tool-result budget policy
    m.add_function(wrap_pyfunction!(tool_ledger_record, m)?)?;
    m.add_function(wrap_pyfunction!(tool_ledger_query, m)?)?;
    m.add_function(wrap_pyfunction!(tool_ledger_snapshot, m)?)?;
    m.add_function(wrap_pyfunction!(tool_budget_plan, m)?)?;

    // Plugin facade callable indirection (opaque native-held targets)
    m.add_function(wrap_pyfunction!(pluginapi_bind, m)?)?;
    m.add("pluginapi_dispatcher", Py::new(_py, FacadeDispatcher)?)?;

    // Native sandbox-guard policy control plane (task/thread-scoped state)
    m.add_function(wrap_pyfunction!(sandbox_guard_push, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_bind_view, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_current_view, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_current_fields, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_pop, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_deactivate, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_reset_vacant, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_depth, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_suspend_host, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_resume_host, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_check_net, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_check_listen, m)?)?;
    m.add_class::<PyGuardScope>()?;
    m.add_class::<GuardedPolicyCallable>()?;
    m.add_class::<GuardHintToken>()?;
    m.add_function(wrap_pyfunction!(sandbox_guard_arm_runtime, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_bind_thread, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_thread_start, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_pool_submit, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_create_task, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_trust_arm, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_trust_record, m)?)?;
    m.add_function(wrap_pyfunction!(sandbox_guard_trust_lookup, m)?)?;

    Ok(())
}

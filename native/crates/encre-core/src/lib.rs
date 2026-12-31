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

//! Encre Agent Core: the native engine crate. Provides text search and grep,
//! similarity scoring, diffing, filesystem access, sandboxing (seccomp/Landlock),
//! permission evaluation, token counting, LSP protocol handling, and a HKDF
//! cryptographic kernel. All of these are exported to Python via `encre-py`.
pub mod bash_safety;
pub mod crypto_kernel;
pub mod diff;
pub mod embedding;
pub mod fs;
pub mod landlock;
pub mod ledger;
pub mod logging;
pub mod lsp_proto;
pub mod memmath;
pub mod path_guard;
pub mod permission;
pub mod plugin_sandbox;
pub mod ratelimit;
pub mod sandbox;
pub mod search;
pub mod seccomp;
pub mod shell;
pub mod simd_search;
pub mod ssrf;
pub mod token_batch;
pub mod tokenizer;
pub mod tool_ledger;

pub use bash_safety::analyze_bash_command;
pub use crypto_kernel::{hkdf_sha256_expand, hkdf_sha256_extract};
pub use diff::{apply_diff, compute_diff, diff_ops, unified_diff};
pub use embedding::{cosine_similarity, text_similarity};
pub use fs::{read_file, write_file};
pub use landlock::{landlock_abi_version, landlock_available};
pub use ledger::scan_lines;
pub use lsp_proto::{
    build_content_length_header, build_lsp_message, build_lsp_notification,
    build_lsp_request, parse_diagnostics, parse_lsp_message, LspDiagnostic,
    LspMessage, LspPosition, LspRange,
};
pub use memmath::{
    build_idf, df_add, df_remove, info_density, jaccard_similarity,
    sparse_cosine_similarity, tf_idf_vectorize, token_coverage, tokenize,
};
pub use path_guard::{resolve_session_files, resolve_workspace, validate_path};
pub use permission::{
    permission_check, permission_get_policies, permission_record_decision,
    permission_set_policies, PolicyState, PolicyValue, PermissionDecision,
};
pub use sandbox::{
    appcontainer_available, sandbox_capabilities, sandbox_execute, sandbox_read_file,
    sandbox_write_file, SandboxCapabilities, SandboxPolicy, SandboxSession,
};
pub use search::{glob, grep, search_codebase, SearchResult};
pub use shell::execute_shell;
pub use simd_search::{simd_contains, simd_find_all, simd_memmem};
pub use token_batch::{count_message_tokens, strip_binary_payloads};
pub use tokenizer::count_tokens;
pub use tool_ledger::{
    tool_budget_plan, tool_ledger_query, tool_ledger_record, tool_ledger_snapshot,
    ToolLedgerEntry, TOOL_LEDGER_CAPACITY,
};

# `native/crates/encre-core/src/lib.rs`

| Field | Value |
|---|---|
| Size | 81 lines |
| Source | [lib.rs](../../../native/crates/encre-core/src/lib.rs) |

## PUBLIC — `pub` items

_None._

## Module registration & re-exports

* Modules: `bash_safety`, `crypto_kernel`, `diff`, `embedding`, `fs`, `landlock`,
  `ledger`, `lsp_proto`, `memmath`, `path_guard`, `permission`, `plugin_sandbox`,
  `ratelimit`, `sandbox`, `search`, `seccomp`, `shell`, `simd_search`, `ssrf`,
  `token_batch`, `tokenizer`.
* Sandbox re-exports: `appcontainer_available`, `sandbox_capabilities`,
  `sandbox_execute`, `sandbox_read_file`, `sandbox_write_file`,
  `SandboxCapabilities`, `SandboxPolicy`, `SandboxSession`.
* Landlock re-exports (probe only): `landlock_abi_version`, `landlock_available`.
  The five legacy profile functions and their crate-root re-exports were removed.

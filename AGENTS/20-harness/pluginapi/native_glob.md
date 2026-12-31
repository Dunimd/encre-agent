# `harness/encre/pluginapi/native_glob.py`

**Purpose** — Native file/glob/diff acceleration SDK facade.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 58 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 26 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [native_glob.py](../../../harness/encre/pluginapi/native_glob.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to the module that actually defines it (harness module `encre.*` or product
module `encre_agent.*`).

## Exports

| Name | Defined in |
|---|---|
| `apply_diff` | `encre.native_api` |
| `build_content_length_header` | `encre.native_api` |
| `build_lsp_request` | `encre.native_api` |
| `compute_diff` | `encre.native_api` |
| `cosine_similarity` | `encre.native_api` |
| `count_message_tokens` | `encre.native_api` |
| `count_tokens` | `encre.native_api` |
| `diff_ops` | `encre.native_api` |
| `glob` | `encre.native_api` |
| `glob_pattern` | `encre.native_api` |
| `grep` | `encre.native_api` |
| `memmath_build_idf` | `encre.native_api` |
| `memmath_cosine_similarity` | `encre.native_api` |
| `memmath_df_add` | `encre.native_api` |
| `memmath_df_remove` | `encre.native_api` |
| `memmath_info_density` | `encre.native_api` |
| `memmath_jaccard_similarity` | `encre.native_api` |
| `memmath_tf_idf_vectorize` | `encre.native_api` |
| `memmath_token_coverage` | `encre.native_api` |
| `memmath_tokenize` | `encre.native_api` |
| `parse_diagnostics` | `encre.native_api` |
| `parse_lsp_message` | `encre.native_api` |
| `path_guard_validate` | `encre.native_api` |
| `read_file` | `encre.native_api` |
| `unified_diff` | `encre.native_api` |
| `write_file` | `encre.native_api` |


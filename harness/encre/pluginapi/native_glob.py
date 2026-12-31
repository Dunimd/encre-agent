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

__doc__ = """Native file/glob/diff acceleration SDK facade."""

from encre.pluginapi._resolver import install_facade

_EXPORTS = {
    'apply_diff': 'encre.native_api',
    'build_content_length_header': 'encre.native_api',
    'build_lsp_request': 'encre.native_api',
    'compute_diff': 'encre.native_api',
    'cosine_similarity': 'encre.native_api',
    'count_message_tokens': 'encre.native_api',
    'count_tokens': 'encre.native_api',
    'diff_ops': 'encre.native_api',
    'glob': 'encre.native_api',
    'glob_pattern': 'encre.native_api',
    'grep': 'encre.native_api',
    'memmath_build_idf': 'encre.native_api',
    'memmath_cosine_similarity': 'encre.native_api',
    'memmath_df_add': 'encre.native_api',
    'memmath_df_remove': 'encre.native_api',
    'memmath_info_density': 'encre.native_api',
    'memmath_jaccard_similarity': 'encre.native_api',
    'memmath_tf_idf_vectorize': 'encre.native_api',
    'memmath_token_coverage': 'encre.native_api',
    'memmath_tokenize': 'encre.native_api',
    'parse_diagnostics': 'encre.native_api',
    'parse_lsp_message': 'encre.native_api',
    'path_guard_validate': 'encre.native_api',
    'read_file': 'encre.native_api',
    'unified_diff': 'encre.native_api',
    'write_file': 'encre.native_api',
}
__all__ = sorted(_EXPORTS)


install_facade(globals(), _EXPORTS, __all__)

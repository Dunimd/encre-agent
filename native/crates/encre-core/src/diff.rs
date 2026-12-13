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

//! Unified line-based diffing built on the `similar` crate.
//!
//! Produces unified patch text (`-` delete, `+` insert, ` ` context) between two
//! versions and replays such patch text back onto the original content.  It is
//! also the single diff algorithm of the product: the line-op list
//! ([`diff_ops`]) backs every non-unified presentation (context / JSON / HTML)
//! that the tool layer renders, so no Python code implements an LCS.
use similar::{ChangeTag, TextDiff};

/// Produce a unified, line-based diff between `old` and `new` text.
/// Deleted lines are prefixed `-`, insertions `+`, context ` `.
pub fn compute_diff(old: &str, new: &str) -> String {
    let diff = TextDiff::from_lines(old, new);
    let mut result = String::new();

    // Emit one annotated line per change (- delete, + insert, space equal).
    for change in diff.iter_all_changes() {
        let sign = match change.tag() {
            ChangeTag::Delete => "-",
            ChangeTag::Insert => "+",
            ChangeTag::Equal => " ",
        };
        result.push_str(&format!("{}{}", sign, change.value()));
    }

    result
}

/// The line operations of one diff, in order.
///
/// Each entry is `(tag, old_start, old_end, new_start, new_end)` with
/// half-open line indices and `tag` one of `equal` / `delete` / `insert` /
/// `replace`.  This is the only representation the product needs: unified
/// output is rendered by [`unified_diff`], and every other presentation
/// (context / JSON / HTML / statistics) is a formatting of these ranges.
pub fn diff_ops(old: &str, new: &str) -> Vec<(String, usize, usize, usize, usize)> {
    let diff = TextDiff::from_lines(old, new);
    diff.ops()
        .iter()
        .map(|op| {
            let tag = match op {
                similar::DiffOp::Equal { .. } => "equal",
                similar::DiffOp::Delete { .. } => "delete",
                similar::DiffOp::Insert { .. } => "insert",
                similar::DiffOp::Replace { .. } => "replace",
            };
            let old_range = op.old_range();
            let new_range = op.new_range();
            (
                tag.to_string(),
                old_range.start,
                old_range.end,
                new_range.start,
                new_range.end,
            )
        })
        .collect()
}

/// Produce a standard unified diff: `---` / `+++` headers and `@@` hunks with
/// `context` unchanged lines around each change.
pub fn unified_diff(
    old: &str,
    new: &str,
    name_old: &str,
    name_new: &str,
    context: usize,
) -> String {
    let diff = TextDiff::from_lines(old, new);
    diff.unified_diff()
        .context_radius(context)
        .header(name_old, name_new)
        .to_string()
}

/// Apply a previously generated diff back onto the original `content`,
/// reconstructing the patched file.
pub fn apply_diff(content: &str, diff: &str) -> Result<String, String> {
    let mut result = String::new();
    let content_lines: Vec<&str> = content.lines().collect();
    let mut content_idx = 0;

    // Replay each diff line, rebuilding the patched output.
    for line in diff.lines() {
        if line.is_empty() {
            continue;
        }
        let (tag, rest) = line.split_at(1);
        match tag {
            " " | "" => {
                if content_idx < content_lines.len() {
                    result.push_str(content_lines[content_idx]);
                    result.push('\n');
                    content_idx += 1;
                } else {
                    result.push_str(rest);
                    result.push('\n');
                }
            }
            "+" => {
                result.push_str(rest);
                result.push('\n');
            }
            "-" => {
                content_idx += 1;
            }
            _ => {
                if content_idx < content_lines.len() {
                    result.push_str(content_lines[content_idx]);
                    result.push('\n');
                    content_idx += 1;
                }
            }
        }
    }

    while content_idx < content_lines.len() {
        result.push_str(content_lines[content_idx]);
        result.push('\n');
        content_idx += 1;
    }

    Ok(result)
}

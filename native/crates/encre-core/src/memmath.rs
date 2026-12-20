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

//! Memory math kernels for the Encre Agent Harness memory directory.
//!
//! Lexicon/bigram tokenization, smoothed IDF, TF-IDF vectorization, sparse
//! cosine similarity, Jaccard similarity, document-frequency table updates,
//! information-density scoring, and token coverage. These kernels are
//! numerically equivalent to the Python implementations in
//! `harness/encre/memdir`, which the Python side retains as a fallback path.
//! Every function operates on plain data (`str` / slices / hash maps),
//! performs no I/O, and keeps no state.

use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

use regex::Regex;

/// Longest n-gram promoted into the lexicon (mirrors `_LEXICON_MAX_GRAM`).
const LEXICON_MAX_GRAM: usize = 3;

/// Lazily compiled regex matching runs of at least two ASCII word characters.
fn ascii_token_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"[A-Za-z0-9_]{2,}").unwrap())
}

/// Lazily compiled regex matching runs of CJK ideographs.
fn cjk_run_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new("[\u{4E00}-\u{9FFF}]+").unwrap())
}

/// Build the lexicon lookup set for one kernel call.
fn lexicon_set(lexicon: &[String]) -> HashSet<&str> {
    lexicon.iter().map(String::as_str).collect()
}

/// Tokenize one CJK run: longest lexicon match first, bigram window fallback.
///
/// A single trailing character (when the remaining run length is one) is
/// emitted as-is, mirroring the Python implementation.
fn tokenize_cjk_run(run: &str, lexicon: &HashSet<&str>, tokens: &mut Vec<String>) {
    let chars: Vec<char> = run.chars().collect();
    let n = chars.len();
    let mut pos = 0usize;
    while pos < n {
        let mut matched: Option<String> = None;
        if !lexicon.is_empty() {
            let mut length = std::cmp::min(LEXICON_MAX_GRAM, n - pos);
            while length >= 2 {
                let candidate: String = chars[pos..pos + length].iter().collect();
                if lexicon.contains(candidate.as_str()) {
                    matched = Some(candidate);
                    break;
                }
                length -= 1;
            }
        }
        match matched {
            Some(word) => {
                pos += word.chars().count();
                tokens.push(word);
            }
            None => {
                if n - pos >= 2 {
                    let bigram: String = chars[pos..pos + 2].iter().collect();
                    tokens.push(bigram);
                    pos += 2;
                } else {
                    tokens.push(chars[pos].to_string());
                    pos += 1;
                }
            }
        }
    }
}

/// Tokenize `text` over an already-built lexicon set.
///
/// ASCII tokens are collected first (mirroring Python's two-pass
/// `re.findall` order), then every CJK run is segmented.
fn tokenize_with(text: &str, lexicon: &HashSet<&str>) -> Vec<String> {
    let lowered = text.to_lowercase();
    let mut tokens: Vec<String> = Vec::new();
    for matched in ascii_token_re().find_iter(&lowered) {
        tokens.push(matched.as_str().to_string());
    }
    for run in cjk_run_re().find_iter(&lowered) {
        tokenize_cjk_run(run.as_str(), lexicon, &mut tokens);
    }
    tokens
}

/// Tokenize `text` for distributional statistics.
///
/// Mirrors `memdir.judgment._tokenize`: lowercase first, collect runs of at
/// least two ASCII word characters, then segment every CJK run
/// longest-match-first against `lexicon`, falling back to the overlapping
/// bigram window for uncovered regions.
pub fn tokenize(text: &str, lexicon: &[String]) -> Vec<String> {
    let set = lexicon_set(lexicon);
    tokenize_with(text, &set)
}

/// Smoothed inverse-document-frequency weights for a corpus.
///
/// Mirrors `memdir.semantic._build_idf`:
/// `log((n + 1) / (document_frequency + 1)) + 1.0`.
pub fn build_idf(corpus: &[String], lexicon: &[String]) -> HashMap<String, f64> {
    let mut out: HashMap<String, f64> = HashMap::new();
    let n = corpus.len();
    if n == 0 {
        return out;
    }
    let set = lexicon_set(lexicon);
    let mut df: HashMap<String, i64> = HashMap::new();
    for doc in corpus {
        let mut seen: HashSet<String> = HashSet::new();
        for token in tokenize_with(doc, &set) {
            if seen.insert(token.clone()) {
                *df.entry(token).or_insert(0) += 1;
            }
        }
    }
    let n_f = n as f64;
    for (term, count) in df {
        let weight = ((n_f + 1.0) / (count as f64 + 1.0)).ln() + 1.0;
        out.insert(term, weight);
    }
    out
}

/// TF-IDF term vector for one document, restricted to `vocabulary`.
///
/// Mirrors `memdir.semantic._tf_idf_vectorize`: `(tf / total) * idf` with
/// `idf` defaulting to `1.0` for unseen terms.
pub fn tf_idf_vectorize(
    doc: &str,
    idf: &HashMap<String, f64>,
    vocabulary: &HashSet<String>,
    lexicon: &[String],
) -> HashMap<String, f64> {
    let mut out: HashMap<String, f64> = HashMap::new();
    let set = lexicon_set(lexicon);
    let tokens = tokenize_with(doc, &set);
    if tokens.is_empty() {
        return out;
    }
    let total = tokens.len() as f64;
    let mut tf: HashMap<String, i64> = HashMap::new();
    for token in tokens {
        *tf.entry(token).or_insert(0) += 1;
    }
    for (term, count) in tf {
        if vocabulary.contains(&term) {
            let weight = idf.get(&term).copied().unwrap_or(1.0);
            out.insert(term, (count as f64 / total) * weight);
        }
    }
    out
}

/// Cosine similarity between two sparse term vectors.
///
/// Mirrors `memdir.semantic._cosine_similarity`: the dot product covers the
/// shared terms while both norms cover every term; returns `0.0` when
/// either vector is empty or has zero magnitude.
pub fn sparse_cosine_similarity(a: &HashMap<String, f64>, b: &HashMap<String, f64>) -> f64 {
    if a.is_empty() || b.is_empty() {
        return 0.0;
    }
    let mut dot = 0.0f64;
    for (term, weight) in a {
        if let Some(other) = b.get(term) {
            dot += weight * other;
        }
    }
    let norm_a: f64 = a.values().map(|v| v * v).sum();
    let norm_b: f64 = b.values().map(|v| v * v).sum();
    let denom = (norm_a * norm_b).sqrt();
    if denom == 0.0 {
        return 0.0;
    }
    (dot / denom).clamp(-1.0, 1.0)
}

/// Jaccard similarity of the token sets of two texts.
///
/// Mirrors `memdir.semantic._jaccard_similarity`; returns `0.0` when either
/// side tokenizes to an empty set.
pub fn jaccard_similarity(a: &str, b: &str, lexicon: &[String]) -> f64 {
    let set = lexicon_set(lexicon);
    let tokens_a: HashSet<String> = tokenize_with(a, &set).into_iter().collect();
    let tokens_b: HashSet<String> = tokenize_with(b, &set).into_iter().collect();
    if tokens_a.is_empty() || tokens_b.is_empty() {
        return 0.0;
    }
    let intersection = tokens_a.intersection(&tokens_b).count();
    let union = tokens_a.union(&tokens_b).count();
    intersection as f64 / union as f64
}

/// Fold one message's distinct tokens into the DF table (+1 each).
///
/// Mirrors the `self._msg_df.update(counts.keys())` step of
/// `SignificanceJudge._remember_message`; duplicates in `tokens` count once.
pub fn df_add(df: &HashMap<String, i64>, tokens: &[String]) -> HashMap<String, i64> {
    let mut out = df.clone();
    let mut distinct: HashSet<&String> = HashSet::new();
    for token in tokens {
        if distinct.insert(token) {
            *out.entry(token.clone()).or_insert(0) += 1;
        }
    }
    out
}

/// Remove an evicted message's counts from the DF table.
///
/// Mirrors the eviction step of `SignificanceJudge._remember_message`:
/// entries whose remaining count reaches zero are dropped entirely.
pub fn df_remove(df: &HashMap<String, i64>, counts: &HashMap<String, i64>) -> HashMap<String, i64> {
    let mut out = df.clone();
    for (token, count) in counts {
        let remaining = out.get(token).copied().unwrap_or(0) - count;
        if remaining > 0 {
            out.insert(token.clone(), remaining);
        } else {
            out.remove(token);
        }
    }
    out
}

/// Information density: normalized mean self-information of message tokens.
///
/// Mirrors `SignificanceJudge._novelty_score`: mean IDF over the message's
/// vocabulary (per the DF table of `history_len` remembered messages),
/// normalized by `log(history_len + 2)`; returns `0.0` for short messages
/// or densities below the `0.7` gate, clamped at `1.0` above.
pub fn info_density(tokens: &[String], df: &HashMap<String, i64>, history_len: usize) -> f64 {
    let unique: HashSet<&String> = tokens.iter().collect();
    if tokens.len() < 4 || unique.is_empty() {
        return 0.0;
    }
    let n = history_len as f64 + 1.0;
    let max_idf = (n + 1.0).ln();
    if max_idf <= 0.0 {
        return 0.0;
    }
    let mut idf_sum = 0.0f64;
    for token in &unique {
        let count = df.get(*token).copied().unwrap_or(0) as f64;
        idf_sum += ((n + 1.0) / (count + 1.0)).ln();
    }
    let density = (idf_sum / unique.len() as f64) / max_idf;
    if density < 0.7 {
        return 0.0;
    }
    if density > 1.0 {
        1.0
    } else {
        density
    }
}

/// Fraction of `matched_text`'s tokens restated by `candidate_text`.
///
/// Mirrors `memdir.curator._token_coverage`; returns `0.0` when the matched
/// text tokenizes to an empty set.
pub fn token_coverage(candidate_text: &str, matched_text: &str, lexicon: &[String]) -> f64 {
    let set = lexicon_set(lexicon);
    let matched: HashSet<String> = tokenize_with(matched_text, &set).into_iter().collect();
    if matched.is_empty() {
        return 0.0;
    }
    let candidate: HashSet<String> = tokenize_with(candidate_text, &set).into_iter().collect();
    matched.intersection(&candidate).count() as f64 / matched.len() as f64
}

#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# You may not use this file except in compliance with the License.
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

import re
from encre.logging_config import get_logger
from encre import native_api as _native_bridge
logger = get_logger('encre.memdir.judgment')


_MEMMATH_TOKENIZE = _native_bridge.memmath_tokenize


_MEMMATH_DF_ADD = _native_bridge.memmath_df_add


_MEMMATH_DF_REMOVE = _native_bridge.memmath_df_remove


_MEMMATH_INFO_DENSITY = _native_bridge.memmath_info_density


#: Phrases that signal the user is correcting or constraining the agent.
_CORRECTION_PATTERNS: tuple[str, ...] = (
    r"\bdon'?t\b",
    r"\bdo not\b",
    r"\bnever\b",
    r"\binstead\b",
    r"\bactually\b",
    r"\bwrong\b",
    r"\bincorrect\b",
    r"\bmistake\b",
    r"\bnot what i\b",
    r"\bthat'?s not\b",
    r"^\s*no\b",
    r"\bplease (?:use|avoid|stop|remember)\b",
    r"\bmust (?:be|use|always|never)\b",
    r"\bshould (?:be|use|always|never)\b",
    r"\balways\b",
    r"\bremember\b",
    r"\bkeep in mind\b",
    r"\bnote that\b",
    r"不要",
    r"不对",
    r"不能用",
    r"必须",
    r"应该",
    r"记住",
    r"注意",
    r"改成",
    r"纠正",
    r"固定",
    r"统一",
    r"规定",
    r"默认(?:用|是|为)",
    r"以后都",
)


#: Phrases that signal an explicit emphasis (without a correction).
_EMPHASIS_PATTERNS: tuple[str, ...] = (
    r"\bimportant\b",
    r"\bcritical\b",
    r"\bessential\b",
    r"\bmandatory\b",
    r"\bfrom now on\b",
    r"\bplease note\b",
    r"重要",
    r"务必",
    r"一定要",
)


#: Phrases that signal a deliberate, goal-advancing decision.
_DECISION_PATTERNS: tuple[str, ...] = (
    r"\bdecided\b",
    r"\bdecision\b",
    r"\bcommit(?:ted|ting)?\b",
    r"\bresolved\b",
    r"\bconclusion\b",
    r"\bsolution\b",
    r"\bwe agreed\b",
    r"决定",
    r"方案",
    r"结论",
    r"采用",
    r"约定",
)


#: Weaker, higher-recall decision hints.  Alone they stay below threshold;
#: combined with another signal they raise the aggregate.
_DECISION_WEAK_PATTERNS: tuple[str, ...] = (
    r"\bwe(?:'ll| will)\b",
    r"\bi(?:'ll| will)\b",
    r"\blet'?s\b",
    r"\bgoing to\b",
    r"\bapproach\b",
    r"\bstrategy\b",
    r"\bplan\b",
    r"计划",
)


#: Phrases that signal a surprising / unexpected outcome.
_SURPRISE_PATTERNS: tuple[str, ...] = (
    r"\bunexpected\b",
    r"\bsurpris(?:e|ing)\b",
    r"\bcontradict\b",
    r"\bhowever\b",
    r"\bbut actually\b",
    r"\bturns out\b",
    r"\bdiscovered\b",
    r"意外",
    r"竟然",
    r"出乎意料",
    r"反而",
)


#: Metadata flags that mark an experience as an error/failure.
_ERROR_FLAGS: tuple[str, ...] = (
    "is_error",
    "error",
    "failed",
    "failure",
    "exception",
    "traceback",
)


#: Metadata flags that mark an experience as a user correction.
_CORRECTION_FLAGS: tuple[str, ...] = (
    "correction",
    "user_correction",
    "is_correction",
)


#: Metadata flags that mark an experience as a goal-advancing decision.
_DECISION_FLAGS: tuple[str, ...] = (
    "decision",
    "key_decision",
    "is_decision",
    "goal_met",
    "milestone",
)


#: Metadata flags that mark an experience as an explicit emphasis.
_EMPHASIS_FLAGS: tuple[str, ...] = (
    "emphasis",
    "user_emphasis",
    "is_emphasis",
)


#: Experience kinds whose content is intrinsically about a decision.
_DECISION_KINDS: frozenset[str] = frozenset({"decision", "key_decision", "commitment", "plan", "goal"})


#: Experience kinds treated as conversational user input.
_USER_KINDS: frozenset[str] = frozenset({"user_message", "user", "correction"})


#: The five significance signals, in stable order.
SIGNALS: tuple[str, ...] = (
    "user_correction",
    "user_emphasis",
    "repeated_pattern",
    "error_or_surprise",
    "key_decision",
    "strong_association",
    "standing_assertion",
    "entity_focus",
    "novel_information",
)


#: Default per-signal weights.  The aggregate is ``1 - prod(1 - w_i * s_i)``,
#: so a single strong signal is already sufficient to clear the default
#: threshold while weak, unrelated content never does.
DEFAULT_WEIGHTS: dict[str, float] = {
    "user_correction": 0.85,
    "user_emphasis": 0.65,
    "repeated_pattern": 0.75,
    "error_or_surprise": 0.65,
    "key_decision": 0.65,
    "strong_association": 0.60,
    #: A user message that paraphrases an earlier one (high cosine overlap)
    #: is a re-assertion of the same standing directive.  Pure distributional
    #: math -- no language-specific vocabulary anywhere.
    "standing_assertion": 0.80,
    #: A message sharing a recurring token with message history extends
    #: knowledge about something already being tracked.
    "entity_focus": 0.65,
    #: High information density (mean self-information of tokens) captures
    #: novel, content-rich first mentions.  Cold-start friendly: as the
    #: buffer fills, common vocabulary loses information content.
    "novel_information": 0.60,
}


#: Rolling user-message history kept for the distributional signals.
_MAX_MESSAGE_MEMORY = 512


#: Content shorter than this is never a memory candidate.
_MIN_CONTENT_CHARS = 8


#: Lower bound of the *edge band*: a rejected experience whose significance
#: lands in ``[REPLAY_SIGNIFICANCE_LO, threshold)`` is too thin for the
#: per-turn math to admit but too real to silently forget -- it is handed to
#: the arbitration funnel (:mod:`encre.memdir.arbitration`) for a model's
#: second look.  Below this bound the content is genuinely noise.
REPLAY_SIGNIFICANCE_LO = 0.35


#: Longest n-gram promoted into the lexicon (segmentation input).
_LEXICON_MAX_GRAM = 3


#: N-gram census length: one level above the promotion limit so a gram's
#: "explained by a longer fixed phrase" coverage can be measured.
_LEXICON_STAT_GRAM = 4


#: A gram must occur at least this many times to be promoted at all.
_LEXICON_MIN_FREQ = 2


#: A gram is a word when it occurs far more often than its parts would
#: predict: PMI = freq(gram) * total / max over splits of
#: freq(prefix) * freq(suffix).  Casual adjacency of two independent words
#: scores around ~1 (``freq("我的") * total / (freq("我") * freq("的"))``);
#: a bound morpheme sequence ("李晓明", "图书馆") scores in the hundreds.
#: The threshold separates the two bands with three orders of magnitude to
#: spare -- pure counting arithmetic, one definition for every language.
_LEXICON_MIN_PMI = 3.0


#: Independence: a gram is only a word when a significant share of its
#: occurrences are NOT explained by one longer fixed phrase.  Shredded
#: sub-words (``晓明`` inside ``李晓明``, ``书馆`` inside ``图书馆``,
#: ``户第一`` inside ``用户第一次``, ``和晓`` inside ``和晓明``) have
#: essentially all their occurrences covered by one (n+1)-gram, while a
#: real word always appears free somewhere (sentence edge, different
#: collocation).  independence = (freq - max(freq(prefix+gram),
#: freq(gram+suffix))) / freq >= this ratio -- pure counting arithmetic.
_LEXICON_MIN_INDEPENDENCE = 0.1


# Precompiled CJK run pattern: the lexicon census calls findall per text and
# fullmatch per assisted word -- the per-word calls dominate.
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")


#: Content longer than this is truncated when forming a candidate.
_MAX_CANDIDATE_CHARS = 2000


#: Scalar fields merged out of a wrapped typed event (see
#: :func:`_unwrap_event_payload`): content-bearing names plus the metadata
#: flags the judge consumes.
_INNER_EVENT_FIELDS: tuple[str, ...] = (
    "content",
    "text",
    "result",
    "message",
    "summary",
    "error",
    "is_error",
    "failed",
    "failure",
    "exception",
    "traceback",
    "tool_name",
    "success",
    "source",
    "correction",
    "decision",
    "emphasis",
    "goal_met",
    "milestone",
    "repeated",
)

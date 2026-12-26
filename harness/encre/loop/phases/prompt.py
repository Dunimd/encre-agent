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

"""Prompt phase: build (and cache) the per-run system prompt.

Extracted verbatim from the original monolithic ``_run_impl`` preparation
section.  ``_build_turn_system_prompt`` classifies intent, activates
``/skill`` invocations, assembles every enrichment block (workspace,
codebase index, architecture contract, Plan-Do-Review, memory, profile,
soul, meta-cognition, device context, stage / working-set / turn-summary /
stuck-recovery, user rules, context annotation) and updates the session's
system + user messages.
"""

import asyncio
import time
from typing import Any

from encre.context_compiler import (
    RetrievedFragment,
)
from encre.events.lifecycle import SessionStarted
from encre.logging_config import get_logger
from encre.loop.phase_api import (
    LoopPhase,
    PhaseContext,
    PhaseResult,
    PhaseScope,
)
from encre.loop.stability import (
    build_standing_orders_reminder,
)

logger = get_logger(__name__)


from encre.loop.phases.prompt_build import (  # noqa: F401
    PromptBuildMixin,
    _tool_names,
)

class PhasePromptMixin(PromptBuildMixin):
    """System-prompt construction for one ``run()`` invocation."""

    def clear_transient_state(self) -> None:
        """Reset in-memory loop state after a history rewrite.

        Rollback / checkout / edit / delete truncate the branch, which removes
        the ``[CONTEXT UPDATE]`` delta messages that carried block updates past
        the rewrite point.  The frozen system prompt and its block hashes still
        describe the pre-rewrite conversation, and blocks whose content shrank
        to empty (working set, task stage, ...) no longer get a corrective
        delta supplied -- the model keeps answering a state that no longer
        exists.  Clearing the freeze forces the next run to rebuild the prefix
        from the surviving state; the branch re-enters the sanitize set so the
        surviving raw history is re-checked and a fresh overlay is installed
        if needed.

        The context-usage caches recorded by the last finished turn
        (``last_context_usage`` and the persisted metadata copy) describe the
        pre-rewrite conversation too; without the refresh below, the next
        ``context_usage`` push overrides the freshly counted token total with
        the stale, larger figure and the gauge keeps showing the pre-rewrite
        context.  A fresh resting breakdown is measured from the surviving
        state (before the frozen prompt is dropped, so the system-prompt
        share stays realistic) and replaces both copies.
        """
        # The context cache may predate the truncation (edit / delete call
        # this hook before rebuild_runtime_caches); drop it so the
        # measurement below counts the SURVIVING messages.
        self.session.mark_messages_dirty()
        _recompute = getattr(self, "current_context_usage", None)
        _fresh = _recompute() if callable(_recompute) else None
        _ws = getattr(self, "_working_set", None)
        if _ws is not None:
            _ws.clear_transient_state()
        self._frozen_system_prompt = None
        self._frozen_sys_sig = None
        _compiler = getattr(self, "_ctx_compiler", None)
        if _compiler is not None:
            _compiler.reset()
        _discovery = getattr(self, "discovery", None)
        if _discovery is not None:
            _discovery.reset_session(self.session.id)
        _sanitized = getattr(self, "_sanitized_branches", None)
        if _sanitized is not None:
            _sanitized.clear()
        self.last_context_usage = _fresh or None
        if _fresh:
            self.session.metadata["context_usage"] = _fresh
        else:
            self.session.metadata.pop("context_usage", None)

        # NOTE: plugin context-provider injection moved to the model phase --
        # providers must contribute FRESH messages before EVERY model call,
        # but this prompt phase only runs once per run() while TurnContext
        # (and its context_msgs) is reset per turn.

    def _build_git_guidance(self) -> str:
        """Git workflow guidance for the system prompt (Settings · 工作区 · Git).

        The agent performs git branch/commit/push only via the generic Bash
        tool, so these settings reach the model purely as prompt guidance.
        Reads three config fields -- ``branch_prefix`` (must end with "/"),
        ``force_push`` (whether --force pushes are allowed) and
        ``commit_message_instruction`` (how the AI writes commit messages) --
        and returns a guidance block with only the non-empty parts.  Returns ""
        when nothing is configured so the prompt is unchanged by default.
        """
        cfg = self.config
        prefix = (getattr(cfg, "branch_prefix", "") or "").strip()
        commit_instr = (getattr(cfg, "commit_message_instruction", "") or "").strip()
        force_push = bool(getattr(cfg, "force_push", False))
        parts: list[str] = []

        if prefix:
            # The stored prefix already ends with "/" (validated on save); the
            # guidance enforces it so the AI never produces a bare branch name.
            parts.append(
                "Git branch naming: when you create a new git branch, you MUST "
                "always prefix the branch name with `"
                + prefix
                + "` (the prefix already ends with a slash -- never omit it and "
                "never add a second slash).  Example: `"
                + prefix
                + "feature-x`.  Never create a branch without this prefix."
            )

        if commit_instr:
            parts.append("Git commit messages: " + commit_instr)

        if force_push:
            parts.append(
                "Git pushing: force-pushes (git push --force / --force-with-lease) "
                "are PERMITTED for this workspace when the user asks for it."
            )
        else:
            parts.append(
                "Git pushing: force-pushes (git push --force / --force-with-lease) "
                "are FORBIDDEN -- never rewrite remote history.  Use a normal "
                "`git push` (or --force-with-lease only if the user explicitly "
                "overrides)."
            )

        if not parts:
            return ""
        return "\n".join(parts)

    async def _collect_session_recall_fragments(self, query: str) -> list[RetrievedFragment]:
        """Complementary recall: plugin stores MERGED with the memory graph.

        Two complementary sources, both consulted every turn and merged by
        score (doc-id deduped, current session excluded):

        * Plugin memory stores (``search(query, top_k)``) -- semantic or
          external knowledge the graph does not have.  Every call is guarded
          and timeout-bounded on the host side; a failure simply contributes
          no fragments.
        * The memory graph's one lexical index over past session transcripts.
          Past sessions are mirrored into the graph as ``episode`` nodes by
          :meth:`~encre.memdir.layers.MemoryLayerStore.ingest_sessions`, and
          the same index that serves associative recall answers this query --
          there is no separate BM25 transcript index any more.

        Args:
            query: The user prompt driving this turn.

        Returns:
            Up to three retrieved fragments (may be empty).
        """
        try:
            # Complementary recall: plugin memory stores and the memory graph
            # are BOTH consulted on every turn and their fragments are MERGED
            # by score.  Plugin stores contribute external knowledge; the
            # graph covers past-session history through its episode nodes.
            # Plugin stores may return plain dicts; normalize everything to
            # RetrievedFragment so the context compiler never sees a
            # heterogeneous list (it renders dataclass attributes only).
            merged: list[RetrievedFragment] = []
            _seen_docs: set[str] = set()

            def _absorb(frags: list) -> None:
                for fr in frags[:6]:
                    if isinstance(fr, RetrievedFragment):
                        norm = fr
                    elif isinstance(fr, dict):
                        norm = RetrievedFragment(
                            doc_id=str(fr.get("doc_id") or fr.get("id") or "plugin"),
                            score=float(fr.get("score", 0.0) or 0.0),
                            snippet=str(
                                fr.get("snippet") or fr.get("content") or fr.get("text") or ""
                            ),
                        )
                    else:
                        continue
                    if norm.doc_id not in _seen_docs:
                        _seen_docs.add(norm.doc_id)
                        merged.append(norm)

            try:
                from encre.kernel.services import (
                    shared_plugin_registry_raw as _get_shared_plugin_registry_raw,
                )

                _reg = _get_shared_plugin_registry_raw()
            except Exception:
                _reg = None
            if _reg is not None:
                _hosts: list = []
                _agent_host = getattr(_reg, "agent_host", None)
                if _agent_host is not None:
                    _hosts.append(_agent_host)
                _shared_host = getattr(_reg, "host", None)
                if _shared_host is not None and _shared_host not in _hosts:
                    _hosts.append(_shared_host)

                # Both hosts are recalled CONCURRENTLY when more than one is
                # wired: their inner providers already run in parallel, so a
                # serial host loop would double the worst-case recall latency.

                async def _recall_host(_h: Any) -> list:
                    try:
                        return await _h.collect_memory_fragments(query, top_k=3)
                    except Exception:
                        logger.debug("[run] plugin memory store failed", exc_info=True)
                        return []

                for _frags in await asyncio.gather(*(_recall_host(_h) for _h in _hosts)):
                    _absorb(_frags)

            store = getattr(self, "memory_layers", None)
            if store is not None and query and query.strip():
                current_session = str(getattr(getattr(self, "session", None), "id", "") or "")
                try:
                    # Both steps walk session directories / the graph index;
                    # keep them off the event loop so the turn's first token is
                    # not delayed.
                    await asyncio.to_thread(store.ingest_sessions, None, exclude=current_session)
                    from encre.contracts.ports import MemoryPort

                    memory_port: MemoryPort = store
                    hits = await asyncio.to_thread(
                        memory_port.search,
                        query,
                        top_k=3,
                        min_score=0.05,
                        types=("episode",),
                        exclude_session=current_session,
                    )
                except Exception:
                    logger.debug("[run] graph session recall failed", exc_info=True)
                    hits = []
                _absorb(
                    [
                        RetrievedFragment(
                            doc_id=str(
                                (hit.entry.metadata or {}).get("session_id") or hit.entry.id
                            ),
                            score=float(hit.score),
                            snippet=hit.snippet,
                        )
                        for hit in hits
                    ]
                )

            merged.sort(key=lambda f: f.score, reverse=True)
            return [fr for fr in merged[:3] if fr.doc_id != (self.session.id or "")]
        except Exception:
            logger.debug("[run] session recall failed", exc_info=True)
            return []


# ``build_delegation_guidance`` is imported lazily at call time in the
# original monolith module scope; import it here for the enrichment block.


class SystemPromptPhase(LoopPhase):
    """Run-scoped phase: classify intent and build the system prompt.

    Wraps :meth:`PhasePromptMixin._build_turn_system_prompt` -- the exact
    code the runner used to call inline before the turn loop.
    """

    name = "system_prompt"
    scope = PhaseScope.RUN

    async def run(self, ctx: PhaseContext) -> PhaseResult:
        await self._loop._build_turn_system_prompt(ctx.turn)
        return PhaseResult.continue_()


class SessionStartPhase(LoopPhase):
    """Run-scoped phase: session-start lifecycle and context sanitisation.

    Wraps the block the runner used to execute directly after the prompt
    phase: the ``session_start`` hook + event, the standing-orders /
    checkpoint-gate initialisation, and the one-time branch sanitisation of
    a freshly loaded session.
    """

    name = "session_start"
    scope = PhaseScope.RUN

    async def run(self, ctx: PhaseContext) -> PhaseResult:
        loop = self._loop
        t = ctx.turn
        _t_hook = time.time()
        await loop.hook_system.emit_session_start()
        loop.event_stream.publish(SessionStarted(session_id=loop.session.id or ""))
        logger.info("[run] emit_session_start done (%.2fs)", time.time() - _t_hook)

        # Standing-orders reminder: loaded once per ``run()`` and merged into
        # the LAST user message before the first model call of a fresh user
        # turn (main agent only).  Re-arms the binding pre-action constraints
        # (recall, clarify, disclose, precedence, rule interpretation) right
        # where the model begins responding; the full text still lives in the
        # system prompt.
        #
        # ``work`` register only.  In ``chat`` the reminder would attach six
        # task gates to a greeting -- which is precisely how conversation got
        # answered as a deliverable.  In ``answer`` the recall/clarify discipline
        # is already carried by the system-prompt blocks that register keeps.
        t.standing_orders_text = (
            build_standing_orders_reminder()
            if (not t.skip_enrichment and t.register == "work")
            else ""
        )
        t.standing_orders_injected = False

        # Checkpoint hard-gate state: injected once per run() when the number
        # of consecutive tool-call steps (since the last user message) crosses
        # the threshold AND the user has not explicitly authorised a hands-off
        # run.  The injected message hands control back to the user.
        #
        # This is the ONE place the pause policy lives.  It used to be stated
        # four times (mandatory_constraints Gate 4, task_completion's "Boundary
        # of Keep Going", standing-orders rule 3, sub-agent enforcement) on top
        # of the code gate here, and the prompt copies -- being closer to the
        # model and phrased as user messages -- out-weighed the system prompt's
        # "finish the job" instruction.  The prompt now only speaks when the
        # gate actually fires.
        t.checkpoint_injected_this_run = False
        t.checkpoint_text = ""

        # Sanitize session messages on every run -- old sessions loaded from
        # disk may contain broken tool_call groups (from crashes) that cause
        # 400 errors.  Only sanitize active branch context; other branches
        # remain untouched.  The sanitized list is installed as the
        # model-context overlay (never persisted back over the branch
        # history): turn files keep every message, including the broken ones.
        active_branch_id = loop.session.active_branch_id
        if active_branch_id not in loop._sanitized_branches:
            sanitized = loop.compact_engine.sanitize(t.context_msgs)
            if len(sanitized) < len(t.context_msgs):
                _upto = max(
                    (m.get("seq_in_branch", -1) for m in t.context_msgs),
                    default=-1,
                )
                loop.session.apply_compacted_view(
                    active_branch_id,
                    sanitized,
                    _upto,
                    reason="sanitize",
                    source_count=len(t.context_msgs),
                )
            loop._sanitized_branches.add(active_branch_id)
            t.context_msgs = loop.session.get_context_messages()
        t.active_branch_id = active_branch_id
        return PhaseResult.continue_()

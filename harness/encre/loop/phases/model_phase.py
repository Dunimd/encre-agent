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

__doc__ = """Backend request preparation and streaming for one turn.

Split out of :mod:`encre.loop.phases.model` (which composes this mixin into ``PhaseModelMixin``): the per-turn ``_phase_model`` pipeline plus the thinking-tag patterns and the LLM-gateway / system-prompt helpers it shares with the rest of the model phase."""


from encre.logging_config import get_logger
import asyncio
import copy
import re
import time
from collections.abc import AsyncGenerator
from typing import Any
from encre.backends.adaptive import apply_to_messages, apply_to_tools, compute_plan, expand_tool_images, relocate_tool_images, tool_intent_fallback
from encre.backends.base import format_backend_error
from encre.backends.multimodal import hydrate_image_paths
from encre.contracts.ports import ModelPort
from encre.model_gateway import (
    ModelBudget,
    ModelCallError,
    ModelErrorObservation,
    ModelRecorder,
)
from encre.recovery import RecoveryAction, RecoveryDecision
from encre.loop.stability import append_to_last_user_message, build_steer_injection, build_thinking_prefill, build_tombstone_messages, check_interrupt, repair_messages
from encre.loop.turn_ctx import TurnContext, TurnExit
from encre.loop.turn_state.transition import TurnTransition
from encre.session import compact_notice_anchor, compact_notice_position
from encre.contracts.spans import DomainSpan
from encre.utils.tokens import count_message_tokens
from encre.events.lifecycle import PromptCacheReported
from encre.events.retry import RetryObservation
from encre.utils.types import BackendError, BackendFinish, BackendText, BackendThinking, BackendToolCall, BackendToolCallDelta, CompactFailed, CompactNotification, CompactStarting, ModelSwitch, create_assistant_boundary, create_finish, create_text_delta, create_thinking_delta, create_tool_call_delta

logger = get_logger(__name__)


class ModelTurnMixin:
    """One turn's model request and streamed response."""

    def _emit_prompt_cache_report(
        self,
        usage: dict[str, Any],
        estimated_tokens: int = 0,
    ) -> PromptCacheReported | None:
        """Build one cache report, publish it on the event stream and return it for the wire."""
        diag = getattr(self, "_prompt_cache_diag", None)
        if diag is None:
            return None
        try:
            model = getattr(self.backend, "model", "") or getattr(self.config, "model", "")
            report = diag.record_usage(
                usage,
                model=model,
                turn=int(getattr(self.session, "turn_count", 0) or 0),
            )
            anchor = getattr(self, "_usage_anchor", None)
            if anchor is not None and report.get("prompt_tokens_total", 0) > 0:
                anchor.record(
                    actual_tokens=int(report.get("prompt_tokens_total", 0)),
                    estimated_tokens=int(estimated_tokens or 0),
                    model=model,
                )
                self.session.metadata["usage_anchor"] = anchor.to_dict()
            prefix = report.get("prefix", {})
            cumulative = report.get("cumulative", {})
            prompt_event = PromptCacheReported(
                session_id=str(getattr(self.session, "id", "") or ""),
                turn=int(report.get("turn", 0)),
                model=str(report.get("model", "")),
                prompt_tokens_total=int(report.get("prompt_tokens_total", 0)),
                cache_read_tokens=int(report.get("cache_read_tokens", 0)),
                cache_creation_tokens=int(report.get("cache_creation_tokens", 0)),
                hit_rate=float(report.get("hit_rate", 0.0)),
                prefix_hash=str(prefix.get("prefix_hash", "")),
                first_changed_index=int(prefix.get("first_changed_index", 0)),
                changed_kind=str(prefix.get("changed_kind", "")),
                tools_changed=bool(prefix.get("tools_changed", False)),
                source_fields=tuple(report.get("source_fields", ())),
                first_changed_label=str(prefix.get("first_changed_label", "")),
                first_changed_section=str(prefix.get("first_changed_section", "")),
                first_changed_block_index=int(prefix.get("first_changed_block_index", -1)),
                cache_invalidated=bool(prefix.get("cache_invalidated", False)),
                cache_boundary_breached=bool(prefix.get("cache_boundary_breached", False)),
                stable_segments=int(prefix.get("stable_segments", 0)),
                segment_count=int(prefix.get("segment_count", 0)),
                total_bytes=int(prefix.get("total_bytes", 0)),
                cache_read_source=str(report.get("cache_read_source", "")),
                cache_write_source=str(report.get("cache_write_source", "")),
                cumulative_hit_rate=float(cumulative.get("hit_rate", 0.0)),
                cumulative_requests=int(cumulative.get("requests", 0)),
                cumulative_prompt_tokens_total=int(cumulative.get("prompt_tokens_total", 0)),
                cumulative_cache_read_tokens=int(cumulative.get("cache_read_tokens", 0)),
                cumulative_cache_creation_tokens=int(cumulative.get("cache_creation_tokens", 0)),
            )
            stream = getattr(self, "event_stream", None)
            if stream is not None:
                stream.publish(prompt_event)
            return prompt_event
        except Exception:
            logger.debug("prompt cache report failed", exc_info=True)
            return None

    async def _phase_model(self, t: TurnContext) -> AsyncGenerator[Any]:
        """Call the model backend and stream its events.

        Refreshes the active tool payload, emits ``pre_model_request`` through
        the phase bus, merges evolution guidance / advisor advice / standing
        orders into the backend messages, runs the pre-API stability checks,
        then drives ``backend.chat()`` with the fallback/retry recovery loop.

        Args:
            t: The shared turn context.

        Yields:
            Streaming ``AgentEvent`` items; may raise :class:`TurnExit` to
            terminate the run (mirrors the original ``return`` statements).
        """
        # ── 能力矩阵自适应: 调用前按 ModelInfo + backend 能力算出降级方案 ──
        # ModelInfo 以 backend 暴露的模型名为准 (registry 查询, 未注册时退到
        # provider 级默认值); 连模型名都拿不到时传 None, 走保守默认。
        _model_info = self._resolve_capability_model_info()
        plan = compute_plan(
            _model_info,
            backend=self.backend,
            config=self.config,
        )
        if plan.degraded:
            self._publish_capability_degraded(plan)
        if getattr(self, "_model_budget", None) is None:
            self._model_budget = ModelBudget()
        if getattr(self, "_model_recorder", None) is None:
            self._model_recorder = ModelRecorder()

        # Always materialize the session's default tool payload (built-in
        # tools, bare definitions): even when native tool calling is degraded,
        # its names drive the text fallback. Weak-model profiles may narrow
        # the payload; execution gates remain independent (every registered
        # tool stays callable, including plugin tools found via manage
        # discover). Do not filter for text fallback.
        _raw_tools = self.discovery.get_default_tools_payload(
            fmt="openai",
            profile=self._model_profile() if plan.use_tools else None,
        )
        tools = apply_to_tools(_raw_tools, plan)
        t.tools = tools

        # Reset the streaming buffer for this turn so the cancel-persistence
        # path only ever sees the current turn's partial content.
        self._pending_stream_text = []
        self._pending_stream_thinking = []

        _t_pm = time.time()
        pre_model = await self.event_bus.emit(
            "pre_model_request",
            messages=self.session.messages,
            tools=tools,
            # The ledger must not reference the live conversation: it is
            # append-only, kept in an in-memory window and flushed to disk,
            # so a live reference would (a) pin one full transcript snapshot
            # per turn -- O(n^2) memory over an n-turn run -- and (b) write
            # the entire conversation into the ledger file every turn.  Hook
            # handlers still receive the real objects; only the recorded
            # event carries this bounded summary.
            ledger_payload={
                "message_count": len(self.session.messages),
                "tool_count": len(tools or ()),
            },
        )
        if isinstance(pre_model, dict) and pre_model.get("block"):
            # A handler vetoed the pre_model phase: the bus-level block only
            # invalidates this turn's pre_model rewrite -- the request still
            # proceeds with the built-in request engineering (never a silent
            # stall), and the veto stays recorded on the ledger.
            logger.warning(
                "pre_model_request blocked by handler (%s) -- ignoring phase rewrite turn=%s",
                pre_model.get("block_reason", "unspecified"),
                self.session.turn_count,
            )
            pre_model = None
        t.pre_model = pre_model
        logger.info(
            "emit_pre_model_request done turn=%s (%.2fs)",
            self.session.turn_count,
            time.time() - _t_pm,
        )

        t.backend_messages = list(t.context_msgs)
        t.backend_tools = tools
        # Plugin context engineering (S6), per-turn: providers contribute
        # fresh message dicts before EVERY model call.  Runs BEFORE the
        # request-engineering block below so a plugin that replaces the
        # whole message list stays authoritative; provider output is
        # guarded, timeout-bounded and collected from both the agent host
        # and the shared registry host.
        await self._inject_plugin_context_messages(t)
        if pre_model and pre_model.get("modified_input"):
            # Plugins hold full request-engineering authority here: they
            # may replace the message list, reshape the tool payload, and
            # override backend call parameters (temperature, max_tokens,
            # ...).  Unknown keys are ignored so a stale plugin cannot
            # corrupt the request.
            mi = pre_model["modified_input"]
            if isinstance(mi, dict):
                if isinstance(mi.get("messages"), list):
                    t.backend_messages = mi["messages"]
                if isinstance(mi.get("tools"), list):
                    t.backend_tools = mi["tools"]
                if isinstance(mi.get("model_params"), dict):
                    # Only the safe parameter surface is honored: unknown
                    # keys are dropped so a plugin cannot crash backends
                    # with unsupported kwargs.
                    t.model_params_override = {
                        k: mi["model_params"][k]
                        for k in ("temperature", "max_tokens", "tool_choice")
                        if k in mi["model_params"]
                    }

        # tools 被降级关闭时, 把工具清单压缩成纯文本指令追加到 system prompt
        # 末尾 (前缀保持稳定), 让模型改用文本表达工具意图。同时更新
        # t.system_prompt, 使后续 request-overhead 估算反映这段新增文本。
        if not plan.use_tools:
            _tool_intent = tool_intent_fallback(_raw_tools)
            if _tool_intent:
                _append_to_system_prompt(t.backend_messages, _tool_intent)
                if t.system_prompt:
                    t.system_prompt = t.system_prompt + "\n\n" + _tool_intent

        # 截图投影：把会话历史中 tool 消息的 ``images`` 侧键展开为图片内容
        # 块，再统一搬进紧随其后的合成 user 消息（OpenAI 系原生接受
        # image_url 块，Google 的 _convert_messages 会转 inline_data，
        # Anthropic 由 backend 内的归一化处理）。顺序必须在下面的 vision
        # 降级之前：无 vision 的模型由 apply_to_messages 把剩余图片块
        # 替换为文本描述。
        t.backend_messages = expand_tool_images(t.backend_messages)
        t.backend_messages = relocate_tool_images(t.backend_messages)
        # Re-expand persisted ``file://`` image references: the transcript
        # keeps only the path so session JSON stays small, while every
        # request needs the inline payload.  No-op for live messages that
        # still carry their data URL.
        t.backend_messages = hydrate_image_paths(t.backend_messages)

        # 无 vision 的模型不再收到图片引用: 剥离并替换为文本描述。
        if not plan.use_vision:
            t.backend_messages = apply_to_messages(t.backend_messages, plan)

        # Inject evolution guidance and feedback into backend messages only
        # (not into self.session.messages) so they don't appear as user input in the UI,
        # don't cause tool duplication on subsequent turns, and -- critically --
        # don't end the agent prematurely.  Guidance is merged into the LAST user
        # message rather than appended as a NEW user turn, because a separate turn
        # tricks the model into responding to the guidance as if it were a fresh
        # instruction, often producing a text-only summary that hits the `return`
        # at the text-only-exit points below, terminating the entire agent loop.
        if self.session.turn_count > 0:
            guidance_parts: list[str] = []
            _evo_port = getattr(self, "evolution_port", None)
            if _evo_port is not None:
                # One merged recall: tool experience and user corrections
                # arrive through the same seam, so they are injected once.
                # Offloaded: the evolution port reads the memory graph and
                # distillation files synchronously; on the event loop that
                # stalls streaming for every other in-flight agent.
                guidance_parts.extend(
                    await asyncio.to_thread(_evo_port.recall, t.prompt[:300], limit=5)
                )
            reflex = getattr(self, "reflex", None)
            reflex_hint = reflex.get_improvement_context() if reflex is not None else ""
            # NOTE: meta self-awareness context is deliberately NOT injected
            # here.  The prompt phase (phases/prompt.py) surfaces it in the
            # system prompt as the authoritative path; adding it here as well
            # duplicated the block in every model call (system prompt AND
            # last user message).  Only query-conditioned per-turn hints
            # (experience/reflex) belong in this turn-scoped merge.
            if reflex_hint:
                guidance_parts.append(reflex_hint)

            if guidance_parts:
                guidance_msg = "\n\n".join(guidance_parts)
                append_to_last_user_message(
                    t.backend_messages, f"[SYSTEM GUIDANCE]\n{guidance_msg}"
                )

        advisor_note = ""
        advisor_seed: list[dict[str, Any]] = []
        _state_mgr = getattr(self, "_state_mgr", None)
        ws_tools = ((getattr(_state_mgr, "working_set", None) or {}).get("tools") or [])
        for item in ws_tools:
            if not isinstance(item, dict):
                continue
            semantics = item.get("semantics") if isinstance(item.get("semantics"), dict) else {}
            advisor_seed.append(
                {
                    "name": item.get("name", ""),
                    "semantics": {
                        "semantic_type": semantics.get("semantic_type", ""),
                        "cost_level": semantics.get("cost_level", ""),
                    },
                }
            )
        _advisor_runner = getattr(self, "_maybe_run_advisor_sub_agent", None)
        if callable(_advisor_runner):
            advisor_note = await _advisor_runner(t.prompt, advisor_seed)
        if advisor_note:
            # Shared helper (loop_stability.append_to_last_user_message) folds
            # the advisor sub-agent's guidance into the context without
            # mutating the original session message.
            append_to_last_user_message(t.backend_messages, f"[SUB-AGENT ADVICE]\n{advisor_note}")

        # 0. Standing-orders reminder: re-arm the binding pre-action
        #    constraints on the FIRST model call after a fresh user turn.
        #    Merged into the last user message (not a new turn) so it does
        #    not trigger a text-only exit or a spurious "fresh instruction"
        #    response.  Main agent only; sub-agents get their own briefing.
        if not t.standing_orders_injected and t.standing_orders_text:
            append_to_last_user_message(t.backend_messages, t.standing_orders_text)
            t.standing_orders_injected = True

        # ── Pre-API stability checks ────────────────────────────────
        # 1. Interrupt check: abort if the user cancelled
        if check_interrupt(self):
            logger.info("interrupt detected before API call turn=%d", self.session.turn_count)
            yield create_finish("cancelled")
            raise TurnExit()

        # 1. Mid-conversation system message injection: drain any queued
        #    system directives (stage transition, stuck recovery, dynamic
        #    policy) and append them as discrete ``role: system`` entries
        #    right after the base system prompt -- without rewriting the
        #    prefix, so the cached base prompt stays stable.
        _system_msgs = self._steer_queue.drain_system()
        t.injected_system_entries = []
        if _system_msgs:
            # Insert after the leading system message(s) but before the
            # user/assistant history.  ``backend_messages`` typically
            # starts with one system entry; we splice ours in after it.
            _insert_at = 0
            for _i, _m in enumerate(t.backend_messages):
                if _m.get("role") == "system":
                    _insert_at = _i + 1
                else:
                    break
            for _offset, _sm in enumerate(_system_msgs):
                _entry = {"role": "system", "content": _sm}
                t.backend_messages.insert(_insert_at + _offset, _entry)
                t.injected_system_entries.append(_entry)
            logger.info(
                "injected %d mid-conversation system message(s) turn=%d",
                len(_system_msgs),
                self.session.turn_count,
            )

        # 2. Steer injection: drain any queued /steer instructions
        t.steer_msgs = self._steer_queue.drain()
        t.steer_text = build_steer_injection(t.steer_msgs)
        if t.steer_text:
            t.backend_messages.append({"role": "user", "content": t.steer_text})
            logger.info(
                "injected %d steer instruction(s) turn=%d",
                len(t.steer_msgs),
                self.session.turn_count,
            )

        # 2b. Background sub-agent completion notices: deliver results to
        #     the parent model without waiting for a new user turn.
        _bg_notices = self.drain_background_notices()
        if _bg_notices:
            t.backend_messages.append({"role": "user", "content": "\n\n".join(_bg_notices)})
            logger.info(
                "injected %d background sub-agent completion notice(s) turn=%d",
                len(_bg_notices),
                self.session.turn_count,
            )

        # 3. Message repair: fix role alternation, surrogates, whitespace
        t.backend_messages = repair_messages(t.backend_messages)
        # 3b. Re-pair tool_call groups after repair so an assistant message
        # with tool_calls is always followed by matching tool results.
        t.backend_messages = self.compact_engine.sanitize(t.backend_messages)

        # 4. Per-turn context window / output slot
        t.context_window = self.backend.context_window_size()
        t.slot_budget = self._resolve_slot_budget()

        # 5. Thinking prefill (if enabled)
        t.thinking_prefill = build_thinking_prefill(
            t.prompt,
            enabled=self._thinking_prefill_enabled,
        )

        # Plugin llm_call gateway: bind a lazy gateway to this loop's live
        # backend on both plugin hosts (idempotent; rebinds when a
        # different loop takes over so backend swaps are honoured).
        try:
            from encre.kernel.services import (
                shared_plugin_registry_raw as _get_shared_plugin_registry_raw,
            )

            _llm_reg = _get_shared_plugin_registry_raw()
            from encre.plugins.host import plugin_hosts_for

            for _llm_host in plugin_hosts_for(_llm_reg):
                _existing_gw = getattr(_llm_host, "llm_gateway", None)
                if _existing_gw is None or getattr(_existing_gw, "_owner_loop", None) is not self:
                    _llm_host.llm_gateway = _make_llm_gateway(self)
        except Exception:
            logger.debug("llm gateway injection skipped", exc_info=True)

        t.response_text = ""
        t.backend_usage = None
        _t_chat = time.time()

        # Cached microcompact is a pipeline strategy: it registers tool
        # results and queues Anthropic cache_edits deletions.  Other
        # backends ignore the block, so only pay the cost when caching is
        # active this turn.
        try:
            _cache_edits_state = self._compaction_pipeline.cache_edits_stage(
                t.backend_messages,
                enabled=bool(self.config.enable_prompt_caching and plan.use_caching),
            )
        except Exception:
            _cache_edits_state = None
            logger.debug("pipeline stage failed", exc_info=True)

        logger.info(
            "calling backend.chat() turn=%s msgs=%s tools=%s",
            self.session.turn_count,
            len(t.backend_messages),
            bool(t.backend_tools),
        )
        _chat_first_event = True
        t.llm_span = DomainSpan(
            f"llm.{self.config.model}",
            span_kind="CLIENT",
            attributes={
                "llm.model": str(self.config.model),
                "llm.input_preview": str(t.backend_messages[0])[:200] if t.backend_messages else "",
                # OTel GenAI semantic conventions (chat operation).
                "gen_ai.operation.name": "chat",
                "gen_ai.request.model": str(self.config.model),
                "gen_ai.provider.name": str(
                    getattr(self.config, "backend_type", "")
                    or getattr(self.backend, "provider_name", "")
                    or "unknown"
                ),
                "gen_ai.conversation.id": str(self.session.id or ""),
            },
            session_id=self.session.id or "",
            turn=self.session.turn_count,
            emitter=getattr(self, "_emit_event", None),
        )
        t.llm_span.set_attribute("llm.turn", self.session.turn_count)
        self.recovery_engine.reset_for_new_turn()
        # Slot reservation: start with a small output budget and
        # escalate to the full budget only when the model hits the
        # limit ("max_tokens" or "length" finish reason).  This
        # encourages concise responses (~70% fit in 4K) while
        # allowing long outputs on demand.
        t.slot_finish_reason = "stop"
        # Fallback loop: retry with fallback model on rate-limit/overload
        _attempt_fallback = True
        t.error_consumed = False
        _model_attempt = 0
        while _attempt_fallback:
            _attempt_fallback = False
            _model_attempt += 1
            t.llm_span.set_attribute("attempt", _model_attempt)
            gateway: ModelPort = self._get_model_port(
                self.backend,
                model_info=self._resolve_capability_model_info(),
            )
            try:
                # Wrap the chat generator with a 120s timeout on the first event,
                # so a hanging API call (wrong key, no network, etc.) surfaces an
                # error rather than freezing the UI indefinitely.
                # Enable caching only when the user requested it AND the backend
                # reports it AND the capability plan allows it this turn.
                _enable_caching = (
                    self.config.enable_prompt_caching
                    and self.backend.supports_prompt_caching()
                    and plan.use_caching
                )
                _mpo = t.model_params_override or {}
                _schema_kw = (
                    {"output_schema": self._active_output_schema}
                    if getattr(self, "_active_output_schema", None) is not None
                    else {}
                )
                _cache_diag = getattr(self, "_prompt_cache_diag", None)
                if _cache_diag is not None:
                    try:
                        _cache_diag.before_request(t.backend_messages, t.backend_tools)
                    except Exception:
                        logger.debug("prompt cache diagnostics failed", exc_info=True)
                _chat_gen = gateway.stream(
                    messages=t.backend_messages,
                    tools=t.backend_tools,
                    max_tokens=int(_mpo.get("max_tokens", t.slot_budget)),
                    temperature=float(_mpo.get("temperature", 0.0)),
                    tool_choice=str(_mpo.get("tool_choice", "auto")),
                    stream=plan.use_streaming,
                    enable_caching=_enable_caching,
                    cache_edits_state=_cache_edits_state,
                    **_schema_kw,
                )
                # Journal the attempt BEFORE the first event so a crash
                # mid-stream leaves a persisted in-flight marker (the
                # idempotency ledger cannot see model calls).
                self.session.record_llm_attempt(
                    getattr(self.backend, "model", "") or getattr(self.config, "model", ""),
                    "in_flight",
                )
                async for event in self._chat_with_retry_notices(_chat_gen, timeout=120.0):
                    # A retry announcement is not model output: it must not mark
                    # the stream as started, and it has to reach the client
                    # unchanged so the turn reads as "still working" instead of
                    # stalled.
                    if isinstance(event, RetryObservation):
                        yield event
                        continue
                    if _chat_first_event:
                        logger.info(
                            "backend.chat() first event after %.1fs turn=%s",
                            time.time() - _t_chat,
                            self.session.turn_count,
                        )
                        _chat_first_event = False
                    if isinstance(event, BackendText):
                        text = event.text
                        # Inline community thinking-tag extraction.
                        # Splits text into text_delta (outside tags) and
                        # thinking_delta (inside tags), handling cross-event
                        # tags via t.think_buf / t.in_think state.

                        if t.in_think:
                            cm = _THINK_CLOSE.search(text)
                            if cm:
                                t.think_buf += text[: cm.start()]
                                if t.think_buf:
                                    if t.tool_seen:
                                        t.extra_thinking.append(t.think_buf)
                                        # Mirror into the cancel-rescue buffer
                                        # too: this thinking was streamed to
                                        # the client, so a cancel before the
                                        # intra-turn merge commits it must not
                                        # lose it.
                                        self._pending_stream_thinking.append(t.think_buf)
                                    else:
                                        t.thinking_parts.append(t.think_buf)
                                        self._pending_stream_thinking.append(t.think_buf)
                                    yield create_thinking_delta(t.think_buf)
                                t.think_buf = ""
                                t.in_think = False
                                text = text[cm.end() :]
                            else:
                                t.think_buf += text
                                text = ""
                        while text:
                            om = _THINK_OPEN.search(text)
                            if om:
                                before = text[: om.start()]
                                if before:
                                    if t.tool_seen:
                                        if not t.in_extra:
                                            t.in_extra = True
                                            yield create_assistant_boundary()
                                        t.extra_text.append(before)
                                        self._pending_stream_text.append(before)
                                    else:
                                        t.text_parts.append(before)
                                        self._pending_stream_text.append(before)
                                    yield create_text_delta(before)
                                t.in_think = True
                                t.think_buf = ""
                                text = text[om.end() :]
                                cm = _THINK_CLOSE.search(text)
                                if cm:
                                    think = text[: cm.start()]
                                    if think:
                                        if t.tool_seen:
                                            t.extra_thinking.append(think)
                                            self._pending_stream_thinking.append(think)
                                        else:
                                            t.thinking_parts.append(think)
                                            self._pending_stream_thinking.append(think)
                                        yield create_thinking_delta(think)
                                    t.in_think = False
                                    text = text[cm.end() :]
                                else:
                                    t.think_buf = text
                                    text = ""
                            else:
                                if text:
                                    if t.tool_seen:
                                        if not t.in_extra:
                                            t.in_extra = True
                                            yield create_assistant_boundary()
                                        t.extra_text.append(text)
                                        self._pending_stream_text.append(text)
                                    else:
                                        t.text_parts.append(text)
                                        self._pending_stream_text.append(text)
                                    yield create_text_delta(text)
                                text = ""
                        t.turn_events += 1

                    elif isinstance(event, BackendThinking):
                        self._record_thinking_block(t, event.text)
                        if event.signature_delta:
                            # Anthropic closes the block with a signature --
                            # it must be replayed verbatim with the block
                            # text or the next request 400s.
                            t._sig_buf += event.signature_delta
                            if t.thinking_blocks:
                                t.thinking_blocks[-1]["signature"] = t._sig_buf
                        if t.tool_seen:
                            if not t.in_extra:
                                t.in_extra = True
                                yield create_assistant_boundary()
                            t.extra_thinking.append(event.text)
                            self._pending_stream_thinking.append(event.text)
                            yield create_thinking_delta(event.text)
                        else:
                            t.thinking_parts.append(event.text)
                            self._pending_stream_thinking.append(event.text)
                            yield create_thinking_delta(event.text)
                        t.turn_events += 1

                    elif isinstance(event, BackendToolCallDelta):
                        t.tool_seen = True
                        if t.in_extra:
                            idx = event.index
                            # If this tool index was already being accumulated
                            # in tool_call_buffers before _in_extra, keep
                            # appending there instead of creating a duplicate
                            # in _extra_buffers.
                            if idx in t.tool_call_buffers:
                                buf = t.tool_call_buffers[idx]
                                if event.key == "name":
                                    buf["name"] += event.value
                                elif event.key == "arguments":
                                    buf["arguments"] += event.value
                            else:
                                if idx not in t.extra_buffers:
                                    t.extra_buffers[idx] = {"id": "", "name": "", "arguments": ""}
                                buf = t.extra_buffers[idx]
                                if event.key == "name":
                                    buf["name"] += event.value
                                elif event.key == "arguments":
                                    buf["arguments"] += event.value
                        else:
                            idx = event.index
                            if idx not in t.tool_call_buffers:
                                t.tool_call_buffers[idx] = {"id": "", "name": "", "arguments": ""}
                            buf = t.tool_call_buffers[idx]
                            if event.key == "name":
                                buf["name"] += event.value
                            elif event.key == "arguments":
                                buf["arguments"] += event.value
                            yield create_tool_call_delta(
                                id=f"call_{t.tool_id_token}_{idx}",
                                key=event.key,
                                value=event.value,
                            )
                        t.turn_events += 1

                    elif isinstance(event, BackendToolCall):
                        t.tool_seen = True
                        if t.in_extra:
                            # Check if this tool already exists in tool_call_buffers
                            # (accumulated from deltas before _in_extra) and update
                            # in-place to avoid duplicates.
                            found = False
                            for _existing_idx, buf in t.tool_call_buffers.items():
                                if buf["id"] == event.id or (
                                    not buf["id"] and buf["name"] == event.name
                                ):
                                    buf["id"] = event.id or buf["id"]
                                    buf["name"] = event.name
                                    buf["arguments"] = event.arguments
                                    found = True
                                    break
                            if not found:
                                for _existing_idx, buf in t.extra_buffers.items():
                                    if buf["id"] == event.id or (
                                        not buf["id"] and buf["name"] == event.name
                                    ):
                                        buf["id"] = event.id or buf["id"]
                                        buf["name"] = event.name
                                        buf["arguments"] = event.arguments
                                        found = True
                                        break
                            if not found:
                                idx = len(t.extra_buffers)
                                t.extra_buffers[idx] = {
                                    "id": event.id,
                                    "name": event.name,
                                    "arguments": event.arguments,
                                }
                        else:
                            # Update existing buffer entry (from deltas) if present;
                            # otherwise create a new one.
                            found = False
                            _streaming_call_idx = -1
                            for _existing_idx, buf in t.tool_call_buffers.items():
                                if buf["id"] == event.id or (
                                    not buf["id"] and buf["name"] == event.name
                                ):
                                    buf["id"] = event.id or buf["id"]
                                    buf["name"] = event.name
                                    buf["arguments"] = event.arguments
                                    found = True
                                    _streaming_call_idx = _existing_idx
                                    break
                            if not found:
                                _streaming_call_idx = len(t.tool_call_buffers)
                                t.tool_call_buffers[_streaming_call_idx] = {
                                    "id": event.id,
                                    "name": event.name,
                                    "arguments": event.arguments,
                                }
                            # Streaming tool execution: pre-execute allowed
                            # read-only tools in background while the model
                            # continues generating output.  Write/shell tools
                            # and tools with runtime-state side effects
                            # (manage discovers/unlocks tools and installs new
                            # ones, agent spawns sub-agents, question waits on
                            # user input) run in the normal post-streaming
                            # phase so an abandoned/retried attempt can never
                            # leave an unrecorded side effect behind.
                            if (
                                self.config.enable_streaming_tool_execution
                                and not self.goal_mode_active
                                and not self._cancelled()
                                and self._should_pre_execute_streaming(
                                    event.name, event.arguments,
                                )
                            ):
                                _sc_client = f"call_{t.tool_id_token}_{_streaming_call_idx}"
                                self._streaming_tool_clients.add(_sc_client)
                                if _sc_client not in self._streaming_tool_results:
                                    _sc_epoch = int(
                                        getattr(self, "_streaming_tool_epoch", 0)
                                    )
                                    _stream_task = asyncio.create_task(
                                        self._pre_execute_in_background(
                                            _sc_client,
                                            event.name,
                                            event.arguments,
                                            epoch=_sc_epoch,
                                        )
                                    )
                                    self._streaming_tool_tasks.add(_stream_task)

                    elif isinstance(event, BackendFinish):
                        # Capture token usage from the backend
                        if event.usage:
                            t.backend_usage = event.usage
                            t.last_backend_usage = event.usage
                            cache_event = self._emit_prompt_cache_report(
                                event.usage,
                                estimated_tokens=count_message_tokens(t.backend_messages),
                            )
                            if cache_event is not None:
                                yield cache_event
                        t.slot_finish_reason = event.reason
                        # Settle the attempt journal: the model call reached
                        # a finish frame, so its output is on record.
                        self.session.record_llm_attempt(
                            getattr(self.backend, "model", "") or getattr(self.config, "model", ""),
                            "ok",
                        )

                    elif isinstance(event, BackendError):
                        await self.hook_system.emit_error(Exception(event.error), "backend_error")
                        await self.hook_system.emit_backend_error(
                            event.error, self.config.backend_type
                        )
                        # Raise so the generic except handler below catches this
                        # and continues the session instead of killing it.
                        raise ModelCallError(
                            ModelErrorObservation.from_backend_error(event)
                        )

            except Exception as exc:
                from encre.errors import AgentError

                # build_tombstone_messages is imported at module top
                # level from encre.loop.stability (the module that
                # actually defines it).  Do NOT re-import it from
                # recovery_loop -- that module does not define it and
                # the import would raise ImportError whenever this
                # fallback path runs.
                # Build structured error from the model gateway taxonomy.
                _observation = gateway.observe_error(exc)
                _agent_err = AgentError(
                    message=_observation.message,
                    code=_observation.error_code,
                    retryable=_observation.retryable,
                    retry_after=_observation.retry_after,
                    details=_observation.details,
                )
                # Settle the attempt journal as failed so a crash right here
                # (or a retry loop cut short by a process death) is visible
                # to the startup reconciliation.
                self.session.record_llm_attempt(
                    getattr(self.backend, "model", "") or getattr(self.config, "model", ""),
                    "failed",
                    error=format_backend_error(exc),
                )
                decision = self.recovery_engine.decide_model(
                    exc,
                    error_code=_agent_err.code,
                    config=self.config,
                    compact_engine=self.compact_engine,
                    session=self.session,
                    backend=self.backend,
                    system_prompt=t.system_prompt or "",
                    tool_call_buffers=t.tool_call_buffers,
                    turn_count=self.session.turn_count,
                )

                # Plugin recovery engineering: an ``on_error`` handler may
                # override the built-in decision via
                # ``{"modified_input": {"recovery_action": "<member>"}}``.
                # Unknown member names are ignored (fail-safe) so a stale
                # plugin cannot derail recovery.
                _plugin_err = await self.hook_system.emit_error(exc, "backend_chat_exception")
                if isinstance(_plugin_err, dict):
                    _act_name = (
                        str((_plugin_err.get("modified_input") or {}).get("recovery_action", ""))
                        .strip()
                        .upper()
                    )
                    _override = getattr(RecoveryAction, _act_name, None) if _act_name else None
                    if _override is not None:
                        decision = RecoveryDecision(
                            action=_override,
                            error_code=_agent_err.code.value,
                            error_category=_agent_err.category.value,
                            detail=f"plugin recovery override: {_act_name}",
                        )
                        logger.info(
                            "plugin override -> %s turn=%s",
                            _act_name,
                            self.session.turn_count,
                        )

                if self._cancelled():
                    # Cancel short-circuit: a cancelled turn must not run any
                    # retry-family branch below (reactive compact, model
                    # fallback with its pool-recycle wait, server/network
                    # backoff, unknown-error retry).  If partial output
                    # already streamed, keep it and let the normal post-stream
                    # path commit it; otherwise end the turn as cancelled.
                    if t.text_parts or t.thinking_parts or t.tool_call_buffers:
                        logger.info(
                            "cancel keeps partial output, skips retry turn=%d",
                            self.session.turn_count,
                        )
                        continue
                    yield create_finish("cancelled")
                    raise TurnExit() from None

                if decision.action == RecoveryAction.COMPACT_CONTINUE:
                    # Reactive compact: compress session and retry
                    _notice_id = ""
                    try:
                        # Compact retry budget: a denied spend aborts the
                        # compaction attempt (mirrors a compaction failure)
                        # instead of looping.
                        if not self.recovery_engine.budget.try_spend("compact"):
                            raise RuntimeError("compact retry budget exhausted")
                        # Authoritative pass: bump the epoch so any in-flight
                        # background compaction discards its result.
                        self._compact_epoch += 1
                        context_msgs = self.session.get_context_messages()
                        est = count_message_tokens(context_msgs)
                        # Notice identity + anchor shared by the live
                        # indicator and the persisted notice.
                        _notice_id, _anchor_id = compact_notice_anchor(context_msgs)
                        _anchor_message_id, _anchor_segment_index = compact_notice_position(
                            self.session.messages, _anchor_id,
                        )
                        # Signal the frontend: the failed (overflowed) attempt
                        # stops here and compression takes over visibly.
                        yield CompactStarting(
                            notice_id=_notice_id,
                            anchor_id=_anchor_id,
                            anchor_message_id=_anchor_message_id,
                            anchor_segment_index=_anchor_segment_index,
                        )
                        compacted = await self.compact_engine.compact(
                            copy.deepcopy(context_msgs),
                            backend=self.backend,
                            turn_count=self.session.turn_count,
                            system_prompt=t.system_prompt or "",
                            enable_caching=self.config.enable_prompt_caching,
                            session_id=self.session.id or "",
                            force=True,
                            tools=t.backend_tools or t.tools,
                        )
                        if compacted is not None:
                            # Apply the compacted view, persist the divider,
                            # refresh usage, and REBUILD the live messages so
                            # this retry sends the compressed context instead
                            # of the overflowing one it just failed on.
                            _upto = max(
                                (m.get("seq_in_branch", -1) for m in context_msgs),
                                default=-1,
                            )
                            self._apply_compaction_result(
                                t,
                                context_msgs,
                                compacted,
                                upto=_upto,
                                notice_id=_notice_id,
                                anchor_id=_anchor_id,
                                old_tokens=est,
                                rebuild_live=True,
                            )
                            yield CompactNotification(
                                old_count=len(context_msgs),
                                new_count=len(compacted),
                                old_tokens=est,
                                new_tokens=count_message_tokens(compacted),
                                notice_id=_notice_id,
                                anchor_id=_anchor_id,
                                anchor_message_id=_anchor_message_id,
                                anchor_segment_index=_anchor_segment_index,
                            )
                            logger.info(
                                "compact succeeded turn=%d, continuing without error",
                                self.session.turn_count,
                            )
                            self._has_attempted_reactive_compact = True
                            t.llm_span.set_attribute("llm.reactive_compact", "succeeded")
                            t.llm_span.end()
                            if self._state is not None:
                                self._state.transitions.record(
                                    TurnTransition.REACTIVE_COMPACT,
                                    turn=self.session.turn_count,
                                    detail="context overflow",
                                )
                            if self.memory_system is not None:
                                try:
                                    self.memory_system.refresh()
                                except Exception:
                                    logger.warning(
                                        "memory refresh failed", exc_info=True
                                    )
                            continue
                        else:
                            # Compaction was a no-op: dismiss the indicator.
                            yield CompactFailed(
                                reason="no compaction applied", notice_id=_notice_id
                            )
                    except Exception as _ce:
                        logger.warning(
                            "compact failed turn=%d: %s", self.session.turn_count, _ce
                        )
                        yield CompactFailed(reason=str(_ce), notice_id=_notice_id)

                if decision.action == RecoveryAction.FALLBACK_CONTINUE:
                    # Model fallback: the pool's own list order (sequential
                    # mode) or a shuffled pick (random mode), restricted to
                    # the target model ids when one was configured (gateway
                    # adapter / automation job) and skipping rate-limited
                    # models that are still cooling down.
                    original_model = self.config.model
                    # Cycle state is keyed by the provider-qualified identity:
                    # the same model_id can be served by several providers, and
                    # excluding the bare id would drop the healthy namesake
                    # too (or cool down an endpoint that was never hit).
                    from encre.config import model_pool_key

                    _active_cfg = self.config.get_active_model()
                    original_key = (
                        model_pool_key(_active_cfg)
                        if _active_cfg is not None and _active_cfg.model_id == original_model
                        else original_model
                    )
                    if original_key:
                        self._fallback_tried.add(original_key)
                    # Rate-limited models cool down before the pool may
                    # touch them again: -1 = unlimited (out until the cycle
                    # is reset), 0 = no cooldown, N = N milliseconds.
                    _cooldown_ms = int(getattr(self.config, "model_pool_cooldown_ms", -1))
                    if decision.error_category == "rate_limit" and original_key:
                        if _cooldown_ms < 0:
                            self._pool_cooldowns[original_key] = float("inf")
                            logger.info(
                                "cooldown %s unlimited (rate limit)", original_model
                            )
                        elif _cooldown_ms > 0:
                            self._pool_cooldowns[original_key] = time.time() + _cooldown_ms / 1000.0
                            logger.info(
                                "cooldown %s for %dms (rate limit)",
                                original_model,
                                _cooldown_ms,
                            )
                    candidates = self.config.resolve_model_candidates(
                        self._fallback_tried,
                        cooldowns=self._pool_cooldowns,
                    )
                    if not candidates:
                        # Every pool model is tried-and-cooling.  -1 (default)
                        # keeps retrying (5s rounds, bounded by the per-turn
                        # budget), 0 retries immediately, N > 0 waits N ms.
                        # Each round clears the cycle state and starts from
                        # the top (the model that just failed stays excluded).
                        _recycle_raw = int(getattr(self.config, "model_pool_recycle_wait_ms", -1))
                        _recycle_ms = 5000 if _recycle_raw < 0 else _recycle_raw
                        if _recycle_ms > 0:
                            logger.info(
                                "pool exhausted -- recycle wait %dms turn=%d",
                                _recycle_ms,
                                self.session.turn_count,
                            )
                            yield self._announce_retry(
                                scope="server",
                                attempt=1,
                                delay_ms=_recycle_ms,
                                message="pool recycle wait",
                            )
                            import asyncio as _aio_r

                            await _aio_r.sleep(_recycle_ms / 1000.0)
                        else:
                            logger.info(
                                "pool exhausted -- immediate recycle turn=%d",
                                self.session.turn_count,
                            )
                        self._fallback_tried.clear()
                        self._pool_cooldowns.clear()
                        if original_key:
                            self._fallback_tried.add(original_key)
                        candidates = self.config.resolve_model_candidates(
                            self._fallback_tried,
                            cooldowns=self._pool_cooldowns,
                        )
                    if not candidates:
                        logger.warning(
                            "no more fallback models available after %s", original_model
                        )
                        decision = RecoveryDecision(
                            RecoveryAction.RELEASE,
                            error_code=_agent_err.code.value,
                            error_category=_agent_err.category.value,
                            detail="no fallback models",
                        )
                        # fall through to RELEASE handling below
                        t.llm_span.set_attribute("llm.error", str(exc))
                        t.llm_span.end()
                        await self.hook_system.emit_error(exc, "backend_chat_exception")
                        await self.hook_system.emit_backend_error(
                            str(exc), type(self.backend).__name__ if self.backend else "unknown"
                        )
                        err_msg = format_backend_error(exc)
                        yield create_finish(
                            "error",
                            error=err_msg,
                            error_code=_agent_err.code.value,
                            error_category=_agent_err.category.value,
                        )
                        raise TurnExit() from None
                    _next = candidates[0]
                    fallback_model = _next.model_id
                    fallback_backend_type = _next.backend_type or self.config.backend_type
                    logger.info(
                        "switching from %s to %s due to: %s",
                        original_model,
                        fallback_model,
                        exc,
                    )
                    self._active_fallback_model = fallback_model
                    self._active_fallback_backend_type = fallback_backend_type
                    t.llm_span.set_attribute("llm.fallback", f"{original_model}->{fallback_model}")
                    t.llm_span.end()
                    # Emit an internal switch event so the dispatch layer refreshes the
                    # context gauge and model selector; no transcript notice is
                    # recorded or persisted for model switches.
                    yield ModelSwitch(
                        from_model=original_model,
                        to_model=fallback_model,
                        reason=str(exc),
                        source="pool",
                    )
                    if t.tool_call_buffers:
                        _tombstones = build_tombstone_messages(
                            t.tool_call_buffers,
                            f"model fallback: {exc}",
                            reasoning_content="".join(t.thinking_parts),
                        )
                        for _ts in _tombstones:
                            self.session.add_message(
                                _ts["role"],
                                _ts.get("content", ""),
                                tool_call_id=_ts.get("tool_call_id"),
                                name=_ts.get("name"),
                                is_error=_ts.get("is_error", False),
                                tool_calls=_ts.get("tool_calls"),
                                reasoning_content=_ts.get("reasoning_content"),
                            )
                        t.tool_call_buffers.clear()
                    from encre.backend import create_backend

                    fallback_backend = create_backend(
                        fallback_backend_type,
                        model=fallback_model,
                        base_url=_next.base_url or self.config.base_url,
                        api_key=_next.api_key or self.config.api_key,
                        thinking_config=self._thinking_config,
                        # The fallback model may have a different context
                        # window (e.g. 1M primary -> 256K fallback); the
                        # compaction thresholds must follow immediately.
                        context_window=getattr(_next, "context_window", 0) or 0,
                        protocol=getattr(_next, "protocol", "") or "",
                    )
                    self.backend = fallback_backend
                    # Update active_model_index so the frontend selector reflects the switch
                    # Match on the qualified identity first: several providers
                    # can expose the same model_id, and matching by id alone
                    # would point the indicator at a namesake on another
                    # provider (wrong endpoint/credentials next turn).
                    _next_key = model_pool_key(_next)
                    _fallback_idx = next(
                        (
                            i
                            for i, _m in enumerate(self.config.models)
                            if model_pool_key(_m) == _next_key
                        ),
                        next(
                            (
                                i
                                for i, _m in enumerate(self.config.models)
                                if _m.model_id == fallback_model
                            ),
                            self.config.active_model_index,
                        ),
                    )
                    self.config.active_model_index = _fallback_idx
                    # Refresh the flat config fields (self.model /
                    # backend_type / api_key / context_window kwargs) onto
                    # the fallback model.  Without this ``self.config.model``
                    # keeps reporting the ORIGINAL model, so the NEXT failure
                    # in this turn excludes the wrong id from
                    # ``_fallback_tried`` and ``candidates[0]`` re-picks the
                    # model that just failed -- the pool cycles in place on
                    # one dead model instead of advancing.
                    self.config.apply_active_model()
                    # The tombstones above already recorded the failed model's
                    # half-emitted tool calls in the session; everything else it
                    # streamed is discarded so the fallback answer is not
                    # prefixed with the dead model's partial text.
                    self._discard_failed_attempt(t)
                    _attempt_fallback = True
                    if self._state is not None:
                        self._state.transitions.record(
                            TurnTransition.MODEL_FALLBACK,
                            turn=self.session.turn_count,
                            detail=f"{original_model} -> {fallback_model}",
                        )
                    # Announce the switch: the turn visibly restarts on another
                    # model, and without this the user only sees the output
                    # begin again from nothing.
                    yield self._announce_retry(
                        scope="model",
                        attempt=1,
                        delay_ms=0,
                        message=f"{original_model} -> {fallback_model}",
                    )
                    continue

                if decision.action == RecoveryAction.RETRY:
                    import asyncio as _aio

                    _retry_kind = "server" if "server" in decision.detail else "network"
                    _retry_count_attr = (
                        "_server_retry_count" if _retry_kind == "server" else "_network_retry_count"
                    )
                    # Announce the wait before taking it -- that wait is exactly
                    # the "why is nothing happening?" window the user should not
                    # be left guessing about.
                    yield self._announce_retry(
                        scope=_retry_kind,
                        attempt=int(getattr(self.recovery_engine, _retry_count_attr, 0)) + 1,
                        delay_ms=int(decision.delay * 1000),
                        message=str(decision.detail or ""),
                    )
                    await _aio.sleep(decision.delay)
                    logger.info(
                        "%s error -- retried after %.1fs delay turn=%d",
                        _retry_kind,
                        decision.delay,
                        self.session.turn_count,
                    )
                    # Fresh attempt: drop what the failed one streamed so the
                    # retry's output is not concatenated onto it.
                    self._discard_failed_attempt(t)
                    _attempt_fallback = True
                    if self._state is not None:
                        self._state.transitions.record(
                            TurnTransition.NETWORK_RETRY,
                            turn=self.session.turn_count,
                            detail=f"{decision.delay}s delay retry",
                        )
                    continue

                if decision.action == RecoveryAction.CONTINUE:
                    # Unknown / uncategorised failure with one attempt still in
                    # reserve (UNKNOWN_ERROR_RETRY_LIMIT).  Retry it for real by
                    # re-entering the fallback loop.  The previous code fell out
                    # of the loop instead (``_attempt_fallback`` was left False),
                    # so the documented "one silent retry" never happened: the
                    # turn then finished with a bare ``stop`` frame -- no output,
                    # no error, nothing for the user or the caller to act on.
                    if t.text_parts or t.thinking_parts or t.tool_call_buffers:
                        # Part of a response already reached the client.  Re-issuing
                        # the call would superimpose a second copy on the same
                        # assistant message, so surface the failure instead.
                        decision = RecoveryDecision(
                            RecoveryAction.RELEASE,
                            error_code=_agent_err.code.value,
                            error_category=_agent_err.category.value,
                            detail="unknown error after partial output",
                        )
                    else:
                        self._discard_failed_attempt(t)
                        _attempt_fallback = True
                        if self._state is not None:
                            self._state.transitions.record(
                                TurnTransition.UNKNOWN_ERROR,
                                turn=self.session.turn_count,
                                detail=decision.detail,
                            )
                        logger.warning(
                            "unknown error -- retrying (%s) turn=%d error=%s",
                            decision.detail,
                            self.session.turn_count,
                            format_backend_error(exc),
                        )
                        continue

                if decision.action == RecoveryAction.CONSUMED:
                    # The orchestrator deliberately withheld the error instead
                    # of surfacing it (per-turn recovery budget exhausted).
                    # Flag the turn so the post-stream phase does not mistake
                    # the resulting empty output for a lazy model and inject a
                    # "please respond" nudge on top of a dead backend.
                    t.error_consumed = True
                    if self._state is not None:
                        self._state.transitions.record(
                            TurnTransition.ERROR_CONSUMED,
                            turn=self.session.turn_count,
                            detail=decision.detail,
                        )
                    logger.warning(
                        "error withheld -- ending turn quietly turn=%d error=%s",
                        self.session.turn_count,
                        format_backend_error(exc),
                    )
                    continue

                # RecoveryAction.RELEASE — surface to user
                t.llm_span.set_attribute("llm.error", str(exc))
                t.llm_span.end()
                await self.hook_system.emit_error(exc, "backend_chat_exception")
                await self.hook_system.emit_backend_error(
                    str(exc), type(self.backend).__name__ if self.backend else "unknown"
                )
                err_msg = format_backend_error(exc)
                yield create_finish(
                    "error",
                    error=err_msg,
                    error_code=_agent_err.code.value,
                    error_category=_agent_err.category.value,
                )
                _last_ui = -1
                for _j in range(len(self.session.messages) - 1, -1, -1):
                    if self.session.messages[_j].get("role") == "user":
                        _last_ui = _j
                        break
                _cur_asst = None
                for _j in range(_last_ui + 1, len(self.session.messages)):
                    if self.session.messages[_j].get("role") == "assistant":
                        _cur_asst = self.session.messages[_j]
                        break
                if _cur_asst is not None:
                    _cur_asst["errorMessage"] = err_msg
                    _cur_asst["errorCode"] = _agent_err.code.value
                    _c = _cur_asst.get("content", "")
                    if isinstance(_c, str):
                        _cur_asst["content"] = _c + f"\n\n[Backend API Error]\n{err_msg}"
                else:
                    self.session.add_message(
                        "assistant",
                        f"[Backend API Error]\n{err_msg}",
                        errorMessage=err_msg,
                        errorCode=_agent_err.code.value,
                        segments=[{"kind": "text", "text": f"[Backend API Error]\n{err_msg}"}],
                    )
                if self._state is not None:
                    self._state.transitions.record(
                        TurnTransition.ERROR,
                        turn=self.session.turn_count,
                        detail=err_msg[:200],
                    )
                logger.info(
                    "stored backend error on assistant msg turn=%s, exiting",
                    self.session.turn_count,
                )
                raise TurnExit() from None
            else:
                if self._cancelled():
                    # The stream was cut short by cancel(): persist the
                    # partial output already streamed, emit the cancelled
                    # finish and exit the run immediately.
                    logger.info(
                        "backend stream cut short by cancel turn=%d",
                        self.session.turn_count,
                    )
                    self._finalize_cancelled_turn()
                    yield create_finish("cancelled")
                    raise TurnExit() from None
                logger.info(
                    "backend.chat() completed in %.1fs turn=%s events=%s",
                    time.time() - _t_chat,
                    self.session.turn_count,
                    t.turn_events,
                )
                # Record token usage on the LLM span when the backend provided it
                if t.backend_usage:
                    t.llm_span.set_attribute(
                        "llm.token_count.prompt", t.backend_usage.get("input_tokens", 0)
                    )
                    t.llm_span.set_attribute(
                        "llm.token_count.completion", t.backend_usage.get("output_tokens", 0)
                    )
                    t.llm_span.set_attribute(
                        "gen_ai.usage.input_tokens", t.backend_usage.get("input_tokens", 0)
                    )
                    t.llm_span.set_attribute(
                        "gen_ai.usage.output_tokens", t.backend_usage.get("output_tokens", 0)
                    )
                t.llm_span.set_attribute(
                    "gen_ai.response.finish_reasons",
                    [str(t.slot_finish_reason or "stop")],
                )
                t.llm_span.set_attribute(
                    "gen_ai.response.model",
                    str(getattr(self.backend, "model", "") or self.config.model),
                )
                t.llm_span.end()

        # Post-model hook
        t.response_text = "".join(t.text_parts)
        await self.hook_system.emit_post_model_response(t.response_text, len(t.tool_call_buffers))

# Patterns for community-standard thinking / CoT tags
_THINK_OPEN = re.compile(r"<(think|thought|thinking|reasoning|analysis)>|\[internal\]")
_THINK_CLOSE = re.compile(r"</(think|thought|thinking|reasoning|analysis)>|\[/internal\]")


def _make_llm_gateway(loop: Any) -> Any:
    """Build the plugin ``llm_call`` gateway bound to a loop's live backend.

    Returns an async ``(messages, *, max_tokens=None, system=None) -> str``
    that streams the loop's *current* backend and collects assistant text.
    Captures the loop rather than the backend instance so fallback swaps
    are honoured automatically.  The ``_owner_loop`` marker lets the model
    phase rebind idempotently when a different loop takes over the hosts.
    """
    async def gateway(
        messages: list[dict[str, Any]],
        *,
        max_tokens: int | None = None,
        system: str | None = None,
    ) -> str:
        backend = getattr(loop, "backend", None)
        if backend is None:
            raise RuntimeError("no active backend")
        config = getattr(loop, "config", None)
        model_gateway: ModelPort = loop._get_model_port(
            backend,
            model_name=str(getattr(config, "model", "") or ""),
        )
        return await model_gateway.complete(
            list(messages),
            max_tokens=max_tokens,
            system=system,
        )

    gateway._owner_loop = loop
    return gateway


def _append_to_system_prompt(messages: list[dict[str, Any]], suffix: str) -> None:
    """把 ``suffix`` 追加到消息列表首条 system 消息的末尾。

    追加而非前置, 保证 system prompt 的既有前缀完全不变, 从而不破坏 prompt
    caching 的缓存前缀语义。若列表中没有 system 消息, 则插入一条新的 system
    消息作为首元素。
    """
    for index, message in enumerate(messages):
        if message.get("role") == "system":
            existing = message.get("content")
            if not isinstance(existing, str):
                existing = "" if existing is None else str(existing)
            messages[index] = {**message, "content": existing + "\n\n" + suffix}
            return
    messages.insert(0, {"role": "system", "content": suffix})


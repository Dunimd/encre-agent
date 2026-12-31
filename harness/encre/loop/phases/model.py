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

__doc__ = """Model phase: prepare the backend request and stream one model slot.

Extracted verbatim from the original monolithic ``_run_impl``.  Contains the
per-turn tool-payload refresh, the ``pre_model_request`` phase-bus emission,
evolution/advisor/standing-orders message merging, the pre-API stability
checks (interrupt, mid-conversation system injection, steer injection, message
repair, token-pressure compact, thinking prefill,
cache-edits registration), the streaming ``backend.chat()`` loop with inline
thinking-tag extraction, and the unified error recovery (reactive compact,
model fallback, retry, consume, release).
"""


import contextlib
from typing import Any

from encre.backends.model_profiles import ModelProfile, resolve_model_profile
from encre.backends.registry import ModelInfo, resolve_model_info
from encre.logging_config import get_logger
from encre.loop.phase_api import (
    LoopPhase,
    PhaseContext,
    PhaseResult,
)
from encre.loop.turn_ctx import TurnContext
from encre.loop.turn_state.transition import TurnTransition

logger = get_logger(__name__)


from encre.loop.phases.model_phase import (  # noqa: F401
    ModelTurnMixin,
    _THINK_CLOSE,
    _THINK_OPEN,
    _append_to_system_prompt,
    _make_llm_gateway,
)

class PhaseModelMixin(ModelTurnMixin):
    """Backend request preparation and streaming for one turn."""

    def _record_thinking_block(self, t: TurnContext, text: str) -> None:
        """Append thinking text to the open thinking block.

        A block opens on the first non-empty thinking event after the
        previous block was closed by its signature (or at turn start), so
        blocks stay aligned with the signatures the server emitted.
        """
        if not text:
            return
        if not t.thinking_blocks or t.thinking_blocks[-1].get("signature"):
            t.thinking_blocks.append({"text": "", "signature": ""})
        t.thinking_blocks[-1]["text"] += text

    def _discard_failed_attempt(self, t: TurnContext) -> None:
        """Drop the streaming state left behind by a failed backend attempt.

        Every recovery action that re-issues ``backend.chat()`` -- the
        unknown-error retry, the network/server backoff retry and the model
        fallback -- starts a brand new attempt, but the turn context still
        holds the buffers the failed attempt filled.  Left in place they get
        concatenated with the retry's output: duplicated text in the
        assistant message and, worse, tool calls the failed model only half
        emitted would be materialised and actually executed.

        ``turn_events`` is deliberately *not* reset: it counts the events
        this turn really emitted (diagnostic, turn-scoped), not per-attempt
        output.
        """
        t.text_parts = []
        t.thinking_parts = []
        t.extra_text = []
        t.extra_thinking = []
        t.tool_call_buffers.clear()
        t.extra_buffers.clear()
        # Invalidate streaming pre-execution tasks and their cached results
        # from the failed attempt: the retry reuses the same turn-local tool
        # ids, so a late result from attempt N would otherwise be consumed as
        # attempt N+1's result (or the same side-effecting tool executed
        # twice concurrently).
        self._reset_streaming_tool_state(cancel=True)
        t.tool_seen = False
        t.in_extra = False
        t.think_buf = ""
        t.in_think = False
        # Block-level thinking capture restarts on every attempt: a fresh
        # response re-emits its own blocks and signatures.
        t.thinking_blocks = []
        t._sig_buf = ""
        t.slot_finish_reason = "stop"
        t.backend_usage = None
        # Also drop the partial content kept for the cancel-persistence path
        # (see LoopSupportMixin): if the user cancels after a retry, only the
        # live attempt's tail belongs in the session.
        self._pending_stream_text = []
        self._pending_stream_thinking = []

    async def _inject_plugin_context_messages(self, t: TurnContext) -> None:
        """Merge plugin context-provider messages into ``t.backend_messages``.

        Plugin providers are COMPLEMENTARY to the built-in context
        assembly: the built-in pipeline produces the base request (session
        history + prompt) and every registered provider contributes extra
        fresh message dicts that are merged on top before this model call.
        Neither side replaces the other.

        Providers may live on the agent's host or the shared registry host
        depending on which activation path ran; collect from both and
        de-duplicate by identity.  Every call is guarded and timeout-bounded
        on the host side -- a failing provider degrades to no injection.

        Args:
            t: The shared turn context (backend_messages updated in place).

        Returns:
            None.
        """
        try:
            from encre.kernel.services import (
                shared_plugin_registry_raw as _get_shared_plugin_registry_raw,
            )

            _plugin_registry = _get_shared_plugin_registry_raw()
        except Exception:
            return
        _plugin_hosts = []
        _agent_host = getattr(_plugin_registry, "agent_host", None)
        if _agent_host is not None:
            _plugin_hosts.append(_agent_host)
        _shared_host = getattr(_plugin_registry, "host", None)
        if _shared_host is not None and _shared_host not in _plugin_hosts:
            _plugin_hosts.append(_shared_host)
        if not _plugin_hosts:
            return
        _extra_msgs: list[dict] = []
        _seen_ids: set[int] = set()
        for _ph in _plugin_hosts:
            try:
                _msgs = await _ph.collect_context_messages(
                    {
                        "prompt": t.prompt,
                        "session_id": self.session.id or "",
                        "turn": getattr(self.session, "turn_count", 0),
                    }
                )
            except Exception:
                logger.debug("plugin context provider failed", exc_info=True)
                continue

            for _m in _msgs:
                if id(_m) not in _seen_ids:
                    _seen_ids.add(id(_m))
                    _extra_msgs.append(_m)
        if _extra_msgs:
            t.backend_messages = [*t.backend_messages, *_extra_msgs]


    def _resolve_capability_model_info(self) -> ModelInfo | None:
        """解析当前 backend 对应的 :class:`ModelInfo`。

        优先按 backend 暴露的模型名查询 registry (未注册时退回 provider 级
        默认值); 聚合型 backend (router / failover)不暴露 ``model``, 此时回退
        到 ``config.model``。当两者都拿不到模型名、或解析过程出现任何异常时返回
        ``None``, 由 :func:`compute_plan` 走保守默认。
        """
        backend = getattr(self, "backend", None)
        model_name = getattr(backend, "model", "") or getattr(self.config, "model", "") or ""
        if not model_name:
            return None
        provider: str | None = None
        provider_fn = getattr(backend, "provider_name", None)
        if callable(provider_fn):
            try:
                provider = str(provider_fn() or "") or None
            except Exception:
                provider = None
        try:
            return resolve_model_info(str(model_name), provider)
        except Exception:
            return None

    def _model_profile(self) -> ModelProfile:
        """当前模型的 :class:`ModelProfile`（带缓存，模型切换时自动失效）。

        以 backend 暴露模型名 + 用户显式 ``capabilities["tier"]`` 为缓存键；
        二者任一变化即重新解析，因此无需在热切换路径上手动清理。解析本身
        绝不抛异常（见 :mod:`encre.backends.model_profiles`）。
        """
        model_info = self._resolve_capability_model_info()
        name = str(getattr(model_info, "name", "") or "") or str(
            getattr(self.backend, "model", "") or getattr(self.config, "model", "") or ""
        )
        capabilities: dict[str, Any] = {}
        try:
            capabilities = dict(getattr(self.config.get_active_model(), "capabilities", {}) or {})
        except Exception:
            capabilities = {}
        cache_key = (name.lower(), str(capabilities.get("tier", "") or ""))
        cached = getattr(self, "_model_profile_memo", None)
        if cached is not None and cached[0] == cache_key:
            return cached[1]
        profile = resolve_model_profile(
            model_info,
            model_id=name,
            backend_type=str(getattr(self.config, "backend_type", "") or ""),
            capabilities=capabilities,
        )
        self._model_profile_memo = (cache_key, profile)
        return profile

    def _try_tier_escalation(self, reason: str) -> bool:
        """卡死的弱模型兜底: 把会话升级到用户池里的更高档模型继续跑。

        仅当当前模型解析为 light 档时由调用方触发。候选 = 用户在
        ``config.models`` 里自己配置的、解析后 tier 非 light 的其他模型
        （strong 优先，其次 standard）-- 绝不发明模型，只使用已配置的。
        每个会话最多升级一次（防乒乓）。镜像 API-error fallback 的切换
        机制（backend + active_model_index），并广播 tier_escalation 事件
        供前端提示"已为你切换更强的模型"。

        Returns:
            True 表示已切换、本轮应继续；False 表示无可升级候选。
        """
        if getattr(self, "_tier_escalated", False):
            return False
        profile = self._model_profile()
        if not profile.is_light:
            return False
        from encre.backends.model_profiles import ModelTier, resolve_model_profile

        current = str(getattr(self.backend, "model", "") or self.config.model or "")
        best: tuple[int, Any] | None = None
        for m in list(getattr(self.config, "models", []) or []):
            mid = str(getattr(m, "model_id", "") or "")
            if not mid or mid == current:
                continue
            try:
                p = resolve_model_profile(
                    None,
                    model_id=mid,
                    capabilities=getattr(m, "capabilities", None) or {},
                )
            except Exception:
                continue
            if p.tier is ModelTier.LIGHT:
                continue
            rank = 0 if p.tier is ModelTier.STRONG else 1
            if best is None or rank < best[0]:
                best = (rank, m)
        if best is None:
            logger.warning(
                "escalation requested but no non-light model in pool (%s)", reason
            )
            return False
        _next = best[1]
        try:
            from encre.backend import create_backend

            fallback_backend = create_backend(
                getattr(_next, "backend_type", "") or self.config.backend_type,
                model=_next.model_id,
                base_url=_next.base_url or self.config.base_url,
                api_key=_next.api_key or self.config.api_key,
                thinking_config=self._thinking_config,
                context_window=getattr(_next, "context_window", 0) or 0,
                protocol=getattr(_next, "protocol", "") or "",
                capabilities=getattr(_next, "capabilities", None),
                extra_headers=getattr(_next, "headers", None) or None,
            )
        except Exception:
            logger.warning("escalation backend creation failed", exc_info=True)
            return False

        self.backend = fallback_backend
        self.config.active_model_index = next(
            (i for i, _m in enumerate(self.config.models) if _m.model_id == _next.model_id),
            self.config.active_model_index,
        )
        self._tier_escalated = True
        # Give the stronger model a clean detection window so the old
        # model's loop history cannot instantly re-halt the turn.
        with contextlib.suppress(Exception):
            self._recent_tool_names.clear()
            self._guardrail_call_counts.clear()
        logger.warning(
            "escalated light model %s -> %s (%s)", current, _next.model_id, reason
        )
        try:
            from encre.contracts.events import new_envelope

            self.events.publish(
                new_envelope(
                    "tier_escalation",
                    session_id=self.session.id or "",
                    payload={
                        "from_model": current,
                        "to_model": _next.model_id,
                        "reason": reason,
                        "turn": self.session.turn_count,
                    },
                )
            )
        except Exception:
            logger.debug("tier_escalation publish failed", exc_info=True)
        if self._state is not None:
            self._state.transitions.record(
                TurnTransition.TIER_ESCALATION,
                turn=self.session.turn_count,
                detail=f"{current} -> {_next.model_id}: {reason}",
            )
        return True

    def _publish_capability_degraded(self, plan: Any) -> None:
        """把降级决策发布到全局事件主干, 供审计/排障。

        ``self.event_bus`` 不可用时静默降级, 绝不因观测失败中断模型调用。
        """
        try:
            from encre.contracts.events import new_envelope

            self.events.publish(
                new_envelope(
                    "capability_degraded",
                    session_id=self.session.id or "",
                    payload={
                        "model": getattr(self.backend, "model", "") or "",
                        "plan": {
                            "use_tools": plan.use_tools,
                            "use_vision": plan.use_vision,
                            "use_caching": plan.use_caching,
                            "use_streaming": plan.use_streaming,
                        },
                        "reasons": dict(plan.reasons),
                    },
                )
            )
        except Exception:
            logger.debug("capability_degraded publish failed", exc_info=True)


class ModelPhase(LoopPhase):
    """Turn-scoped phase: backend request preparation and model streaming.

    Wraps :meth:`PhaseModelMixin._phase_model` -- the exact code the runner
    used to call second inside every turn iteration.  A :class:`TurnExit`
    raised deep inside the streaming loop propagates unchanged; the pipeline
    driver translates it into the historical immediate run exit.
    """

    name = "model"

    async def run(self, ctx: PhaseContext) -> PhaseResult:
        await self._stream_through(ctx, self._loop._phase_model(ctx.turn))
        return PhaseResult.continue_()

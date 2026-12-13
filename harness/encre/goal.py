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

"""Evaluator-driven goal policy for Encre.

:class:`EncreGoalRunner` is deliberately a policy/controller, not an execution
runtime. It renders the goal prompt, asks a (typically cheaper) evaluator model
whether the stated criteria were met, and feeds the verdict into the next
attempt. It never builds an :class:`~encre.loop.EncreLoop` or an
:class:`~encre.session.EncreSession`; every attempt runs through an injected
:class:`GoalTurnExecutor`.

The default executor, :class:`DelegationGoalExecutor`, submits a
:class:`~encre.contracts.delegation.DelegationRequest` to the single
:class:`~encre.delegation.engine.DelegationEngine`. That engine owns the
durable claim, fence, lease and heartbeat in the harness ExecutionKernel, so a
goal attempt is recovered, fenced and cancelled like every other delegated
unit of work. The executor only folds the child's event stream into the text
and verification evidence the evaluator judges.

:class:`EncreGoalLoop` is the agent-facing wrapper: it enforces the input
guards and resolves the agent's delegation engine at execution time.
"""

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any

from encre.backend import create_backend
from encre.backends.base import BaseBackend
from encre.config import EncreConfig
from encre.contracts.delegation import DelegationRequest, DelegationStatus
from encre.logging_config import get_logger
from encre.modes.mode_profiles import AgentMode
from encre.prompts.loader import PromptLoader
from encre.utils.text import extract_json_object
from encre.utils.types import (
    TextDelta,
    ToolProgress,
    ToolResult,
)

# Tools whose outcomes count as verification evidence for the goal evaluator.
_VERIFY_EVIDENCE_TOOLS = frozenset({"test_run", "lint_format", "lsp", "bash", "powershell"})

logger = get_logger("encre.goal")


class GoalStatus(Enum):
    """Lifecycle states of a goal-driven execution run."""

    PENDING = auto()
    IN_PROGRESS = auto()
    SUCCESS = auto()
    FAILED = auto()
    TIMEOUT = auto()
    MAX_ATTEMPTS = auto()


@dataclass
class GoalDefinition:
    """A verifiable goal for autonomous execution."""
    description: str
    success_criteria: str  # e.g. "All tests pass", "Zero TypeScript errors"
    max_attempts: int = 20
    timeout_seconds: int = 3600  # 1 hour
    evaluator_model: str = ""  # Defaults to config model, can use cheaper one
    evaluator_provider: str = ""  # Defaults to config backend_type


@dataclass
class GoalResult:
    status: GoalStatus
    summary: str = ""
    attempts: int = 0
    elapsed_seconds: float = 0.0
    final_output: str = ""
    milestones: list[str] = field(default_factory=list)


@dataclass
class GoalEvent:
    """Events emitted during goal-driven execution."""
    status: GoalStatus
    attempt: int = 0
    message: str = ""


@dataclass
class GoalTurn:
    """One attempt's output plus the evidence the evaluator judges.

    ``evidence`` holds ``(tool_name, passed, snippet)`` entries for the
    verification tools (tests, lint, type-check, shell). ``error`` is set when
    the delegated execution did not complete normally.
    """

    output: str = ""
    evidence: list[tuple[str, bool, str]] = field(default_factory=list)
    error: str = ""


_loader = PromptLoader()


class DelegationGoalExecutor:
    """Execute one goal attempt through the single delegation engine.

    The engine owns the durable execution record for the attempt; this class
    never spawns an agent itself and never touches the ExecutionKernel
    directly. It only forwards the prompt, applies the mode, and folds the
    child's streamed events into a :class:`GoalTurn` for the controller.
    """

    def __init__(self, delegation: Any) -> None:
        """Store the agent loop's delegation engine.

        Args:
            delegation: The ``DelegationEngine`` exposed by ``EncreLoop``.
        """
        self._delegation = delegation

    async def run_turn(
        self,
        prompt: str,
        *,
        mode: AgentMode | str | None = None,
    ) -> GoalTurn:
        """Run ``prompt`` as one delegated attempt and fold its events."""
        output: list[str] = []
        evidence: list[tuple[str, bool, str]] = []
        # Tool-name -> tool_name pairing context, reset per attempt so a stale
        # tool name from a previous attempt can never be attributed to a fresh
        # tool result. ``ToolResult`` lacks a tool name; the preceding
        # ``ToolProgress`` carries it under the same client id.
        progress_ctx: dict[str, str] = {}

        async def _on_event(event: Any) -> None:
            if isinstance(event, TextDelta):
                output.append(event.text)
            elif isinstance(event, ToolResult):
                output.append(f"\n[Tool: {event.content[:500]}]")
                ev_tool = progress_ctx.get(f"tool_name:{event.id}", "")
                if ev_tool in _VERIFY_EVIDENCE_TOOLS and event.content:
                    evidence.append(
                        (ev_tool, not event.is_error, event.content[:600]),
                    )
            elif isinstance(event, ToolProgress):
                ev_prog_tool = getattr(event, "tool_name", "") or ""
                if ev_prog_tool:
                    progress_ctx[f"tool_name:{event.id}"] = ev_prog_tool

        result = await self._delegation.delegate(
            DelegationRequest(
                prompt=prompt,
                event_callback=_on_event,
                mode=mode,
                origin_metadata={
                    "surface": "goal",
                    "description": prompt[:200],
                },
            )
        )
        text = "".join(output)
        if not text:
            text = result.content
        error = ""
        if result.status in (DelegationStatus.FAILED, DelegationStatus.CANCELLED):
            error = result.error or result.content or f"delegation {result.status.value}"
        return GoalTurn(output=text, evidence=evidence, error=error)


class EncreGoalRunner:
    """Policy/controller for evaluator-driven goal execution.

    Runs a goal with progress evaluation:
    1. An injected turn executor works on the goal.
    2. After each attempt, an evaluator model checks if the goal is met.
    3. If not met, feedback is injected and the agent tries again.
    4. If met -> success. If max attempts -> failure.

    Execution itself is not this class's responsibility: it never constructs a
    loop or session. Callers wire a :class:`GoalTurnExecutor`; the default
    wiring in :class:`EncreGoalLoop` uses :class:`DelegationGoalExecutor`.
    """

    # Prompt for the evaluator model
    EVALUATOR_SYSTEM_PROMPT = _loader.load("goal_evaluator", category="goal")

    def __init__(
        self,
        config: EncreConfig,
        executor: Any = None,
    ) -> None:
        """Create a goal policy/controller.

        Args:
            config: Configuration used to build the evaluator backend.
            executor: Optional turn executor used by :meth:`run`. It must
                expose ``async run_turn(prompt, *, mode) -> GoalTurn``.
        """
        self.config = config
        self.executor = executor

    def _make_evaluator_backend(self, goal: GoalDefinition) -> BaseBackend:
        """Build the backend used for goal evaluation.

        Uses the goal's explicit ``evaluator_provider``/``evaluator_model`` when
        given; otherwise it reuses the configured provider and model.

        There is deliberately no per-provider "cheap model" table here: which
        model a provider offers is provider data owned by the product catalog,
        and a harness-local copy drifts the moment a provider renames or retires
        its small model. Callers that want a cheaper judge pin
        ``GoalDefinition.evaluator_model`` explicitly.

        Args:
            goal: The goal whose evaluator settings should be applied.

        Returns:
            A configured :class:`~encre.backends.base.BaseBackend` instance.
        """
        provider = goal.evaluator_provider or self.config.backend_type
        model = goal.evaluator_model or self.config.model
        _sampling = self.config.active_model_sampling_overrides()
        # A stale sampling copy persisted inside backend_kwargs must not
        # shadow the explicit values.
        _bk = {k: v for k, v in self.config.backend_kwargs.items() if k not in self.config._SAMPLING_KEYS}
        return create_backend(
            provider,
            api_key=self.config.api_key,
            base_url=self.config.base_url,
            model=model,
            **_sampling,
            **_bk,
        )

    async def run(
        self,
        goal: GoalDefinition,
        on_attempt: Callable[[GoalEvent], None] | None = None,
        mode: AgentMode | str | None = None,
        executor: Any = None,
    ) -> GoalResult:
        """Drive ``goal`` to a verdict through an injected turn executor.

        Args:
            goal: The definition to drive.
            on_attempt: Optional observer called after each attempt.
            mode: Agent mode forwarded to the executor.
            executor: Per-call executor override; falls back to the executor
                injected at construction.

        Returns:
            The terminal :class:`GoalResult`.

        Raises:
            RuntimeError: When no turn executor is available.
        """
        active_executor = executor or self.executor
        if active_executor is None:
            raise RuntimeError(
                "Goal execution needs a turn executor; pass "
                "DelegationGoalExecutor(loop.delegation) or another executor."
            )

        start_time = time.time()
        result = GoalResult(status=GoalStatus.IN_PROGRESS)

        evaluator = self._make_evaluator_backend(goal)

        # Build the initial prompt with goal context
        goal_prompt = self._build_goal_prompt(goal)

        full_trace: list[str] = []
        current_feedback: str = ""
        previous_output: str = ""

        for attempt in range(1, goal.max_attempts + 1):
            elapsed = time.time() - start_time
            if elapsed > goal.timeout_seconds:
                result.status = GoalStatus.TIMEOUT
                result.elapsed_seconds = elapsed
                result.attempts = attempt
                result.summary = f"Timed out after {elapsed:.0f}s ({attempt} attempts)"
                return result

            # Build the prompt for this attempt. Each attempt is an isolated
            # delegation, so the previous attempt's output and the evaluator's
            # feedback carry the continuity that a shared session would.
            if attempt == 1:
                prompt = goal_prompt
            else:
                prior = previous_output[-5000:] if len(previous_output) > 5000 else previous_output
                prompt = (
                    f"[CONTINUING]\nGoal not yet met. Feedback: {current_feedback}\n\n"
                    f"Previous attempt output:\n{prior}\n\n"
                    f"Please continue working on the goal. Focus on what's missing.\n"
                    f"Goal: {goal.description}\n"
                    f"Success criteria: {goal.success_criteria}"
                )

            turn = await active_executor.run_turn(prompt, mode=mode)
            turn_text = turn.output
            if turn.error:
                turn_text = (
                    f"{turn_text}\n[execution error: {turn.error}]"
                    if turn_text
                    else f"[execution error: {turn.error}]"
                )
            previous_output = turn_text
            full_trace.append(f"--- Attempt {attempt} ---\n{turn_text}")

            if on_attempt:
                on_attempt(GoalEvent(
                    status=GoalStatus.IN_PROGRESS,
                    attempt=attempt,
                    message=turn_text[:300],
                ))

            # Evaluate: did we achieve the goal?  Evidence-based: the evaluator
            # sees concrete test/lint/build outcomes, not just narrative.
            eval_result = await self._evaluate(
                evaluator,
                goal,
                full_trace,
                turn.evidence,
            )

            if eval_result.get("met"):
                result.status = GoalStatus.SUCCESS
                result.attempts = attempt
                result.elapsed_seconds = time.time() - start_time
                result.final_output = turn.output
                result.summary = eval_result.get("reasoning", "Goal achieved.")
                if eval_result.get("milestone"):
                    result.milestones.append(eval_result["milestone"])
                if on_attempt:
                    on_attempt(GoalEvent(
                        status=GoalStatus.SUCCESS,
                        attempt=attempt,
                        message=result.summary,
                    ))
                return result

            current_feedback = eval_result.get("feedback", "Goal not yet met. Continue.")

            # If confidence is very low and we're past half attempts, warn
            confidence = eval_result.get("confidence", 0.0)
            if confidence < 0.2 and attempt > goal.max_attempts // 2:
                current_feedback += (
                    f"\nWARNING: Progress confidence is very low ({confidence:.0%}). "
                    "Consider a different approach."
                )

        result.status = GoalStatus.MAX_ATTEMPTS
        result.attempts = goal.max_attempts
        result.elapsed_seconds = time.time() - start_time
        result.summary = f"Reached max attempts ({goal.max_attempts}) without meeting the goal."
        if on_attempt:
            on_attempt(GoalEvent(
                status=GoalStatus.MAX_ATTEMPTS,
                attempt=goal.max_attempts,
                message=result.summary,
            ))
        return result

    def _build_goal_prompt(self, goal: GoalDefinition) -> str:
        """Render the initial goal prompt from the goal's template.

        Substitutes the goal's description, success criteria and attempt budget
        into the ``goal_prompt`` template (category ``"goal"``) loaded via the
        prompt loader, producing the first-turn instruction the agent sees.

        Args:
            goal: The goal providing the template variables.

        Returns:
            The fully rendered goal prompt string.
        """
        return _loader.load_with_context(
            "goal_prompt", category="goal",
            description=goal.description,
            success_criteria=goal.success_criteria,
            max_attempts=goal.max_attempts,
        )

    async def _evaluate(
        self,
        evaluator: BaseBackend,
        goal: GoalDefinition,
        trace: list[str],
        verify_evidence: list[tuple[str, bool, str]] | None = None,
    ) -> dict[str, Any]:
        """Ask the evaluator model to check if the goal has been met.

        Evidence-based: besides the execution trace, the evaluator receives the
        concrete verification outcomes (test / lint / typecheck / shell results
        with pass-fail flags) so it can judge *delivery* rather than the model's
        self-reported confidence.
        """
        trace_text = "\n".join(trace[-5:])  # Last 5 attempts
        if len(trace_text) > 8000:
            trace_text = trace_text[-8000:]

        evidence_text = ""
        if verify_evidence:
            lines = []
            for tool, passed, content in verify_evidence[-20:]:
                status = "PASS" if passed else "FAIL"
                snippet = content.replace("\n", " ")[:200]
                lines.append(f"- {tool}: {status} -- {snippet}")
            if lines:
                evidence_text = "\n".join(lines)

        eval_prompt = (
            f"Goal: {goal.description}\n\n"
            f"Success Criteria: {goal.success_criteria}\n\n"
            f"Agent Execution Trace:\n{trace_text}\n\n"
        )
        if evidence_text:
            eval_prompt += (
                f"Verification Evidence (tool outcomes from this attempt):\n"
                f"{evidence_text}\n\n"
            )
        eval_prompt += (
            "Has the goal been met according to the success criteria? "
            "Reply with JSON only. Base your verdict on the verification "
            "evidence first: if the success criteria require passing tests / "
            "types / lint and the evidence shows failures or is absent, the "
            "goal is NOT met regardless of what the trace claims."
        )

        messages = [
            {"role": "system", "content": self.EVALUATOR_SYSTEM_PROMPT},
            {"role": "user", "content": eval_prompt},
        ]

        try:
            full_response: str = ""
            async for event in evaluator.chat(
                messages=messages,
                max_tokens=1024,
                temperature=0.0,
                enable_caching=False,
            ):
                from encre.utils.types import BackendText
                if isinstance(event, BackendText):
                    full_response += event.text
                elif hasattr(event, "error"):
                    break

            # Parse JSON from response
            parsed = extract_json_object(full_response)
            if parsed is not None:
                return parsed
            return {"met": False, "confidence": 0.0, "reasoning": "Could not parse evaluator response", "feedback": full_response[:500]}

        except json.JSONDecodeError as e:
            logger.warning(f"Could not parse evaluator JSON response (first 200 chars): {full_response[:200]}")
            return {"met": False, "confidence": 0.0, "reasoning": f"Evaluator JSON parse error: {e}", "feedback": "Continue."}
        except Exception as e:
            logger.error(f"Evaluator request failed: {e}", exc_info=True)
            return {"met": False, "confidence": 0.0, "reasoning": f"Evaluator error: {e}", "feedback": "Continue."}


class EncreGoalLoop:
    """Agent-facing goal wrapper that supplies the delegation executor.

    Usage:
        agent = EncreAgent(config)
        goal_loop = EncreGoalLoop(agent)
        result = await goal_loop.execute(
            description="Implement user authentication",
            success_criteria="Login endpoint works with JWT tokens, tests pass",
        )

    The wrapper owns no execution machinery. It validates inputs and resolves
    the agent loop's single delegation engine at ``execute()`` time, so
    construction stays a pure description step.
    """

    def __init__(
        self,
        agent: Any,
        description: str = "",
        success_criteria: str = "",
        max_attempts: int = 20,
        timeout_seconds: int = 3600,
    ) -> None:
        self.agent = agent
        self._description = description
        self._success_criteria = success_criteria
        self._max_attempts = max_attempts
        self._timeout_seconds = timeout_seconds
        self.runner = EncreGoalRunner(agent.config)

    def _delegation_engine(self) -> Any:
        """Return the agent loop's delegation engine, the only execution entry."""
        loop = getattr(self.agent, "loop", None)
        delegation = getattr(loop, "delegation", None)
        if delegation is None:
            raise RuntimeError(
                "EncreGoalLoop requires an agent whose loop exposes a "
                "delegation engine."
            )
        return delegation

    async def execute(
        self,
        description: str = "",
        success_criteria: str = "",
        max_attempts: int = 20,
        timeout_seconds: int = 3600,
        evaluator_model: str = "",
        evaluator_provider: str = "",
        on_progress: Callable[[GoalEvent], None] | None = None,
    ) -> GoalResult:
        description = description or self._description
        success_criteria = success_criteria or self._success_criteria
        if not description or not success_criteria:
            raise ValueError("description and success_criteria are required.")
        goal = GoalDefinition(
            description=description,
            success_criteria=success_criteria,
            max_attempts=max_attempts or self._max_attempts,
            timeout_seconds=timeout_seconds or self._timeout_seconds,
            evaluator_model=evaluator_model,
            evaluator_provider=evaluator_provider,
        )
        return await self.runner.run(
            goal,
            on_attempt=on_progress,
            mode=getattr(self.agent, "mode", None),
            executor=DelegationGoalExecutor(self._delegation_engine()),
        )

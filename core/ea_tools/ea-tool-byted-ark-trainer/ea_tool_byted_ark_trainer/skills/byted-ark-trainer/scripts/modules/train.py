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

"""
Training utilities for the ARK trainer CLI: model evaluation and RFT
training-data collection.

`evaluate_command` runs an async best-of-N evaluation over a dataset using
caller-supplied rollout and grader plugins, and `rft_data_collect_command`
distills reusable training samples out of the evaluation output. Tool
definitions needed by Function-Calling samples are resolved from an explicit
tools file or from the rollout plugin.
"""

import asyncio
import importlib.util
import inspect
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List
from dataclasses import dataclass, field

from encre.pluginapi.system import get_logger, setup_logging

logger = get_logger(__name__)

# SDK imports needed for the rollout proxy types
from ark_sdk.core.plugin.rollout.proxy import InferenceProxy, Mode


@dataclass
class EvalConfig:
    """Evaluation configuration.

    Note: the evaluated model name, endpoint ID, and custom model ID are
    **not** configured here. They are decided by the ``model=`` argument the
    rollout function passes to `chat.completions.create()`. Before running
    evaluate, edit the model field inside rollout.py to the target model.
    """

    n_rollouts: int = 8
    max_concurrency: int = 15
    batch_size: int = 15

    # Model endpoint and key used by InferenceProxy
    model_service: Dict = field(
        default_factory=lambda: {
            "base_url": "https://ark.cn-beijing.volces.com/api/v3",
            "api_key": os.environ.get("ARK_API_KEY", ""),
        }
    )

    # Grader list carried in the config object
    graders: List[Dict] = field(default_factory=list)

    # Rollout plugin reference used by the config
    rollout: Dict = field(
        default_factory=lambda: {"python_func": "rollout:rollout_func", "envs": {}}
    )


def load_dataset(dataset_path: str) -> List[Dict]:
    """
    Load a dataset from a JSON or JSONL file.

    Args:
        dataset_path: Path to the dataset file

    Returns:
        List of data samples
    """
    data = []
    path = Path(dataset_path)

    if not path.exists():
        raise FileNotFoundError(f"Dataset file not found: {dataset_path}")

    # Try loading as JSON
    try:
        with open(dataset_path, "r", encoding="utf-8") as f:
            content = json.load(f)
            if isinstance(content, list):
                data = content
            else:
                data = [content]
        return data
    except json.JSONDecodeError:
        pass

    # Load as JSONL
    with open(dataset_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                data.append(json.loads(line))
            except json.JSONDecodeError as e:
                logger.warning('Failed to parse line: %s', e)

    return data


def load_rollout_function(rollout_path: str):
    """
    Load the rollout function from a Python file.

    Args:
        rollout_path: Path to the rollout function file

    Returns:
        Rollout function
    """
    path = Path(rollout_path)

    if not path.exists():
        raise FileNotFoundError(f"Rollout file not found: {rollout_path}")

    # Make the file's own directory importable for its local imports
    sys.path.insert(0, str(path.parent))

    # Load the file directly so same-stem modules elsewhere cannot shadow it
    spec = importlib.util.spec_from_file_location(f"_ark_rollout_{path.stem}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load rollout module from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    # Prefer functions carrying a rollout decorator marker
    rollout_functions = []
    for attr_name in dir(module):
        attr = inspect.getattr_static(module, attr_name)
        if callable(attr):
            # Test for the rollout marker attributes directly
            if (
                hasattr(attr, "_is_rollout")
                or hasattr(attr, "_is_single_rollout")
                or hasattr(attr, "_is_group_rollout")
            ):
                rollout_functions.append((attr_name, attr))
            # Also accept a wrapper around a decorated function
            elif hasattr(attr, "__wrapped__"):
                # The wrapped object carries the rollout marker
                wrapped = inspect.getattr_static(attr, "__wrapped__")
                if (
                    hasattr(wrapped, "_is_rollout")
                    or hasattr(wrapped, "_is_single_rollout")
                    or hasattr(wrapped, "_is_group_rollout")
                ):
                    rollout_functions.append((attr_name, attr))

    if len(rollout_functions) == 1:
        logger.info("Found rollout function '%s' via decorator", rollout_functions[0][0])
        return rollout_functions[0][1]
    elif len(rollout_functions) > 1:
        function_names = [name for name, _ in rollout_functions]
        raise AttributeError(
            f"Multiple rollout functions found in {rollout_path}: {', '.join(function_names)}. "
            f"Please ensure only one function is decorated with @rollout, @single_rollout, or @group_rollout."
        )

    # Last resort: resolve the rollout by its conventional name
    if hasattr(module, "rollout_func"):
        return getattr(module, "rollout_func")
    elif hasattr(module, "rollout"):
        return getattr(module, "rollout")
    else:
        raise AttributeError(
            f"No rollout function found in {rollout_path}. Please ensure either:\n"
            f"1. A function is decorated with @rollout, @single_rollout, or @group_rollout, OR\n"
            f"2. A function named 'rollout_func' or 'rollout' exists in the file."
        )


def load_grader_function(grader_path: str):
    """
    Load the grader function from a Python file.

    Args:
        grader_path: Path to the grader function file

    Returns:
        Grader function
    """
    path = Path(grader_path)

    if not path.exists():
        raise FileNotFoundError(f"Grader file not found: {grader_path}")

    # Make the file's own directory importable for its local imports
    sys.path.insert(0, str(path.parent))

    # Load the file directly so same-stem modules elsewhere cannot shadow it
    spec = importlib.util.spec_from_file_location(f"_ark_grader_{path.stem}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load grader module from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    # Prefer functions carrying a grader decorator marker
    grader_functions = []
    for attr_name in dir(module):
        attr = inspect.getattr_static(module, attr_name)
        if callable(attr):
            # Test for the grader marker attributes directly
            if (
                hasattr(attr, "_is_grader")
                or hasattr(attr, "_is_single_grader")
                or hasattr(attr, "_is_group_grader")
            ):
                grader_functions.append((attr_name, attr))
            # Also accept a wrapper around a decorated function
            elif hasattr(attr, "__wrapped__"):
                # The wrapped object carries the grader marker
                wrapped = inspect.getattr_static(attr, "__wrapped__")
                if (
                    hasattr(wrapped, "_is_grader")
                    or hasattr(wrapped, "_is_single_grader")
                    or hasattr(wrapped, "_is_group_grader")
                ):
                    grader_functions.append((attr_name, attr))

    if len(grader_functions) == 1:
        logger.info("Found grader function '%s' via decorator", grader_functions[0][0])
        return grader_functions[0][1]
    elif len(grader_functions) > 1:
        function_names = [name for name, _ in grader_functions]
        raise AttributeError(
            f"Multiple grader functions found in {grader_path}: {', '.join(function_names)}. "
            f"Please ensure only one function is decorated with @grader, @single_grader, or @group_grader."
        )

    # Last resort: resolve the grader by its conventional name
    if hasattr(module, "grader_func"):
        return getattr(module, "grader_func")
    elif hasattr(module, "grader"):
        return getattr(module, "grader")
    elif hasattr(module, "reward_func"):
        return getattr(module, "reward_func")
    else:
        raise AttributeError(
            f"No grader function found in {grader_path}. Please ensure either:\n"
            f"1. A function is decorated with @grader, @single_grader, or @group_grader, OR\n"
            f"2. A function named 'grader_func', 'grader', or 'reward_func' exists in the file."
        )


class BONEvaluator:
    """
    Best of N (BON) Evaluator

    Evaluates a model using multiple rollouts per sample and calculates:
    - BON (Best of N): Proportion with at least one correct rollout
    - AON (All of N): Proportion with all rollouts correct
    - AvgN (Average N): Average accuracy across all rollouts
    """

    def __init__(self, config: EvalConfig):
        self.config = config

    async def evaluate(
        self,
        dataset: List[Dict],
        rollout_func,
        grader_func,
        output_dir: str = "./eval_output",
    ) -> Dict[str, Any]:
        """
        Run BON evaluation with async concurrency.

        Args:
            dataset: List of data samples
            rollout_func: Rollout function (async)
            grader_func: Grader function (async)
            output_dir: Output directory for results

        Returns:
            Dictionary with BON, AON, AvgN scores and detailed results
        """

        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        n_rollouts = self.config.n_rollouts
        max_concurrency = self.config.max_concurrency

        logger.info('Starting BON evaluation with %s samples, %s rollouts each', len(dataset), n_rollouts)
        logger.info('Max concurrency: %s', max_concurrency)

        # Limits how many rollouts run at once
        sem = asyncio.Semaphore(max_concurrency)

        # Final results, indexed by sample order
        results = [None] * len(dataset)  # Pre-sized so sample order is stable

        async def run_single_rollout(
            sample_idx: int, sample: Dict, rollout_idx: int
        ) -> Dict:
            """Run a single rollout and grade the result."""
            async with sem:  # Hold the semaphore for the duration of this rollout
                try:
                    # SDK types are imported locally so this helper stays light
                    from ark_sdk.types.pipeline_plugin.rollout import (
                        ChatCompletionSample,
                        Trajectory,
                    )

                    # Build the chat sample the proxy expects
                    if "messages" in sample:
                        chat_sample = ChatCompletionSample(
                            messages=sample["messages"], extra=sample.get("extra", {})
                        )
                    else:
                        chat_sample = ChatCompletionSample(**sample)

                    # Proxy carries the conversation to the model endpoint
                    proxy = InferenceProxy(
                        chat_sample,
                        url=self.config.model_service["base_url"],
                        jwt_token=self.config.model_service["api_key"],
                        mode=Mode.Inference,
                    )

                    # Ask the model for one completion
                    resp = await rollout_func({}, proxy, chat_sample)

                    # Score the produced trajectory
                    trajectory = Trajectory(
                        messages=proxy.messages,
                        usage=proxy.usage,
                        finish_reason=proxy.finish_reason,
                        extra=resp.extra if resp else {},
                    )
                    grader_res = await grader_func({}, chat_sample, [trajectory])
                    reward = (
                        grader_res.rewards[0]
                        if grader_res and grader_res.rewards
                        else 0
                    )

                    is_correct = reward == 1.0 or reward == 1

                    # Flatten every conversation message into a JSON-friendly dict.
                    messages_data = []
                    for msg in proxy.messages:
                        if hasattr(msg, "model_dump"):
                            msg_dict = msg.model_dump()
                        elif isinstance(msg, dict):
                            msg_dict = msg.copy()
                        else:
                            msg_dict = {
                                "role": getattr(msg, "role", ""),
                                "content": getattr(msg, "content", ""),
                            }
                        messages_data.append(msg_dict)

                    return {
                        "sample_idx": sample_idx,
                        "rollout_idx": rollout_idx,
                        "result": resp.model_dump()
                        if resp and hasattr(resp, "model_dump")
                        else str(resp),
                        "messages": messages_data,
                        "trajectory": trajectory.model_dump()
                        if hasattr(trajectory, "model_dump")
                        else str(trajectory),
                        "reward": reward,
                        "correct": is_correct,
                    }

                except Exception as e:
                    logger.warning('Rollout %s failed for sample %s: %s', rollout_idx, sample_idx, e)
                    return {
                        "sample_idx": sample_idx,
                        "rollout_idx": rollout_idx,
                        "error": str(e),
                        "correct": False,
                    }

        # Every sample is rolled out n_rollouts times
        all_tasks = []
        for sample_idx, sample in enumerate(dataset):
            for rollout_idx in range(n_rollouts):
                # Keep the (sample, rollout) coordinates with each task
                task = run_single_rollout(sample_idx, sample, rollout_idx)
                all_tasks.append((sample_idx, rollout_idx, task))

        # Fan all tasks out with a progress bar
        logger.info('Total tasks to run: %s', len(all_tasks))
        task_coros = [t[2] for t in all_tasks]

        # return_exceptions lets a failing task be reported instead of aborting
        # Concurrency is capped by the semaphore inside each task
        # A progress bar tracks completion across all tasks
        from tqdm.asyncio import tqdm_asyncio

        all_results = []
        for f in tqdm_asyncio.as_completed(
            task_coros, total=len(task_coros), desc="Evaluating"
        ):
            result = await f
            all_results.append(result)

        # Rebuild a per-sample view from the flat results
        sample_results_map = {
            i: {"sample_idx": i, "data": dataset[i], "rollouts": [], "correct_count": 0}
            for i in range(len(dataset))
        }

        for result in all_results:
            # Convert a raised task into a recorded failure
            if isinstance(result, Exception):
                logger.warning('Rollout task failed: %s', result)
                result = {
                    "sample_idx": -1,
                    "rollout_idx": -1,
                    "error": str(result),
                    "correct": False,
                }

            sample_idx = result.get("sample_idx")
            if sample_idx not in sample_results_map:
                logger.warning('Rollout result has invalid sample_idx: %s', sample_idx)
                continue

            sample_results_map[sample_idx]["rollouts"].append(result)
            if result.get("correct", False):
                sample_results_map[sample_idx]["correct_count"] += 1

        # Preserve dataset order in the final list
        results = [sample_results_map[i] for i in range(len(dataset))]

        # Summarize the finished run
        logger.info('Completed all %s rollouts for %s samples', len(all_tasks), len(dataset))

        # Aggregate the per-sample counts into scores
        bon_count = 0  # Counts samples with >= 1 correct rollout
        aon_count = 0  # Counts samples where every rollout is correct
        total_correct = 0
        total_rollouts = 0

        for result in results:
            correct_count = result["correct_count"]
            n_roll = len(result["rollouts"])

            # BON: a sample counts when at least one rollout is correct
            if correct_count > 0:
                bon_count += 1

            # AON: a sample counts when every rollout is correct
            if correct_count == n_roll and n_roll > 0:
                aon_count += 1

            total_correct += correct_count
            total_rollouts += n_roll

        n_samples = len(results)

        metrics = {
            "bon_score": bon_count / n_samples if n_samples > 0 else 0.0,
            "aon_score": aon_count / n_samples if n_samples > 0 else 0.0,
            "avgn_score": total_correct / total_rollouts if total_rollouts > 0 else 0.0,
            "total_samples": n_samples,
            "n_rollouts_per_sample": n_rollouts,
            "bon_count": bon_count,
            "aon_count": aon_count,
            "total_correct": total_correct,
            "total_rollouts": total_rollouts,
        }

        # Write metrics and per-sample detail to disk
        results_file = output_path / "eval_results.json"
        with open(results_file, "w", encoding="utf-8") as f:
            json.dump(
                {"metrics": metrics, "detailed_results": results},
                f,
                ensure_ascii=False,
                indent=2,
            )

        logger.info('Evaluation complete. Results saved to: %s', results_file)
        logger.info('BON Score: %.4f', metrics['bon_score'])
        logger.info('AON Score: %.4f', metrics['aon_score'])
        logger.info('AvgN Score: %.4f', metrics['avgn_score'])

        return metrics


def evaluate_command(args):
    """
    Handle the ``train evaluate`` sub-command.
    """
    try:
        # Route all logging to a file and keep the console clean
        log_level = "DEBUG" if args.verbose else "INFO"

        # All artifacts of one run (results + logs) share the output dir:
        # log files land in <output-dir>/logs.
        log_dir = Path(args.output_dir) / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_file = log_dir / f"eval_{timestamp}.log"

        # Attach the file-only logger sink
        setup_logging(
            level=log_level,
            log_file=str(log_file),
            rotation="10 MB",
            console=False,
            intercept_stdlib=True,
        )
        logger.info('评估日志已保存到: %s', log_file.absolute())
        print(f"📝 详细运行日志已保存到: {log_file.absolute()}")

        # The model endpoint needs a key to call
        if not os.environ.get("ARK_API_KEY"):
            logger.error("ARK_API_KEY environment variable is not set")
            sys.exit(1)

        # Read and validate the evaluation dataset
        logger.info('Loading dataset from: %s', args.dataset)
        dataset = load_dataset(args.dataset)
        logger.info('Loaded %s samples', len(dataset))

        # Resolve the rollout plugin
        logger.info('Loading rollout function from: %s', args.rollout)
        rollout_func = load_rollout_function(args.rollout)

        # Resolve the grader plugin
        logger.info('Loading grader function from: %s', args.grader)
        grader_func = load_grader_function(args.grader)

        # Assemble the evaluation configuration
        # The model under evaluation comes from the 'model=' field inside the
        # rollout plugin; this command takes no --model flag.
        config = EvalConfig(
            n_rollouts=args.n_rollouts,
            max_concurrency=args.max_concurrency,
            batch_size=args.batch_size,
        )

        # Instantiate the evaluator and run the async evaluation
        evaluator = BONEvaluator(config)

        logger.info("Starting evaluation...")
        metrics = asyncio.run(
            evaluator.evaluate(
                dataset=dataset,
                rollout_func=rollout_func,
                grader_func=grader_func,
                output_dir=args.output_dir,
            )
        )

        # Render the summary block to the console
        print("\n" + "=" * 70)
        print("Evaluation Results")
        print("=" * 70)
        print(f"BON Score:  {metrics['bon_score']:.4f}")
        print(f"AON Score:  {metrics['aon_score']:.4f}")
        print(f"AvgN Score: {metrics['avgn_score']:.4f}")
        print("=" * 70)
        print(f"\nDetailed results saved to: {args.output_dir}")

        return metrics

    except Exception:
        logger.exception("Evaluation failed")
        sys.exit(1)


def _clean_rft_message(message: Dict[str, Any]) -> Dict[str, Any]:
    """
    Drop the runtime metadata out of an evaluation trajectory message, keeping
    only the dialogue fields that training needs.
    """
    allowed_keys = {
        "role",
        "content",
        "tool_calls",
        "tool_call_id",
        "name",
        "reasoning_content",
        "loss_weight",
    }
    cleaned = {
        key: value
        for key, value in message.items()
        if key in allowed_keys and value is not None
    }

    if cleaned.get("role") != "assistant":
        cleaned.pop("reasoning_content", None)
    elif cleaned.get("reasoning_content") == "":
        cleaned.pop("reasoning_content", None)

    if cleaned.get("tool_calls") == []:
        cleaned.pop("tool_calls", None)

    return cleaned


def _messages_use_tools(messages: List[Dict[str, Any]]) -> bool:
    for message in messages:
        if message.get("role") == "tool" or message.get("tool_calls"):
            return True
    return False


def _normalize_tools_config(raw_config: Any, source: str) -> Dict[str, Any]:
    """
    Normalize a tools configuration into ``{"tools": [...],
    "parallel_tool_calls": optional bool}``.

    Accepts either a bare tools list or an object that carries a ``tools``
    field. A falsy result yields an empty mapping.

    Args:
        raw_config: The configuration value from a file, rollout plugin, or
            trajectory.
        source: Human-readable origin of ``raw_config``, used in error text.

    Returns:
        Normalized tools mapping, or ``{}`` when no tools are configured.

    Raises:
        ValueError: If the value is neither a list nor an object, or the
            ``tools`` field is present but not a list.
    """
    if raw_config is None:
        return {}

    if isinstance(raw_config, list):
        tools = raw_config
        parallel_tool_calls = None
    elif isinstance(raw_config, dict):
        tools = raw_config.get("tools")
        parallel_tool_calls = raw_config.get("parallel_tool_calls")
    else:
        raise ValueError(f"{source} 的tools配置格式不支持: {type(raw_config).__name__}")

    if not tools:
        return {}

    if not isinstance(tools, list):
        raise ValueError(f"{source} 的tools字段必须是数组")

    config = {"tools": tools}
    if isinstance(parallel_tool_calls, bool):
        config["parallel_tool_calls"] = parallel_tool_calls
    return config


def _load_tools_from_file(tools_file: str) -> Dict[str, Any]:
    path = Path(tools_file)
    if not path.exists():
        raise FileNotFoundError(f"tools文件不存在: {tools_file}")

    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return _normalize_tools_config(raw, str(path))
    except json.JSONDecodeError:
        tools = []
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    tools.append(json.loads(line))
        return _normalize_tools_config(tools, str(path))


def _load_tools_from_rollout(rollout_path: str) -> Dict[str, Any]:
    """
    Read tool definitions from a rollout plugin by convention.

    The plugin is imported in isolation and scanned for the first defined
    variable among ``rollout_tools``, ``tools``, ``TOOL_DEFINITIONS``, and
    ``TOOLS``; a ``parallel_tool_calls`` boolean is picked up alongside.

    Args:
        rollout_path: Path to the rollout plugin file.

    Returns:
        Normalized tools mapping, or ``{}`` when the plugin defines none.

    Raises:
        FileNotFoundError: If the file does not exist.
        ImportError: If the file cannot be loaded as a module.
    """
    path = Path(rollout_path)
    if not path.exists():
        raise FileNotFoundError(f"Rollout文件不存在: {rollout_path}")

    module_name = f"_ark_trainer_tools_{path.stem}_{abs(hash(path.resolve()))}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载Rollout文件: {rollout_path}")

    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        try:
            sys.path.remove(str(path.parent))
        except ValueError:
            pass

    tools = None
    for attr_name in ("rollout_tools", "tools", "TOOL_DEFINITIONS", "TOOLS"):
        value = inspect.getattr_static(module, attr_name, None)
        if value:
            tools = value
            break

    config = _normalize_tools_config(tools, rollout_path)
    parallel_tool_calls = getattr(module, "parallel_tool_calls", None)
    if isinstance(parallel_tool_calls, bool):
        config["parallel_tool_calls"] = parallel_tool_calls
    return config


def _resolve_fallback_tools_config(args) -> Dict[str, Any]:
    if getattr(args, "tools_file", None):
        return _load_tools_from_file(args.tools_file)
    if getattr(args, "rollout", None):
        return _load_tools_from_rollout(args.rollout)
    return {}


def _apply_tools_config(sample: Dict[str, Any], tools_config: Dict[str, Any]) -> None:
    if not tools_config:
        return

    if "tools" not in sample:
        sample["tools"] = tools_config["tools"]

    if "parallel_tool_calls" not in sample and "parallel_tool_calls" in tools_config:
        sample["parallel_tool_calls"] = tools_config["parallel_tool_calls"]


def _sample_has_reasoning_content(sample: Dict[str, Any]) -> bool:
    for message in sample.get("messages", []):
        if message.get("reasoning_content"):
            return True
    return False


def _set_thinking_field(sample: Dict[str, Any]) -> None:
    """
    Derive the ``thinking`` field from whether a sample carries reasoning.

    This mirrors the reference dataset tooling: the value is recomputed per
    split sample instead of inherited, so a sample never ends up with
    "thinking enabled" while containing no ``reasoning_content``.

    Args:
        sample: The sample to update in place; its ``thinking`` field is
            set to ``"enabled"`` or ``"disabled"`` (or an object carrying
            that ``type``) according to the sample's messages.
    """
    thinking_type = "enabled" if _sample_has_reasoning_content(sample) else "disabled"
    existing = sample.get("thinking")

    if isinstance(existing, dict):
        updated = existing.copy()
        updated["type"] = thinking_type
        sample["thinking"] = updated
    elif isinstance(existing, str):
        sample["thinking"] = thinking_type
    else:
        sample["thinking"] = {"type": thinking_type}


def _split_multi_turn_reasoning_sample(sample: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Split one multi-turn reasoning sample into single-reasoning segments.

    A sample carrying several ``reasoning_content`` turns is expanded into
    several samples where only the final assistant message retains the
    reasoning content. Earlier assistant messages in the carried context are
    stripped of their reasoning content and given ``loss_weight=0`` so the
    same reply is never trained twice.

    Args:
        sample: The source sample with a ``messages`` list.

    Returns:
        List of processed samples, one per reasoning segment. Empty when the
        sample has no messages.
    """
    messages = [_clean_rft_message(msg) for msg in sample.get("messages", [])]
    if not messages:
        return []

    base_sample = {k: v for k, v in sample.items() if k != "messages"}
    message_result_list = []
    processed_messages = []
    not_set_loss_weight_indices = []

    for index, current in enumerate(messages):
        current = current.copy()

        if index == len(messages) - 1:
            if (
                current.get("role") == "assistant"
                and current.get("reasoning_content")
                and not_set_loss_weight_indices
            ):
                for msg_index in not_set_loss_weight_indices:
                    processed_messages[msg_index]["loss_weight"] = 0
                not_set_loss_weight_indices = []
            processed_messages.append(current)
            message_result_list.append([msg.copy() for msg in processed_messages])
            break

        if current.get("role") == "assistant":
            has_loss_weight_zero = current.get("loss_weight") == 0
            has_reasoning_content = bool(current.get("reasoning_content"))

            if not has_loss_weight_zero and has_reasoning_content:
                current_segment = [msg.copy() for msg in processed_messages]
                current_segment.append(current.copy())
                message_result_list.append(current_segment)

                continuing_message = current.copy()
                continuing_message.pop("reasoning_content", None)
                continuing_message["loss_weight"] = 0
                processed_messages.append(continuing_message)

                for msg_index in not_set_loss_weight_indices:
                    processed_messages[msg_index]["loss_weight"] = 0
                not_set_loss_weight_indices = []

            elif has_loss_weight_zero:
                continuing_message = current.copy()
                continuing_message.pop("reasoning_content", None)
                processed_messages.append(continuing_message)
            else:
                processed_messages.append(current)
                if "loss_weight" not in current:
                    not_set_loss_weight_indices.append(len(processed_messages) - 1)
        else:
            processed_messages.append(current)

    processed_samples = []
    for messages_part in message_result_list:
        processed_sample = base_sample.copy()
        processed_sample["messages"] = messages_part
        _set_thinking_field(processed_sample)
        processed_samples.append(processed_sample)

    return processed_samples


def rft_data_collect_command(args):
    """
    Handle the ``train rft-data-collect`` sub-command.

    Walks the evaluation output and keeps every reward-1.0 trajectory as a
    training sample, applying tool-definition resolution and multi-turn
    reasoning splitting. Results are written as JSONL to ``--output-file``.

    Args:
        args: ``argparse.Namespace`` providing ``eval_results``,
            ``output_file``, and optionally ``rollout`` / ``tools_file``.

    Returns:
        The collected sample list, or ``None`` when the evaluation file
        holds no usable data or an error occurs.
    """
    try:
        print("\n=== 收集RFT训练数据 ===")

        input_path = Path(args.eval_results)
        if not input_path.exists():
            raise FileNotFoundError(f"评估结果文件不存在: {args.eval_results}")

        # Load the evaluation JSON produced by the evaluate command.
        with open(input_path, "r", encoding="utf-8") as f:
            eval_data = json.load(f)

        detailed_results = eval_data.get("detailed_results", [])
        if not detailed_results:
            logger.error("评估结果中没有detailed_results数据")
            return None

        fallback_tools_config = _resolve_fallback_tools_config(args)
        if fallback_tools_config:
            logger.info('已加载tools定义: %s个', len(fallback_tools_config.get('tools', [])))

        rft_samples = []
        total_correct = 0
        missing_tools_count = 0

        for sample in detailed_results:
            data = sample.get("data", {})

            # Only reward-1.0 trajectories become training samples
            for rollout in sample.get("rollouts", []):
                if rollout.get("correct", False) and rollout.get("reward", 0) == 1.0:
                    trajectory = rollout.get("trajectory", {})
                    if not isinstance(trajectory, dict):
                        logger.warning('跳过格式异常的trajectory: sample_idx=%s', sample.get('sample_idx'))
                        continue

                    traj_messages = trajectory.get("messages", [])

                    if not traj_messages:
                        continue

                    # RFT keeps the prompt from the data field and the full
                    # trajectory as messages.
                    # Function Calling / RL keeps assistant.tool_calls and
                    # tool messages.
                    rft_sample = {k: v for k, v in data.items() if k != "messages"}
                    rft_sample["messages"] = traj_messages
                    trajectory_tools_config = _normalize_tools_config(
                        trajectory, "trajectory"
                    )
                    if "tools" not in rft_sample and trajectory_tools_config:
                        _apply_tools_config(rft_sample, trajectory_tools_config)

                    if "tools" not in rft_sample and _messages_use_tools(traj_messages):
                        if fallback_tools_config:
                            _apply_tools_config(rft_sample, fallback_tools_config)
                        else:
                            missing_tools_count += 1

                    rft_samples.extend(_split_multi_turn_reasoning_sample(rft_sample))
                    total_correct += 1
                    break  # Keep only the first correct rollout per sample

        # Write the collected samples out
        output_path = Path(args.output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, "w", encoding="utf-8") as f:
            for sample in rft_samples:
                f.write(json.dumps(sample, ensure_ascii=False) + "\n")

        print("✅ RFT数据收集完成！")
        print(f"总样本数: {len(detailed_results)}")
        print(f"正确样本数: {total_correct}")
        print(f"输出样本数: {len(rft_samples)}")
        if fallback_tools_config:
            print(f"已补充tools定义: {len(fallback_tools_config.get('tools', []))}个")
        if missing_tools_count:
            print(
                f"⚠️  有 {missing_tools_count} 条含 tool_calls/tool 消息的轨迹缺少顶层 tools。请通过 --rollout 或 --tools-file 补充工具定义。"
            )
        print(f"RFT训练数据已保存到: {output_path}")

        return rft_samples

    except Exception as e:
        logger.exception('RFT数据收集失败: %s', str(e))
        return None
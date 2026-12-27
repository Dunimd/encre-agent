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
GRPO LoRA training job submission template (customization type ``GRPOLoRA``).

How to use this template:

1. Copy the file into an experiment directory (``experiments/exp_xxx/job.py``)
   and adjust every value to match your own setup.
2. ``hyperparameters`` may only carry keys listed in the ``GRPOLoRA`` section
   of ``ark get foundation-model --model <X> --version <Y>
   --fields hyperparameters``; any other key is rejected.
3. Submit by running ``python job.py`` from inside the experiment directory.
4. Leave ``enable_trajectory`` set to ``True`` so the console can render
   trajectories; this needs the TLS log service activated beforehand.

Field naming traps to watch for:

- ``model_version`` is a string (for example ``"250615"``), never an integer.
- The GRPO learning-rate key is ``lr``; do not reuse the SFT key
  ``learning_rate`` here.
- ``num_generations`` must be one of the discrete values the query returns
  (usually ``{8, 16, 32}``).
- GRPO requires ``custom_rl_pipeline``; an SFT job must never send it.
- Do not invent internal keys such as ``loss_name``.
"""

import sys
import os

# Make the current directory importable so the local plugin packages resolve.
sys.path.insert(0, os.getcwd())

from ark_sdk.resources.model_customization_job import ModelCustomizationJob
from ark_sdk.resources.pipeline_plugin import PipelinePluginWrapper
from ark_sdk.resources.pipeline_plugin.pipeline_plugin import GRPOPipeline
from ark_sdk.types.model_customization_job.model_customization_job import (
    CustomizationType,
)

# Reward grader and rollout plugins that drive the RL pipeline.
from plugins.random_reward import random_reward_fn
from plugins.weather_rollout import demo_rollout


if __name__ == "__main__":
    mcj = ModelCustomizationJob(
        name="grpo-lora-demo",
        # model_reference selects the base for the GRPO run: either a
        # foundation model or an earlier fine-tune.
        model_reference={
            # Option (a) -- start from a foundation model. Swap this in and
            # drop "custom_model_id" when training from the base model:
            # "foundation_model": {
            #     "name": "doubao-seed-1-6-flash",
            #     "model_version": "250615",  # string form, e.g. "250615"
            # },
            # Option (b) -- continue from an existing custom model (RFT/SFT
            # output); this is the branch the template ships with.
            "custom_model_id": "cm-xxxxxxxxxxxxxx-xxxxx",
        },
        customization_type=CustomizationType.GRPOLoRA,
        hyperparameters={
            # Allowed keys: the GRPOLoRA section of
            # ``ark get foundation-model ... --fields hyperparameters``.
            "num_steps": "20",
            # GRPOLoRA batch_size is an enum whose smallest value is 32.
            "batch_size": "32",
            "lr": "0.000001",  # GRPO spells the learning rate "lr"
            "lr_warmup_steps": "5",
            "num_generations": "8",
            "num_iterations_per_batch": "2",
            "temperature": "1.0",
            "top_p": "1",
            "max_new_tokens": "1024",
            "clip_ratio_high": "0.2",
            "clip_ratio_low": "0.2",
            "kl_coefficient": "0.001",
            "loss_agg_mode": "seq-mean-token-mean",
            "save_every_n_steps": "10",
            "test_every_n_steps": "5",
            "test_num_generations": "1",
            "test_top_p": "1",
            "lora_rank": "32",
            "lora_alpha": "4",
        },
        data={
            "training_set": {
                "local_files": [
                    "./data/rl_train_data.jsonl",
                ],
            },
            # Optional: a validation set used for evaluation during training.
            # "validation_set": {"local_files": ["./data/rl_test_data.jsonl"]},
        },
        custom_rl_pipeline=GRPOPipeline(
            graders=[
                PipelinePluginWrapper(
                    plugin=random_reward_fn,
                    envs={"foo": "bar"},
                    weight=0.5,
                ),
            ],
            rollout=PipelinePluginWrapper(
                plugin=demo_rollout,
                envs={"foo": "bar"},
            ),
        ),
        enable_trajectory=True,  # Needed for RL console analysis (TLS log service)
        save_model_limit=1,
    )

    mcj.submit()
    print(f"Job submitted. view job at {mcj.url}")
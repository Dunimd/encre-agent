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
SFT LoRA training job submission template (customization type
``FinetuneLoRA``).

How to use this template:

1. Copy the file into an experiment directory (``experiments/exp_xxx/job.py``)
   and adjust every value to match your own setup.
2. ``hyperparameters`` may only carry keys that appear in the output of
   ``ark get foundation-model --model <X> --version <Y>
   --fields hyperparameters``; anything else is rejected.
3. Submit by running ``python job.py`` from inside the experiment directory.

Field naming traps to watch for:

- ``model_version`` is a string (for example ``"250615"``), never an integer.
- ``data.training_set`` must describe a training dataset that names at least
  one of ``local_files``, ``tos_bucket``, or ``datasets``.
- An SFT job must never send ``custom_rl_pipeline`` or ``enable_trajectory``.
- The SFT learning-rate key is ``learning_rate``; it is not interchangeable
  with the GRPO key ``lr``.
- Do not invent internal keys such as ``dyn_bsz`` or ``freeze_vit``.
"""

import sys
import os

# Make the current directory importable so the job can import local modules.
sys.path.insert(0, os.getcwd())

from ark_sdk.resources.model_customization_job import ModelCustomizationJob
from ark_sdk.types.model_customization_job.model_customization_job import (
    CustomizationType,
)


if __name__ == "__main__":
    mcj = ModelCustomizationJob(
        name="sft-lora-demo",
        model_reference={
            "foundation_model": {
                "name": "doubao-seed-1-6",
                "model_version": "250615",  # String value, never an integer
            }
        },
        customization_type=CustomizationType.FinetuneLoRA,
        hyperparameters={
            # Allowed keys: the FinetuneLoRA section of
            # ``ark get foundation-model ... --fields hyperparameters``.
            "epoch": "1",
            "batch_size": "8",
            "learning_rate": "0.00001",  # SFT spells the learning rate "learning_rate"
            "warmup_step_rate": "0.05",
            "seq_len": "32768",
            "lora_rank": "32",
            "lora_alpha": "4",
            "save_model_per_epoch": "1",
        },
        data={
            "training_set": {
                "local_files": [
                    "./data/sft_train_data.jsonl",
                ],
            },
            # Optional: reserve part of the training set for evaluation.
            "validation_percentage": 10,
            # "validation_set": {"local_files": ["./data/sft_val_data.jsonl"]},
        },
        save_model_limit=1,
    )

    mcj.submit()
    print(f"Job submitted. view job at {mcj.url}")
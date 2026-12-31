# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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

"""Characterization tests for config parsing/grouping pure helpers.

Locks the CURRENT behavior of `_optional_float`, `_optional_int` and
`_group_models_into_providers` in `config.py`.
"""

from encre.config import (
    ModelConfig,
    _group_models_into_providers,
    _optional_float,
    _optional_int,
)


def _model(api_key: str = "k", base_url: str = "u") -> ModelConfig:
    return ModelConfig(name="n", model_id="m", backend_type="openai",
                       api_key=api_key, base_url=base_url)


def test_optional_float_none():
    assert _optional_float(None) is None


def test_optional_float_empty_string():
    assert _optional_float("") is None


def test_optional_float_valid():
    assert _optional_float("3.14") == 3.14


def test_optional_float_invalid():
    assert _optional_float("abc") is None


def test_optional_float_inf_is_none():
    assert _optional_float(float("inf")) is None


def test_optional_int_truncates():
    assert _optional_int("5.7") == 5


def test_optional_int_empty_is_none():
    assert _optional_int("") is None


def test_optional_int_invalid_is_none():
    assert _optional_int("abc") is None


def test_grouping_same_credentials_one_provider():
    provs = _group_models_into_providers([_model(), _model()])
    assert len(provs) == 1
    assert len(provs[0].models) == 2


def test_grouping_different_api_key_two_providers():
    provs = _group_models_into_providers([_model(api_key="a"), _model(api_key="b")])
    assert len(provs) == 2

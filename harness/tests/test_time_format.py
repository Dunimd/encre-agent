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

"""Tests for the configurable timezone/date/time display helpers."""


from datetime import UTC, datetime

import pytest
from encre import config_store, time_format
from encre.config import EncreConfig

TS = datetime(2026, 12, 20, 18, 5, 9, tzinfo=UTC).timestamp()


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch):
    def _apply(**values: str) -> None:
        bag = {
            "timezone": "system",
            "date_format": "YYYY-MM-DD",
            "time_format": "24h",
            **values,
        }
        monkeypatch.setattr(config_store, "load_settings_file", lambda: dict(bag))

    return _apply


def test_defaults_and_config_fields() -> None:
    cfg = EncreConfig()
    assert cfg.timezone == "system"
    assert cfg.date_format == "YYYY-MM-DD"
    assert cfg.time_format == "24h"
    assert {"timezone", "date_format", "time_format"} <= set(config_store.UI_SETTING_KEYS)
    assert {"timezone", "date_format", "time_format"} <= set(config_store.PANEL_SETTING_KEYS)


def test_timezone_and_formats(settings) -> None:
    settings(timezone="Asia/Shanghai", date_format="YYYY-MM-DD", time_format="24h")
    assert time_format.format_datetime(TS, seconds=True) == "2026-12-21 02:05:09"
    assert time_format.format_date(TS) == "2026-12-21"
    assert time_format.format_time(TS) == "02:05"

    settings(timezone="America/New_York", date_format="MM/DD/YYYY", time_format="12h")
    assert time_format.format_datetime(TS, seconds=True) == "12/20/2026 1:05:09 PM"
    assert time_format.format_datetime(TS, include_year=False) == "12/20 1:05 PM"

    settings(timezone="Asia/Shanghai", date_format="DD.MM.YYYY", time_format="12h")
    assert time_format.format_date(TS) == "21.12.2026"
    assert time_format.format_datetime(TS) == "21.12.2026 2:05 AM"

    settings(timezone="UTC", date_format="DD/MM/YYYY", time_format="24h")
    assert time_format.format_date(TS) == "20/12/2026"
    settings(timezone="UTC", date_format="YYYY/MM/DD")
    assert time_format.format_date(TS) == "2026/12/20"


def test_prompt_date_and_buckets(settings) -> None:
    settings(timezone="Asia/Shanghai", date_format="DD/MM/YYYY")
    assert time_format.format_prompt_date(TS) == "Monday, 21/12/2026"
    assert time_format.local_day_key(TS) == "2026-12-21"
    assert time_format.local_month_key(TS) == "2026-12"
    assert time_format.local_hour(TS) == 2


def test_datetime_prompt_block_uses_preferences(settings) -> None:
    from encre.prompts.blocks import _current_datetime_block

    settings(timezone="Asia/Shanghai", date_format="DD/MM/YYYY", time_format="12h")
    content = _current_datetime_block().content
    assert "Timezone **Asia/Shanghai**" in content
    assert "Date **DD/MM/YYYY**" in content
    assert "Time **12h**" in content
    assert "**{{" not in content


def test_cron_next_fire_uses_configured_timezone(settings) -> None:
    from encre.scheduler_models import CronSchedule

    # 2026-12-20 12:00 UTC is 20:00 in Shanghai and 07:00 in New York.
    base = datetime(2026, 12, 20, 12, 0, tzinfo=UTC).timestamp()
    cron = CronSchedule.parse("0 9 * * *")
    settings(timezone="Asia/Shanghai")
    shanghai_fire = cron.next_fire(base)
    assert shanghai_fire is not None
    assert datetime.fromtimestamp(shanghai_fire, UTC) == datetime(2026, 12, 21, 1, 0, tzinfo=UTC)
    settings(timezone="America/New_York")
    ny_fire = cron.next_fire(base)
    assert ny_fire is not None
    assert datetime.fromtimestamp(ny_fire, UTC) == datetime(2026, 12, 20, 14, 0, tzinfo=UTC)


def test_invalid_values_fall_back(settings) -> None:
    settings(timezone="Not/AZone", date_format="bogus", time_format="bogus")
    assert time_format.resolve_timezone("Not/AZone") is not None
    assert time_format.format_date(TS, timezone_name="Not/AZone").count("-") == 2
    assert time_format.configured_time_format() == "24h"


def test_locale_time_defaults() -> None:
    zh = time_format.locale_time_defaults("zh")
    assert zh == {"timezone": "Asia/Shanghai", "date_format": "YYYY-MM-DD", "time_format": "24h"}
    assert time_format.locale_time_defaults("zh-hant") == time_format.LOCALE_TIME_DEFAULTS["zh-Hant"]
    en = time_format.locale_time_defaults("en")
    assert en == {"timezone": "system", "date_format": "MM/DD/YYYY", "time_format": "12h"}
    assert time_format.locale_time_defaults("") is None
    assert time_format.locale_time_defaults("unknown") is None

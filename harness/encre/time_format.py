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

__doc__ = """User-configurable timezone and date/time display helpers.

The settings ``timezone``, ``date_format`` and ``time_format`` live in the
flat UI overlay (``config/ui.json``) together with every other panel setting.
Backend-produced user-visible strings -- scheduler prompts, session
placeholder names, commitment reminders, memory day buckets and the prompt
date block -- call the helpers in this module instead of the process-local
``time.localtime`` / ``strftime`` so they follow the same preference the
desktop renderer applies to its own timestamps.

Public API:
  - :func:`configured_timezone_name`, :func:`configured_date_format`,
    :func:`configured_time_format` -- read the persisted preferences.
  - :func:`resolve_timezone` -- turn a preference value into a ``tzinfo``.
  - :func:`to_configured_datetime` -- epoch seconds to an aware datetime.
  - :func:`format_date`, :func:`format_time`, :func:`format_datetime`,
    :func:`format_prompt_date` -- display formatting.
  - :func:`local_day_key`, :func:`local_month_key`, :func:`local_hour` --
    timezone-aware calendar buckets for backend logic.
"""


from datetime import UTC, datetime, tzinfo
from typing import Any
from zoneinfo import ZoneInfo

__all__ = [
    "DATE_FORMATS",
    "LOCALE_TIME_DEFAULTS",
    "TIME_FORMATS",
    "configured_date_format",
    "configured_time_format",
    "configured_timezone_name",
    "format_date",
    "format_datetime",
    "format_prompt_date",
    "format_time",
    "local_day_key",
    "local_hour",
    "local_month_key",
    "locale_time_defaults",
    "resolve_timezone",
    "to_configured_datetime",
]

DATE_FORMATS = (
    "YYYY-MM-DD",
    "MM/DD/YYYY",
    "DD/MM/YYYY",
    "YYYY/MM/DD",
    "DD.MM.YYYY",
)
TIME_FORMATS = ("24h", "12h")
_SYSTEM_TIMEZONES = frozenset({"", "system", "auto", "local"})

# Best-fit time display preferences for each supported UI language.  Used by
# the settings handler when a client changes ``language`` without supplying
# explicit timezone/date/time-format values in the same patch.
LOCALE_TIME_DEFAULTS: dict[str, dict[str, str]] = {
    "zh": {"timezone": "Asia/Shanghai", "date_format": "YYYY-MM-DD", "time_format": "24h"},
    "zh-Hant": {"timezone": "Asia/Taipei", "date_format": "YYYY/MM/DD", "time_format": "12h"},
    "en": {"timezone": "system", "date_format": "MM/DD/YYYY", "time_format": "12h"},
    "ja": {"timezone": "Asia/Tokyo", "date_format": "YYYY/MM/DD", "time_format": "24h"},
    "ko": {"timezone": "Asia/Seoul", "date_format": "YYYY-MM-DD", "time_format": "24h"},
    "de": {"timezone": "Europe/Berlin", "date_format": "DD.MM.YYYY", "time_format": "24h"},
    "es": {"timezone": "Europe/Madrid", "date_format": "DD/MM/YYYY", "time_format": "24h"},
    "pt": {"timezone": "Europe/Lisbon", "date_format": "DD/MM/YYYY", "time_format": "24h"},
    "tr": {"timezone": "Europe/Istanbul", "date_format": "DD.MM.YYYY", "time_format": "24h"},
    "ar": {"timezone": "Asia/Riyadh", "date_format": "DD/MM/YYYY", "time_format": "12h"},
    "he": {"timezone": "Asia/Jerusalem", "date_format": "DD/MM/YYYY", "time_format": "24h"},
}


def locale_time_defaults(locale: str) -> dict[str, str] | None:
    """Return the best-fit time preferences for *locale*, or ``None``.

    Locale matching is case-insensitive on the region subtag so ``zh-hant``
    and ``zh-Hant`` resolve to the same bundle.
    """
    key = str(locale or "").strip()
    if not key:
        return None
    if key in LOCALE_TIME_DEFAULTS:
        return dict(LOCALE_TIME_DEFAULTS[key])
    lowered = key.lower()
    for known, defaults in LOCALE_TIME_DEFAULTS.items():
        if known.lower() == lowered:
            return dict(defaults)
    return None


def _settings() -> dict[str, Any]:
    """Read the persisted UI overlay without raising on a broken store."""
    try:
        from encre import config_store

        return config_store.load_settings_file()
    except Exception:
        return {}


def configured_timezone_name() -> str:
    """Return the persisted timezone preference (``"system"`` by default)."""
    return str(_settings().get("timezone", "system") or "system")


def configured_date_format() -> str:
    """Return the persisted date format, falling back to ``YYYY-MM-DD``."""
    value = str(_settings().get("date_format", "YYYY-MM-DD") or "YYYY-MM-DD")
    return value if value in DATE_FORMATS else "YYYY-MM-DD"


def configured_time_format() -> str:
    """Return the persisted time format (``"24h"`` or ``"12h"``)."""
    value = str(_settings().get("time_format", "24h") or "24h")
    return value if value in TIME_FORMATS else "24h"


def _system_timezone() -> tzinfo:
    """Return the operating system's current local timezone."""
    local = datetime.now().astimezone().tzinfo
    return local or UTC


def resolve_timezone(name: str | None = None) -> tzinfo:
    """Resolve a timezone preference (IANA name or ``"system"``) to tzinfo.

    Invalid or unavailable names degrade to the system timezone so a typo or
    a machine without the IANA database never breaks a timestamp.
    """
    key = configured_timezone_name() if name is None else str(name or "system")
    if key.strip().lower() in _SYSTEM_TIMEZONES:
        return _system_timezone()
    try:
        return ZoneInfo(key)
    except Exception:
        return _system_timezone()


def to_configured_datetime(ts: float | None = None, tz: tzinfo | None = None) -> datetime:
    """Convert *ts* (epoch seconds, default now) to an aware datetime."""
    zone = tz or resolve_timezone()
    if ts is None:
        return datetime.now(zone)
    return datetime.fromtimestamp(float(ts), zone)


def _format_date_obj(dt: datetime, date_format: str | None = None) -> str:
    fmt = date_format if date_format in DATE_FORMATS else configured_date_format()
    year = f"{dt.year:04d}"
    month = f"{dt.month:02d}"
    day = f"{dt.day:02d}"
    if fmt == "MM/DD/YYYY":
        return f"{month}/{day}/{year}"
    if fmt == "DD/MM/YYYY":
        return f"{day}/{month}/{year}"
    if fmt == "YYYY/MM/DD":
        return f"{year}/{month}/{day}"
    if fmt == "DD.MM.YYYY":
        return f"{day}.{month}.{year}"
    return f"{year}-{month}-{day}"


def _format_time_obj(dt: datetime, time_format: str | None = None, seconds: bool = False) -> str:
    fmt = time_format if time_format in TIME_FORMATS else configured_time_format()
    minute = f"{dt.minute:02d}"
    if fmt == "12h":
        hour12 = dt.hour % 12 or 12
        suffix = "AM" if dt.hour < 12 else "PM"
        base = f"{hour12}:{minute}"
        if seconds:
            base += f":{dt.second:02d}"
        return f"{base} {suffix}"
    base = f"{dt.hour:02d}:{minute}"
    if seconds:
        base += f":{dt.second:02d}"
    return base


def format_date(
    ts: float | None = None,
    *,
    date_format: str | None = None,
    timezone_name: str | None = None,
    tz: tzinfo | None = None,
) -> str:
    """Format *ts* as a date using the configured format and timezone."""
    zone = tz or resolve_timezone(timezone_name)
    return _format_date_obj(to_configured_datetime(ts, zone), date_format)


def format_time(
    ts: float | None = None,
    *,
    seconds: bool = False,
    time_format: str | None = None,
    timezone_name: str | None = None,
    tz: tzinfo | None = None,
) -> str:
    """Format *ts* as a clock time using the configured 12/24-hour format."""
    zone = tz or resolve_timezone(timezone_name)
    return _format_time_obj(to_configured_datetime(ts, zone), time_format, seconds)


def format_datetime(
    ts: float | None = None,
    *,
    seconds: bool = False,
    date_format: str | None = None,
    time_format: str | None = None,
    timezone_name: str | None = None,
    tz: tzinfo | None = None,
    include_year: bool = True,
) -> str:
    """Format *ts* as ``<date> <time>`` using the configured preferences.

    Args:
        ts: Epoch seconds; ``None`` means now.
        seconds: Include seconds in the clock part.
        date_format / time_format: Override the persisted formats.
        timezone_name / tz: Override the persisted timezone.
        include_year: When False, emit only month/day in the configured order
            (used by compact reminder notes).
    """
    zone = tz or resolve_timezone(timezone_name)
    dt = to_configured_datetime(ts, zone)
    if include_year:
        date_part = _format_date_obj(dt, date_format)
    else:
        fmt = date_format if date_format in DATE_FORMATS else configured_date_format()
        month = f"{dt.month:02d}"
        day = f"{dt.day:02d}"
        if fmt == "DD/MM/YYYY":
            date_part = f"{day}/{month}"
        elif fmt == "DD.MM.YYYY":
            date_part = f"{day}.{month}"
        else:
            date_part = f"{month}/{day}"
    return f"{date_part} {_format_time_obj(dt, time_format, seconds)}"


def format_prompt_date(ts: float | None = None) -> str:
    """Format the current date for the model's temporal-awareness block.

    Keeps the weekday name for the model while the numeric date follows the
    user's configured format and timezone.
    """
    dt = to_configured_datetime(ts)
    return f"{dt.strftime('%A')}, {_format_date_obj(dt)}"


def local_day_key(ts: float | None = None, tz: tzinfo | None = None) -> str:
    """Return the configured-timezone ``YYYY-MM-DD`` calendar bucket for *ts*."""
    dt = to_configured_datetime(ts, tz)
    return f"{dt.year:04d}-{dt.month:02d}-{dt.day:02d}"


def local_month_key(ts: float | None = None, tz: tzinfo | None = None) -> str:
    """Return the configured-timezone ``YYYY-MM`` calendar bucket for *ts*."""
    dt = to_configured_datetime(ts, tz)
    return f"{dt.year:04d}-{dt.month:02d}"


def local_hour(ts: float | None = None, tz: tzinfo | None = None) -> int:
    """Return the configured-timezone hour of day (0-23) for *ts*."""
    return to_configured_datetime(ts, tz).hour

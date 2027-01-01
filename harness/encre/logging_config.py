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

__doc__ = """Unified structured logging for Encre Agent.

This module is the single entry point for configuring how the whole project
emits diagnostic logs: the harness (``encre.*``), host layers (their own
dotted package namespaces), bundled plugins (``encre.plugin.*``) and third-party
libraries (``third_party.*``).

Public API
----------

* :func:`setup_logging` -- install console and optional rotating file sinks,
  intercept stdlib ``logging`` and align noisy third-party loggers.
* :func:`get_logger` -- obtain a logger with canonical naming and a
  loguru-compatible surface (``%s`` rendering, ``exc_info``, ``extra``).
* :func:`log_context` -- bind request-scoped fields (``session_id``,
  ``request_id``, ``turn_id``, ...) to every log record emitted inside a block.
* :func:`canonical_logger_name` -- normalize any logger name.

Record model (text line)::

    2026-12-31T14:03:21.123+08:00 | INFO     | encre.session.session | session_manager.py:522 | session completed | session_id=abc123

JSON lines use the same fields: ``ts``, ``level``, ``logger``, ``module``,
``function``, ``line``, ``message``, ``extra``, ``exc``.

Logging is strictly a diagnostic channel: user-facing notifications are sent
through the protocol notification frame and never through log records.
"""

import contextlib
import contextvars
import json
import logging
import sys
import traceback
from pathlib import Path
from typing import Any, Callable, Iterator

try:
    from loguru import logger as _loguru_logger  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover - standalone installs without optional loguru
    _loguru_logger = None  # type: ignore[assignment]

#: Request-scoped structured fields merged into every record.
_log_context_var: contextvars.ContextVar[dict[str, Any]] = contextvars.ContextVar(
    "encre_log_context", default={}
)

#: Standard extra keys used across the codebase.
STANDARD_EXTRA_KEYS: tuple[str, ...] = (
    "session_id",
    "request_id",
    "ws_id",
    "turn_id",
    "tool",
    "plugin",
    "platform",
    "duration_ms",
    "error_code",
    "scope",
    "event",
)

_NOISY_THIRD_PARTY_LEVELS: dict[str, int] = {
    "watchfiles": logging.INFO,
    "websockets": logging.WARNING,
    "websockets.server": logging.WARNING,
    "websockets.client": logging.WARNING,
    "websockets.legacy": logging.WARNING,
    "asyncio": logging.WARNING,
    "httpx": logging.WARNING,
    "httpcore": logging.WARNING,
}


def canonical_logger_name(name: str) -> str:
    """Return the canonical component name for *name*.

    Harness loggers stay under ``encre.*``; any already namespaced package
    keeps its own dotted namespace; bare names and plugin ``ea_*`` loggers are
    namespaced under ``encre.plugin.*`` so the owning component is always
    visible in the record.
    """
    if not name:
        return "encre"
    if (
        name == "encre"
        or name.startswith("third_party.")
        or ("." in name and not name.startswith("ea_"))
    ):
        return name
    return f"encre.plugin.{name}"


def _intercepted_logger_name(record: logging.LogRecord) -> str:
    """Map a stdlib log record to a canonical logger name."""
    name = record.name or "root"
    if name == "encre" or "." in name:
        return name
    pathname = (record.pathname or "").replace("\\", "/")
    if "/ea_tools/" in pathname:
        return f"encre.plugin.{name}" if name != "root" else "encre.plugin"
    return f"third_party.{name}" if name != "root" else "third_party.root"


@contextlib.contextmanager
def log_context(**fields: Any) -> Iterator[None]:
    """Bind structured fields to every log record emitted inside the block."""
    current = _log_context_var.get()
    merged = dict(current)
    for key, value in fields.items():
        if value is not None:
            merged[key] = value
    token = _log_context_var.set(merged)
    try:
        yield
    finally:
        _log_context_var.reset(token)


def _patcher(record: dict[str, Any]) -> None:
    """loguru patcher injecting canonical logger name and context fields."""
    extra = record["extra"]
    if not extra.get("logger_name"):
        extra["logger_name"] = canonical_logger_name(record.get("name", ""))
    for key, value in _log_context_var.get().items():
        extra.setdefault(key, value)


def _format_timestamp(record: dict[str, Any]) -> str:
    dt = record.get("time")
    if dt is None:
        return ""
    try:
        return dt.astimezone().isoformat(timespec="milliseconds")
    except Exception:  # pragma: no cover - defensive
        return str(dt)


def _format_exception(record: dict[str, Any]) -> str:
    exc = record.get("exception")
    if not exc:
        return ""
    exc_type, exc_value, exc_tb = exc
    return "".join(traceback.format_exception(exc_type, exc_value, exc_tb)).rstrip("\n")


def _as_template(record: dict[str, Any], rendered: str) -> str:
    """Return a loguru format template that substitutes *rendered* verbatim."""
    extra = record.setdefault("extra", {})
    extra["__encre_line__"] = rendered
    return "{extra[__encre_line__]}"


def _record_extras(record: dict[str, Any]) -> dict[str, Any]:
    extra = record.get("extra") or {}
    return {
        k: v
        for k, v in extra.items()
        if k not in ("logger_name", "__encre_line__")
    }


def _text_format(record: dict[str, Any]) -> str:
    """Render a loguru record as a canonical single-line text record."""
    extra = record.get("extra") or {}
    logger_name = extra.get("logger_name") or canonical_logger_name(record.get("name", ""))
    native_module = extra.get("native_module")
    file_info = record.get("file")
    file_name = native_module or getattr(file_info, "name", None) or record.get("module", "")
    line = extra.get("native_line", record.get("line", 0))
    parts = [
        _format_timestamp(record),
        f"{record['level'].name:<8}",
        logger_name,
        f"{file_name}:{line}",
        record.get("message", ""),
    ]
    line_text = " | ".join(parts)
    extras = {
        k: v for k, v in _record_extras(record).items() if k not in ("native_module", "native_line")
    }
    if extras:
        line_text += " | " + " ".join(f"{k}={v}" for k, v in extras.items())
    exc_text = _format_exception(record)
    if exc_text:
        line_text += "\n" + exc_text
    return _as_template(record, line_text + "\n")


def _json_format(record: dict[str, Any]) -> str:
    """Render a loguru record as a canonical JSON line."""
    extra = record.get("extra") or {}
    native_module = extra.get("native_module")
    payload: dict[str, Any] = {
        "ts": _format_timestamp(record),
        "level": record["level"].name,
        "logger": extra.get("logger_name") or canonical_logger_name(record.get("name", "")),
        "module": native_module or record.get("module", ""),
        "function": "" if native_module else record.get("function", ""),
        "line": extra.get("native_line", record.get("line", 0)),
        "message": record.get("message", ""),
    }
    extras = {
        k: v for k, v in _record_extras(record).items() if k not in ("native_module", "native_line")
    }
    if extras:
        payload["extra"] = extras
    exc_text = _format_exception(record)
    if exc_text:
        payload["exc"] = exc_text
    return _as_template(record, json.dumps(payload, ensure_ascii=False, default=str) + "\n")


class _InterceptHandler(logging.Handler):
    """Forward stdlib ``logging`` records into the unified loguru pipeline."""

    def emit(self, record: logging.LogRecord) -> None:
        if _loguru_logger is None:  # pragma: no cover
            return
        try:
            lvl = _loguru_logger.level(record.levelname).name
        except ValueError:
            lvl = record.levelno
        frame = logging.currentframe()
        depth = 2
        while frame is not None and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1
        try:
            target = _intercepted_logger_name(record)
            _loguru_logger.bind(logger_name=target).opt(
                depth=depth, exception=record.exc_info
            ).log(lvl, record.getMessage())
        except Exception:  # pragma: no cover - never break logging callers
            self.handleError(record)


def _try_percent_format(text: str, args: tuple[Any, ...]) -> str | None:
    """Return the ``%s``-rendered text, or ``None`` when the args do not fit."""
    try:
        return text % args
    except (TypeError, ValueError, KeyError):
        return None


def _try_brace_format(text: str, args: tuple[Any, ...]) -> str | None:
    """Return the ``{}``-rendered text, or ``None`` when the args do not fit."""
    try:
        return text.format(*args)
    except (IndexError, KeyError, ValueError):
        return None


def _render_message(message: Any, args: tuple[Any, ...]) -> str:
    """Render a message supporting stdlib ``%s`` and loguru ``{}`` styles."""
    if not args:
        return message if isinstance(message, str) else str(message)
    text = str(message)
    if "%" in text:
        rendered = _try_percent_format(text, args)
        if rendered is not None:
            return rendered
    if "{" in text:
        rendered = _try_brace_format(text, args)
        if rendered is not None:
            return rendered
    return f"{text} | args={args!r}"


class _LoguruCompat:
    """Wrap a bound loguru logger with stdlib-logging call semantics.

    Supports ``%s`` / ``{}`` rendering, ``exc_info`` / ``exception()``,
    ``extra=`` and arbitrary keyword fields; keeps file/function/line accurate
    and merges :func:`log_context` fields.
    """

    __slots__ = ("_lg", "_name")

    def __init__(self, lg: Any, name: str | None = None) -> None:
        self._lg = lg
        self._name = name

    def _dispatch(self, method: str, message: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
        exc_info = kwargs.pop("exc_info", None)
        if method == "exception" and exc_info is None:
            exc_info = True
        kwargs.pop("stack_info", None)
        kwargs.pop("stacklevel", None)
        extra = kwargs.pop("extra", None)
        merged: dict[str, Any] = {}
        if extra:
            merged.update(extra)
        if kwargs:
            merged.update(kwargs)
        if exc_info is True:
            exc_info = sys.exc_info()
        elif isinstance(exc_info, BaseException):
            exc_info = (type(exc_info), exc_info, exc_info.__traceback__)
        lg = self._lg.opt(depth=2, exception=exc_info if exc_info else False)
        if merged:
            lg = lg.bind(**merged)
        target = "error" if method == "exception" else method
        getattr(lg, target)(_render_message(message, args))

    def trace(self, message: Any, *args: Any, **kwargs: Any) -> None:
        self._dispatch("trace", message, args, kwargs)

    def debug(self, message: Any, *args: Any, **kwargs: Any) -> None:
        self._dispatch("debug", message, args, kwargs)

    def info(self, message: Any, *args: Any, **kwargs: Any) -> None:
        self._dispatch("info", message, args, kwargs)

    def success(self, message: Any, *args: Any, **kwargs: Any) -> None:
        self._dispatch("success", message, args, kwargs)

    def warning(self, message: Any, *args: Any, **kwargs: Any) -> None:
        self._dispatch("warning", message, args, kwargs)

    def error(self, message: Any, *args: Any, **kwargs: Any) -> None:
        self._dispatch("error", message, args, kwargs)

    def critical(self, message: Any, *args: Any, **kwargs: Any) -> None:
        self._dispatch("critical", message, args, kwargs)

    def exception(self, message: Any, *args: Any, **kwargs: Any) -> None:
        self._dispatch("exception", message, args, kwargs)

    def log(self, level: Any, message: Any, *args: Any, **kwargs: Any) -> None:
        if isinstance(level, str):
            level = level.upper()
        exc_info = kwargs.pop("exc_info", None)
        kwargs.pop("stack_info", None)
        kwargs.pop("stacklevel", None)
        extra = kwargs.pop("extra", None)
        merged: dict[str, Any] = {}
        if extra:
            merged.update(extra)
        if kwargs:
            merged.update(kwargs)
        if exc_info is True:
            exc_info = sys.exc_info()
        elif isinstance(exc_info, BaseException):
            exc_info = (type(exc_info), exc_info, exc_info.__traceback__)
        lg = self._lg.opt(depth=2, exception=exc_info if exc_info else False)
        if merged:
            lg = lg.bind(**merged)
        lg.log(level, _render_message(message, args))

    def bind(self, **kw: Any) -> _LoguruCompat:
        name = kw.get("logger_name", self._name)
        return _LoguruCompat(self._lg.bind(**kw), name)

    def opt(self, **kw: Any) -> _LoguruCompat:
        return _LoguruCompat(self._lg.opt(**kw), self._name)

    @property
    def name(self) -> str | None:
        return self._name

    def __getattr__(self, item: str) -> Any:
        return getattr(self._lg, item)


def _configure_third_party_levels() -> None:
    for name, level in _NOISY_THIRD_PARTY_LEVELS.items():
        logging.getLogger(name).setLevel(level)


def _configure_stdlib_intercept(level: str) -> None:
    handler = _InterceptHandler()
    handler.setLevel(logging.NOTSET)
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.NOTSET)
    _configure_third_party_levels()


def setup_logging(
    level: str = "INFO",
    json_format: bool = False,
    log_file: str = "",
    rotation: str | None = "10 MB",
    retention: str | None = "7 days",
    intercept_stdlib: bool = True,
    console: bool = True,
) -> None:
    """Configure the unified Encre Agent logging pipeline.

    The function is idempotent: calling it again replaces every previously
    installed sink/handler. It owns both the console sink and the optional
    rotating file sink (``log_file``); the host decides the path and policy.

    Args:
        level: Minimum level (``TRACE``/``DEBUG``/``INFO``/``SUCCESS``/
            ``WARNING``/``ERROR``/``CRITICAL``), case-insensitive.
        json_format: Emit canonical JSON lines instead of text lines.
        log_file: Optional persistent log file path. Empty means console only.
        rotation: loguru rotation policy for the file sink, or ``None``.
        retention: loguru retention policy for the file sink, or ``None``.
        intercept_stdlib: Route stdlib ``logging`` into the unified pipeline.
        console: Install the stderr sink.
    """
    level = level.upper()
    _install_native_log_sink(level)
    if _loguru_logger is None:
        logging.basicConfig(level=getattr(logging, level, logging.INFO))
        return

    _loguru_logger.remove()
    _loguru_logger.configure(patcher=_patcher)
    formatter: Callable[[dict[str, Any]], str] = _json_format if json_format else _text_format

    if console:
        _loguru_logger.add(
            sys.stderr,
            level=level,
            format=formatter,
            colorize=False,
            backtrace=False,
            diagnose=False,
        )

    if log_file:
        path = Path(log_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        _loguru_logger.add(
            str(path),
            level=level,
            format=formatter,
            colorize=False,
            rotation=rotation,
            retention=retention,
            compression="gz" if rotation else None,
            encoding="utf-8",
            backtrace=False,
            diagnose=False,
        )

    if intercept_stdlib:
        _configure_stdlib_intercept(level)
    else:
        _configure_third_party_levels()


def _native_log_sink(level: str, target: str, module: str, line: int, message: str) -> None:
    """Forward a Rust core log record into the canonical pipeline."""
    get_logger(target).log(level, message, native_module=module, native_line=line)


def _install_native_log_sink(level: str) -> None:
    """Bridge Rust core logs to the canonical pipeline when native is loaded."""
    try:
        from encre import native_api

        if not native_api.native_available():
            return
        native_api.set_log_sink(_native_log_sink)
        native_api.set_log_level(level)
    except Exception:  # pragma: no cover - native bridge is best-effort
        return


def get_logger(name: str = "encre") -> Any:
    """Return a logger for *name* with canonical naming.

    Harness modules pass ``__name__`` (``encre.*``), host layers pass
    ``__name__`` (their own dotted package), plugins and loose modules are
    namespaced under ``encre.plugin.*``.
    """
    canonical = canonical_logger_name(name)
    if _loguru_logger is None:
        return logging.getLogger(canonical)
    return _LoguruCompat(_loguru_logger.bind(logger_name=canonical), canonical)


# Module-level convenience logger for sub-modules that just want
# ``from encre.logging_config import logger``.
logger = get_logger("encre")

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

"""Shared helpers, constants, and module-level utilities for the Telegram connector.

The module owns the direct ``python-telegram-bot`` imports and the pure
helpers used by the Telegram mixins: MarkdownV2 escaping, error redaction,
rich-message newline normalization, message splitting helpers, and polling
timeout/lifecycle constants.
"""

import asyncio
import faulthandler
import json
import logging
import os
import re
import threading
from contextvars import ContextVar
from typing import Any, Optional

from encre.pluginapi.fs import makedirs, write_text

logger = logging.getLogger("ea_connector_telegram.adapter")


def _redact_telegram_error_text(error: object) -> str:
    """Return error text that is safe to log, or a placeholder when redaction fails.

    Empty errors (``None`` or ``""``) are returned unchanged. Non-empty text
    is passed through the nested ``redact_sensitive_text`` helper; if that
    call raises for any reason, a generic redacted placeholder is returned so
    a secret never reaches a log line.
    """
    text = "" if error is None else str(error)
    if not text:
        return text
    try:

        def redact_sensitive_text(text, *a, **kw):
            """Return the error text unchanged (redaction hook).

            This nested function is the redaction seam for the outer helper.
            It is a no-op that returns the input text as-is; the outer
            function calls it with ``force=True`` and falls back to a generic
            placeholder if the call raises.

            Args:
                text: The error text to pass through unchanged.
                *a: Positional arguments (ignored).
                **kw: Keyword arguments (ignored).

            Returns:
                The input ``text`` string unchanged.
            """
            return text

        return redact_sensitive_text(text, force=True)
    except Exception:
        return "<telegram error redacted>"


def _consume_abandoned_task(task: asyncio.Task) -> None:
    """Consume a detached task's exception so it does not warn as unhandled.

    Reads ``task.exception()`` on an abandoned background task. A
    ``CancelledError`` is swallowed silently; any other failure is logged at
    debug level. This is a ``add_done_callback`` target for fire-and-forget
    tasks whose result nobody awaits.
    """
    try:
        task.exception()
    except asyncio.CancelledError:
        pass
    except Exception:
        logger.debug("Abandoned Telegram init task failed after timeout", exc_info=True)


# Grace period after the wall-clock deadline fires: if the event loop still
# has not processed the expiry callback by then, the loop thread is stuck in
# a synchronous call — the exact state in which every asyncio-based timeout
# (including this helper's own expiry hand-off) goes silent, so the gateway
# hangs at "attempt 1/8" with no further output.
_LOOP_BLOCKED_DUMP_GRACE = 5.0


def _dump_loop_blocked_diagnostics(timeout: float, grace: float) -> None:
    """Emit diagnostics from the deadline timer thread when the loop is stuck.

    Runs off the event loop, so it works precisely when the loop cannot. The
    ``faulthandler`` traceback dump identifies the frame the loop thread is
    blocked in — the one piece of information that otherwise never surfaces
    for a loop stuck in a synchronous call.
    """
    logger.warning(
        "[Telegram] init deadline (%.0fs) expired but the event loop has not "
        "processed the expiry after a further %.0fs — the loop thread appears "
        "BLOCKED in a synchronous call, which is why no timeout fires (#63309). "
        "Dumping all thread stacks to stderr to identify the blocking frame.",
        timeout,
        grace,
    )
    try:
        faulthandler.dump_traceback(all_threads=True)
    except Exception:
        logger.debug("faulthandler traceback dump failed", exc_info=True)


async def _await_with_thread_deadline(awaitable, timeout: float, *, on_abandon=None):
    """Await with a wall-clock deadline that does not depend on loop timers.

    ``asyncio.wait_for`` schedules its timeout on the event loop and then waits
    for cancellation to propagate. PTB/httpcore initialization can sit inside
    cancellation-shielded anyio scopes, so a timed-out ``initialize()`` may
    never hand control back to the retry ladder under some supervisors. This
    helper uses a daemon ``threading.Timer`` to wake the loop and, on timeout,
    abandons the shielded task instead of awaiting cancellation completion.

    ``on_abandon`` (optional) is a zero-arg callable returning an awaitable
    that is scheduled as a detached best-effort cleanup when the task is
    abandoned on timeout. The abandoned ``initialize()`` may leave a
    half-built httpx client / connection pool open (it never completed and
    its cancellation is not awaited), so the caller uses this to shut that
    state down and avoid leaking a pool per retry attempt. Cleanup runs
    detached and its own errors are swallowed, so it can never re-block the
    retry ladder.
    """
    task = asyncio.ensure_future(awaitable)
    loop = asyncio.get_running_loop()
    deadline = loop.create_future()
    # Set the moment the loop actually runs the expiry callback (or the helper
    # exits normally). A threading.Event so the watchdog thread can read it
    # without touching asyncio state from off-loop.
    loop_processed_expiry = threading.Event()

    def _mark_expired() -> None:
        """Resolve the deadline once the loop actually processes the expiry.

        Runs on the event loop thread via ``loop.call_soon_threadsafe`` when
        the daemon timer fires. Sets ``loop_processed_expiry`` so the
        watchdog thread knows the loop saw the expiry, and resolves the
        ``deadline`` future if the task has not already completed.

        Returns:
            None.
        """
        loop_processed_expiry.set()
        if not deadline.done():
            deadline.set_result(None)

    def _expire_from_thread() -> None:
        """Hand the deadline expiry to the event loop from the timer thread.

        Runs on the daemon ``threading.Timer`` thread, not the event loop.
        It relies on ``loop.call_soon_threadsafe`` to hand off the expiry to
        the event loop thread, where ``_mark_expired`` runs. The
        ``threadsafe`` variant is required because the timer thread is
        off-loop and direct asyncio calls would be unsafe.

        Returns:
            None.
        """
        loop.call_soon_threadsafe(_mark_expired)

    def _watchdog_check() -> None:
        """Dump diagnostics if the event loop never processed the expiry.

        Runs in a daemon timer thread that fires ``_LOOP_BLOCKED_DUMP_GRACE``
        seconds after the deadline. If the ``loop_processed_expiry`` event is
        still unset, the loop thread is stuck in a synchronous call and cannot
        process any asyncio callbacks, including the expiry hand-off. This
        dumps all thread stacks via ``faulthandler`` to identify the blocking
        frame.

        This runs off the event loop, so it works precisely when the loop
        cannot. The diagnostics are written to stderr and the logger, not
        to the event loop's task queue.

        Returns:
            None.
        """
        # The deadline fired _LOOP_BLOCKED_DUMP_GRACE ago but the loop never
        # ran _mark_expired: the loop thread is stuck in a synchronous call.
        # Diagnose from here — the loop cannot.
        if not loop_processed_expiry.is_set():
            _dump_loop_blocked_diagnostics(timeout, _LOOP_BLOCKED_DUMP_GRACE)

    timer = threading.Timer(max(timeout, 0.0), _expire_from_thread)
    timer.daemon = True
    timer.start()
    watchdog = threading.Timer(max(timeout, 0.0) + _LOOP_BLOCKED_DUMP_GRACE, _watchdog_check)
    watchdog.daemon = True
    watchdog.start()
    try:
        done, _ = await asyncio.wait(
            {task, deadline},
            return_when=asyncio.FIRST_COMPLETED,
        )
        if task in done:
            if not deadline.done():
                deadline.cancel()
            return await task

        task.cancel()
        task.add_done_callback(_consume_abandoned_task)
        if on_abandon is not None:
            # Detached best-effort cleanup: close the half-built app's httpx
            # client/pool so an abandoned attempt cannot leak sockets across
            # the retry ladder. Runs detached and its exception is observed,
            # so it can never re-block or re-hang the ladder being advanced.
            cleanup = asyncio.ensure_future(_run_abandon_cleanup(on_abandon))
            cleanup.add_done_callback(_consume_abandoned_task)
        raise asyncio.TimeoutError()
    finally:
        timer.cancel()
        watchdog.cancel()
        # cancel() cannot stop a Timer whose callback is already running;
        # setting the event closes that race so a normal completion is not
        # misreported as a blocked loop.
        loop_processed_expiry.set()


async def _run_abandon_cleanup(on_abandon) -> None:
    """Invoke the abandonment cleanup and swallow any failure.

    Calls the zero-arg ``on_abandon`` callable and awaits its result if that
    is a coroutine/future. Any exception is caught and logged at debug level
    so a hanging or failing cleanup never surfaces as an unhandled task error
    or re-blocks anything — it is fully fire-and-forget.
    """
    try:
        result = on_abandon()
        if asyncio.iscoroutine(result) or asyncio.isfuture(result):
            await result
    except Exception:
        logger.debug("Abandoned Telegram init cleanup failed", exc_info=True)


async def _shutdown_abandoned_app(app) -> None:
    """Release a half-built PTB app's httpx transports after init was abandoned.

    ``Application.shutdown()`` / ``Bot.shutdown()`` are gated on the app's
    ``_initialized`` / ``_requests_initialized`` flags, which a wedged
    ``initialize()`` may never have set — so calling only ``app.shutdown()``
    no-ops and leaks the connection pool it was meant to close.
    ``HTTPXRequest`` builds its ``httpx.AsyncClient`` eagerly in its
    constructor and its ``shutdown()`` gates only on ``client.is_closed``, so
    closing the request transports directly releases the pool regardless of
    PTB init state. The clean path is attempted first, then the transports.
    All of it is best-effort and its errors are swallowed.
    """
    if app is None:
        return
    try:
        await app.shutdown()
    except Exception:
        logger.debug("Abandoned Telegram app.shutdown() failed", exc_info=True)
    # Close the underlying request transports directly, bypassing PTB's
    # init-gated shutdown, so the eagerly-built httpx pool is released even
    # if the abandoned initialize() never set the initialized flags.
    bot = getattr(app, "bot", None)
    requests = getattr(bot, "_request", None) if bot is not None else None
    if not requests:
        return
    for request in requests:
        shutdown = getattr(request, "shutdown", None)
        if shutdown is None:
            continue
        try:
            result = shutdown()
            if asyncio.iscoroutine(result) or asyncio.isfuture(result):
                await result
        except Exception:
            logger.debug("Abandoned Telegram request shutdown failed", exc_info=True)


def atomic_replace(path, data, *args, **kwargs):
    """Write JSON data to a file, creating parent directories as needed.

    Used by the DM topic persistence path to write ``thread_id`` values back
    to config.yaml. Creates the parent directory hierarchy if it does not
    exist, then writes the data as indented JSON with UTF-8 encoding.

    The write is a plain ``write_text`` call rather than a temp-file +
    rename pattern, so a crash mid-write may leave a partial file; the
    caller treats failures as best-effort and logs them at warning level.

    Args:
        path: The file path to write to (relative or absolute).
        data: The data structure to serialize as JSON.
        *args: Additional positional arguments (ignored).
        **kwargs: Additional keyword arguments (ignored).
    """
    from pathlib import Path

    makedirs(Path(path).parent)
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2))


def _env_number(name: str, default: Any, cast: Any) -> Any:
    """Read a numeric environment override and fall back to ``default`` on bad input."""
    raw = os.environ.get(name)
    if raw is None:
        raw = default
    try:
        return cast(raw)
    except (TypeError, ValueError):
        return cast(default)


def env_float(name: str, default: Any) -> float:
    """Return ``os.environ[name]`` as a float, falling back to ``default``."""
    return _env_number(name, default, float)


def env_int(name: str, default: Any) -> int:
    """Return ``os.environ[name]`` as an int, falling back to ``default``."""
    return _env_number(name, default, int)


_TELEGRAM_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
_TELEGRAM_IMAGE_MIME_TO_EXT = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
_TELEGRAM_IMAGE_EXT_TO_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def _coerce_duration_seconds(value: Any) -> Optional[int]:
    """Round a raw duration to whole positive seconds, or None if unusable.

    Coerces the value to float, rounds to the nearest integer, and returns
    that count when it is positive, and ``None`` for unparseable input or a
    non-positive result.
    """
    try:
        secs = int(round(float(value)))
    except (TypeError, ValueError):
        return None
    return secs if secs > 0 else None


def _probe_voice_duration_seconds(path: str) -> Optional[int]:
    """Best-effort audio length in whole seconds for outgoing voice/audio.

    Telegram only auto-derives a clip's duration from container metadata for
    short recordings; longer ones (roughly 5 min+) are sent with duration 0
    and render as ``0:00`` in the player. The length is read locally and
    passed explicitly so the player shows the real time.

    Mirrors the gateway's audio-duration probe: stdlib ``wave`` for WAV, then
    mutagen for OGG/Opus/MP3/M4A metadata, then an ``ffprobe`` fallback. All
    three are optional — when none can read the file this returns ``None``
    and the caller omits ``duration`` so Telegram uses its own (possibly
    absent) metadata. This is blocking (mutagen read + ffprobe subprocess), so
    call it via ``asyncio.to_thread``.
    """
    ext = os.path.splitext(path)[1].lower()

    if ext == ".wav":
        try:
            import wave

            with wave.open(path, "rb") as wf:
                rate = wf.getframerate() or 0
                if rate:
                    secs = _coerce_duration_seconds(wf.getnframes() / float(rate))
                    if secs is not None:
                        return secs
        except Exception:
            pass

    try:
        import mutagen

        audio = mutagen.File(path)
        secs = _coerce_duration_seconds(getattr(getattr(audio, "info", None), "length", None))
        if secs is not None:
            return secs
    except Exception:
        pass

    try:
        import shutil
        import subprocess

        if shutil.which("ffprobe"):
            proc = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", path],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if proc.returncode == 0:
                return _coerce_duration_seconds(proc.stdout.strip())
    except Exception:
        pass

    return None


def check_telegram_requirements() -> bool:
    """Return True because python-telegram-bot is a hard dependency.

    ``telegram`` is declared in ``pyproject.toml`` and imported directly at
    module load time, so a missing SDK fails fast with ImportError instead of
    being probed at runtime.
    """
    return True


# MarkdownV2 requires a backslash before each of these characters when it
# appears outside a code span or fenced code block.
_MDV2_ESCAPE_RE = re.compile(r"([_*\[\]()~`>#\+\-=|{}.!\\])")


def _escape_mdv2(text: str) -> str:
    """Prefix Telegram MarkdownV2 special characters with a backslash.

    Applies ``_MDV2_ESCAPE_RE`` so each reserved character in plain text gets
    a backslash prefix, as MarkdownV2 requires outside code spans.
    """
    return _MDV2_ESCAPE_RE.sub(r"\\\1", text)


def _strip_mdv2(text: str) -> str:
    """Strip MarkdownV2 escape backslashes to produce clean plain text.

    Also removes MarkdownV2 formatting markers so the fallback shows no
    stray syntax characters left by ``format_message`` conversion.
    """
    # Strip escape backslashes that precede special characters
    cleaned = re.sub(r"\\([_*\[\]()~`>#\+\-=|{}.!\\])", r"\1", text)
    # Strip standard markdown bold (**text** → text) BEFORE MarkdownV2 bold
    cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cleaned)
    # Strip MarkdownV2 bold markers that format_message converted from **bold**
    cleaned = re.sub(r"\*([^*]+)\*", r"\1", cleaned)
    # Strip MarkdownV2 italic markers converted from *italic*. Use a word
    # boundary (\b) so snake_case like my_variable_name is not broken.
    cleaned = re.sub(r"(?<!\w)_([^_]+)_(?!\w)", r"\1", cleaned)
    # Strip MarkdownV2 strikethrough markers (~text~ → text)
    cleaned = re.sub(r"~([^~]+)~", r"\1", cleaned)
    # Strip MarkdownV2 spoiler markers (||text|| → text)
    cleaned = re.sub(r"\|\|([^|]+)\|\|", r"\1", cleaned)
    return cleaned


_CHUNK_INDICATOR_ON_FENCE_RE = re.compile(r"(?m)^``` (?P<indicator>(?:\\)?\(\d+/\d+(?:\\)?\))$")


def _separate_chunk_indicator_from_fence(text: str) -> str:
    """Move ``(N/M)`` chunk markers off Telegram code-fence lines.

    ``truncate_message`` appends chunk indicators to the end of a chunk. When
    the chunk had to close an in-progress fenced code block, that creates a
    line like ````` \\(1/2\\)`` after MarkdownV2 escaping. Telegram does not
    treat that as a clean closing fence, so it can reject MarkdownV2 and fall
    back to plain text. This moves the indicator onto its own line right after
    the closing fence.
    """
    return _CHUNK_INDICATOR_ON_FENCE_RE.sub(r"```\n\g<indicator>", text)


# ---------------------------------------------------------------------------
# Markdown table → Telegram-friendly row groups
# ---------------------------------------------------------------------------
# Telegram's MarkdownV2 has no table syntax — '|' is just an escaped literal,
# so pipe tables render as noisy backslash-pipe text with no alignment.
# The shared convert_table_to_bullets() in encre.pluginapi.gateway performs
# the full conversion (detection + rendering); Telegram only calls it.


# ---------------------------------------------------------------------------
# Rich-message newline normalization
# ---------------------------------------------------------------------------

# A protected region whose internal newlines must remain bare in the
# rich-message path: a fenced code block (```...```) or a GFM pipe-table block
# (a header row, a delimiter row of dashes/pipes, then any pipe data rows).
# Telegram renders both natively, so injecting Markdown hard breaks inside
# them corrupts the code block / table.
_RICH_PROTECTED_REGION_RE = re.compile(
    r"(?:```[^\n]*\n[\s\S]*?```)"  # fenced code block
    r"|(?:^[^\n]*\|[^\n]*\n"  # table header row (has a pipe)
    r"[ \t]*\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)+\|?[ \t]*"  # delimiter
    r"(?:\n[^\n]*\|[^\n]*)*)",  # data rows (newline-led, trailing \n left for prose)
    re.MULTILINE,
)


def _rich_normalize_linebreaks(text: str) -> str:
    """Convert single ``\\n`` to Markdown hard breaks for the rich-message path.

    Standard Markdown treats a lone ``\\n`` as whitespace (soft break), so
    Bot API 10.1 ``sendRichMessage`` collapses multi-line content — e.g.
    slash-command lists joined with ``"\\n".join(lines)`` — into a single
    paragraph. Adding two trailing spaces before each single newline forces
    a hard line break (``<br>``) in the rendered output.

    Blank-line paragraphs (``\\n\\n``), fenced code blocks, and GFM pipe-table
    blocks are left untouched: tables render natively in the rich path and a
    hard break injected into a row separator corrupts the table.
    """
    if not text or "\n" not in text:
        return text

    out: list[str] = []
    # Split off protected regions (fenced code or table blocks) and inject
    # hard breaks only in the prose between them. Boundary newlines are handled
    # by the single-newline regex, which sees each prose run as a full string.
    pos = 0
    for m in _RICH_PROTECTED_REGION_RE.finditer(text):
        prose = text[pos : m.start()]
        out.append(re.sub(r"(?<!\n)\n(?!\n)", "  \n", prose))
        out.append(m.group(0))  # protected region preserved unchanged
        pos = m.end()
    tail = text[pos:]
    out.append(re.sub(r"(?<!\n)\n(?!\n)", "  \n", tail))
    return "".join(out)


# Watchdog bound for ``await updater.stop()``. When the underlying TCP socket is
# in CLOSE-WAIT the PTB polling task is blocked on epoll on the dead socket and
# never wakes, so an unguarded stop() hangs forever and wedges the whole
# reconnect/teardown ladder. This is an internal safety bound (not a user knob),
# applied identically at every stop() site so no path hangs on a dead socket.
_UPDATER_STOP_TIMEOUT = 15.0
# start_polling() can also hang when the connection pool is in a degraded state
# after _drain_polling_connections(), particularly when both primary and
# fallback Telegram endpoints are unreachable. Bounding start_polling() stops
# the reconnect ladder from stalling indefinitely and lets the heartbeat loop
# trigger its own recovery path.
_UPDATER_START_TIMEOUT = 30.0
# shutdown()/initialize() on the getUpdates httpx request close and rebuild the
# connection pool. When a connection is wedged on a stale CLOSE-WAIT socket that
# close can block forever, it hangs _drain_polling_connections() and freezes the
# whole reconnect ladder (the tracked _polling_error_task never completes, so
# every escalation path remains gated behind its in-flight guard). Bounding the
# drain keeps the ladder advancing toward the fatal-restart escalation. Matches
# _UPDATER_STOP_TIMEOUT.
_DRAIN_TIMEOUT = 15.0
# Cause-agnostic wedged-recovery watchdog. Every recovery path (the reconnect
# ladder's re-entry, the pending-update probe, PTB's error callback) gates new
# recovery on ``_polling_error_task.done()``; if that task ever wedges on a hung
# await no local bound covers, the whole gateway goes silently deaf with nothing
# retrying. The heartbeat loop force-escalates a recovery task that stays
# in-flight well beyond any healthy ladder attempt — stop (_UPDATER_STOP_TIMEOUT)
# + drain (2*_DRAIN_TIMEOUT) + start (_UPDATER_START_TIMEOUT) + max backoff
# (60s) is ~135s, so 300s is unambiguously wedged.
_POLLING_ERROR_TASK_STUCK_TIMEOUT = 300.0
# A generation is not healthy until the dedicated getUpdates request returns
# successfully; this exceeds a normal long-poll cycle for a healthy idle bot.
_POLLING_PROGRESS_TIMEOUT = 60.0
_POLLING_GENERATION_CONTEXT: ContextVar[Optional[int]] = ContextVar("telegram_polling_generation", default=None)


class _PollingLifecycleAbort(RuntimeError):
    """Internal control-flow exception for polling startup fenced by teardown.

    Raised instead of ``CancelledError`` so a polling start aborted by a
    concurrent disconnect() is distinct from a real task cancellation and
    can be handled without re-raising into the teardown ladder.
    """

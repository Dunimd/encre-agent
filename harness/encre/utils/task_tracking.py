# Copyright (c) 2026 Dunimd. All rights reserved.
# SPDX-License-Identifier: AGPL-3.0-only

from __future__ import annotations

import asyncio
from typing import Any
from encre.logging_config import get_logger


def track_task(
    task: asyncio.Task[Any],
    bucket: set[asyncio.Task[Any]],
    *,
    logger: Any = None,
    label: str = "background task",
) -> asyncio.Task[Any]:
    """Reference a fire-and-forget task and log any unhandled failure.

    Adds ``task`` to ``bucket``, removes it on completion, and retrieves
    exceptions so they are logged instead of being silently discarded.
    """
    bucket.add(task)

    def _done(done: asyncio.Task[Any]) -> None:
        bucket.discard(done)
        if done.cancelled():
            return
        exc = done.exception()
        if exc is not None:
            (logger or get_logger("encre.tasks")).error(
                "%s failed: %s",
                label,
                exc,
                exc_info=(type(exc), exc, exc.__traceback__),
            )

    task.add_done_callback(_done)
    return task

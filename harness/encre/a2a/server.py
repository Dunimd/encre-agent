#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Starlette A2A JSON-RPC + SSE server for Encre.

Lazily imported via ``encre.a2a``; never imported by the core loop.  Exposes
``create_agent_card`` and ``create_a2a_app``.

``handler`` may be an async callable ``(text: str, context_id: str | None) ->
str | dict``; when omitted (and ``sdk_factory`` omitted), an ``EncreSDK``
instance per ``contextId`` is created lazily so multi-turn ``contextId``
conversations share session history.
"""

from __future__ import annotations

import asyncio
import inspect
import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from encre.logging_config import get_logger

from .card import AgentCard, create_agent_card
from .models import (
    TERMINAL_STATES,
    A2AArtifact,
    Message,
    Task,
    TaskStatus,
    TextPart,
    extract_text,
    new_id,
)

logger = get_logger(__name__)

TaskHandler = Callable[[str, str | None], Any]


def _rpc_ok(rpc_id: Any, result: dict[str, Any]):
    from starlette.responses import JSONResponse

    return JSONResponse({"jsonrpc": "2.0", "id": rpc_id, "result": result})


def _rpc_err(rpc_id: Any, code: int, message: str, data: Any = None):
    from starlette.responses import JSONResponse

    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return JSONResponse({"jsonrpc": "2.0", "id": rpc_id, "error": err})


def _sse_event(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


def _as_bool(value: Any, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() not in ("false", "0", "no", "off")
    return bool(value)


async def _close_quietly(obj: Any) -> None:
    close = getattr(obj, "aclose", None)
    if callable(close):
        try:
            res = close()
            if inspect.isawaitable(res):
                await res
        except Exception as exc:
            logger.debug("A2A SDK close failed: %s", exc)


def create_a2a_app(
    handler: TaskHandler | None = None,
    *,
    card: AgentCard | dict[str, Any],
    sdk_factory: Callable[[], Any] | None = None,
):
    """Create a Starlette app speaking A2A JSON-RPC 2.0 and SSE.

    Routes:
        * ``GET /.well-known/agent-card.json`` (and legacy ``agent.json``)
        * ``POST /`` and ``POST /rpc`` (JSON-RPC: ``message/send``,
          ``message/stream``, ``tasks/get``, ``tasks/cancel``)
    """
    try:
        from starlette.applications import Starlette
        from starlette.responses import JSONResponse, StreamingResponse
        from starlette.routing import Route
    except ImportError as exc:
        raise RuntimeError(
            "encre.a2a server requires the 'starlette' package. "
            "Install it with `pip install starlette uvicorn`."
        ) from exc

    resolved_card = AgentCard.from_dict(card) if isinstance(card, dict) else card
    if not isinstance(resolved_card, AgentCard):
        raise TypeError("card must be an AgentCard or dict")

    tasks: dict[str, Task] = {}
    running: dict[str, asyncio.Task[Any]] = {}
    sdks: dict[str, Any] = {}

    async def _invoke(text: str, context_id: str | None) -> tuple[str, list[A2AArtifact]]:
        if handler is not None:
            out = handler(text, context_id)
            if inspect.isawaitable(out):
                out = await out
            if isinstance(out, str):
                return out, [A2AArtifact(parts=[TextPart(text=out)], name="response")]
            if isinstance(out, dict):
                raw_arts = out.get("artifacts")
                if raw_arts:
                    arts = [
                        A2AArtifact.from_dict(a) if isinstance(a, dict) else a
                        for a in raw_arts
                    ]
                    text_out = out.get("text")
                    if text_out is None:
                        first = arts[0]
                        text_out = (
                            first.text
                            if isinstance(first, A2AArtifact)
                            else extract_text(first.get("parts", []))
                        )
                    return str(text_out or ""), arts
                if "text" in out:
                    answer = str(out["text"])
                elif "answer" in out:
                    answer = str(out["answer"])
                else:
                    answer = json.dumps(out, ensure_ascii=False, default=str)
                return answer, [A2AArtifact(parts=[TextPart(text=answer)], name="response")]
            answer = str(out if out is not None else "")
            return answer, [A2AArtifact(parts=[TextPart(text=answer)], name="response")]

        key = context_id or "_default"
        sdk = sdks.get(key)
        if sdk is None:
            if sdk_factory is not None:
                sdk = sdk_factory()
            else:
                import os

                from encre.config import EncreConfig
                from encre.sdk import EncreSDK

                cfg = EncreConfig(
                    model=os.environ.get("ENCRE_MODEL", "gpt-4o"),
                    backend_type=os.environ.get("ENCRE_BACKEND_TYPE", "openai"),
                    api_key=os.environ.get("ENCRE_API_KEY", ""),
                    permission_mode="auto",
                )
                sdk = EncreSDK.from_config(cfg)
            sdks[key] = sdk
        if hasattr(sdk, "collect"):
            res = sdk.collect(text)
            if inspect.isawaitable(res):
                res = await res
            if isinstance(res, str):
                answer = res
            elif isinstance(res, dict):
                answer = str(res.get("text", ""))
            else:
                answer = str(getattr(res, "text", "") or "")
        else:
            chunks: list[str] = []
            stream = sdk.run(text)
            async for ev in stream:
                piece = getattr(ev, "text", None)
                if isinstance(piece, str):
                    chunks.append(piece)
            answer = "".join(chunks)
        return answer, [A2AArtifact(parts=[TextPart(text=answer)], name="response")]

    async def _execute_task(task_id: str, text: str, context_id: str) -> None:
        task = tasks[task_id]
        try:
            answer, artifacts = await _invoke(text, context_id)
            if task.status.state == "canceled":
                return
            agent_msg = Message(
                role="agent",
                parts=[TextPart(text=answer)],
                contextId=context_id,
                taskId=task_id,
            )
            task.artifacts = artifacts
            task.history.append(agent_msg)
            task.status = TaskStatus(state="completed", message=agent_msg)
        except asyncio.CancelledError:
            logger.debug("A2A task canceled: %s", task_id)
            task.status = TaskStatus(
                state="canceled",
                message=Message(
                    role="agent",
                    parts=[TextPart(text="Task canceled.")],
                    contextId=context_id,
                    taskId=task_id,
                ),
            )
            return
        except Exception as exc:
            logger.debug("A2A task failed: %s", exc)
            task.status = TaskStatus(
                state="failed",
                message=Message(
                    role="agent",
                    parts=[TextPart(text=f"{type(exc).__name__}: {exc}")],
                    contextId=context_id,
                    taskId=task_id,
                ),
            )
        finally:
            running.pop(task_id, None)

    def _start_task(task_id: str, text: str, context_id: str) -> asyncio.Task[Any]:
        tasks[task_id].status = TaskStatus(state="working")
        bg = asyncio.create_task(_execute_task(task_id, text, context_id))
        running[task_id] = bg
        return bg

    async def well_known(_request: Any) -> Any:
        return JSONResponse(resolved_card.to_dict())

    async def jsonrpc_endpoint(request: Any) -> Any:
        try:
            body = await request.json()
        except Exception as exc:
            logger.debug("A2A JSON-RPC parse error: %s", exc)
            return _rpc_err(None, -32700, "Parse error")
        if not isinstance(body, dict):
            return _rpc_err(None, -32600, "Invalid Request")

        rpc_id = body.get("id")
        method = body.get("method")
        params = body.get("params") or {}
        if not isinstance(method, str):
            return _rpc_err(rpc_id, -32600, "Invalid Request: missing method")
        if not isinstance(params, dict):
            return _rpc_err(rpc_id, -32602, "Invalid params: expected object")

        if method in ("message/send", "message/stream"):
            raw_message = params.get("message") or {}
            if not isinstance(raw_message, dict):
                return _rpc_err(rpc_id, -32602, "Invalid params.message")
            parts = raw_message.get("parts") or []
            text = extract_text(parts)
            if not text and isinstance(raw_message.get("text"), str):
                text = raw_message["text"]
            # Tolerate contextId both inside message and at params top level.
            context_id = (
                raw_message.get("contextId")
                or params.get("contextId")
                or new_id()
            )
            requested_id = raw_message.get("taskId") or params.get("taskId")
            task_id = str(requested_id or new_id())
            metadata = raw_message.get("metadata") or params.get("metadata")
            user_msg = Message(
                role=str(raw_message.get("role", "user") or "user"),
                parts=parts or [TextPart(text=text)],
                messageId=str(raw_message.get("messageId") or new_id()),
                contextId=context_id,
                taskId=task_id,
                metadata=metadata,
            )

            existing = tasks.get(task_id)
            if existing is not None and existing.status.state not in TERMINAL_STATES:
                if not raw_message.get("contextId") and not params.get("contextId"):
                    context_id = existing.contextId
                user_msg.contextId = context_id
                existing.history.append(user_msg)
            else:
                task_id = task_id if requested_id and task_id not in tasks else new_id()
                user_msg.taskId = task_id
                tasks[task_id] = Task(
                    id=task_id,
                    contextId=context_id,
                    status=TaskStatus(state="submitted"),
                    artifacts=[],
                    history=[user_msg],
                    metadata=metadata if isinstance(metadata, dict) else None,
                )

            if method == "message/send":
                configuration = params.get("configuration") or {}
                blocking = _as_bool(
                    configuration.get("blocking")
                    if isinstance(configuration, dict)
                    else True,
                    default=True,
                )
                if blocking:
                    bg = _start_task(task_id, text, context_id)
                    try:
                        await bg
                    except asyncio.CancelledError as exc:
                        # Task was canceled via tasks/cancel; return its state.
                        logger.debug("A2A blocking send canceled: %s", exc)
                    return _rpc_ok(rpc_id, tasks[task_id].to_dict())
                initial = tasks[task_id].to_dict()
                _start_task(task_id, text, context_id)
                return _rpc_ok(rpc_id, initial)

            # message/stream -> SSE
            async def sse_stream() -> AsyncIterator[str]:
                yield _sse_event(
                    {
                        "kind": "status-update",
                        "taskId": task_id,
                        "contextId": context_id,
                        "status": TaskStatus(state="working").to_dict(),
                        "final": False,
                    }
                )
                bg = _start_task(task_id, text, context_id)
                try:
                    await bg
                except asyncio.CancelledError as exc:
                    logger.debug("A2A stream task canceled: %s", exc)
                    if tasks[task_id].status.state != "canceled":
                        tasks[task_id].status = TaskStatus(state="canceled")
                task = tasks[task_id]
                state = task.status.state
                if state == "completed":
                    artifact = (
                        task.artifacts[0]
                        if task.artifacts
                        else A2AArtifact(
                            parts=[TextPart(text=task.status.message.text if task.status.message else "")],
                            name="response",
                        )
                    )
                    artifact_dict = (
                        artifact.to_dict()
                        if isinstance(artifact, A2AArtifact)
                        else dict(artifact)
                    )
                    yield _sse_event(
                        {
                            "kind": "artifact-update",
                            "taskId": task_id,
                            "contextId": context_id,
                            "artifact": artifact_dict,
                        }
                    )
                yield _sse_event(
                    {
                        "kind": "status-update",
                        "taskId": task_id,
                        "contextId": context_id,
                        "status": task.status.to_dict(),
                        "final": True,
                    }
                )

            return StreamingResponse(
                sse_stream(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                },
            )

        if method == "tasks/get":
            task_id = str(params.get("id") or "")
            task = tasks.get(task_id)
            if task is None:
                return _rpc_err(
                    rpc_id, -32001, "Task not found", {"taskId": task_id}
                )
            return _rpc_ok(rpc_id, task.to_dict())

        if method == "tasks/cancel":
            task_id = str(params.get("id") or "")
            task = tasks.get(task_id)
            if task is None:
                return _rpc_err(
                    rpc_id, -32001, "Task not found", {"taskId": task_id}
                )
            if task.status.state not in TERMINAL_STATES:
                bg = running.get(task_id)
                if bg is not None and not bg.done():
                    bg.cancel()
                    try:
                        await bg
                    except (asyncio.CancelledError, Exception) as exc:
                        logger.debug("A2A cancel wait finished: %s", exc)
                if task.status.state != "canceled":
                    task.status = TaskStatus(
                        state="canceled",
                        message=Message(
                            role="agent",
                            parts=[TextPart(text="Task canceled.")],
                            contextId=task.contextId,
                            taskId=task.id,
                        ),
                    )
            return _rpc_ok(rpc_id, task.to_dict())

        return _rpc_err(rpc_id, -32601, f"Method not found: {method}")

    @asynccontextmanager
    async def lifespan(_app: Any) -> AsyncIterator[None]:
        yield
        for bg in list(running.values()):
            if not bg.done():
                bg.cancel()
        for bg in list(running.values()):
            try:
                await bg
            except (asyncio.CancelledError, Exception) as exc:
                logger.debug("A2A lifespan task cleanup: %s", exc)
        running.clear()
        for sdk in list(sdks.values()):
            await _close_quietly(sdk)
        sdks.clear()

    app = Starlette(
        routes=[
            Route(
                "/.well-known/agent-card.json",
                well_known,
                methods=["GET"],
            ),
            Route(
                "/.well-known/agent.json",
                well_known,
                methods=["GET"],
            ),
            Route("/", jsonrpc_endpoint, methods=["POST"]),
            Route("/rpc", jsonrpc_endpoint, methods=["POST"]),
        ],
        lifespan=lifespan,
    )
    app.state.a2a_tasks = tasks
    app.state.a2a_running = running
    app.state.a2a_card = resolved_card
    return app


__all__ = ["AgentCard", "create_agent_card", "create_a2a_app"]

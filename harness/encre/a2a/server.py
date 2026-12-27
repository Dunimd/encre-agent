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

"""Starlette A2A JSON-RPC + SSE server for Encre.

Lazily imported via ``encre.a2a``; never imported by the core loop.  Exposes
``create_agent_card`` and ``create_a2a_app`` with durable task storage,
bearer/OAuth-aware authentication, push notifications, task resubscription and
authenticated extended Agent Cards.
"""

from __future__ import annotations

import asyncio
import inspect
import json
from collections import defaultdict
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from encre.logging_config import get_logger

from .auth import build_server_auth
from .card import AgentCard, create_agent_card
from .models import (
    NON_TERMINAL_STATES,
    TERMINAL_STATES,
    A2AArtifact,
    Message,
    PushNotificationConfig,
    Task,
    TaskStatus,
    TextPart,
    extract_text,
    new_id,
)
from .push import PushSender, send_push_notification
from .store import A2ATaskStore, InMemoryA2ATaskStore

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


def _sse_event(payload: dict[str, Any], event_id: str | None = None) -> str:
    prefix = f"id: {event_id}\n" if event_id is not None else ""
    return f"{prefix}data: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


def _as_bool(value: Any, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() not in ("false", "0", "no", "off")
    return bool(value)


def _task_id_param(params: dict[str, Any]) -> str:
    return str(params.get("taskId") or params.get("id") or "")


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
    store: A2ATaskStore | None = None,
    auth: Any = None,
    extended_card: AgentCard | dict[str, Any] | None = None,
    push_sender: PushSender | None = None,
    push_http_client: Any = None,
):
    """Create a Starlette app speaking A2A JSON-RPC 2.0 and SSE.

    Routes:
        * ``GET /.well-known/agent-card.json`` (legacy ``agent.json``)
        * ``POST /`` and ``POST /rpc`` (JSON-RPC methods below)

    RPC methods: ``message/send``, ``message/stream``, ``tasks/get``,
    ``tasks/cancel``, ``tasks/resubscribe``, ``tasks/pushNotificationConfig``
    ``set/get/list/delete`` and ``agent/getAuthenticatedExtendedCard``.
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
    resolved_extended = (
        AgentCard.from_dict(extended_card)
        if isinstance(extended_card, dict)
        else extended_card
    )
    if resolved_extended is not None and not isinstance(resolved_extended, AgentCard):
        raise TypeError("extended_card must be an AgentCard, dict, or None")
    verifier = build_server_auth(auth)
    resolved_store = store if store is not None else InMemoryA2ATaskStore()
    running: dict[str, asyncio.Task[Any]] = {}
    sdks: dict[str, Any] = {}
    subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)
    push_tasks: set[asyncio.Task[Any]] = set()
    sender: PushSender = push_sender or (
        lambda config, payload: send_push_notification(
            config, payload, http_client=push_http_client
        )
    )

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

    def _subscribe(task_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        subscribers[task_id].add(queue)
        return queue

    def _unsubscribe(task_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        bucket = subscribers.get(task_id)
        if not bucket:
            return
        bucket.discard(queue)
        if not bucket:
            subscribers.pop(task_id, None)

    def _publish(task_id: str, event: dict[str, Any]) -> dict[str, Any]:
        payload = dict(event)
        event_id = resolved_store.append_event(task_id, payload)
        payload["eventId"] = event_id
        for queue in list(subscribers.get(task_id, ())):
            queue.put_nowait(dict(payload))
        return payload

    async def _deliver_push(config: PushNotificationConfig, payload: dict[str, Any]) -> None:
        try:
            res = sender(config, payload)
            if inspect.isawaitable(res):
                await res
        except Exception as exc:
            logger.warning("A2A push notification to %s failed: %s", config.url, exc)

    def _schedule_push(task: Task) -> None:
        configs = resolved_store.list_push_configs(task.id)
        if not configs:
            return
        payload = task.to_dict()

        async def _run() -> None:
            for config in configs:
                await _deliver_push(config, payload)

        bg_push = asyncio.create_task(_run())
        push_tasks.add(bg_push)
        bg_push.add_done_callback(push_tasks.discard)

    def _set_status(
        task: Task,
        state: str,
        *,
        message: Message | None = None,
        final: bool = False,
        notify_push: bool = True,
    ) -> dict[str, Any]:
        task.status = TaskStatus(state=state, message=message)
        resolved_store.save(task)
        event = _publish(
            task.id,
            {
                "kind": "status-update",
                "taskId": task.id,
                "contextId": task.contextId,
                "status": task.status.to_dict(),
                "final": bool(final),
            },
        )
        if notify_push:
            _schedule_push(task)
        return event

    async def _execute_task(task_id: str, text: str, context_id: str) -> None:
        task = resolved_store.get(task_id)
        if task is None:
            return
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
            resolved_store.save(task)
            if artifacts:
                artifact = artifacts[0]
                artifact_dict = (
                    artifact.to_dict()
                    if isinstance(artifact, A2AArtifact)
                    else dict(artifact)
                )
                _publish(
                    task_id,
                    {
                        "kind": "artifact-update",
                        "taskId": task_id,
                        "contextId": context_id,
                        "artifact": artifact_dict,
                    },
                )
            _set_status(task, "completed", message=agent_msg, final=True)
        except asyncio.CancelledError:
            logger.debug("A2A task canceled: %s", task_id)
            if task.status.state != "canceled":
                _set_status(
                    task,
                    "canceled",
                    message=Message(
                        role="agent",
                        parts=[TextPart(text="Task canceled.")],
                        contextId=context_id,
                        taskId=task_id,
                    ),
                    final=True,
                )
            return
        except Exception as exc:
            logger.debug("A2A task failed: %s", exc)
            _set_status(
                task,
                "failed",
                message=Message(
                    role="agent",
                    parts=[TextPart(text=f"{type(exc).__name__}: {exc}")],
                    contextId=context_id,
                    taskId=task_id,
                ),
                final=True,
            )
        finally:
            running.pop(task_id, None)

    def _start_task(task_id: str, text: str, context_id: str) -> asyncio.Task[Any]:
        task = resolved_store.get(task_id)
        if task is None:
            raise KeyError(task_id)
        _set_status(task, "working", final=False)
        bg = asyncio.create_task(_execute_task(task_id, text, context_id))
        running[task_id] = bg
        return bg

    async def _stream_task(
        task_id: str,
        queue: asyncio.Queue[dict[str, Any]] | None = None,
        *,
        after_id: str | None = None,
    ) -> AsyncIterator[str]:
        if queue is None:
            queue = _subscribe(task_id)
        seen: set[str] = set()
        try:
            for event in resolved_store.get_events(task_id, after_id=after_id):
                event_id = str(event.get("eventId") or "")
                if event_id:
                    seen.add(event_id)
                yield _sse_event(event, event_id=event_id or None)
            task = resolved_store.get(task_id)
            if task is None or task.status.state in TERMINAL_STATES:
                return
            while True:
                event = await queue.get()
                event_id = str(event.get("eventId") or "")
                if event_id and event_id in seen:
                    continue
                if event_id:
                    seen.add(event_id)
                yield _sse_event(event, event_id=event_id or None)
                if event.get("final") is True:
                    return
        finally:
            _unsubscribe(task_id, queue)

    async def _authorized(request: Any) -> bool:
        if verifier is None:
            return True
        return await verifier.verify(request.headers.get("authorization"))

    def _unauthorized() -> Any:
        return JSONResponse(
            {"error": "unauthorized"},
            status_code=401,
            headers={"WWW-Authenticate": verifier.www_authenticate if verifier else "Bearer"},
        )

    async def well_known(_request: Any) -> Any:
        return JSONResponse(resolved_card.to_dict())

    async def extended_card_endpoint(request: Any) -> Any:
        if not await _authorized(request):
            return _unauthorized()
        card_obj = resolved_extended or resolved_card
        return JSONResponse(card_obj.to_dict())

    def _register_push_config(task_id: str, raw: Any) -> dict[str, Any] | None:
        if not isinstance(raw, dict):
            return None
        cfg = PushNotificationConfig.from_dict(raw)
        if not cfg.url:
            return None
        return resolved_store.set_push_config(task_id, cfg).to_dict()

    async def jsonrpc_endpoint(request: Any) -> Any:
        if not await _authorized(request):
            return _unauthorized()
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
            if not isinstance(parts, list):
                return _rpc_err(rpc_id, -32602, "Invalid params.message.parts")
            text = extract_text(parts)
            if not text and isinstance(raw_message.get("text"), str):
                text = raw_message["text"]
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

            existing = resolved_store.get(task_id)
            if existing is not None and existing.status.state not in TERMINAL_STATES:
                if not raw_message.get("contextId") and not params.get("contextId"):
                    context_id = existing.contextId
                user_msg.contextId = context_id
                existing.history.append(user_msg)
                resolved_store.save(existing)
                task = existing
            else:
                task_id = task_id if requested_id and existing is None else new_id()
                user_msg.taskId = task_id
                task = Task(
                    id=task_id,
                    contextId=context_id,
                    status=TaskStatus(state="submitted"),
                    artifacts=[],
                    history=[user_msg],
                    metadata=metadata if isinstance(metadata, dict) else None,
                )
                resolved_store.save(task)

            configuration = params.get("configuration") or {}
            if isinstance(configuration, dict) and configuration.get("pushNotificationConfig"):
                registered = _register_push_config(
                    task_id, configuration.get("pushNotificationConfig")
                )
                if registered is None:
                    return _rpc_err(rpc_id, -32602, "Invalid pushNotificationConfig")

            if method == "message/send":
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
                        logger.debug("A2A blocking send canceled: %s", exc)
                    current = resolved_store.get(task_id)
                    return _rpc_ok(rpc_id, current.to_dict() if current else task.to_dict())
                initial = task.to_dict()
                _start_task(task_id, text, context_id)
                return _rpc_ok(rpc_id, initial)

            queue = _subscribe(task_id)
            _start_task(task_id, text, context_id)
            return StreamingResponse(
                _stream_task(task_id, queue),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                },
            )

        if method == "tasks/get":
            task_id = _task_id_param(params)
            task = resolved_store.get(task_id)
            if task is None:
                return _rpc_err(rpc_id, -32001, "Task not found", {"taskId": task_id})
            return _rpc_ok(rpc_id, task.to_dict())

        if method == "tasks/cancel":
            task_id = _task_id_param(params)
            task = resolved_store.get(task_id)
            if task is None:
                return _rpc_err(rpc_id, -32001, "Task not found", {"taskId": task_id})
            if task.status.state not in TERMINAL_STATES:
                bg = running.get(task_id)
                if bg is not None and not bg.done():
                    bg.cancel()
                    try:
                        await bg
                    except (asyncio.CancelledError, Exception) as exc:
                        logger.debug("A2A cancel wait finished: %s", exc)
                    task = resolved_store.get(task_id) or task
                if task.status.state != "canceled":
                    _set_status(
                        task,
                        "canceled",
                        message=Message(
                            role="agent",
                            parts=[TextPart(text="Task canceled.")],
                            contextId=task.contextId,
                            taskId=task.id,
                        ),
                        final=True,
                    )
            return _rpc_ok(rpc_id, task.to_dict())

        if method == "tasks/resubscribe":
            task_id = _task_id_param(params)
            task = resolved_store.get(task_id)
            if task is None:
                return _rpc_err(rpc_id, -32001, "Task not found", {"taskId": task_id})
            after_id = (
                params.get("lastEventId")
                or params.get("afterEventId")
                or request.headers.get("last-event-id")
            )
            return StreamingResponse(
                _stream_task(task_id, after_id=str(after_id) if after_id is not None else None),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "X-Accel-Buffering": "no",
                },
            )

        if method == "tasks/pushNotificationConfig/set":
            task_id = _task_id_param(params)
            if resolved_store.get(task_id) is None:
                return _rpc_err(rpc_id, -32001, "Task not found", {"taskId": task_id})
            raw_cfg = params.get("pushNotificationConfig")
            if raw_cfg is None:
                raw_cfg = {k: v for k, v in params.items() if k not in ("taskId", "id")}
                if params.get("id") and not params.get("taskId"):
                    raw_cfg["id"] = params.get("id")
            registered = _register_push_config(task_id, raw_cfg)
            if registered is None:
                return _rpc_err(rpc_id, -32602, "Invalid pushNotificationConfig")
            return _rpc_ok(rpc_id, registered)

        if method == "tasks/pushNotificationConfig/list":
            task_id = _task_id_param(params)
            if resolved_store.get(task_id) is None:
                return _rpc_err(rpc_id, -32001, "Task not found", {"taskId": task_id})
            configs = [cfg.to_dict() for cfg in resolved_store.list_push_configs(task_id)]
            return _rpc_ok(rpc_id, {"taskId": task_id, "configs": configs})

        if method == "tasks/pushNotificationConfig/get":
            task_id = _task_id_param(params)
            if resolved_store.get(task_id) is None:
                return _rpc_err(rpc_id, -32001, "Task not found", {"taskId": task_id})
            config_id = str(
                params.get("pushNotificationConfigId")
                or params.get("configId")
                or ""
            )
            if config_id:
                cfg = resolved_store.get_push_config(task_id, config_id)
            else:
                configs = resolved_store.list_push_configs(task_id)
                cfg = configs[0] if configs else None
            if cfg is None:
                return _rpc_err(rpc_id, -32001, "Push notification config not found")
            return _rpc_ok(rpc_id, cfg.to_dict())

        if method == "tasks/pushNotificationConfig/delete":
            task_id = _task_id_param(params)
            if resolved_store.get(task_id) is None:
                return _rpc_err(rpc_id, -32001, "Task not found", {"taskId": task_id})
            config_id = str(
                params.get("pushNotificationConfigId")
                or params.get("configId")
                or ""
            )
            if not config_id:
                return _rpc_err(rpc_id, -32602, "pushNotificationConfigId required")
            deleted = resolved_store.delete_push_config(task_id, config_id)
            return _rpc_ok(rpc_id, {"taskId": task_id, "id": config_id, "deleted": deleted})

        if method == "agent/getAuthenticatedExtendedCard":
            card_obj = resolved_extended or resolved_card
            return _rpc_ok(rpc_id, card_obj.to_dict())

        return _rpc_err(rpc_id, -32601, f"Method not found: {method}")

    async def _recover_interrupted() -> None:
        for task in resolved_store.list_tasks():
            if task.status.state in NON_TERMINAL_STATES:
                _set_status(
                    task,
                    "failed",
                    message=Message(
                        role="agent",
                        parts=[TextPart(text="Task interrupted by server restart.")],
                        contextId=task.contextId,
                        taskId=task.id,
                    ),
                    final=True,
                )

    @asynccontextmanager
    async def lifespan(_app: Any) -> AsyncIterator[None]:
        await _recover_interrupted()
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
        for push in list(push_tasks):
            push.cancel()
        if push_tasks:
            await asyncio.gather(*push_tasks, return_exceptions=True)
        push_tasks.clear()
        subscribers.clear()
        for sdk in list(sdks.values()):
            await _close_quietly(sdk)
        sdks.clear()

    app = Starlette(
        routes=[
            Route("/.well-known/agent-card.json", well_known, methods=["GET"]),
            Route("/.well-known/agent.json", well_known, methods=["GET"]),
            Route("/.well-known/agent-card-extended.json", extended_card_endpoint, methods=["GET"]),
            Route("/", jsonrpc_endpoint, methods=["POST"]),
            Route("/rpc", jsonrpc_endpoint, methods=["POST"]),
        ],
        lifespan=lifespan,
    )
    app.state.a2a_tasks = resolved_store
    app.state.a2a_running = running
    app.state.a2a_card = resolved_card
    app.state.a2a_auth = verifier
    return app


__all__ = ["AgentCard", "create_agent_card", "create_a2a_app"]
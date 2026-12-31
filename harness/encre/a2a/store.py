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

__doc__ = """Durable task, event and push-config stores for the A2A adapter.

The in-memory store is the default for tests and ephemeral agents.  The file
store persists each task together with its event log and push-notification
configs as one atomically written JSON record, keyed by a SHA-256 of the task
id so arbitrary client-supplied ids can never escape the data directory.
"""


import hashlib
import json
import threading
from pathlib import Path
from typing import Any

from encre.capabilities.fs import atomic_write, read_text

from .models import PushNotificationConfig, Task


class A2ATaskStore:
    """Common synchronous interface implemented by A2A stores."""

    def get(self, task_id: str) -> Task | None:
        raise NotImplementedError

    def save(self, task: Task) -> None:
        raise NotImplementedError

    def list_tasks(self) -> list[Task]:
        raise NotImplementedError

    def append_event(self, task_id: str, event: dict[str, Any]) -> str:
        raise NotImplementedError

    def get_events(self, task_id: str, after_id: str | None = None) -> list[dict[str, Any]]:
        raise NotImplementedError

    def set_push_config(self, task_id: str, config: PushNotificationConfig) -> PushNotificationConfig:
        raise NotImplementedError

    def get_push_config(self, task_id: str, config_id: str) -> PushNotificationConfig | None:
        raise NotImplementedError

    def list_push_configs(self, task_id: str) -> list[PushNotificationConfig]:
        raise NotImplementedError

    def delete_push_config(self, task_id: str, config_id: str) -> bool:
        raise NotImplementedError



class InMemoryA2ATaskStore(A2ATaskStore):
    """Process-local A2A store.  Suitable for tests and ephemeral servers."""

    def __init__(self) -> None:
        self._tasks: dict[str, Task] = {}
        self._events: dict[str, list[tuple[str, dict[str, Any]]]] = {}
        self._push: dict[str, dict[str, PushNotificationConfig]] = {}
        self._next_event = 1
        self._lock = threading.RLock()

    def get(self, task_id: str) -> Task | None:
        with self._lock:
            return self._tasks.get(task_id)

    def save(self, task: Task) -> None:
        with self._lock:
            self._tasks[task.id] = task

    def list_tasks(self) -> list[Task]:
        with self._lock:
            return list(self._tasks.values())

    def append_event(self, task_id: str, event: dict[str, Any]) -> str:
        with self._lock:
            event_id = str(self._next_event)
            self._next_event += 1
            payload = dict(event)
            payload.setdefault("eventId", event_id)
            self._events.setdefault(task_id, []).append((event_id, payload))
            return event_id

    def get_events(self, task_id: str, after_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            rows = list(self._events.get(task_id, []))
        if after_id is not None:
            for index, (event_id, _event) in enumerate(rows):
                if event_id == str(after_id):
                    rows = rows[index + 1 :]
                    break
        return [dict(event) for _event_id, event in rows]

    def set_push_config(self, task_id: str, config: PushNotificationConfig) -> PushNotificationConfig:
        with self._lock:
            self._push.setdefault(task_id, {})[config.id] = config
        return config

    def get_push_config(self, task_id: str, config_id: str) -> PushNotificationConfig | None:
        with self._lock:
            return self._push.get(task_id, {}).get(config_id)

    def list_push_configs(self, task_id: str) -> list[PushNotificationConfig]:
        with self._lock:
            return list(self._push.get(task_id, {}).values())

    def delete_push_config(self, task_id: str, config_id: str) -> bool:
        with self._lock:
            bucket = self._push.get(task_id)
            if not bucket or config_id not in bucket:
                return False
            del bucket[config_id]
            if not bucket:
                self._push.pop(task_id, None)
            return True


class FileA2ATaskStore(A2ATaskStore):
    """Atomic JSON-per-task store with durable events and push configs."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _path(self, task_id: str) -> Path:
        digest = hashlib.sha256(task_id.encode("utf-8")).hexdigest()
        return self.root / f"{digest}.json"

    def _read_record(self, task_id: str) -> dict[str, Any] | None:
        path = self._path(task_id)
        if not path.is_file():
            return None
        try:
            raw = read_text(str(path))
            data = json.loads(raw)
        except Exception:
            return None
        return data if isinstance(data, dict) else None

    def _write_record(self, task_id: str, record: dict[str, Any]) -> None:
        atomic_write(
            self._path(task_id),
            json.dumps(record, ensure_ascii=False, default=str).encode("utf-8"),
            root=self.root,
        )

    def _ensure_record(self, task_id: str) -> dict[str, Any]:
        record = self._read_record(task_id)
        if record is None:
            record = {"task": None, "events": [], "push_configs": [], "next_event": 1}
        record.setdefault("events", [])
        record.setdefault("push_configs", [])
        record.setdefault("next_event", 1)
        return record

    def get(self, task_id: str) -> Task | None:
        with self._lock:
            record = self._read_record(task_id)
            if not record or not isinstance(record.get("task"), dict):
                return None
            return Task.from_dict(record["task"])

    def save(self, task: Task) -> None:
        with self._lock:
            record = self._ensure_record(task.id)
            record["task"] = task.to_dict()
            self._write_record(task.id, record)

    def list_tasks(self) -> list[Task]:
        rows: list[Task] = []
        with self._lock:
            for path in sorted(self.root.glob("*.json")):
                try:
                    record = json.loads(read_text(str(path)))
                except Exception:
                    continue
                if isinstance(record, dict) and isinstance(record.get("task"), dict):
                    rows.append(Task.from_dict(record["task"]))
        return rows

    def append_event(self, task_id: str, event: dict[str, Any]) -> str:
        with self._lock:
            record = self._ensure_record(task_id)
            event_id = str(record["next_event"])
            record["next_event"] = int(record["next_event"]) + 1
            payload = dict(event)
            payload.setdefault("eventId", event_id)
            record["events"].append({"id": event_id, "event": payload})
            self._write_record(task_id, record)
            return event_id

    def get_events(self, task_id: str, after_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            record = self._read_record(task_id)
            rows = list((record or {}).get("events") or [])
        if after_id is not None:
            for index, row in enumerate(rows):
                if str(row.get("id")) == str(after_id):
                    rows = rows[index + 1 :]
                    break
        return [dict(row.get("event") or {}) for row in rows]

    def set_push_config(self, task_id: str, config: PushNotificationConfig) -> PushNotificationConfig:
        with self._lock:
            record = self._ensure_record(task_id)
            configs = [
                row
                for row in record["push_configs"]
                if str((row or {}).get("id")) != config.id
            ]
            configs.append(config.to_dict())
            record["push_configs"] = configs
            self._write_record(task_id, record)
        return config

    def get_push_config(self, task_id: str, config_id: str) -> PushNotificationConfig | None:
        with self._lock:
            record = self._read_record(task_id) or {}
            for row in record.get("push_configs") or []:
                if str((row or {}).get("id")) == config_id:
                    return PushNotificationConfig.from_dict(row)
        return None

    def list_push_configs(self, task_id: str) -> list[PushNotificationConfig]:
        with self._lock:
            record = self._read_record(task_id) or {}
            return [
                PushNotificationConfig.from_dict(row)
                for row in (record.get("push_configs") or [])
                if isinstance(row, dict)
            ]

    def delete_push_config(self, task_id: str, config_id: str) -> bool:
        with self._lock:
            record = self._read_record(task_id)
            if not record:
                return False
            before = list(record.get("push_configs") or [])
            after = [
                row
                for row in before
                if str((row or {}).get("id")) != config_id
            ]
            if len(after) == len(before):
                return False
            record["push_configs"] = after
            self._write_record(task_id, record)
            return True


__all__ = ["A2ATaskStore", "InMemoryA2ATaskStore", "FileA2ATaskStore"]
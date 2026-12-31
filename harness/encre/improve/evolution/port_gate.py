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

__doc__ = """The safety half of the evolution port: write gate and probation ledger.

Split out of :mod:`encre.improve.evolution.port` (which re-exports both classes
and the shared metric constants) so the port module stays under the file-size
ceiling.
"""


import contextlib
import re
import shutil
import time
import uuid
from pathlib import Path
from typing import Any

from encre.capabilities.fs import copy_tree, move, remove_tree, rename
from encre.logging_config import get_logger
from encre.storage.io import local_path, read_json, write_json
from encre.storage.keys import storage_key

logger = get_logger(__name__)

# A snapshot is a full byte copy of the memory root (single-digit MB once the
# layer ledgers are compacted; it was ~150 MB before compaction existed).
# Without a ceiling, one snapshot per new agent/rollback process grows the data
# dir without bound. Existing snapshots are never touched by this constant --
# only newly created snapshots are pruned.
_MAX_SNAPSHOTS = 10
_SNAPSHOT_ID_RE = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{8}$")

__all__ = [
    "EvolutionWriteGate",
    "ProbationLedger",
]

#: Metric keys that decide whether a pass may stand.  ``higher_is_better`` is
#: inverted for effort metrics (fewer corrections / rework is better).
_EFFORT_METRICS = ("correction_rate", "rework_rounds", "restatement_rate")
#: Quality is measured by outcome evidence, not by the agent's self-report:
#: ``confirmation_rate`` is the share of recalled memories that survived the
#: turn that used them (see ``MemoryLayerStore.evidence``).
_QUALITY_METRICS = ("first_pass_acceptance", "confirmation_rate")

#: A metric must move by more than this to count as a regression (noise floor).
_REGRESSION_EPSILON = 0.02

#: Minimum number of *new* scored turns a window must contain before any
#: comparison is trusted.  Three turns cannot resolve a two-point difference;
#: judging on them turned noise into commits and rollbacks.
_MIN_WINDOW_SAMPLES = 8

#: Weight of each candidate priority signal when ordering the consolidation backlog.
_PRIORITY_WEIGHTS = {
    "corrections": 3.0,
    "failures": 2.0,
    "conflicts": 2.0,
    "repeats": 1.0,
}


class EvolutionWriteGate:
    """Snapshot / review / protect: the safety half of self-evolution.

    The gate makes a reflection pass reversible.  A snapshot is a byte copy
    of the memory root; a restore first snapshots the *current* state, so an
    undo is itself undoable.  Protected nodes (human-authored files, anything
    stamped ``protected``) are never a legal machine write target -- the gate
    exposes that decision so the graph and the strategies agree on one rule.
    """

    def __init__(
        self,
        layers: Any = None,
        *,
        memory_root: str | Path | None = None,
        snapshot_root: str | Path | None = None,
    ) -> None:
        self._layers = layers
        root = memory_root
        if root is None:
            root = getattr(layers, "root", None)
        self._memory_key = str(root) if root is not None else storage_key("memory")
        self._snapshot_key = (
            str(snapshot_root)
            if snapshot_root is not None
            else self._snapshot_child("evolution", "snapshots")
        )

    def _snapshot_child(self, *parts: str) -> str:
        if Path(self._memory_key).is_absolute():
            return str(Path(self._memory_key).joinpath(*parts))
        return storage_key(self._memory_key, *parts)

    def _snapshot_file(self, *parts: str) -> str:
        if Path(self._snapshot_key).is_absolute():
            return str(Path(self._snapshot_key).joinpath(*parts))
        return storage_key(self._snapshot_key, *parts)

    def _memory_local(self) -> Path | None:
        return local_path(self._memory_key)

    def _snapshot_local(self) -> Path | None:
        return local_path(self._snapshot_key)

    @property
    def snapshot_root(self) -> Path:
        """Local directory holding every snapshot (diagnostics only)."""
        return self._snapshot_local() or Path(self._snapshot_key)

    def _prune_snapshots(self) -> None:
        """Retire snapshots beyond ``_MAX_SNAPSHOTS`` without deleting memory.

        Retired snapshots are moved under ``retired/`` instead of removed:
        memory (including its backups) is only ever faded, never deleted.
        """
        snapshot_root = self._snapshot_local()
        if snapshot_root is None:
            return
        try:
            entries = [
                p for p in snapshot_root.iterdir()
                if p.is_dir() and _SNAPSHOT_ID_RE.match(p.name)
            ]
            entries.sort(key=lambda p: p.stat().st_mtime_ns)
            retired = snapshot_root / "retired"
            for stale in entries[:-_MAX_SNAPSHOTS]:
                retired.mkdir(parents=True, exist_ok=True)
                target = retired / stale.name
                if target.exists():
                    target = retired / f"{stale.name}-{uuid.uuid4().hex[:6]}"
                rename(stale, target)
        except Exception:
            logger.warning("snapshot pruning failed", exc_info=True)

    def snapshot(self, label: str = "") -> str:
        """Copy the memory root into a new snapshot and return its id."""
        memory_root = self._memory_local()
        snapshot_root = self._snapshot_local()
        if memory_root is None or snapshot_root is None or not memory_root.is_dir():
            return ""
        snapshot_id = "{0}-{1}".format(
            time.strftime("%Y%m%d-%H%M%S"), uuid.uuid4().hex[:8]
        )
        dest = snapshot_root / snapshot_id
        try:
            dest.mkdir(parents=True, exist_ok=True)
            # The snapshot root lives inside the memory root, so copying the
            # whole tree would embed the snapshots directory in its own
            # snapshot -- every pass would then duplicate the previous ones and
            # grow without bound.  Snapshots are derived data, never state.
            copy_tree(
                memory_root,
                dest / "memory",
                ignore=shutil.ignore_patterns(snapshot_root.name),
            )
            write_json(
                self._snapshot_file(snapshot_id, "manifest.json"),
                {
                    "id": snapshot_id,
                    "label": str(label or ""),
                    "created_at": time.time(),
                    "source": self._memory_key,
                },
            )
        except Exception:
            logger.warning("snapshot failed", exc_info=True)
            return ""
        self._prune_snapshots()
        return snapshot_id

    def restore(self, snapshot_id: str) -> bool:
        """Restore ``snapshot_id`` over the live memory root (undoable).

        Snapshots live *inside* the memory root (``memory/evolution/snapshots``),
        so the snapshot must be copied out to a sibling staging directory
        *before* the live tree is touched: deleting the live tree first also
        deleted the snapshot source, and the failed copy then left the memory
        directory gone for good.  The swap is two renames with the previous
        tree kept as a backup until the new tree is in place.
        """
        if not snapshot_id:
            return False
        memory_root = self._memory_local()
        snapshot_root = self._snapshot_local()
        if memory_root is None or snapshot_root is None:
            return False
        dest = snapshot_root / str(snapshot_id)
        source = dest / "memory"
        if not source.is_dir():
            logger.warning("snapshot %s is missing", snapshot_id)
            return False
        # The undo must itself be undoable.
        pre_id = self.snapshot("pre-restore:{0}".format(snapshot_id))
        parent = memory_root.parent
        token = uuid.uuid4().hex[:8]
        staging = parent / f".memory-restore-{token}"
        backup = parent / f".memory-backup-{token}"
        try:
            copy_tree(source, staging)
        except Exception:
            logger.warning("restore failed", exc_info=True)
            remove_tree(staging, ignore_errors=True)
            return False
        try:
            if memory_root.exists():
                rename(memory_root, backup)
            rename(staging, memory_root)
        except Exception:
            logger.warning("restore failed", exc_info=True)
            if not memory_root.exists() and backup.exists():
                with contextlib.suppress(Exception):
                    rename(backup, memory_root)
            remove_tree(staging, ignore_errors=True)
            return False
        # The restored tree is a snapshot copy: the snapshots directory was
        # excluded when it was captured, so carry the pre-restore snapshot
        # over from the backup to keep the undo reachable.
        with contextlib.suppress(Exception):
            rel = snapshot_root.relative_to(memory_root)
            if pre_id:
                src_pre = backup / rel / pre_id
                dst_pre = memory_root / rel / pre_id
                if src_pre.is_dir():
                    dst_pre.parent.mkdir(parents=True, exist_ok=True)
                    copy_tree(src_pre, dst_pre)
        # The replaced live tree is memory: preserve it as a snapshot instead
        # of deleting it.  Nothing in the memory layer is ever removed outright.
        with contextlib.suppress(Exception):
            live_id = "{0}-{1}".format(
                time.strftime("%Y%m%d-%H%M%S"), uuid.uuid4().hex[:8]
            )
            live_dir = snapshot_root / live_id
            live_dir.mkdir(parents=True, exist_ok=True)
            move(str(backup), str(live_dir / "memory"))
            write_json(
                self._snapshot_file(live_id, "manifest.json"),
                {
                    "id": live_id,
                    "label": "pre-restore-live:{0}".format(snapshot_id),
                    "created_at": time.time(),
                    "source": self._memory_key,
                },
            )
            self._prune_snapshots()
        if backup.exists():
            move(str(backup), str(snapshot_root / f"retired-{uuid.uuid4().hex[:8]}"))
        reload = getattr(self._layers, "reload", None)
        if callable(reload):
            with contextlib.suppress(Exception):
                reload()
        logger.info("restored snapshot %s", snapshot_id)
        return True

    def protect(self, entry: Any) -> bool:
        """Whether ``entry`` is a protected (machine-immutable) node."""
        checker = getattr(self._layers, "is_protected", None)
        if callable(checker):
            try:
                return bool(checker(entry))
            except Exception:
                logger.debug("protect check failed", exc_info=True)
        meta = getattr(entry, "metadata", {}) or {}
        source = str(getattr(entry, "source", "") or "")
        return (
            bool(meta.get("protected"))
            or source.startswith("md:")
            or str(meta.get("origin", "") or "") == "directive"
        )

    @staticmethod
    def prioritize(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Order consolidation candidates by replay priority, not by recency.

        Corrections outrank failures, failures and contradictions outrank
        repetition: the pass revisits what proved the current behavior wrong.
        """

        def _score(candidate: dict[str, Any]) -> float:
            return sum(
                _PRIORITY_WEIGHTS.get(key, 0.0) * float(candidate.get(key, 0) or 0)
                for key in _PRIORITY_WEIGHTS
            )

        return sorted(candidates, key=_score, reverse=True)

    @staticmethod
    def _regressed(before: dict[str, float], after: dict[str, float]) -> bool:
        """Whether effort grew or quality dropped beyond the noise floor."""
        for key in _EFFORT_METRICS:
            if float(after.get(key, 0.0)) > float(before.get(key, 0.0)) + _REGRESSION_EPSILON:
                return True
        for key in _QUALITY_METRICS:
            if float(after.get(key, 1.0)) < float(before.get(key, 1.0)) - _REGRESSION_EPSILON:
                return True
        return False

    @staticmethod
    def _improved(before: dict[str, float], after: dict[str, float]) -> bool:
        """Whether effort fell or quality rose beyond the noise floor."""
        for key in _EFFORT_METRICS:
            if float(after.get(key, 0.0)) < float(before.get(key, 0.0)) - _REGRESSION_EPSILON:
                return True
        for key in _QUALITY_METRICS:
            if float(after.get(key, 1.0)) > float(before.get(key, 1.0)) + _REGRESSION_EPSILON:
                return True
        return False

    @classmethod
    def compare(cls, before: dict[str, float], after: dict[str, float]) -> str:
        """Classify a window as ``degraded`` / ``neutral`` / ``improved``.

        A window that does not contain at least :data:`_MIN_WINDOW_SAMPLES`
        new scored turns is always ``neutral``: below that, the difference
        between two rates is indistinguishable from noise, and acting on it
        produced confidence in random fluctuations.
        """
        window = float(after.get("attempts", 0.0) or 0.0) - float(
            before.get("attempts", 0.0) or 0.0
        )
        if window < _MIN_WINDOW_SAMPLES:
            return "neutral"
        if cls._regressed(before, after):
            return "degraded"
        if cls._improved(before, after):
            return "improved"
        return "neutral"

    def review(
        self,
        snapshot_id: str,
        before: dict[str, float],
        after: dict[str, float],
    ) -> bool:
        """Roll the pass back when it regressed; return whether it did."""
        if not self._regressed(before, after):
            return False
        if not snapshot_id:
            logger.warning("regression without a snapshot")
            return False
        restored = self.restore(snapshot_id)
        if restored:
            logger.info("pass rolled back: %s", snapshot_id)
        return restored


class ProbationLedger:
    """Persistent promise-keeping window for candidate claims.

    A candidate may act before its value is proven, but only for ``window``
    comparable runs.  Settling with ``degraded`` rolls it back immediately; a
    window that ends without ``improved`` also rolls back.  State is a plain
    JSON file so the window survives restarts.
    """

    #: Comparable runs a claim may act before its value must be proven.  The
    #: window is per task class: a memory claim needs enough scored turns to
    #: separate signal from noise, a skill claim needs independent uses.
    DEFAULT_WINDOW = 8
    _WINDOW_BY_CLASS = {"memory": 8, "skill": 5}

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = (
            str(path)
            if path is not None
            else storage_key("memory", "evolution", "probation.json")
        )
        self._entries: list[dict[str, Any]] = self._load()

    def _load(self) -> list[dict[str, Any]]:
        try:
            data = read_json(str(self._path), default=None)
        except Exception:
            logger.debug("load failed", exc_info=True)
            return []
        if isinstance(data, dict) and isinstance(data.get("entries"), list):
            return [entry for entry in data["entries"] if isinstance(entry, dict)]
        return []

    def _save(self) -> None:
        try:
            write_json(str(self._path), {"entries": self._entries})
        except Exception:
            logger.warning("save failed", exc_info=True)

    def open(
        self,
        *,
        task_class: str,
        target: str,
        snapshot_id: str,
        window: int | None = None,
        evidence: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Register a new probationary claim and return its record."""
        entry = {
            "id": uuid.uuid4().hex[:12],
            "task_class": str(task_class or ""),
            "target": str(target or ""),
            "state": "probation",
            "window": int(
                window
                or self._WINDOW_BY_CLASS.get(str(task_class or ""), self.DEFAULT_WINDOW)
            ),
            "rounds": 0,
            "snapshot_id": str(snapshot_id or ""),
            "evidence": dict(evidence or {}),
            "created_at": time.time(),
            "settled_at": 0.0,
        }
        self._entries.append(entry)
        if len(self._entries) > 400:
            self._entries = self._entries[-400:]
        self._save()
        return entry

    def settle(self, task_class: str, outcome: str) -> list[dict[str, Any]]:
        """Advance the window for ``task_class`` and return settled claims."""
        settled: list[dict[str, Any]] = []
        for entry in self._entries:
            if entry.get("state") != "probation":
                continue
            if str(entry.get("task_class", "")) != str(task_class or ""):
                continue
            entry["rounds"] = int(entry.get("rounds", 0)) + 1
            if outcome == "degraded":
                entry["state"] = "rolled_back"
            elif outcome == "improved":
                entry["state"] = "committed"
            elif entry["rounds"] >= int(entry.get("window", self.DEFAULT_WINDOW)):
                # The window closed without proof: undo the promise.
                entry["state"] = "rolled_back"
            else:
                continue
            entry["settled_at"] = time.time()
            settled.append(dict(entry))
        if settled:
            self._save()
        return settled

    def active(self) -> list[dict[str, Any]]:
        """Every claim still inside its promise-keeping window."""
        return [dict(entry) for entry in self._entries if entry.get("state") == "probation"]

    def all(self) -> list[dict[str, Any]]:
        """Every recorded claim (audit view)."""
        return [dict(entry) for entry in self._entries]

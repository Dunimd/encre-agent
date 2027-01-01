#!/usr/bin/env python3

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


import sys
import time
from datetime import datetime, timedelta
from typing import Any
from encre.storage.io import read_json, write_json
from encre.storage.keys import storage_key
from encre.time_format import local_day_key, local_hour, resolve_timezone, to_configured_datetime

from ._consolidation_common import (
    GRAY_ZONE_HI as GRAY_ZONE_HI,
    GRAY_ZONE_LO as GRAY_ZONE_LO,
    _BELIEF_FLOW_DAYS as _BELIEF_FLOW_DAYS,
    _EVOLUTION_DEFAULTS as _EVOLUTION_DEFAULTS,
    logger as logger,
)


def _config_path() -> str:
    """Logical key of the shared evolution config document (ciphertext at rest)."""
    return storage_key("memory", "evolution", "evolution.json")


def load_evolution_config() -> dict[str, Any]:
    """Load the evolution config (missing keys -> defaults, corrupt -> all)."""
    try:
        data = read_json(_config_path())
        if isinstance(data, dict):
            legacy_model = str(data.get("evolution_model") or "").strip()
            known = {key: value for key, value in data.items() if key in _EVOLUTION_DEFAULTS}
            merged = {**_EVOLUTION_DEFAULTS, **known}
            # Migrate the short-lived whole-drive default to OS-managed dirs only.
            if sys.platform == "win32" and known.get("env_file_exclude_paths") == ["C:\\"]:
                merged["env_file_exclude_paths"] = list(_EVOLUTION_DEFAULTS["env_file_exclude_paths"])
            if legacy_model:
                if not str(merged.get("decision_model") or "").strip():
                    merged["decision_model"] = legacy_model
                if not str(merged.get("execution_model") or "").strip():
                    merged["execution_model"] = legacy_model
            tool_mode = str(merged.get("autonomy_tool_mode") or "").strip().lower()
            merged["autonomy_tool_mode"] = "write" if tool_mode == "write" else "readonly"
            return merged
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    return dict(_EVOLUTION_DEFAULTS)


def save_evolution_config(cfg: dict[str, Any]) -> None:
    """Persist the evolution config (failure logged only)."""
    try:
        write_json(_config_path(), cfg)
    except Exception:
        logger.warning("failed to persist config", exc_info=True)


def resolve_evolution_model(key: str = "execution_model") -> str:
    """Resolve an explicit role model override (never the session model).

    Reads *key* (``decision_model`` or ``execution_model``) from the shared
    evolution config.  An unset decision model follows the execution model;
    otherwise an empty value falls back to the first enabled model in the main
    configuration so judgment calls and long-haul autonomy never silently
    inherit the active chat session's model.
    """
    cfg = load_evolution_config() or {}
    model = str(cfg.get(key) or "").strip()
    if not model and key == "decision_model":
        model = str(cfg.get("execution_model") or "").strip()
    if model:
        return model
    try:
        from encre.config import EncreConfig

        models = EncreConfig.from_file().get_enabled_models()
        if models:
            first = models[0]
            return str(getattr(first, "model_id", "") or getattr(first, "name", "") or "")
    except Exception:
        logger.debug("default evolution model resolution failed", exc_info=True)
    return ""


class ConsolidationPass:
    """Scheduled corpus-wide consolidation pass over the memory graph.

    Args:
        store: The memory graph store to consolidate.
        curator: Optional :class:`~encre.memdir.curator.MemoryCurator`; when
            present its corpus passes (pruning) are reused instead of
            duplicated -- one pruning implementation, never two.
        consolidation_hour: Local hour (0-23) the pass prefers to run at.
        enabled: Master switch; a disabled consolidator keeps its thread off.
        queue: Optional arbitration queue
            (:class:`~encre.memdir.arbitration.ArbitrationQueue`-shaped, with
            ``enqueue`` and the producer doors).  This is the *producer* half
            of the funnel: gray-zone nodes and distilled hypotheses enter
            here.
        executor: Optional arbitration executor
            (:class:`~encre.memdir.arbitration.ArbitrationExecutor`-shaped,
            with ``drain``).  This is the *consumption* half: when anything
            was enqueued this pass, the drain runs inside the consolidation window
            (bounded per pass).
            so hypothesis mining shares the window and the funnel.  The consolidation
            report stays the audit record either way.
        reflection_hook: Optional callable that replaces the direct
            ``run_once`` invocation of a scheduled pass.  The owning engine
            passes the evolution port's ``reflect``, so the idle/night trigger
            gets the snapshot/review/rollback safety net; the hook itself calls
            ``run_once`` through the consolidation strategy, never a second pass.
    """

    def __init__(
        self,
        store: Any,
        *,
        curator: Any = None,
        consolidation_hour: int = 0,
        enabled: bool = True,
        queue: Any = None,
        executor: Any = None,
        on_run: Any = None,
        idle_probe: Any = None,
        reflection_hook: Any = None,
    ) -> None:
        self._store = store
        self._curator = curator
        self._queue = queue
        self._executor = executor
        self._consolidation_hour = max(0, min(23, int(consolidation_hour)))
        self._enabled = bool(enabled)
        # Idle probe: ``() -> bool`` answering "is the machine free right
        # now?" (no live user conversation).  Injected by the owning engine;
        # without one the consolidator falls back to the periodic hour only.
        self._idle_probe = idle_probe
        # Reflection hook: the owning engine's evolution-port ``reflect``
        # callable.  When present the scheduled pass goes through the port
        # (snapshot -> consolidate -> review -> rollback), so the idle/night
        # trigger and any on-demand pass share one implementation.  Without a
        # hook the pass runs :meth:`run_once` directly.
        self._reflection_hook = reflection_hook
        self._last_run_ts: float = 0.0
        # Optional completion callback (set by the owning engine): invoked
        # with the pass summary after every run.
        self._on_run = on_run
        self._last_run_date: str = ""

    # ------------------------------------------------------------------
    # Scheduling (clock-driven by the background driver -- no private thread)
    # ------------------------------------------------------------------

    def maybe_run(self) -> bool:
        """Run one pass when the consolidation window is due; return whether it ran.

        The single scheduling entry point, driven by the background driver's
        heartbeat (there is no private timer thread any more).  Two trigger
        paths share one gating:

        * **Nightly floor** -- once per local day at/after the shared
          ``autonomy_quiet_start`` hour (the original guarantee; a machine
          that never sits idle still gets its periodic housekeeping).
        * **Idle drive** -- whenever the injected ``idle_probe`` says the
          machine is free and at least ``consolidation_interval_hours`` have
          passed since the last pass.

        The shared evolution config is hot-read every call, so a change
        saved from the desktop's self-evolution panel takes effect without
        a restart.  The single ``autonomy_enabled`` switch governs both
        autonomous runs and consolidation consolidation.
        """
        try:
            cfg = load_evolution_config()
            try:
                quiet_start = int(cfg.get("autonomy_quiet_start", self._consolidation_hour))
                self._consolidation_hour = max(0, min(23, quiet_start))
            except (TypeError, ValueError) as exc:
                logger.debug("invalid quiet_start value in autonomy config: %s", exc)
            self._enabled = bool(cfg.get("autonomy_enabled", self._enabled))
            if not self._enabled:
                return False
            today = local_day_key()
            hour = local_hour()
            nightly_due = self._last_run_date != today and hour >= self._consolidation_hour
            idle_due = False
            if callable(self._idle_probe):
                try:
                    min_interval = float(cfg.get("consolidation_interval_hours", 6) or 6)
                except (TypeError, ValueError):
                    min_interval = 6.0
                min_interval = max(0.5, min_interval) * 3600.0
                try:
                    machine_idle = bool(self._idle_probe())
                except Exception:
                    logger.debug("idle probe failed", exc_info=True)
                    machine_idle = False
                idle_due = machine_idle and (time.time() - self._last_run_ts) >= min_interval
            if not (nightly_due or idle_due):
                return False
            self._last_run_date = today
            self._last_run_ts = time.time()
            self._run_pass()
            return True
        except Exception:
            logger.warning("consolidation tick failed", exc_info=True)
            return False

    def _run_pass(self) -> None:
        """Run one pass, through the owner's reflection hook when present.

        The hook is the evolution port's ``reflect``: it snapshots the
        substrate before the pass, reviews the effort metrics afterwards and
        rolls back a regression.  A failing hook degrades to the raw pass so
        the periodic guarantee survives a broken port.
        """
        hook = self._reflection_hook
        if callable(hook):
            try:
                hook()
                return
            except Exception:
                logger.warning(
                    "reflection hook failed; running the raw pass",
                    exc_info=True,
                )
        self.run_once()

    # ------------------------------------------------------------------
    # The pass
    # ------------------------------------------------------------------

    def run_once(self) -> dict[str, Any]:
        """Run one full consolidation pass and write the consolidation report.

        Returns:
            A summary dict with the pass counts (also logged).
        """
        summary: dict[str, Any] = {"ts": time.time(), "archived": 0, "pruned": 0, "gray_zone": []}
        # 1) Decay sweep: recompute freshness corpus-wide only.  Fading is a
        #    model action through memory_fade; background math must not hide
        #    valuable memory automatically.
        try:
            sweep = getattr(self._store, "apply_decay", None)
            if callable(sweep):
                result = sweep(archive=False)
                if isinstance(result, dict):
                    archived = result.get("archived", 0)
                    summary["archived"] = (
                        len(archived) if isinstance(archived, list | tuple) else int(archived or 0)
                    )
                    # Fade candidates are measurements for the host's review,
                    # not actions: the consolidation never hides a long-term memory.
                    summary["fade_candidate_count"] = int(
                        result.get("fade_candidate_count", 0) or 0
                    )
                    summary["fade_candidates"] = list(result.get("fade_candidates", []) or [])
        except Exception:
            logger.warning("decay sweep failed", exc_info=True)
        # 2) Corpus-wide weak-link pruning through the curator's own pass --
        #    never a second pruning implementation.
        try:
            prune = getattr(self._curator, "_prune_weak_links", None)
            if callable(prune):
                summary["pruned"] = int(prune() or 0)
        except Exception:
            logger.warning("pruning failed", exc_info=True)
        # 3) Gray-zone collection is report-only: math surfaces candidates as
        #    audit hints; memory changes stay model-driven through memory_*
        #    tools, never an automatic background queue/drain.
        try:
            gray: list[dict[str, Any]] = []
            for entry in self._store.long_term():
                conf = float(getattr(entry, "confidence", 0.0) or 0.0)
                if GRAY_ZONE_LO <= conf < GRAY_ZONE_HI:
                    gray.append(
                        {
                            "id": getattr(entry, "id", ""),
                            "type": str(getattr(getattr(entry, "type", None), "value", "") or ""),
                            "confidence": round(conf, 4),
                            "access_count": int(
                                getattr(getattr(entry, "decay", None), "access_count", 0) or 0
                            ),
                            "content": str(getattr(entry, "content", "") or "")[:160],
                        }
                    )
            gray.sort(key=lambda g: g["confidence"])
            summary["gray_zone"] = gray[:50]
        except Exception:
            logger.warning("gray-zone scan failed", exc_info=True)
        # 4) Write the report -- the consolidation the morning surface can read.
        try:
            out = self._store.long_term()
            confs = [float(getattr(e, "confidence", 0.0) or 0.0) for e in out]
            summary["corpus"] = {
                "long_term": len(out),
                "buffer": len(self._store.buffer()),
                "mean_confidence": round(sum(confs) / len(confs), 4) if confs else 0.0,
            }
            write_json(
                storage_key("memory", "evolution", "consolidation_report.json"),
                summary,
            )
        except Exception:
            logger.warning("failed to write report", exc_info=True)
        logger.info(
            "consolidation pass done: archived={0} pruned={1} gray={2}",
            summary["archived"],
            summary["pruned"],
            len(summary["gray_zone"]),
        )
        # Surface callback (engine-owned): lets the desktop mirror announce
        # the consolidation's completion live, so the evolution surface shows the
        # consolidation actually ran instead of silently working overnight.
        on_run = getattr(self, "_on_run", None)
        if callable(on_run):
            try:
                on_run(summary)
            except Exception:
                logger.warning("on_run callback failed", exc_info=True)
        return summary


def _read_state(name: str) -> dict[str, Any]:
    """Read one evolution state file (missing/corrupt -> empty dict)."""
    try:
        data = read_json(storage_key("memory", "evolution", name))
        if isinstance(data, dict):
            return data
    except Exception:
        logger.debug("exception suppressed", exc_info=True)
    return {}


def _local_midnight(ts: float) -> float:
    """Configured-timezone midnight of the calendar day containing ``ts``."""
    zone = resolve_timezone()
    dt = to_configured_datetime(ts, zone)
    midnight = datetime(dt.year, dt.month, dt.day, tzinfo=zone)
    return midnight.timestamp()


def _belief_flow(entries: Any, days: int = _BELIEF_FLOW_DAYS) -> dict[str, Any]:
    """Project the recent belief flow: what moved belief, what was recalled.

    Only two real signals are used, nothing inferred:

    * **Belief change** -- every ``confidence_history`` record carries an
      ``at`` timestamp and a signed ``delta``.  Positive deltas are beliefs
      the corpus confirmed, negative deltas are beliefs it corrected; these
      records are the only place a confidence actually moves, so they *are*
      the growth signal.
    * **Recall** -- ``decay.last_access``.  The graph keeps the latest
      retrieval stamp per node rather than a per-day recall log, so a recall
      is bucketed on the day it last happened.

    Args:
        entries: The long-term corpus (any iterable of memory entries).
        days: How many trailing local calendar days to bucket.

    Returns:
        ``{"days", "buckets": [{date, strengthened, weakened, recalled}],
        "strengthened", "weakened", "recalled", "outcomes",
        "confirmation_rate"}``.  The top-level counters are the window
        totals, so the chart and the summary always agree.
    """
    zone = resolve_timezone()
    today = to_configured_datetime(time.time(), zone).date()
    buckets: list[dict[str, Any]] = []
    by_date: dict[str, dict[str, Any]] = {}
    for offset in range(days - 1, -1, -1):
        day = today - timedelta(days=offset)
        stamp = day.isoformat()
        bucket: dict[str, Any] = {
            "date": stamp,
            "strengthened": 0,
            "weakened": 0,
            "recalled": 0,
        }
        buckets.append(bucket)
        by_date[stamp] = bucket
    window_start = datetime.combine(
        today - timedelta(days=days - 1), datetime.min.time(), tzinfo=zone
    ).timestamp()

    if entries:
        for entry in entries:
            meta = getattr(entry, "metadata", {}) or {}
            history = meta.get("confidence_history")
            if isinstance(history, list):
                for record in history:
                    if not isinstance(record, dict):
                        continue
                    try:
                        at = float(record.get("at") or 0.0)
                        delta = float(record.get("delta") or 0.0)
                    except (TypeError, ValueError):
                        continue
                    if at < window_start or delta == 0.0:
                        continue
                    bucket = by_date.get(local_day_key(at, zone))
                    if bucket is None:
                        continue
                    bucket["strengthened" if delta > 0 else "weakened"] += 1
            try:
                last_access = float(
                    getattr(getattr(entry, "decay", None), "last_access", 0.0) or 0.0
                )
            except (TypeError, ValueError):
                last_access = 0.0
            if last_access >= window_start:
                bucket = by_date.get(local_day_key(last_access, zone))
                if bucket is not None:
                    bucket["recalled"] += 1

    strengthened = sum(bucket["strengthened"] for bucket in buckets)
    weakened = sum(bucket["weakened"] for bucket in buckets)
    recalled = sum(bucket["recalled"] for bucket in buckets)
    outcomes = strengthened + weakened
    return {
        "days": days,
        "buckets": buckets,
        "strengthened": strengthened,
        "weakened": weakened,
        "recalled": recalled,
        "outcomes": outcomes,
        "confirmation_rate": round(strengthened / outcomes, 4) if outcomes else 0.0,
    }

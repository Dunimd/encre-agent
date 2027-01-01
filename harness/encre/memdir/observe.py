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

__doc__ = """Observers: what the agent can learn without being told.

Two read-only observation channels feed context for the model:

* :class:`SessionStyleTracker` -- pure per-turn statistics over the user's
  messages (script ratio, message length, code-fence usage).  Nothing here is
  language-specific: "CJK script share" is a Unicode-range measurement, not a
  keyword list.  The statistics are rendered into a prompt directive only;
  the tracker never writes memory itself -- the model decides whether to
  remember anything via the ``memory_*`` tools.
* :class:`EnvironmentObserver` -- a throttled sampler of the machine the user
  actually works on.  On Windows it snapshots the foreground window title
  (a 24h usage histogram emerges from pure counting) and tracks the
  Recent-shortcuts folder.  Both scans are individually toggleable and
  OFF-by-default flags are stored in the evolution config; a disabled observer
  costs one boolean check.  Like the style tracker it only renders a context
  directive and never publishes memory candidates on its own.

Also hosted here: :func:`intake_explicit_suggestion`, the intake function the
settings UI will call to turn a user-written suggestion into a graph node.
Explicit suggestions carry ``origin="explicit_suggestion"`` and a high initial
confidence -- what the user *said* outranks what the agent *guessed*; the
model-facing ``memory_create`` tool deliberately cannot set that origin, so
a model can never fake an explicit source.

All state lives under ``<data>/memory/evolution/`` via
the storage seam ``encre.storage.io`` (ciphertext at rest).
"""


import os
import re
import statistics
import threading
import time
from collections import deque
from typing import Any

from encre.logging_config import get_logger
from encre.storage.io import append_jsonl, read_json, write_json
from encre.storage.keys import storage_key
from encre.time_format import local_day_key, local_hour

logger = get_logger(__name__)

__all__ = [
    "APP_POLL_SECONDS",
    "STYLE_WINDOW",
    "EnvironmentObserver",
    "SessionStyleTracker",
    "intake_explicit_suggestion",
]

#: Foreground-window sampling interval (seconds).
APP_POLL_SECONDS = 60.0

#: Rolling message window behind every style statistic.
STYLE_WINDOW = 200


def _evolution_path(name: str) -> str:
    return storage_key("memory", "evolution", name)


def _normalize_path(raw: str) -> str:
    value = str(raw or "").strip().strip('"').strip("'")
    if not value:
        return ""
    value = os.path.expandvars(os.path.expanduser(value))
    try:
        return os.path.normcase(os.path.abspath(value))
    except Exception:
        return ""


def _excluded_path(path: str, excludes: list[str]) -> bool:
    candidate = _normalize_path(path)
    if not candidate:
        return False
    for raw in excludes:
        root = _normalize_path(raw)
        if not root:
            continue
        if root.endswith(os.sep):
            if candidate.startswith(root):
                return True
        elif candidate == root or candidate.startswith(root + os.sep):
            return True
    return False


def _lnk_target_path(lnk_path: str) -> str:
    """Best-effort extraction of a Windows shortcut's local target path."""
    try:
        with open(lnk_path, "rb") as handle:
            data = handle.read(262144)
    except OSError:
        return ""
    for match in re.finditer(rb"[A-Za-z]:\\[^\x00\r\n\"<>|*?]{1,500}", data):
        raw = match.group()
        try:
            text = raw.decode("mbcs", errors="ignore").strip()
        except LookupError:
            text = raw.decode("utf-8", errors="ignore").strip()
        if text:
            return text
    for match in re.finditer(
        rb"(?:[A-Za-z]\x00:\x00\\\x00(?:[^\x00]\x00){1,500})", data
    ):
        text = match.group().decode("utf-16le", errors="ignore").strip()
        if text:
            return text
    return ""


# ---------------------------------------------------------------------------
# Explicit suggestion channel (settings UI -> graph)
# ---------------------------------------------------------------------------


def intake_explicit_suggestion(
    bus: Any,
    content: str,
    session_id: str = "",
    reason: str = "",
) -> str:
    """Turn a user-written suggestion into a high-confidence graph node.

    This is the ONLY write path allowed to stamp ``origin=explicit_suggestion``:
    it lives in the harness, takes no model input, and the model-facing
    ``memory_create`` schema cannot reach it.  The candidate rides the regular
    ``memory_candidate`` event, so the store buffers it and the curator wires
    it exactly like every other belief -- the graph never grows a second
    intake mechanism.

    Args:
        bus: The event backbone to publish on.
        content: The suggestion statement (a refined standalone sentence).
        session_id: Session to attribute the node to (may be empty).
        reason: Optional free-text provenance from the user.

    Returns:
        ``"ok"`` on publish, or an error string the UI can show directly.
    """
    text = str(content or "").strip()
    if not text:
        return "Error: suggestion text is required."
    if bus is None:
        return "Error: event backbone unavailable."
    try:
        from encre.memdir.judgment import MemoryCandidate

        candidate = MemoryCandidate(
            content=text,
            significance=0.9,
            reasons=[reason] if reason else ["explicit user suggestion"],
            suggested_type="preference",
            session_id=str(session_id or ""),
            metadata={
                "origin": "explicit_suggestion",
                "full_content": text,
                "experience_kind": "explicit_suggestion",
            },
        )
        bus.publish(
            "memory_candidate",
            session_id=str(session_id or ""),
            payload=candidate.to_dict(),
        )
        append_jsonl(
            _evolution_path("explicit.jsonl"),
            {"ts": time.time(), "content": text, "reason": reason, "session_id": session_id},
        )
        return "ok"
    except Exception as e:
        logger.warning("explicit suggestion intake failed", exc_info=True)
        return f"Error: {e}"


# ---------------------------------------------------------------------------
# Session style statistics
# ---------------------------------------------------------------------------


class SessionStyleTracker:
    """Rolling, lexicon-free statistics over the user's messages.

    Every observation is a triple: (CJK-script share, message length,
    code-fence presence).  The rolling statistics are rendered by
    :meth:`directive` as read-only context; the tracker never publishes
    memory candidates on its own -- remembering is the model's decision
    through the ``memory_*`` tools.
    """

    def __init__(self, state_path: str | None = None) -> None:
        self._path = state_path or _evolution_path("style.json")
        self._lock = threading.Lock()
        self._samples: deque[dict[str, float]] = deque(maxlen=STYLE_WINDOW)
        self._load()

    def _load(self) -> None:
        """Load prior aggregates (defensive: corrupt -> fresh)."""
        try:
            data = read_json(self._path)
            if isinstance(data, dict):
                for s in data.get("recent") or []:
                    if isinstance(s, dict):
                        self._samples.append(s)
        except Exception:
            logger.debug("exception suppressed", exc_info=True)

    def _save(self) -> None:
        """Persist aggregates (failure logged only)."""
        try:
            write_json(self._path, {"recent": list(self._samples)})
        except Exception:
            logger.warning("failed to persist style state", exc_info=True)

    @staticmethod
    def _cjk_ratio(text: str) -> float:
        """Share of CJK ideographs among all letters in the text (0.0-1.0).

        Pure Unicode-range counting: no script is named in code, the ratio
        itself is the signal.  A message with no letters at all yields 0.0.
        """
        cjk = 0
        letters = 0
        for ch in text:
            code = ord(ch)
            if (0x4E00 <= code <= 0x9FFF) or (0x3400 <= code <= 0x4DBF):
                cjk += 1
                letters += 1
            elif ch.isalpha():
                letters += 1
        return cjk / letters if letters else 0.0

    def observe_user_message(self, content: str) -> None:
        """Fold one user message into the rolling statistics."""
        text = str(content or "").strip()
        if not text:
            return
        sample = {
            "cjk": round(self._cjk_ratio(text), 4),
            "len": float(len(text)),
            "code": 1.0 if "```" in text else 0.0,
            "ts": time.time(),
        }
        with self._lock:
            self._samples.append(sample)
            self._save()

    def directive(self) -> str:
        """Render the current style snapshot for the context compiler."""
        with self._lock:
            if not self._samples:
                return ""
            window = list(self._samples)[-40:]
        ratios = [s["cjk"] for s in window if s["cjk"] > 0.0]
        avg_len = statistics.fmean([s["len"] for s in window])
        code_share = statistics.fmean([s["code"] for s in window])
        script = "-"
        if ratios:
            mean = statistics.fmean(ratios)
            script = "cjk" if mean >= 0.5 else "latin"
        from encre.prompts.loader import PromptLoader

        return PromptLoader().load_with_context(
            "observed_style",
            category="evolution",
            script=script,
            window=len(window),
            avg_len=f"{avg_len:.0f}",
            code_share=f"{code_share:.0%}",
        )


# ---------------------------------------------------------------------------
# Environment observation (app rhythm + recent-file landscape)
# ---------------------------------------------------------------------------


def _system_observation_allowed() -> bool:
    """True when the app-wide ``system`` device permission is on.

    The foreground-window title is runtime-environment information, so it
    follows the same switch as the OS details in the prompt.  A missing
    settings store falls back to allowed (the product default).
    """
    try:
        from encre.device.permissions import is_device_permission_allowed

        return is_device_permission_allowed("system")
    except Exception:
        return True


def _foreground_app() -> str:
    """Best-effort foreground application key from the active window title.

    The raw window title is read through the single capability seam
    :func:`encre.capabilities.os_probe.foreground_window_title`.  The app key
    is the title's leading segment -- window titles lead with the app display
    name far more often than not ("Visual Studio Code - foo.py", "微信").
    Non-Windows platforms return "" and the sampler idles.
    """
    if not _system_observation_allowed():
        return ""
    from encre.capabilities.os_probe import foreground_window_title

    title = foreground_window_title()
    if not title:
        return ""
    for sep in (" - ", " — ", " | "):
        if sep in title:
            title = title.split(sep, 1)[0]
            break
    return title[:40]


class EnvironmentObserver:
    """Throttled, read-only sampler turning machine usage into rhythm stats.

    Two independent, individually toggleable scans (both default OFF until the
    settings surface flips them on -- observing the user's machine must be an
    explicit choice, the config is the choice):

    * **app rhythm** -- the foreground window title is sampled every
      :data:`APP_POLL_SECONDS`; per-app counts and the set of distinct days
      accumulate into a histogram.
    * **file landscape** -- the Recent-shortcuts folder is tracked against a
      snapshot.

    The observer is exception-isolated and never touches file *contents* --
    paths and titles are metadata, not private text.  It only renders a
    read-only context directive and never publishes memory candidates: the
    model decides whether to remember anything through the ``memory_*`` tools.
    """

    def __init__(self, state_path: str | None = None) -> None:
        self._path = state_path or _evolution_path("environment.json")
        self._lock = threading.Lock()
        self._state: dict[str, Any] = {}
        self._last_tick = 0.0
        self._load()
        self._load_config()

    # -- state ------------------------------------------------------------

    def _load(self) -> None:
        """Load prior rhythm state (defensive: corrupt -> fresh)."""
        try:
            data = read_json(self._path)
            if isinstance(data, dict):
                self._state = data
        except Exception:
            logger.debug("exception suppressed", exc_info=True)

    def _load_config(self) -> None:
        """Read the shared evolution config (toggles live there)."""
        try:
            from encre.memdir.consolidation import load_evolution_config

            cfg = load_evolution_config()
            self._app_enabled = bool(cfg.get("env_app_scan", False))
            self._files_enabled = bool(cfg.get("env_file_scan", False))
            raw_excludes = cfg.get("env_file_exclude_paths") or []
            if isinstance(raw_excludes, str):
                raw_excludes = re.split(r"[\r\n,;]+", raw_excludes)
            self._file_excludes = [
                str(item).strip() for item in raw_excludes if str(item).strip()
            ]
        except Exception:
            logger.debug("exception suppressed", exc_info=True)
            self._app_enabled = False
            self._files_enabled = False
            self._file_excludes = []

    def _save(self) -> None:
        """Persist rhythm state (failure logged only)."""
        try:
            write_json(self._path, self._state)
        except Exception:
            logger.warning("failed to persist environment state", exc_info=True)

    def tick(self) -> None:
        """Run one throttled sampling pass (called by the governor)."""
        now = time.time()
        if now - self._last_tick < APP_POLL_SECONDS:
            return
        self._last_tick = now
        self._tick()

    def _tick(self) -> None:
        """One sampling pass: app sighting + recent-file snapshot."""
        self._load_config()
        today = local_day_key()
        with self._lock:
            if self._app_enabled and _system_observation_allowed():
                app = _foreground_app()
                if app:
                    apps: dict[str, Any] = self._state.setdefault("apps", {})
                    rec: dict[str, Any] = apps.setdefault(
                        app, {"count": 0, "days": [], "hours": [0] * 24}
                    )
                    rec["count"] = int(rec["count"]) + 1
                    hour = local_hour()
                    rec["hours"][hour] = int(rec["hours"][hour]) + 1
                    if today not in rec["days"]:
                        rec["days"].append(today)
                    self._state["last_seen"] = time.time()
            if self._files_enabled:
                self._scan_recent(today)
            self._save()

    def _scan_recent(self, today: str) -> None:
        """Track the Recent-shortcuts folder against the stored snapshot."""
        recent_dir = os.path.join(
            os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Recent"
        )
        if not os.path.isdir(recent_dir):
            return
        try:
            entries = [
                n
                for n in os.listdir(recent_dir)
                if n.lower().endswith(".lnk") and not n.startswith("~")
            ]
        except OSError:
            return
        excludes = list(getattr(self, "_file_excludes", []) or [])
        names = set()
        for name in entries:
            target = _lnk_target_path(os.path.join(recent_dir, name))
            if target:
                if excludes and _excluded_path(target, excludes):
                    continue
                names.add(name)
            elif not excludes:
                names.add(name)
        seen: dict[str, Any] = self._state.setdefault("recent_files", {})
        seen["_day"] = today
        for name in names:
            seen[name] = True
        stale = [k for k in seen if not str(k).startswith("_")]
        for k in stale[: max(0, len(stale) - 2000)]:
            seen.pop(k, None)

    def directive(self) -> str:
        """Render the usage-rhythm snapshot for the context compiler."""
        if not _system_observation_allowed():
            return ""
        with self._lock:
            apps = dict(self._state.get("apps") or {})
        if not apps:
            return ""
        from encre.prompts.loader import PromptLoader

        ranked = sorted(apps.items(), key=lambda kv: int(kv[1].get("count", 0)), reverse=True)[:2]
        lines: list[str] = []
        for name, rec in ranked:
            hours = rec.get("hours") or [0] * 24
            peak = max(range(24), key=lambda h: int(hours[h]))
            lines.append(
                f"- {name}: {int(rec.get('count', 0))}x / "
                f"{len(rec.get('days') or [])}d, peak {peak:02d}:00"
            )
        return PromptLoader().load_with_context(
            "observed_environment", category="evolution", lines="\n".join(lines)
        )

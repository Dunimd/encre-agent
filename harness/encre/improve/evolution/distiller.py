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

"""The dream's brain: mine the corpus into hypotheses worth naming.

The per-turn half of self-evolution (judge, curator, competence) only ever
*counts*: it records what happened, re-weights beliefs and measures ability.
Counting can never answer the questions that make an agent feel like a
person who knows you -- "what is the user actually working on lately?",
"who or what keeps showing up together?", "which of my own habits keeps
failing the same way?".  This module mines exactly those three families of
patterns out of the graph corpus, on a schedule (the nightly dream window),
and hands each mined pattern to the **one** arbitration funnel as a
``distill_hypothesis`` task so the model can name the belief the counts
imply.

The division of labour is the project's standing rule -- math decides what
deserves a second look, the model may name what the math counted, and the
funnel's math gate + single write-back path keep every admission auditable:

* **Relation hypotheses** -- two entity hubs co-occurring in many entries
  across many distinct days with no direct edge between them.  The co-stats
  are pure counting; the model may name the relation ("these two belong to
  the same project").
* **Profile hypotheses** -- entity hubs (already through the curator's
  anti-generic gates) recurring across many distinct days.  The model turns
  the histogram into one statement about the user's current focus.
* **Strategy hypotheses** -- competence classes with interventions (the
  user had to correct the agent) whose autonomy score is still low.  The
  model turns the failure shape into one lesson about how to work.

Nothing here writes the graph directly: the only output is funnel tasks.
Confidence of an admitted belief starts modest (the executor's gate clamps
it) and grows only through the regular outcome-feedback path -- a nightly
guess earns belief, it never buys it.
"""

from __future__ import annotations

import itertools
import os
import time
from collections import Counter
from typing import Any

from encre.logging_config import get_logger
from encre.paths import get_data_dir
from encre.storage.io import read_json
from encre.time_format import local_day_key, local_month_key

logger = get_logger(__name__)

__all__ = ["DreamDistiller"]

#: How far back the mining window reaches (days).  Older behaviour belongs
#: to the consolidated beliefs, not to "what the user is doing lately".
_WINDOW_DAYS = 30.0

#: Node kinds whose text is free human language -- the mining corpus.  Mirrors
#: the enum members the curator's natural-language gate admits; hubs, working
#: scratchpads and commitments are never mined.
_MINING_TYPES = frozenset({"episode", "fact", "preference", "decision"})

#: Relation hypothesis gates: a hub pair must co-occur in at least this many
#: entries spread over at least this many distinct days before the counts
#: alone justify a model look.
_PAIR_MIN_ENTRIES = 4
_PAIR_MIN_DAYS = 3

#: Profile hypothesis gates: a hub must appear in at least this many window
#: entries across this many distinct days to say anything about "lately".
_THEME_MIN_DF = 6
_THEME_MIN_DAYS = 4

#: Competence gate: a class qualifies as a strategy hypothesis when the user
#: had to intervene at least this many times and autonomy is still below the
#: top rung (score < 0.8).
_STRATEGY_MIN_INTERVENTIONS = 2
_STRATEGY_MAX_SCORE = 0.8

#: Friction gate: a tool qualifies as a friction hypothesis when the recent
#: telemetry shows at least this many failures AND a majority-failure rate
#: -- counting alone would flag every rarely-used tool.
_FRICTION_MIN_FAILURES = 3
_FRICTION_MIN_RATE = 0.5
#: The marginal band BELOW the hard gate: the math is only the first sieve,
#: never the final judge.  Tools that fail often enough to be suspicious but
#: not hard-gate material are still handed to the model with a lower prior
#: and a "borderline" marker -- the model decides whether the pattern is a
#: real recurring friction or a mundane explanation (a flaky network, a
#: one-off outage).  Math ranks what deserves a look; the model judges.
_FRICTION_MARGINAL_FAILURES = 2
_FRICTION_MARGINAL_RATE = 0.25
_FRICTION_MAX_EVENTS = 2000
_FRICTION_MAX_SESSIONS = 5
_MAX_FRICTION_HYPOTHESES = 2
_MAX_FRICTION_MARGINAL = 1

#: Evidence snippet length per mined line.
_SNIPPET_CHARS = 80

#: Per-pass family budgets: the dream is a bounded reflection, never a burst.
_MAX_RELATION_HYPOTHESES = 2
_MAX_PROFILE_HUBS = 4
_MAX_STRATEGY_HYPOTHESES = 2
_MAX_CURATE_TASKS = 2

#: Batch-curation gates: the pool covers the whole live corpus (buffered
#: candidates + long-term nodes, newest first), and two nodes enter one
#: cluster only when their token sets overlap at least this Jaccard share --
#: the math gate that keeps the model from merging unrelated beliefs.
_CURATE_JACCARD = 0.5
_CURATE_CLUSTER_MAX = 4
_CURATE_MIN_CONTENT = 8

#: File-inspection family: at most this many Recent files are actually read
#: per pass (through the tool host), and only their first this-many chars
#: become evidence.
_FILE_INSPECT_MAX = 2
_FILE_EVIDENCE_CHARS = 600

#: Workspace deep-scan family (gated by ``env_file_scan``): the dream
#: may walk the user's actual working tree -- recently modified text files
#: only, bounded in count and size, skipping dependency/build dirs.  This is
#: the difference between noticing shortcuts and understanding the project
#: the user really lives in.
_WS_RECENCY_DAYS = 7.0
_WS_WALK_DIR_CAP = 500
_WS_WALK_FILE_CAP = 4000
_WS_MIN_FILE_BYTES = 64
_WS_MAX_FILE_BYTES = 400_000
_WS_INSPECT_MAX = 2
_WS_EVIDENCE_CHARS = 600
_WS_SKIP_DIRS = frozenset({
    "node_modules", ".git", ".hg", ".svn", "__pycache__", ".venv", "venv",
    "dist", "build", "target", ".next", ".nuxt", "coverage", ".idea",
    ".vscode", ".mypy_cache", ".pytest_cache", ".ruff_cache", "vendor",
})
_WS_BINARY_EXTS = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".pdf",
    ".zip", ".gz", ".tar", ".7z", ".rar", ".exe", ".dll", ".so", ".dylib",
    ".pyd", ".bin", ".o", ".a", ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".mp3", ".mp4", ".mkv", ".avi", ".wav", ".flac", ".sqlite", ".db",
    ".class", ".jar", ".wasm", ".psd", ".ai", ".sketch",
})

#: Per-pass hypotheses budget (shared across every family).
_MAX_HYPOTHESES = 6


def _competence_state_path() -> str:
    """Path of the competence tracker's persisted state."""
    return str(get_data_dir() / "memory" / "evolution" / "competence.json")


class DreamDistiller:
    """Nightly miner turning corpus statistics into funnel hypotheses.

    Args:
        store: The memory graph store (the single mining corpus).
        queue: The :class:`~encre.memdir.arbitration.ArbitrationQueue` to
            enqueue mined hypotheses on.  Without a queue the miner is a
            no-op -- mining without the funnel would be a second write path.
        tool_host: Optional
            :class:`~encre.improve.evolution.tool_host.EvolutionToolHost`;
            when present (and the config opts in) the file-inspection family
            actually reads recently-touched files through the live tool
            registry, so the nightly analysis is grounded in what the files
            really contain -- never in a second file-reading implementation.
    """

    def __init__(
        self,
        store: Any,
        *,
        queue: Any = None,
        tool_host: Any = None,
        workspace_getter: Any = None,
    ) -> None:
        self._store = store
        self._queue = queue
        self._tool_host = tool_host
        # ``() -> str`` resolving the active workspace root (injected by the
        # owning engine, resolved live through its loop bindings).  Without
        # one the workspace family simply never fires.
        self._workspace_getter = workspace_getter

    # ------------------------------------------------------------------
    # Mining pass (pure math; the only output is funnel tasks)
    # ------------------------------------------------------------------

    def mine(self) -> int:
        """Run one mining pass; return how many hypotheses were enqueued.

        The families share one per-pass budget, in inspection-first order:
        file evidence (the closest to ground truth) claims the budget before
        the corpus-statistics families.  Each family is exception-isolated by
        the caller; a failing family degrades to fewer hypotheses, never to
        a broken dream.
        """
        if self._queue is None:
            return 0
        reset = getattr(self._tool_host, "reset_pass", None)
        if callable(reset):
            try:
                reset()
            except Exception:
                logger.debug("exception suppressed", exc_info=True)
        total = 0
        remaining = _MAX_HYPOTHESES
        for family in (
            self._mine_files,
            self._mine_workspace,
            self._mine_frictions,
            self._mine_curations,
            self._mine_relations,
            self._mine_profile,
            self._mine_strategies,
        ):
            if remaining <= 0:
                break
            try:
                got = int(family(remaining) or 0)
            except Exception:
                logger.warning("[evolution.distiller] mining family failed", exc_info=True)
                got = 0
            total += got
            remaining -= got
        if total:
            logger.info("[evolution.distiller] mined {0} hypothesis task(s)", total)
        return total

    # -- corpus scan (shared by the two graph-mining families) -----------

    def _window_entries(self) -> list[tuple[Any, set[str], str]]:
        """Visible recent natural-language entries as (entry, tokens, day)."""
        cutoff = time.time() - _WINDOW_DAYS * 86400.0
        out: list[tuple[Any, set[str], str]] = []
        from encre.memdir.judgment import _lexicon_tokenize

        for entry in self._store.long_term():
            if getattr(entry, "superseded_by", ""):
                continue
            if getattr(getattr(entry, "decay", None), "archived", False):
                continue
            if str(getattr(entry, "type", "")) not in _MINING_TYPES:
                continue
            if float(getattr(entry, "created_at", 0.0) or 0.0) < cutoff:
                continue
            content = str(getattr(entry, "content", "") or "")
            if not content.strip():
                continue
            day = local_day_key(float(entry.created_at))
            out.append((entry, set(_lexicon_tokenize(content)), day))
        return out

    def _live_hubs(self) -> dict[str, Any]:
        """Live entity hubs keyed by their statistical token."""
        from encre.memdir.layers import MemoryType

        hubs: dict[str, Any] = {}
        for hub in self._store.by_type(MemoryType.ENTITY):
            if getattr(hub, "superseded_by", ""):
                continue
            if getattr(getattr(hub, "decay", None), "archived", False):
                continue
            token = str((getattr(hub, "metadata", {}) or {}).get("hub_token", "") or "")
            if token:
                hubs[token] = hub
        return hubs

    @staticmethod
    def _linked(hub_a: Any, hub_b_id: str) -> bool:
        """True when two hubs already share any direct edge."""
        for edge in getattr(hub_a, "links", []) or []:
            if str(getattr(edge, "target_id", "")) == hub_b_id:
                return True
        return False

    def _distilled(self, distill_key: str) -> bool:
        """True when a node carrying this ``distill_key`` already exists."""
        from encre.memdir.arbitration import _has_distill_key

        return _has_distill_key(self._store, distill_key)

    @staticmethod
    def _snippet(content: str) -> str:
        """One short evidence snippet from an entry's content."""
        text = " ".join(str(content or "").split())
        return text[:_SNIPPET_CHARS] + ("..." if len(text) > _SNIPPET_CHARS else "")

    def _enqueue(self, subject: dict[str, Any]) -> int:
        """Enqueue one hypothesis; dedupe/budget are the funnel's concerns."""
        try:
            task = self._queue.enqueue_distill(subject, session_id="dream")
        except Exception:
            logger.warning("[evolution.distiller] enqueue failed", exc_info=True)
            return 0
        return 1 if task is not None else 0

    # -- family 0: ground-truth file inspection ---------------------------

    def _inspectable_recent(self) -> list[str]:
        """Recent-shortcut names worth inspecting, newest first (bounded).

        Reads the environment observer's persisted Recent landscape and
        orders candidates by the shortcut's own mtime -- the math signal for
        "actually opened lately", not an assumption.
        """
        import os as _os

        from encre.paths import get_data_dir as _data_dir
        from encre.storage.io import read_json as _read_json

        try:
            state = _read_json(
                str(_data_dir() / "memory" / "evolution" / "environment.json")
            )
        except Exception:
            return []
        seen = state.get("recent_files") if isinstance(state, dict) else None
        if not isinstance(seen, dict):
            return []
        names = [
            str(k) for k in seen if not str(k).startswith("_") and str(k).endswith(".lnk")
        ]
        recent_dir = _os.path.join(
            _os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Recent"
        )

        def _mtime(name: str) -> float:
            try:
                return _os.stat(_os.path.join(recent_dir, name)).st_mtime
            except OSError:
                return 0.0

        names.sort(key=_mtime, reverse=True)
        return names[:24]

    def _mine_files(self, budget: int) -> int:
        """Inspect recently-touched files through the tool host.

        The gate is the tool host's own (read-only by default, opt-in
        config, budgeted, audited); this family only decides *which* files
        deserve the budget: shortcuts never inspected before (the
        ``distill_key`` check), resolvable to an existing target.  The read
        result's head becomes the evidence -- the model names what the file
        is actually about, grounded in its real content.
        """
        if budget <= 0 or self._tool_host is None:
            return 0
        invoke = getattr(self._tool_host, "invoke", None)
        if not callable(invoke):
            return 0
        from encre.improve.evolution.tool_host import resolve_lnk_target

        enqueued = 0
        inspected = 0
        for name in self._inspectable_recent():
            if enqueued >= min(budget, _FILE_INSPECT_MAX):
                break
            if inspected >= _FILE_INSPECT_MAX * 2:  # bounded probing
                break
            key = f"file:{name}"
            if self._distilled(key):
                continue
            inspected += 1
            stem = name[:-4] if name.lower().endswith(".lnk") else name
            recent_dir = os.path.join(
                os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Recent"
            )
            target = resolve_lnk_target(os.path.join(recent_dir, name))
            if not target:
                continue
            outcome = invoke("file_read", {"file_path": target})
            if not outcome or not outcome.get("ok"):
                continue
            content = " ".join(str(outcome.get("result", "") or "").split())
            if not content:
                continue
            prior = 0.40
            enqueued += self._enqueue(
                {
                    "distill_key": key,
                    "kind_hint": "file_insight",
                    "evidence": [
                        f"Recently opened file '{stem}' (resolved to a real "
                        f"path) reads: {content[:_FILE_EVIDENCE_CHARS]}",
                    ],
                    "source_refs": [f"envfile:{name}", f"path:{target}"],
                    "hub_ids": [],
                    "prior": prior,
                }
            )
        return enqueued

    # -- family 0.5: workspace deep scan ------------------------------------

    def _mine_workspace(self, budget: int) -> int:
        """Scan the user's real working tree for what they are building.

        The shortcut family sees what the OS opened; this family sees the
        *project*: recently modified text files under the active workspace,
        walked directly.  The single ``env_file_scan`` switch gates both the
        environment observer and this workspace scan -- unattended inspection
        of the user's tree is a choice, never a default.  The actual reads go
        through the tool host's gate (budgeted, audited); the math only decides
        which files deserve the budget, and the model names what the user is
        working on, grounded in the real file content.
        """
        if budget <= 0 or self._tool_host is None:
            return 0
        try:
            from encre.memdir.consolidation import load_evolution_config

            cfg = load_evolution_config()
        except Exception:
            return 0
        if not bool(cfg.get("env_file_scan", False)):
            return 0
        getter = self._workspace_getter
        root = ""
        if callable(getter):
            try:
                root = str(getter() or "").strip()
            except Exception:
                logger.debug("[evolution.distiller] workspace resolve failed", exc_info=True)
        if not root or not os.path.isdir(root):
            return 0
        invoke = getattr(self._tool_host, "invoke", None)
        if not callable(invoke):
            return 0

        cutoff = time.time() - _WS_RECENCY_DAYS * 86400.0
        candidates: list[tuple[float, str]] = []
        dirs_walked = 0
        files_seen = 0
        try:
            for dirpath, dirnames, filenames in os.walk(root):
                dirs_walked += 1
                if dirs_walked > _WS_WALK_DIR_CAP or files_seen > _WS_WALK_FILE_CAP:
                    break
                dirnames[:] = [d for d in dirnames if d not in _WS_SKIP_DIRS]
                for fn in filenames:
                    files_seen += 1
                    if fn.startswith(".") or fn.endswith("~"):
                        continue
                    dot = fn.rfind(".")
                    if dot >= 0 and fn[dot:].lower() in _WS_BINARY_EXTS:
                        continue
                    path = os.path.join(dirpath, fn)
                    try:
                        st = os.stat(path)
                    except OSError:
                        continue
                    if st.st_mtime < cutoff:
                        continue
                    if not _WS_MIN_FILE_BYTES <= st.st_size <= _WS_MAX_FILE_BYTES:
                        continue
                    candidates.append((st.st_mtime, path))
        except Exception:
            logger.debug("[evolution.distiller] workspace walk failed", exc_info=True)
            return 0
        candidates.sort(key=lambda item: -item[0])
        enqueued = 0
        inspected = 0
        for _mtime, path in candidates:
            if enqueued >= min(budget, _WS_INSPECT_MAX):
                break
            if inspected >= _WS_INSPECT_MAX * 3:  # bounded probing
                break
            key = f"wsfile:{path}"
            if self._distilled(key):
                continue
            inspected += 1
            outcome = invoke("file_read", {"file_path": path})
            if not outcome or not outcome.get("ok"):
                continue
            content = " ".join(str(outcome.get("result", "") or "").split())
            if not content:
                continue
            rel = os.path.relpath(path, root)
            enqueued += self._enqueue(
                {
                    "distill_key": key,
                    "kind_hint": "workspace_insight",
                    "evidence": [
                        f"Recently modified workspace file '{rel}' reads: "
                        f"{content[:_WS_EVIDENCE_CHARS]}",
                    ],
                    "source_refs": [f"wsfile:{rel}", f"path:{path}"],
                    "hub_ids": [],
                    "prior": 0.40,
                }
            )
        return enqueued

    # -- family 0.6: cross-session tool friction ---------------------------

    def _mine_frictions(self, budget: int) -> int:
        """Mine the telemetry log for tools that keep failing.

        This is the dream's inspection of *the agent's own behaviour*, not
        just the user's corpus: the persisted ``tool_call`` records already
        say which tools succeeded and which burned turns.  The math gate is
        double -- a tool needs both enough failures (count) and a
        majority-failure rate (share) before the model is asked to name the
        recurring friction as one lesson; a monthly ``distill_key`` keeps the
        same chronic problem from being re-mined every night.
        """
        if budget <= 0:
            return 0
        from encre.improve.evolution.telemetry_replay import _decode, _default_dir

        directory = _default_dir()
        if not directory.is_dir():
            return 0
        try:
            files = sorted(
                (p for p in directory.glob("*.jsonl") if p.is_file()),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )[:_FRICTION_MAX_SESSIONS]
        except OSError:
            return 0
        calls: Counter[str] = Counter()
        failures: Counter[str] = Counter()
        events = 0
        for path in files:
            if events >= _FRICTION_MAX_EVENTS:
                break
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for line in lines:
                if events >= _FRICTION_MAX_EVENTS:
                    break
                data = _decode(line)
                if data is None or data.get("event") != "tool_call":
                    continue
                name = str(data.get("tool_name") or "").strip()
                if not name:
                    continue
                events += 1
                calls[name] += 1
                if not bool(data.get("success", True)):
                    failures[name] += 1
        month = local_month_key()
        hard: list[tuple[int, str]] = []
        marginal: list[tuple[int, str]] = []
        for name, fail_count in failures.items():
            total = calls[name]
            rate = fail_count / total if total else 0.0
            if fail_count < _FRICTION_MARGINAL_FAILURES:
                continue
            if fail_count < _FRICTION_MARGINAL_RATE * total:
                continue
            key = f"friction:{name}:{month}"
            if self._distilled(key):
                continue
            if fail_count >= _FRICTION_MIN_FAILURES and fail_count >= _FRICTION_MIN_RATE * total:
                hard.append((fail_count, name))
            else:
                marginal.append((fail_count, name))
        hard.sort(key=lambda item: -item[0])
        marginal.sort(key=lambda item: -item[0])
        enqueued = 0
        for fail_count, name in hard[: min(budget, _MAX_FRICTION_HYPOTHESES)]:
            total = calls[name]
            rate = fail_count / total if total else 0.0
            enqueued += self._enqueue(
                {
                    "distill_key": f"friction:{name}:{month}",
                    "kind_hint": "friction",
                    "evidence": [
                        f"Tool '{name}' failed {fail_count} of {total} recent "
                        f"calls (failure rate {rate:.0%}) across the newest "
                        f"{len(files)} session log(s); name the recurring "
                        f"friction and one concrete way to avoid it.",
                    ],
                    "source_refs": [f"telemetry:{name}"],
                    "hub_ids": [],
                    "prior": 0.45,
                }
            )
            budget -= 1
        # The marginal band: below the hard gate, above the noise floor.
        # The math says only "suspicious"; the model decides whether the
        # pattern survives -- a mundane explanation must come out as a veto
        # (the funnel's confidence floor drops it with zero writes).
        for fail_count, name in marginal[: max(0, min(budget, _MAX_FRICTION_MARGINAL))]:
            total = calls[name]
            rate = fail_count / total if total else 0.0
            enqueued += self._enqueue(
                {
                    "distill_key": f"friction:{name}:{month}",
                    "kind_hint": "friction",
                    "evidence": [
                        f"BORDERLINE pattern: tool '{name}' failed {fail_count} "
                        f"of {total} recent calls (failure rate {rate:.0%}) "
                        f"across the newest {len(files)} session log(s). The "
                        f"count alone cannot decide whether this is a real "
                        f"recurring friction or a mundane explanation; if it "
                        f"is mundane, veto the hypothesis.",
                    ],
                    "source_refs": [f"telemetry:{name}"],
                    "hub_ids": [],
                    "prior": 0.30,
                }
            )
        return enqueued

    # -- family 1: batch curation (the model's own tidy-up) ---------------

    def _curation_pool(self) -> list[tuple[Any, set[str], str]]:
        """The unprocessed-material pool: buffered + visible, newest first.

        This is exactly the material the user described -- everything the
        agent did or was told that the per-turn math never fully settled:
        buffered candidates still awaiting promotion, plus live corpus nodes
        whose phrasings may have drifted into fragments and duplicates.  The
        pool covers every live node and carries each node's verbatim detail
        (not just its shortened summary) into clustering and the model prompt.
        """
        from encre.memdir.judgment import _lexicon_tokenize

        entries: list[Any] = []
        seen_ids: set[str] = set()
        for entry in list(self._store.buffer()) + list(self._store.long_term()):
            eid = str(getattr(entry, "id", "") or "")
            if not eid or eid in seen_ids:
                continue
            seen_ids.add(eid)
            if getattr(entry, "superseded_by", ""):
                continue
            if getattr(getattr(entry, "decay", None), "archived", False):
                continue
            entries.append(entry)
        details: dict[str, str] = {}
        loader = getattr(self._store, "load_details", None)
        if callable(loader):
            try:
                details = dict(loader(entries) or {})
            except Exception:
                details = {}
        pool: list[tuple[Any, set[str], str]] = []
        for entry in entries:
            content = str(details.get(str(getattr(entry, "id", "")), "") or "").strip()
            if not content:
                content = str(getattr(entry, "content", "") or "").strip()
            if len(content) < _CURATE_MIN_CONTENT:
                continue
            pool.append((entry, set(_lexicon_tokenize(content)), content))
        pool.sort(key=lambda item: float(getattr(item[0], "created_at", 0.0) or 0.0), reverse=True)
        return pool

    @staticmethod
    def _jaccard(a: set[str], b: set[str]) -> float:
        """Token-set Jaccard share (pure set arithmetic)."""
        union = a | b
        if not union:
            return 0.0
        return len(a & b) / len(union)

    def _mine_curations(self, budget: int) -> int:
        """Cluster overlapping/fragmentary nodes; let the model merge them.

        The math only *clusters* (greedy Jaccard grouping, bounded cluster
        size) and picks which clusters deserve the night's curation budget;
        the model decides whether a cluster is one belief said many ways and
        writes the merged statement.  Every merge returns through the
        funnel's curation write-back: intake + edge hand-over + supersede --
        a reorganisation through the lineage path, never a deletion.
        """
        if budget <= 0:
            return 0
        pool = self._curation_pool()
        if len(pool) < 2:
            return 0
        from encre.memdir.judgment import _fingerprint

        # Inverted token index: a pair can only clear the Jaccard gate when
        # they share at least one token, so candidates come from the index
        # instead of scanning every other node in the corpus.
        token_index: dict[str, list[int]] = {}
        for index, (_entry, tokens, _full) in enumerate(pool):
            for token in tokens:
                token_index.setdefault(token, []).append(index)
        # Greedy clustering: seed with the newest unassigned node, absorb
        # every later node whose tokens overlap the seed at the Jaccard gate.
        clusters: list[list[tuple[Any, set[str], str]]] = []
        assigned: set[int] = set()
        for i, (entry, tokens, full) in enumerate(pool):
            if i in assigned or not tokens:
                continue
            cluster = [(entry, tokens, full)]
            assigned.add(i)
            candidates: set[int] = set()
            for token in tokens:
                for j in token_index.get(token, ()):
                    if j > i and j not in assigned:
                        candidates.add(j)
            for j in sorted(candidates):
                if len(cluster) >= _CURATE_CLUSTER_MAX:
                    break
                other_entry, other_tokens, other_full = pool[j]
                if not other_tokens:
                    continue
                # Every member must overlap every existing member (not just
                # the seed): chaining through a single hub token would pull
                # unrelated beliefs into one merge cluster.
                if all(
                    self._jaccard(other_tokens, member_tokens) >= _CURATE_JACCARD
                    for _member, member_tokens, _member_full in cluster
                ):
                    cluster.append((other_entry, other_tokens, other_full))
                    assigned.add(j)
            if len(cluster) >= 2:
                clusters.append(cluster)
        # Rank clusters by how much redundant text they hold (the tidy-up
        # value): total member chars.  Newest-first pool already biases the
        # seeds toward recently unjudged material.
        clusters.sort(key=lambda c: -sum(len(full) for _e, _t, full in c))
        enqueued = 0
        for cluster in clusters[: min(budget, _MAX_CURATE_TASKS)]:
            ids = sorted(str(getattr(e, "id", "")) for e, _t, _full in cluster)
            key = f"curate:{_fingerprint('|'.join(ids))}"
            if self._distilled(key):
                continue
            entries = [
                {
                    "id": str(getattr(e, "id", "") or ""),
                    "content": full,
                    "type": str(getattr(e, "type", "") or ""),
                    "confidence": float(getattr(e, "confidence", 0.0) or 0.0),
                }
                for e, _t, full in cluster
            ]
            enqueued += self._enqueue_curate(
                {
                    "curate_key": key,
                    "entries": entries,
                    "hint": "corpus fragments, near-duplicates or unpromoted buffer candidates",
                }
            )
        return enqueued

    def _enqueue_curate(self, subject: dict[str, Any]) -> int:
        """Enqueue one curation cluster through its own funnel door."""
        try:
            task = self._queue.enqueue_curate(subject, session_id="dream")
        except Exception:
            logger.warning("[evolution.distiller] curate enqueue failed", exc_info=True)
            return 0
        return 1 if task is not None else 0

    # -- family 2: entity-pair relations ---------------------------------

    def _mine_relations(self, budget: int) -> int:
        """Mine hub pairs that co-occur widely but are not yet linked."""
        hubs = self._live_hubs()
        if len(hubs) < 2:
            return 0
        pair_entries: dict[tuple[str, str], list[tuple[str, str]]] = {}
        for _entry, tokens, day in self._window_entries():
            hits = sorted(t for t in tokens if t in hubs)
            for a, b in itertools.combinations(hits, 2):
                pair_entries.setdefault((a, b), []).append((day, self._snippet(
                    getattr(_entry, "content", "")
                )))
        ranked: list[tuple[float, str, str, str, list[tuple[str, str]]]] = []
        for (a, b), obs in pair_entries.items():
            if len(obs) < _PAIR_MIN_ENTRIES:
                continue
            days = {d for d, _ in obs}
            if len(days) < _PAIR_MIN_DAYS:
                continue
            hub_a, hub_b = hubs[a], hubs[b]
            if self._linked(hub_a, hub_b.id) or self._linked(hub_b, hub_a.id):
                continue
            key = f"rel:{a}:{b}"
            if self._distilled(key):
                continue
            ranked.append((float(len(obs) * len(days)), key, a, b, obs))
        ranked.sort(key=lambda item: -item[0])
        enqueued = 0
        for score, key, a, b, obs in ranked[: min(budget, _MAX_RELATION_HYPOTHESES)]:
            pair_days = {d for d, _ in obs}
            prior = round(min(0.30 + 0.05 * len(pair_days), 0.55), 4)
            evidence = [
                f"'{a}' and '{b}' co-occur in {len(obs)} entries "
                f"across {len(pair_days)} distinct days "
                f"(statistical strength {score:.0f}).",
            ]
            evidence += [f"e.g. {snippet} (day {day})" for day, snippet in obs[:3]]
            enqueued += self._enqueue(
                {
                    "distill_key": key,
                    "kind_hint": "relation",
                    "evidence": evidence,
                    "source_refs": [f"hub:{hubs[a].id}", f"hub:{hubs[b].id}"],
                    "hub_ids": [hubs[a].id, hubs[b].id],
                    "prior": prior,
                }
            )
        return enqueued

    # -- family 2: recurring-subject profile -----------------------------

    def _mine_profile(self, budget: int) -> int:
        """Mine the user's current focus from recurring live hubs."""
        hubs = self._live_hubs()
        if not hubs:
            return 0
        docs = self._window_entries()
        if len(docs) < _THEME_MIN_DF:
            return 0
        month = local_month_key()
        key = f"profile:{month}"
        if self._distilled(key):
            return 0
        df: Counter[str] = Counter()
        days: dict[str, set[str]] = {}
        samples: dict[str, list[str]] = {}
        for _entry, tokens, day in docs:
            for token in set(t for t in tokens if t in hubs):
                df[token] += 1
                days.setdefault(token, set()).add(day)
                samples.setdefault(token, [])
                if len(samples[token]) < 2:
                    samples[token].append(self._snippet(getattr(_entry, "content", "")))
        qualified = [
            (token, df[token], days[token])
            for token in df
            if df[token] >= _THEME_MIN_DF
            and len(days[token]) >= _THEME_MIN_DAYS
            and df[token] <= 0.5 * len(docs)  # anti-generic share gate
        ]
        if len(qualified) < 2:
            return 0
        qualified.sort(key=lambda item: -(len(item[2]) * item[1]))
        if budget <= 0:
            return 0
        top = qualified[:_MAX_PROFILE_HUBS]
        evidence: list[str] = []
        hub_ids: list[str] = []
        max_days = 0
        for token, count, token_days in top:
            max_days = max(max_days, len(token_days))
            evidence.append(
                f"'{token}': {count} entries across {len(token_days)} "
                f"distinct recent days, e.g. {samples[token][0]}"
            )
            hub_ids.append(hubs[token].id)
        prior = round(min(0.30 + 0.04 * max_days, 0.55), 4)
        return self._enqueue(
            {
                "distill_key": key,
                "kind_hint": "profile",
                "evidence": evidence,
                "source_refs": [f"hub:{hid}" for hid in hub_ids],
                "hub_ids": hub_ids,
                "prior": prior,
            }
        )

    # -- family 3: competence gaps ----------------------------------------

    def _mine_strategies(self, budget: int) -> int:
        """Mine task classes where interventions keep recurring."""
        try:
            state = read_json(_competence_state_path())
        except Exception:
            return 0
        classes = state.get("classes") if isinstance(state, dict) else None
        if not isinstance(classes, list):
            return 0
        month = local_month_key()
        candidates: list[tuple[int, dict[str, Any]]] = []
        for klass in classes:
            if not isinstance(klass, dict):
                continue
            try:
                interventions = int(klass.get("interventions", 0) or 0)
                score = float(klass.get("c", 0.5) or 0.0)
            except (TypeError, ValueError):
                continue
            if interventions < _STRATEGY_MIN_INTERVENTIONS or score >= _STRATEGY_MAX_SCORE:
                continue
            class_id = str(klass.get("id", "") or "")
            key = f"strategy:{class_id}:{month}"
            if self._distilled(key):
                continue
            candidates.append((interventions, klass))
        candidates.sort(key=lambda item: -item[0])
        enqueued = 0
        for interventions, klass in candidates[: min(budget, _MAX_STRATEGY_HYPOTHESES)]:
            tools = ", ".join(str(t) for t in (klass.get("tools") or [])[:8])
            recent = [
                f"{score:.2f}" for score in (klass.get("recent_x") or [])[-5:]
                if isinstance(score, (int, float))
            ]
            enqueued += self._enqueue(
                {
                    "distill_key": f"strategy:{klass.get('id', '')}:{month}",
                    "kind_hint": "strategy",
                    "evidence": [
                        f"Task class {tools or klass.get('id', '')} needed the "
                        f"user to correct the agent {interventions} time(s); "
                        f"autonomy score {klass.get('c', 0.5)} with recent "
                        f"turn scores [{', '.join(recent) or 'n/a'}].",
                    ],
                    "source_refs": [f"competence:{klass.get('id', '')}"],
                    "hub_ids": [],
                    "prior": 0.45,
                }
            )
        return enqueued

    # -- surface -----------------------------------------------------------

    def status(self) -> dict[str, Any]:
        """A small read-only status for the evolution surface."""
        pending = getattr(self._queue, "stats", None)
        stats = pending() if callable(pending) else {}
        return {
            "queue": stats,
            "window_days": _WINDOW_DAYS,
            "budget": _MAX_HYPOTHESES,
        }

import re
import time
from typing import Any

_DIFF_BLOCK_RE = re.compile(r"```diff\n(.+?)\n```", re.DOTALL)


def compact_notice_anchor(context_msgs: list[dict[str, Any]]) -> tuple[str, str]:
    """Return ``(notice_id, anchor_id)`` for a compaction over *context_msgs*.

    The anchor is the id of the LAST message the compaction consumes: the
    persisted notice is spliced into the renderer stream right after it, so
    the live "compressing" indicator and the completed "compacted" notice
    occupy the same line instead of jumping to a different position.
    """
    seq = -1
    anchor_id = ""
    for m in context_msgs or []:
        s = m.get("seq_in_branch")
        if isinstance(s, int) and s > seq:
            seq = s
        mid = m.get("id")
        if mid:
            anchor_id = mid
    return f"cp-{int(time.time() * 1000)}-{seq}", anchor_id


_MEMORY_FILE_REF_PREFIXES = (
    "memory: ",
    "read memory: ",
    "deleted memory: ",
    "searched memory: ",
)


def _memory_ref_key(tool: str, summary: str) -> str:
    """Normalization key for memory-file reference dedup.

    Returns "" for non memory-file references (search/profile/web/MCP).
    Memory create/read/update/delete on the same file all map to one key so
    repeated operations on the same memory collapse into a single entry.
    """
    t = (tool or "").lower()
    if not t.startswith("memory_") or t in ("memory_search", "memory_profile"):
        return ""
    fn = (summary or "").strip()
    lowered = fn.lower()
    for prefix in _MEMORY_FILE_REF_PREFIXES:
        if lowered.startswith(prefix):
            fn = fn[len(prefix):]
            break
    fn = fn.strip()
    if not fn:
        return ""
    if not fn.lower().endswith(".md"):
        fn += ".md"
    return "memory:" + fn.lower()


def _tool_to_icon(tool_name: str) -> str:
    """Map a tool name to a Lucide icon for the references panel."""
    if tool_name.startswith("mcp__"):
        return "cable"
    name = tool_name.lower()
    if "memory" in name or "profile" in name:
        return "brain"
    if "web_search" in name:
        return "globe"
    if "web_fetch" in name:
        return "external-link"
    if "agent" in name or "sub-agent" in name or "sub_agent" in name:
        return "bot"
    if "question" in name or "ask" in name:
        return "help-circle"
    if "bash" in name or "shell" in name or "execute" in name:
        return "terminal"
    if "git" in name:
        return "git-branch"
    if "database" in name or "sql" in name or "db" in name:
        return "database"
    if "search" in name or "grep" in name or "glob" in name or "find" in name:
        return "search"
    if "cron" in name or "schedule" in name:
        return "clock"
    if "notebook" in name or "jupyter" in name:
        return "notebook"
    if "browser" in name:
        return "monitor"
    if "workflow" in name or "dag" in name:
        return "git-merge"
    if "email" in name:
        return "mail"
    if "docker" in name:
        return "container"
    if "http" in name or "curl" in name or "api" in name:
        return "cloud"
    if "deploy" in name or "publish" in name:
        return "rocket"
    return "zap"

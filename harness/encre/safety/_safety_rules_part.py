# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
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
import fnmatch
import math
import os
import re
import sys
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any
from encre.config import PermissionRule

_BASH_RULE_TOOLS = frozenset({"bash", "terminal", "shell", "powershell", "sh"})


def _primary_arg_text(tool_name: str, tool_input: dict[str, Any] | None) -> str:
    """Extract the primary scope argument for rule matching."""
    if not isinstance(tool_input, dict) or not tool_input:
        return ""
    low = str(tool_name or "").lower()
    if low in _BASH_RULE_TOOLS:
        return str(tool_input.get("command") or "")
    for key in ("file_path", "path", "url", "pattern", "query", "command"):
        val = tool_input.get(key)
        if isinstance(val, str) and val:
            return val
    for val in tool_input.values():
        if isinstance(val, str) and val:
            return val
    return ""


def derive_permission_rule(
    tool_name: str,
    tool_input: dict[str, Any] | None,
    effect: str,
    rule_spec: str = "",
) -> PermissionRule:
    """Build a scoped ``PermissionRule`` instead of a whole-tool wildcard.

    Accepts explicit specs like ``Bash(npm test:*)`` / ``bash(rm -rf *)`` /
    ``file_write(src/*)`` and derives a scoped pattern from the primary argument
    (command prefix or exact target) when no explicit spec is given.
    """
    spec = str(rule_spec or "").strip()
    if "(" in spec and spec.endswith(")"):
        label, _, rest = spec.partition("(")
        return PermissionRule(
            tool=label.strip() or tool_name,
            pattern=rest[:-1],
            effect=effect,
        )
    if spec and spec not in ("*", tool_name):
        return PermissionRule(tool=tool_name, pattern=spec, effect=effect)

    low = str(tool_name or "").lower()
    if low in _BASH_RULE_TOOLS:
        cmd = str((tool_input or {}).get("command") or "").strip()
        tokens = cmd.split()
        prefix = " ".join(tokens[:2]) if tokens else ""
        return PermissionRule(
            tool="Bash" if tool_name.lower() in ("bash", "shell") else tool_name,
            pattern=f"{prefix}:*" if prefix else "*",
            effect=effect,
        )
    arg = _primary_arg_text(tool_name, tool_input)
    return PermissionRule(
        tool=tool_name,
        pattern=arg if arg else "*",
        effect=effect,
    )


def match_permission_rule(
    rule: PermissionRule, tool_name: str, tool_input: dict[str, Any] | None
) -> bool:
    """Match a ``PermissionRule`` against one tool invocation."""
    if not fnmatch.fnmatchcase(
        str(tool_name or "").lower(), str(rule.tool or "*").lower()
    ):
        return False
    pat = str(rule.pattern or "*").strip()
    if "(" in pat and pat.endswith(")"):
        _label, _, rest = pat.partition("(")
        pat = rest[:-1]
    if pat in ("", "*"):
        return True
    arg_text = _primary_arg_text(tool_name, tool_input)
    if pat.endswith(":*"):
        prefix = pat[:-2]
        if not prefix:
            return True
        return (
            arg_text == prefix
            or arg_text.startswith(prefix + " ")
            or arg_text.startswith(prefix + ":")
            or (prefix.endswith(("/", "\\")) and arg_text.startswith(prefix))
            or fnmatch.fnmatchcase(arg_text, pat)
        )
    return arg_text == pat or fnmatch.fnmatchcase(arg_text, pat)


class DangerLevel(Enum):
    SAFE = auto()        # Read-only, no side effects
    LOW = auto()         # Writes to project directory only
    MEDIUM = auto()      # Writes outside project, network access
    HIGH = auto()        # System modification, privilege escalation
    CRITICAL = auto()    # Data destruction, reverse shells, kernel access


@dataclass
class BashAnalysis:
    """Result of static analysis on a bash command."""
    command: str
    danger_level: DangerLevel = DangerLevel.SAFE
    injection_detected: bool = False
    injection_details: list[str] = field(default_factory=list)
    contains_substitution: bool = False
    contains_redirect: bool = False
    contains_pipe: bool = False
    contains_chained_command: bool = False
    contains_network_access: bool = False
    contains_file_write: bool = False
    contains_system_modification: bool = False
    contains_privilege_escalation: bool = False
    contains_encoded_content: bool = False
    contains_unicode_homoglyph: bool = False
    write_targets: list[str] = field(default_factory=list)
    network_targets: list[str] = field(default_factory=list)
    subcommands: list[str] = field(default_factory=list)
    shlex_error_type: str = ""  # "", "unbalanced_quote", "injection_detected"
    #: Blacklist verdicts from the Rust engine: ``{severity, category, pattern}``.
    #: Populated by :func:`_dangerous_matches`; the source of the danger level.
    danger_hits: list[dict[str, str]] = field(default_factory=list)


_DANGER_CATEGORY_LABEL: dict[str, str] = {
    "fs": "filesystem destruction",
    "priv-esc": "privilege escalation",
    "shell": "reverse shell / interactive shell",
    "remote-exec": "remote code piped into an interpreter",
    "exfil": "data exfiltration",
    "network": "network or firewall change",
    "obfuscation": "encoded or obfuscated execution",
    "system": "system service or kernel change",
    "package": "destructive package operation",
    "persistence": "persistence or boot modification",
    "power": "power state change",
    "resource": "resource exhaustion",
    "disclosure": "sensitive file read",
}


_DANGER_SEVERITY_LEVEL: dict[str, DangerLevel] = {
    "critical": DangerLevel.CRITICAL,
    "high": DangerLevel.HIGH,
    "medium": DangerLevel.MEDIUM,
    "low": DangerLevel.LOW,
    "safe": DangerLevel.SAFE,
}


_DANGER_SEVERITY_ORDER: dict[str, int] = {
    "safe": 0, "low": 1, "medium": 2, "high": 3, "critical": 4,
}


_CAPABILITY_KEYS: frozenset[str] = frozenset({
    "network", "file", "bash_io", "docker", "browser",
    "workflow", "git", "deploy", "desktop", "database", "misc", "mcp",
})


_BASH_FLAG_SUBSTITUTION = 1 << 0


_BASH_FLAG_REDIRECT = 1 << 1


_BASH_FLAG_PIPE = 1 << 2


_BASH_FLAG_CHAINED = 1 << 3


_BASH_FLAG_NETWORK = 1 << 4


_BASH_FLAG_FILE_WRITE = 1 << 5


_BASH_FLAG_SYS_MOD = 1 << 6


_BASH_FLAG_PRIV_ESC = 1 << 7


_BASH_FLAG_ENCODED = 1 << 8


_BASH_FLAG_HOMOGLYPH = 1 << 9


_BASH_SIGNAL_PATH_VAR_MANIP = 1 << 0


_BASH_SIGNAL_IFS_MANIP = 1 << 1


_BASH_SIGNAL_IFS_REFERENCE = 1 << 2


_BASH_SIGNAL_BACKSLASH_FRAGMENT = 1 << 3


_BASH_SIGNAL_BRACE_EXPANSION = 1 << 4


_BASH_SHLEX_OK = 0


_BASH_SHLEX_UNBALANCED_QUOTE = 1


_BASH_SHLEX_INJECTION = 2


_BASH_DANGER_LEVELS: tuple[DangerLevel, ...] = (
    DangerLevel.SAFE, DangerLevel.LOW, DangerLevel.MEDIUM,
    DangerLevel.HIGH, DangerLevel.CRITICAL,
)


def _runtime_guard_policy_for(workspace: str, config: Any) -> Any:
    """Build the runtime guard policy spec for *workspace* without activating it.

    Constructing an :class:`~encre.safety.engine.EncreSafetyEngine` must never
    install a process-wide network deny policy or rewrite global filesystem
    roots.  Activation happens only when a caller explicitly enters
    :meth:`EncreSafetyEngine.runtime_guard_scope` (ContextVar-local, restored
    on exit).  Network policy comes from the same ``EncreConfig.get_network_policy()``
    snapshot every other gate reads (``allow`` / ``allowlist`` / ``deny``).
    """
    from encre.sandbox.guard import GuardPolicy
    from encre.storage.io import local_path

    roots = [workspace]
    host_root = local_path("")
    if host_root is not None:
        roots.append(str(host_root))
    import tempfile

    scratch = tempfile.gettempdir()
    if scratch:
        roots.append(scratch)

    mode, allowlist = ("allow", [])
    getter = getattr(config, "get_network_policy", None)
    if callable(getter):
        try:
            mode, allowlist = getter()
        except Exception:
            mode, allowlist = "allow", []
    if mode == "allow":
        patterns: dict[str, str] = {}
        default = "allow"
    elif mode == "allowlist":
        patterns = {str(domain): "allow" for domain in (allowlist or [])}
        default = "deny"
    else:
        patterns = {}
        default = "deny"

    return GuardPolicy(
        writable_roots=tuple(roots),
        network_patterns=tuple(patterns.items()),
        network_default=default,
        listen_hosts=("127.0.0.1", "::1", "localhost"),
    )


_REDACT_PLACEHOLDER = "<redacted>"
#: Skip the per-line entropy pass above this payload size (perf guard);
#: the cheap structured regexes still run.
_REDACT_ENTROPY_SKIP_BYTES = 256 * 1024
_REDACT_ENTROPY_THRESHOLD = 4.5

_RE_PEM_BLOCK = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY[A-Z ]*-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY[A-Z ]*-----"
)
_RE_PEM_HEADER = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY[A-Z ]*-----")
_RE_URL_CREDENTIALS = re.compile(r"(?i)([a-z][a-z0-9+.-]*://)([^/\s:@]+):([^/\s@]+)@")
_RE_AUTH_HEADER = re.compile(
    r"(?i)(\b(?:proxy-)?authorization\s*[:=]\s*)(?:bearer\s+)?[^\s\"']+"
)
_RE_BEARER = re.compile(r"(?i)(\bbearer\s+)[A-Za-z0-9._~+/=\-]{8,}")
_RE_SECRET_KV = re.compile(
    r"(?i)(?P<prefix>(?<![A-Za-z0-9])"
    r"(?:[A-Za-z0-9]+[_-])*"
    r"(?:api[_-]?key|apikey|secret(?:[_-]?key)?|access[_-]?key|auth[_-]?token|"
    r"token|password|passwd|pwd|authorization|bearer|private[_-]?key|"
    r"client[_-]?secret|credential[s]?)"
    r"\b\\?[\"']?\s*[:=]\s*)"
    r"(?:(?P<ob>\\)?(?P<quote>[\"'])(?P<qval>[^\"'\n]+?)(?P<cb>\\)?(?P=quote)|(?P<uval>[^\s\"'&,;]+))"
)
_RE_KNOWN_TOKEN = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|"
    r"xox[baprs]-[A-Za-z0-9-]{10,})\b"
)
_RE_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
# High-entropy quoted strings (only inside secret-keyed context lines).
_RE_QUOTED_SPAN = re.compile(r"[\"']([^\"'\n]{20,})[\"']")
_RE_SECRET_CONTEXT = re.compile(
    r"(?i)\b(key|secret|token|password|passwd|pwd|authorization|auth|credential)"
)


def _shannon_entropy(value: str) -> float:
    """Return the Shannon entropy (bits per char) of *value*."""
    if not value:
        return 0.0
    counts: dict[str, int] = {}
    for ch in value:
        counts[ch] = counts.get(ch, 0) + 1
    n = float(len(value))
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def redact_text(text: str) -> tuple[str, int]:
    """Redact credential-shaped material from *text*.

    Returns ``(redacted_text, replacement_count)`` with matches replaced by
    ``<redacted>``.  Structured patterns (PEM blocks, URL credentials,
    authorization headers, key/value shapes including quoted JSON keys and
    prefixed environment variable names, cloud/API/JWT tokens) always
    run; the high-entropy quoted-string pass (Shannon entropy > 4.5,
    length >= 20) only fires on lines carrying a secret-keyed keyword and is
    skipped entirely for payloads over 256 KB to bound latency on large tool
    outputs.
    """
    if not text or not isinstance(text, str):
        return text, 0
    count = 0

    def _plain_sub(_m: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return _REDACT_PLACEHOLDER

    def _url_sub(m: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return f"{m.group(1)}{_REDACT_PLACEHOLDER}@"

    def _auth_sub(m: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return f"{m.group(1)}{_REDACT_PLACEHOLDER}"

    def _bearer_sub(m: re.Match[str]) -> str:
        nonlocal count
        count += 1
        return f"{m.group(1)}{_REDACT_PLACEHOLDER}"

    def _kv_sub(m: re.Match[str]) -> str:
        nonlocal count
        count += 1
        prefix = m.group("prefix")
        quote = m.group("quote")
        if quote:
            opening = m.group("ob") or ""
            closing = m.group("cb") or ""
            return f"{prefix}{opening}{quote}{_REDACT_PLACEHOLDER}{closing}{quote}"
        return f"{prefix}{_REDACT_PLACEHOLDER}"

    def _entropy_sub(m: re.Match[str]) -> str:
        nonlocal count
        if _shannon_entropy(m.group(1)) > _REDACT_ENTROPY_THRESHOLD:
            count += 1
            return f"{m.group(0)[0]}{_REDACT_PLACEHOLDER}{m.group(0)[-1]}"
        return m.group(0)

    text = _RE_PEM_BLOCK.sub(_plain_sub, text)
    text = _RE_PEM_HEADER.sub(_plain_sub, text)
    text = _RE_URL_CREDENTIALS.sub(_url_sub, text)
    text = _RE_AUTH_HEADER.sub(_auth_sub, text)
    text = _RE_SECRET_KV.sub(_kv_sub, text)
    text = _RE_BEARER.sub(_bearer_sub, text)
    text = _RE_KNOWN_TOKEN.sub(_plain_sub, text)
    text = _RE_JWT.sub(_plain_sub, text)

    if len(text) <= _REDACT_ENTROPY_SKIP_BYTES:
        lines = text.split("\n")
        for i, line in enumerate(lines):
            if not _RE_SECRET_CONTEXT.search(line):
                continue
            new_line = _RE_QUOTED_SPAN.sub(_entropy_sub, line)
            if new_line != line:
                lines[i] = new_line
        text = "\n".join(lines)
    return text, count


def mask_secrets(text: str) -> str:
    """Return *text* with credential-shaped values replaced by markers."""
    return redact_text(text)[0]


def contains_secret(text: str) -> bool:
    """Return True when *text* contains a credential-shaped value."""
    return redact_text(text)[1] > 0


_NETWORK_CLIENTS = frozenset(
    {
        "curl", "curl.exe", "wget", "wget.exe", "ping", "ping.exe",
        "nc", "ncat", "netcat", "telnet", "ssh", "scp", "sftp", "ftp",
        "rsync", "invoke-webrequest", "iwr", "invoke-restmethod", "irm",
        "start-bitstransfer",
    }
)
_HOSTNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?$")
_URL_RE = re.compile(r"(?i)\b(?:https?|ftp|ftps|ssh|sftp)://([^\s/\"'<>]+)")
_REMOTE_SPEC_RE = re.compile(r"^(?:[^@\s]+@)?([A-Za-z0-9._-]+):(?!\\)")

_VALUE_FLAGS = frozenset(
    {
        "-o", "--output", "-d", "--data", "--data-raw", "--data-binary",
        "-h", "--header", "-x", "--request", "-u", "--user", "-a",
        "--user-agent", "-e", "--referer", "-f", "--form", "-t",
        "--upload-file", "-b", "--cookie", "-c", "--cookie-jar",
        "--resolve", "-m", "--max-time", "--connect-timeout", "-p",
        "--port", "-i", "-l", "-w", "--write-out", "--proxy", "-k",
        "--key", "--cert", "--cacert",
    }
)
_CURL_BOOLEAN_FLAGS = frozenset({"-i", "-k", "-s", "-S", "-L", "-I", "-v", "--insecure", "--silent", "--location", "--fail"})
_SEPARATOR_OPERATORS = frozenset({";", "|", "||", "&&", "&", "\n"})
_REDIRECT_OPERATORS = frozenset({">", ">>", "<", "<<", "2>", "2>>", "&>"})


def _normalize_shell(shell: str) -> str:
    lowered = (shell or "").strip().lower()
    if lowered in ("", "auto"):
        return "powershell" if sys.platform == "win32" else "bash"
    if lowered in ("powershell", "pwsh"):
        return "powershell"
    if lowered in ("cmd", "cmd.exe"):
        return "cmd"
    if lowered in ("python", "node"):
        return "other"
    return lowered


def _tokenize_events(command: str, shell: str) -> tuple[list[tuple[str, str]], str, bool, int]:
    """Return ordered ``(kind, value)`` events: kind is ``token``/``op``."""
    normalized = _normalize_shell(shell)
    is_posix = normalized in ("bash", "zsh", "sh")
    is_pwsh = normalized == "powershell"
    events: list[tuple[str, str]] = []
    buf: list[str] = []
    quote: str | None = None
    obfuscated = False
    substitutions = 0
    i = 0
    n = len(command)

    def flush() -> None:
        if buf:
            events.append(("token", "".join(buf)))
            buf.clear()

    while i < n:
        ch = command[i]
        nxt = command[i + 1] if i + 1 < n else ""
        if quote == "'":
            if is_pwsh and ch == "'" and nxt == "'":
                buf.append("'")
                i += 2
                continue
            if ch == "'":
                quote = None
            else:
                buf.append(ch)
            i += 1
            continue
        if quote == '"':
            esc = "`" if is_pwsh else "\\"
            if ch == esc and i + 1 < n:
                buf.append(nxt)
                i += 2
                continue
            if ch == '"':
                quote = None
                i += 1
                continue
            if ch == "$" and nxt == "(":
                obfuscated = True
                substitutions += 1
            elif is_posix and ch == "`":
                obfuscated = True
                substitutions += 1
            buf.append(ch)
            i += 1
            continue
        esc = "`" if is_pwsh else "\\"
        if ch == esc and normalized != "cmd" and i + 1 < n:
            buf.append(nxt)
            i += 2
            continue
        if ch in ("'", '"'):
            quote = ch
            i += 1
            continue
        if ch == "$" and nxt == "(":
            obfuscated = True
            substitutions += 1
            buf.append(ch)
            i += 1
            continue
        if is_posix and ch == "$" and nxt == "{":
            obfuscated = True
            substitutions += 1
            buf.append(ch)
            i += 1
            continue
        if is_posix and ch == "`":
            obfuscated = True
            substitutions += 1
            buf.append(ch)
            i += 1
            continue
        if is_pwsh and ch == "@" and nxt in ("(", "{"):
            obfuscated = True
            substitutions += 1
            buf.append(ch)
            i += 1
            continue
        if ch in " \t\r":
            flush()
            i += 1
            continue
        if ch.isdigit() and nxt in (">", "<"):
            flush()
            op = ch
            i += 1
            while i < n and command[i] in "><":
                op += command[i]
                i += 1
            events.append(("op", op))
            continue
        if ch == "\n" or ch in ";|&<>":
            flush()
            op = ch
            if ch in ("&", "|", ">", "<") and nxt == ch:
                op = ch + nxt
                i += 1
            events.append(("op", op))
            i += 1
            continue
        buf.append(ch)
        i += 1
    flush()
    if quote is not None:
        return events, "unterminated quote", True, substitutions
    return events, "", obfuscated, substitutions


def _segment_commands(events: list[tuple[str, str]]) -> tuple[list[list[str]], list[str]]:
    segments: list[list[str]] = []
    current: list[str] = []
    redirects: list[str] = []
    pending_redirect = False
    for kind, value in events:
        if kind == "op":
            if value in _SEPARATOR_OPERATORS:
                if current:
                    segments.append(current)
                    current = []
                pending_redirect = False
            elif value in _REDIRECT_OPERATORS or value.endswith(">") or value.startswith("<"):
                redirects.append(value)
                pending_redirect = True
        elif pending_redirect:
            pending_redirect = False
        else:
            current.append(value)
    if current:
        segments.append(current)
    return segments, redirects


def _is_network_client(token: str) -> bool:
    base = os.path.basename(token.replace("\\", "/")).lower()
    return base in _NETWORK_CLIENTS


def _clean_host(raw: str) -> str:
    token = raw.strip().strip("\"'")
    if not token:
        return ""
    match = _URL_RE.search(token)
    if match:
        token = match.group(1)
    if "://" in token:
        token = token.split("://", 1)[1]
    token = token.rsplit("@", 1)[-1].split("/", 1)[0].split("?", 1)[0]
    if token.startswith("["):
        token = token[1:].split("]", 1)[0]
    else:
        token = token.split(":", 1)[0]
    token = token.strip(".").lower()
    if not token or not _HOSTNAME_RE.match(token):
        return ""
    return token


def _extract_hosts(segment: list[str]) -> list[str]:
    client = os.path.basename(segment[0].replace("\\", "/")).lower()
    hosts: list[str] = []
    skip_next = False
    for arg in segment[1:]:
        if skip_next:
            skip_next = False
            continue
        low = arg.lower()
        if client.startswith("curl") and low in _CURL_BOOLEAN_FLAGS:
            continue
        if low in _VALUE_FLAGS:
            skip_next = True
            continue
        if arg.startswith("-"):
            continue
        for match in _URL_RE.finditer(arg):
            host = _clean_host(match.group(1))
            if host:
                hosts.append(host)
        remote = _REMOTE_SPEC_RE.match(arg)
        if remote and client in ("scp", "sftp", "rsync", "ssh"):
            host = _clean_host(remote.group(1))
            if host:
                hosts.append(host)
        if "://" not in arg and not remote and not arg.startswith("/") and "\\" not in arg:
            host = _clean_host(arg)
            if host and ("." in host or host == "localhost" or client == "ssh"):
                hosts.append(host)
    return hosts


def analyze_shell_command(command: str, shell: str = "auto") -> dict[str, Any]:
    """Parse *command* conservatively and extract network targets."""
    events, error, obfuscated, substitutions = _tokenize_events(command or "", shell)
    if error:
        return {
            "ok": False,
            "error": error,
            "obfuscated": True,
            "substitutions": substitutions,
            "segments": [],
            "redirects": [],
            "has_network": False,
            "hosts": [],
        }
    segments, redirects = _segment_commands(events)
    network_segments = [seg for seg in segments if _is_network_client(seg[0])]
    hosts: list[str] = []
    for seg in network_segments:
        for host in _extract_hosts(seg):
            if host not in hosts:
                hosts.append(host)
    # PowerShell encoded invocation is a known regex bypass.
    if any(
        os.path.basename(seg[0].replace("\\", "/")).lower()
        in ("powershell", "pwsh", "powershell.exe", "pwsh.exe")
        and any(tok.lower() in ("-encodedcommand", "-enc", "-ec", "-e") for tok in seg[1:])
        for seg in segments
    ):
        obfuscated = True
    return {
        "ok": True,
        "error": "",
        "obfuscated": obfuscated,
        "substitutions": substitutions,
        "segments": segments,
        "redirects": redirects,
        "has_network": bool(network_segments),
        "hosts": hosts,
    }


def host_allowed(host: str, allowlist: list[str] | tuple[str, ...]) -> bool:
    """Match *host* against allowlist entries (exact or fnmatch wildcard)."""
    lowered = host.lower()
    return any(fnmatch.fnmatchcase(lowered, str(pat).lower()) for pat in allowlist)

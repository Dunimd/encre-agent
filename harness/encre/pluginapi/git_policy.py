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

__doc__ = """Shared Git workflow policy.

Both Git entry points enforce the user's Settings · Git choices:

- the dedicated ``git`` tool (``core/ea_tools/ea-tool-git-tool``), which works
  on an argv vector;
- the generic ``bash`` tool, which works on a raw shell command string.

Keeping the rules in one place guarantees a branch created through Bash gets
the same prefix as one created through the Git tool, and that
``git push --force`` is blocked no matter which tool issues it.
"""


from collections.abc import Iterable

from encre.pluginapi._resolver import install_facade

# Flags that request a force push; blocked unless ``force_push`` is allowed.
FORCE_FLAGS: tuple[str, ...] = (
    "--force",
    "-f",
    "--force-with-lease",
    "--force-if-includes",
    "-ff",
)

# Subcommands that can create a new branch, mapped to the flags whose VALUE is
# the new branch name (e.g. ``checkout -b NAME``).  An empty tuple means the
# first positional argument is the new branch (e.g. ``branch NAME``).
NEW_BRANCH_CMDS: dict[str, tuple[str, ...]] = {
    "branch": (),
    "checkout": ("-b", "--branch", "-B"),
    "switch": ("-c", "--create", "-C"),
    "worktree": ("-b", "--branch", "-B"),
}

# ``git branch`` flags that operate on existing branches instead of creating
# one, so a positional argument must NOT be prefixed.
_BRANCH_NON_CREATE_FLAGS = frozenset(
    {
        "-d",
        "-D",
        "--delete",
        "-m",
        "-M",
        "--move",
        "-c",
        "-C",
        "--copy",
        "-a",
        "--all",
        "-r",
        "--remotes",
        "--list",
        "-l",
        "-v",
        "-vv",
        "--contains",
        "--merged",
        "--no-merged",
        "--points-at",
        "--sort",
    }
)

# Shell wrappers that may precede the real command in a segment.
_WRAPPERS = frozenset(
    {"sudo", "doas", "env", "nohup", "command", "time", "exec", "xargs", "nice", "stdbuf"}
)


def coerce_bool(value: object) -> bool:
    """Interpret a settings value that may arrive as a string.

    The renderer persists toggles as ``"true"``/``"false"`` strings, so a naive
    ``bool("false")`` would be truthy.  Accept the common textual spellings and
    fall back to Python truthiness for real booleans/numbers.
    """
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def read_git_settings() -> tuple[str, bool]:
    """Read ``(branch_prefix, force_push)`` from the active loop's config.

    Falls back to ``("", False)`` when no loop is bound (the tool runs outside
    an agent turn) or the config cannot be read.
    """
    try:
        from encre.pluginapi.runtime import resolve_loop

        loop = resolve_loop()
        cfg = getattr(loop, "config", None)
    except Exception:
        return "", False
    if cfg is None:
        return "", False
    prefix = (getattr(cfg, "branch_prefix", "") or "").strip()
    force_push = coerce_bool(getattr(cfg, "force_push", False))
    return prefix, force_push


def _is_force_flag(arg: str) -> bool:
    return arg in FORCE_FLAGS or arg.startswith("--force")


def argv_has_force_flag(args: Iterable[str]) -> bool:
    """Return True when *args* contains any force-push flag."""
    return any(_is_force_flag(a) for a in args)


def argv_force_push_violation(
    subcommand: str,
    args: Iterable[str],
    force_push_allowed: bool,
) -> str:
    """Return a rejection message for a force push, or ``""`` when allowed."""
    if subcommand != "push" or force_push_allowed:
        return ""
    if not argv_has_force_flag(args):
        return ""
    return (
        "blocked by the Git settings: force push is disabled. "
        "Remove the force flag or enable Force push in Settings · Git."
    )


def _should_prefix(name: str, prefix: str) -> bool:
    return bool(
        name
        and prefix
        and not name.startswith(prefix)
        and not name.startswith("/")
        and "://" not in name
        and "@" not in name
    )


def argv_apply_branch_prefix(
    subcommand: str,
    args: list[str],
    prefix: str,
) -> list[str]:
    """Return *args* with a new-branch NAME namespaced under *prefix*.

    ``git branch NAME``, ``git checkout -b NAME`` and ``git switch -c NAME``
    (plus the ``worktree add -b`` form) are covered.  Existing branches,
    remote refs, URLs and absolute paths pass through untouched.
    """
    if not prefix:
        return args
    if subcommand == "branch" and any(a in _BRANCH_NON_CREATE_FLAGS for a in args):
        return args
    new_branch_flags = NEW_BRANCH_CMDS.get(subcommand)
    if new_branch_flags is None:
        return args

    target: int | None = None
    if new_branch_flags:
        for i, a in enumerate(args):
            if a in new_branch_flags:
                if i + 1 < len(args):
                    target = i + 1
                break
            if a.startswith("--") and "=" in a:
                flag, _, value = a.partition("=")
                if flag in new_branch_flags:
                    if _should_prefix(value, prefix):
                        out = list(args)
                        out[i] = f"{flag}={prefix}{value}"
                        return out
                    return args
    else:
        for i, a in enumerate(args):
            if not a.startswith("-"):
                target = i
                break
    if target is None:
        return args
    name = args[target]
    if not _should_prefix(name, prefix):
        return args
    out = list(args)
    out[target] = prefix + name
    return out


# --------------------------------------------------------------------------
# Raw shell command handling (for the generic ``bash`` tool)
# --------------------------------------------------------------------------


def _split_segments(command: str) -> list[tuple[str, str]]:
    """Split *command* on shell operators outside quotes.

    Returns ``(segment, separator_after)`` pairs so the original operators and
    whitespace are preserved when the command is rebuilt.
    """
    segments: list[tuple[str, str]] = []
    buf: list[str] = []
    i = 0
    n = len(command)
    quote = ""
    while i < n:
        ch = command[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and quote == '"' and i + 1 < n:
                buf.append(command[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = ""
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            buf.append(ch)
            buf.append(command[i + 1])
            i += 2
            continue
        if command.startswith("&&", i) or command.startswith("||", i):
            segments.append(("".join(buf), command[i : i + 2]))
            buf = []
            i += 2
            continue
        if ch in (";", "|", "\n"):
            segments.append(("".join(buf), ch))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    segments.append(("".join(buf), ""))
    return segments


def _tokenize(segment: str) -> list[tuple[str, int, int]]:
    """Return ``(value, start, end)`` tokens with quote-aware value decoding."""
    tokens: list[tuple[str, int, int]] = []
    i = 0
    n = len(segment)
    while i < n:
        while i < n and segment[i].isspace():
            i += 1
        if i >= n:
            break
        start = i
        quote = ""
        out: list[str] = []
        while i < n:
            ch = segment[i]
            if quote:
                if ch == quote:
                    quote = ""
                    i += 1
                    continue
                if ch == "\\" and quote == '"' and i + 1 < n:
                    out.append(segment[i + 1])
                    i += 2
                    continue
                out.append(ch)
                i += 1
                continue
            if ch in ("'", '"'):
                quote = ch
                i += 1
                continue
            if ch.isspace():
                break
            if ch == "\\" and i + 1 < n:
                out.append(segment[i + 1])
                i += 2
                continue
            out.append(ch)
            i += 1
        tokens.append(("".join(out), start, i))
    return tokens


def _git_invocation(
    tokens: list[tuple[str, int, int]],
) -> tuple[int, str, list[tuple[str, int, int]]] | None:
    """Locate a ``git <subcommand> ...`` invocation in *tokens*.

    Returns ``(subcommand_index, subcommand, args)``.  The token before ``git``
    must be the segment start or a known wrapper / ``VAR=value`` assignment, so
    ``echo git push`` is not mistaken for a real push.
    """
    for idx, (value, _start, _end) in enumerate(tokens):
        base = value.replace("\\", "/").rsplit("/", 1)[-1].lower()
        if base not in ("git", "git.exe"):
            continue
        if idx:
            prev = [t[0] for t in tokens[:idx]]
            if not _is_wrapper_prefix(prev):
                continue
        j = idx + 1
        # Skip git's global options (and their values).
        while j < len(tokens):
            val = tokens[j][0]
            if val in ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"):
                j += 2
                continue
            if val.startswith("-"):
                j += 1
                continue
            break
        if j >= len(tokens):
            return None
        return j, tokens[j][0], tokens[j + 1 :]
    return None


def _is_wrapper_prefix(values: list[str]) -> bool:
    for v in values:
        if not v:
            return False
        if v in _WRAPPERS:
            continue
        if "=" in v and not v.startswith("-"):
            continue
        return False
    return True


def apply_branch_prefix(command: str, prefix: str) -> str:
    """Rewrite new-branch names in a raw shell *command* under *prefix*."""
    if not prefix or "git" not in command:
        return command
    pieces: list[str] = []
    for segment, sep in _split_segments(command):
        pieces.append(_rewrite_segment(segment, prefix))
        pieces.append(sep)
    return "".join(pieces)


def _rewrite_segment(segment: str, prefix: str) -> str:
    tokens = _tokenize(segment)
    if not tokens:
        return segment
    inv = _git_invocation(tokens)
    if inv is None:
        return segment
    _sub_idx, subcommand, args = inv
    if subcommand not in NEW_BRANCH_CMDS:
        return segment

    arg_values = [t[0] for t in args]
    if subcommand == "branch" and any(a in _BRANCH_NON_CREATE_FLAGS for a in arg_values):
        return segment

    flags = NEW_BRANCH_CMDS[subcommand]
    target_arg: int | None = None
    replace_with = ""
    if flags:
        for k, (val, _s, _e) in enumerate(args):
            if val in flags and k + 1 < len(args):
                target_arg = k + 1
                break
            if val.startswith("--") and "=" in val:
                flag, _, name = val.partition("=")
                if flag in flags and _should_prefix(name, prefix):
                    # ``--branch=NAME`` form: rewrite the whole token.
                    _v, s, e = args[k]
                    return segment[:s] + f"{flag}={prefix}{name}" + segment[e:]
                return segment
            if val.startswith("-") and len(val) > 2 and val[:2] in flags:
                # ``-bNAME`` combined form.
                name = val[2:]
                if _should_prefix(name, prefix):
                    _v, s, e = args[k]
                    return segment[:s] + f"{val[:2]}{prefix}{name}" + segment[e:]
                return segment
    else:
        for k, (val, _s, _e) in enumerate(args):
            if not val.startswith("-"):
                target_arg = k
                break
    if target_arg is None:
        return segment
    name = args[target_arg][0]
    if not _should_prefix(name, prefix):
        return segment
    replace_with = prefix + name
    _v, s, e = args[target_arg]
    # Preserve the original quoting when the token was quoted.
    raw = segment[s:e]
    if raw[:1] in ("'", '"') and raw[-1:] == raw[:1] and len(raw) >= 2:
        replaced = f"{raw[0]}{replace_with}{raw[-1]}"
    else:
        replaced = replace_with
    return segment[:s] + replaced + segment[e:]


def force_push_violation(command: str, force_push_allowed: bool) -> str:
    """Return a rejection message for a force push in *command*, or ``""``."""
    if force_push_allowed or "push" not in command:
        return ""
    for segment, _sep in _split_segments(command):
        tokens = _tokenize(segment)
        if not tokens:
            continue
        inv = _git_invocation(tokens)
        if inv is None:
            continue
        _sub_idx, subcommand, args = inv
        if subcommand == "push" and argv_has_force_flag([t[0] for t in args]):
            return (
                "blocked by the Git settings: force push is disabled. "
                "Remove the force flag or enable Force push in Settings · Git."
            )
    return ""


__all__ = [
    "FORCE_FLAGS",
    "NEW_BRANCH_CMDS",
    "apply_branch_prefix",
    "argv_apply_branch_prefix",
    "argv_force_push_violation",
    "argv_has_force_flag",
    "coerce_bool",
    "force_push_violation",
    "read_git_settings",
]


_EXPORTS = {name: ("encre.pluginapi.git_policy", name) for name in __all__}
install_facade(globals(), _EXPORTS, __all__)

---
name: tool-computer
description: "Desktop automation through the OS accessibility tree: observe a UI as refs, act on a ref, observe again to verify."
context: inline
---

# tool-computer

One tool for native desktop applications on Windows, macOS and Linux. It reads
the OS accessibility tree (UI Automation / AX / AT-SPI) and returns a compact
digest of actionable elements, each with a `ref`. You act on a ref, then
observe again to confirm the result.

There are no screenshots, no OCR and no pixel matching in the loop. A
text-only model can drive any app that exposes an accessibility tree.

## The loop

```
observe(app="notepad.exe")        → refs: @s8f3k2p9:e5 (button "保存")
click(ref="@s8f3k2p9:e5")         → disposition.delivery / retry
observe(app="notepad.exe")        → verify the UI actually changed
```

Observe → act → observe. Never chain two actions off one observation: the
second ref is already stale.

## Refs

- A ref looks like `@s8f3k2p9:e5` and **carries the snapshot it came from**.
  A bare `@e5` is rejected with `INVALID_ARGS` — do not hand-edit refs.
- The UI changes invalidate refs. `STALE_REF` and `AMBIGUOUS_TARGET` both mean
  "observe again and take a fresh ref". The tool never guesses between
  candidates.
- Several windows for one app give `AMBIGUOUS_TARGET`; `list_windows` returns
  the candidate ids — pass one as `window_id`.

## Cost control

- `observe` defaults to `skeleton=true, compact=true, interactive=true`.
  Keep them. A full walk of a dense Electron app (Trae, OpenCode, VS Code,
  Slack) exceeds the engine's 3 s deadline and fails with `TIMEOUT`; the
  skeleton returns in ~2.4 s. Measured: a full browser tree is ~39 KB of JSON
  — about ten thousand tokens.
- `observe` returns at most 200 refs and sets `truncated: true` when it cut
  the tree. Then drill in: `observe(root="@s8f3k2p9:e3")` returns that
  container's children only.
- Need geometry? `include_bounds=true`. Need a full tree? `skeleton=false`
  and raise `timeout_ms`.

## Cost model (measured on Windows 11 x64, engine 1.3.1)

Per-call overhead no longer dominates: the tool keeps a warm MCP session, so a
cheap command costs ~30-60 ms instead of ~45-95 ms for a fresh process.

What actually costs time is the accessibility walk:

| Target | `observe` (focused surface) | `observe` (window) |
|---|---|---|
| Notepad | ~170 ms | ~280 ms |
| Windows Terminal | ~200 ms | ~360 ms |
| OpenCode (Electron) | ~670 ms | ~1 180 ms |
| Trae CN (Electron) | **~170 ms** | **~3 900 ms** |
| DeepSeek Harness (Electron) | n/a | ~3 900 ms |

Rules that follow from that:

1. **`observe` already tries the focused surface first** when you pass `app`
   without `window_id` or `surface`. It falls back automatically, so the result
   is identical — you just get it 20× faster when the app is frontmost.
2. `max_depth` and `skeleton=false` do **not** reduce that cost (measured:
   3 928 ms / 3 932 ms versus 3 952 ms). Do not "optimise" with them.
3. `find` is **slower** than a snapshot on dense apps (~9 s, usually
   `TIMEOUT`). Prefer `observe` + refs.
4. Repeatedly observing one Electron app is intrinsically expensive. Prefer one
   `observe`, then act on several refs from that snapshot, instead of
   observe → act → observe for every micro-step.
5. To make a dense app cheap, focus it first: `focus_window` (~300 ms) then
   `observe(surface="focused")` (~170 ms) beats a ~3.9 s window walk.

## Physical input

Default delivery is **headless and semantic**: the engine invokes the
accessibility action without moving the pointer or stealing focus, so actions
never disturb the user's desktop. Commands that *require* physical input
(`hover`, `drag`, `mouse_*`, `double_click`, `triple_click`, `right_click`)
fail with `POLICY_DENIED` until you pass `headed=true`.

Set `headed=true` only when the user expects real mouse/keyboard behaviour,
and say so before doing it.

Some controls expose **no semantic action at all** — notably the RichEdit body
of Windows 11 Notepad. Typing into them fails with
`Target is not actionable: supported_action (semantic action is unavailable
and focus fallback is denied)`. That is the engine refusing to synthesise
input without permission, not a broken ref: retry the same call with
`headed=true`, which focuses the element and sends real keystrokes. Verify the
result with `get(property="text")` afterwards.

### Human pointer motion

`mouse_move` and `mouse_click` accept a screen coordinate and, by default
(`human=true`), move there along a **human-like path**: a quadratic bezier with
a random sideways bow, smoothstep easing, per-frame hand jitter, roughly one
move in five overshooting by a few pixels and correcting, and randomised
frame pacing. A ~340 px move takes 9 frames and ~0.85 s — about what a hand
does. Set `human=false` only when you want the cursor to teleport.

Because the cursor must actually move, this path always uses physical
delivery regardless of `headed`. Coordinates come from `include_bounds=true`
on an element, or from `list_windows` bounds.

## Targeting the right window

`launch` returns the windows it actually created (`windows`, plus a
convenience `window_id`) by diffing the window list around the call. Use that
id — never assume the frontmost window is yours, and never pick a window by
title alone:

- Packaged apps (Store/MSIX, e.g. Windows 11 Notepad) report a launcher PID
  that does not own the real window.
- A title can belong to a document the user has open with unsaved changes.

Pass `window_id` to `observe` and `screenshot` to scope every read, and to the
window actions (`focus_window`, `resize_window`, `move_window`, `minimize`,
`maximize`, `restore`) to scope every change.

## Choosing an action

| Goal | Action |
|---|---|
| See what an app shows | `observe` (optionally `app`, `root`, `surface`) |
| Start an app | `launch` — returns the `windows` it created and their `window_id` |
| Press/click a control | `click`, `double_click`, `right_click`, `toggle`, `check`, `expand` |
| Enter text | `type` (keystrokes) or `set_value` (direct write) |
| Choose from a list | `select` with `value` |
| Keyboard shortcut | `press` with `key` (`ctrl+c`, `alt+F4`, `return`) |
| Scroll | `scroll` with `direction`/`amount`, or `scroll_to` to reveal |
| Find by name/role | `find` with `role`/`name`/`text`, `exact`, `limit` |
| Read one property | `get` with `property` (`text`, `value`, `title`, `bounds`, `role`, `states`) |
| Check a state | `is` with `property` (`visible`, `enabled`, `checked`, `focused`, `expanded`, `selected`) |
| App lifecycle | `launch`, `close_app`, `list_apps` |
| Window management | `list_windows`, `focus_window`, `resize_window`, `move_window`, `minimize`, `maximize`, `restore` |
| Wait instead of sleeping | `wait` with `ms`, `ref`, `text` or `window` |
| Clipboard | `clipboard_get`, `clipboard_set`, `clipboard_clear` |
| System notifications | `notifications`, `dismiss_notification` |
| Capture a window image | `screenshot` (arrives as an attached image) |
| Engine health | `status`, `engine` |

## When NOT to use this

- **Web pages.** The `browser` tool drives pages with selectors and is
  cheaper and far more reliable there. This tool sees a browser only as one
  accessibility window.
- **Files, commands, text editing.** Filesystem and terminal tools are faster
  and deterministic.
- **Anything a headless HTTP call can do.** Use `web_fetch` or `rest_client`.
- **Batch or repeatable operations.** UI automation is the slowest, most
  brittle path available. Prefer a script.

## Failure handling

Read `code` before retrying:

| Code | Meaning | Do this |
|---|---|---|
| `STALE_REF`, `AMBIGUOUS_TARGET` | UI changed / several candidates | observe again, pick a fresh ref |
| `TIMEOUT` | Walk exceeded its deadline | keep `skeleton=true`, drill with `root`, or raise `timeout_ms` |
| `POLICY_DENIED` | Physical input disabled | add `headed=true` only if the user expects it |
| `INVALID_ARGS` | Bad ref or missing parameter | fix the argument; do not retry as-is |
| `ENGINE_UNAVAILABLE` | Binary missing for this platform | report it; do not retry |

Retry an identical call only when the result says `retryable: true`.

## Platform notes

- **Windows**: UIA. Needs Windows 10 1809+. No extra permission prompt.
- **macOS**: AX. Requires the Accessibility grant; `status` reports it and the
  user must approve it once in System Settings.
- **Linux**: AT-SPI. Needs Ubuntu 24.04+ on X11 or Wayland.

## Privacy

Snapshots, screenshots, clipboard reads and window titles can contain private
content. Do not paste them into public logs, issues or uploads.

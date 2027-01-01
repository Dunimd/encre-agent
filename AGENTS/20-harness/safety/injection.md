# `harness/encre/safety/injection.py`

**Purpose** — Indirect prompt-injection screening for untrusted tool output: scan
tool results for embedded instruction overrides, role spoofing, prompt probes and
exfiltration patterns, and fence flagged output as data.

| Field | Value |
|---|---|
| Package | `harness.encre.safety` |
| Size | 213 lines |
| Tag | — |
| `__all__` | DATA_BEGIN_MARKER, DATA_END_MARKER, InjectionSignal, scan_untrusted_text, screen_tool_output, unwrap_tool_output |
| Source | [injection.py](../../../harness/encre/safety/injection.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `InjectionSignal` | class | `class InjectionSignal` | One matched prompt-injection indicator (`kind`, `severity`, `match`). | PUBLIC |
| `scan_untrusted_text` | function | `def scan_untrusted_text(text: str) -> list[InjectionSignal]` | Return the prompt-injection signals found in untrusted *text*. | PUBLIC |
| `screen_tool_output` | function | `def screen_tool_output(tool_name: str, output: str) -> tuple[str, list[InjectionSignal]]` | Screen one tool result and always fence it as untrusted data. | PUBLIC |
| `DATA_BEGIN_MARKER` | constant | — | Opening fence marker placed before flagged tool output. | PUBLIC |
| `DATA_END_MARKER` | constant | — | Closing fence marker placed after flagged tool output. | PUBLIC |

## Classes

### `InjectionSignal` (frozen dataclass)

Visibility: **PUBLIC** · One matched prompt-injection indicator.

| Field | Type | Description |
|---|---|---|
| `kind` | `str` | Stable rule identifier (e.g. `instruction_override`, `role_marker_spoof`, `invisible_unicode`). |
| `severity` | `str` | `"high"` for direct directives/role spoofing, `"medium"` for persona nudges. |
| `match` | `str` | Short excerpt of the matched text (logs/UI only). |

## Module constants

| Name | Description |
|---|---|
| `DATA_BEGIN_MARKER` / `DATA_END_MARKER` | Fence markers (`<<<UNTRUSTED_TOOL_OUTPUT>>>` / `<<<END_UNTRUSTED_TOOL_OUTPUT>>>`). Forged copies in the payload are stripped before fencing so the payload cannot close the fence early. |
| `_HIGH_RULES` / `_MEDIUM_RULES` | `(kind, compiled regex)` tables: English + Chinese instruction override, system-prompt probe, role-marker spoof (`<\|im_start\|>`, `<<SYS>>`, `### System:`), credential exfiltration, `new instructions:`, persona override (medium). |
| `_INVISIBLE_RE` | Two or more invisible format characters in a row (zero-width, bidi overrides, BOM, word joiners). |

## Behavior notes

- `scan_untrusted_text` reports at most one signal per rule, is linear in text
  length and never raises on arbitrary input; empty text returns `[]`.
- `screen_tool_output` always wraps the payload in DATA markers, so
  benign results keep their exact shape. When a rule matches, the payload is
  fenced: a `[encre.safety] WARNING: ...` header names the matched kinds and
  instructs the model to treat the enclosed text as DATA, followed by
  `DATA_BEGIN_MARKER`, the payload, and `DATA_END_MARKER`.
- Wired into `EncreSafetyEngine.validate_tool_output` (`safety/engine.py`), which
  truncates to `tool_result_max_chars` first, then always fences the text as
  untrusted data through
  `screen_tool_output`.
- Regression tests: `harness/tests/test_safety_output_screening.py`.

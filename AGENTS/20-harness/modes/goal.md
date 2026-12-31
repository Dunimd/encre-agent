# `harness/encre/modes/goal.py`

**Purpose** — Standing goal for goal and spec modes.

| Field | Value |
|---|---|
| Package | `harness.encre.modes` |
| Size | 511 lines |
| Tag | — |
| `__all__` | — |
| Source | [goal.py](../../../harness/encre/modes/goal.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `normalize_status` | function | `def normalize_status(value: Any) -> str` | Map any status spelling onto ``pending`` / ``active`` / ``done``. | PUBLIC |
| `normalize_text` | function | `def normalize_text(value: Any) -> str` | Fold whitespace/punctuation so two spellings of one item compare equal. | PUBLIC |
| `GoalItem` | class | `class GoalItem` | One deliverable of the standing goal. | PUBLIC |
| `ActiveGoal` | class | `class ActiveGoal` | The session's approved objective, plus the drive bookkeeping. | PUBLIC |
| `extract_items` | function | `def extract_items(*, files: Any=None, plan_items: Any=None, spec_sections: Any=None) -> list[GoalItem]` | Build the goal checklist from the best available source. | PUBLIC |
| `build_continue_message` | function | `def build_continue_message(goal: ActiveGoal) -> str` | The nudge pushed when the model tries to stop with items outstanding (also tells it how to register an already-done item). | PUBLIC |
| `build_complete_message` | function | `def build_complete_message(goal: ActiveGoal) -> str` | The note left in context when every item is done (goal closed, drive paused, mode kept). | PUBLIC |
| `build_incomplete_message` | function | `def build_incomplete_message(goal: ActiveGoal) -> str` | The finish error when the drive stalled with items outstanding. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_MAX_ARTIFACT_BYTES`, `_RE_CHECKBOX`, `_RE_HEADING`, `_RE_NUMBERED`, `_RE_BULLET`, `_configured_turn_limit`, `_STRUCTURAL_HEADINGS`, `_read_artifact_lines`, `_dedupe`, `_from_plan_items`, `_from_checkboxes`, `_from_sections`, `_from_headings`, `_from_numbered`, `_pending_preview`

## Module constants

| Name | Value |
|---|---|
| `GOAL_META_KEY` | `'active_goal'` |
| `PENDING` | `'pending'` |
| `ACTIVE` | `'active'` |
| `DONE` | `'done'` |
| `MAX_ITEMS` | `40` |
| `_MAX_ARTIFACT_BYTES` | `400000` |
| `_RE_CHECKBOX` | `re.compile('^\\s*(?:[-*+]\|\\d+[.)])\\s*\\[([ xX~\\-])\\]\\s*(.+?)\\s*$')` |
| `_RE_HEADING` | `re.compile('^#{2,4}\\s+(.+?)\\s*$')` |
| `_RE_NUMBERED` | `re.compile('^\\s*\\d+[.)]\\s+(.+?)\\s*$')` |
| `_RE_BULLET` | `re.compile('^\\s*[-*+]\\s+(.+?)\\s*$')` |
| `_STRUCTURAL_HEADINGS` | `frozenset({'overview', 'summary', 'feedback', 'status', 'checklist', 'notes', 'appendix', 'reference', 'references', 're…` |

## Classes

### `GoalItem`

Visibility: **PUBLIC** · One deliverable of the standing goal.

| Field | Type | Default |
|---|---|---|
| `id` | `str` | `` |
| `text` | `str` | `` |
| `status` | `str` | `PENDING` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `done` | `@property def done() -> bool` |  | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(raw: Any) -> GoalItem \| None` |  | PUBLIC |

### `ActiveGoal`

Visibility: **PUBLIC** · The session's approved objective, plus the drive bookkeeping.

| Field | Type | Default |
|---|---|---|
| `kind` | `str` | `` |
| `title` | `str` | `''` |
| `items` | `list[GoalItem]` | `field(default_factory=list)` |
| `files` | `list[str]` | `field(default_factory=list)` |
| `approved` | `bool` | `True` |
| `started_at` | `float` | `field(default_factory=time.time)` |
| `updated_at` | `float` | `field(default_factory=time.time)` |
| `nudges` | `int` | `0` |
| `progress_mark` | `int` | `0` |
| `pushes_total` | `int` | `0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `total` | `@property def total() -> int` |  | PUBLIC |
| `done_count` | `def done_count() -> int` |  | PUBLIC |
| `pending_items` | `def pending_items() -> list[GoalItem]` |  | PUBLIC |
| `next_pending` | `def next_pending() -> GoalItem \| None` |  | PUBLIC |
| `is_complete` | `def is_complete() -> bool` |  | PUBLIC |
| `drives` | `@property def drives() -> bool` | True when this goal is a live stop condition (approved + items). | PUBLIC |
| `sync_items` | `def sync_items(raw_items: Any) -> bool` | Merge a live plan-items list into the goal's checklist. | PUBLIC |
| `nudge_budget` | `@property def nudge_budget() -> int` | Pushes allowed before a no-progress run counts as stalled. | PUBLIC |
| `note_push` | `def note_push() -> bool` | Record one push; ``False`` once the drive may no longer continue. | PUBLIC |
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `from_dict` | `@classmethod def from_dict(raw: Any) -> ActiveGoal \| None` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `normalize_status` | `def normalize_status(value: Any) -> str` | Map any status spelling onto ``pending`` / ``active`` / ``done``. | PUBLIC |
| `normalize_text` | `def normalize_text(value: Any) -> str` | Fold whitespace/punctuation so two spellings of one item compare equal. | PUBLIC |
| `extract_items` | `def extract_items(*, files: Any=None, plan_items: Any=None, spec_sections: Any=None) -> list[GoalItem]` | Build the goal checklist from the best available source. | PUBLIC |
| `build_continue_message` | `def build_continue_message(goal: ActiveGoal) -> str` | The nudge pushed when the model tries to stop with items outstanding (also tells it how to register an already-done item). | PUBLIC |
| `build_complete_message` | `def build_complete_message(goal: ActiveGoal) -> str` | The note left in context when every item is done (goal closed, drive paused, mode kept). | PUBLIC |
| `build_incomplete_message` | `def build_incomplete_message(goal: ActiveGoal) -> str` | The finish error when the drive stalled with items outstanding. | PUBLIC |

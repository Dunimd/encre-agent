# `harness/encre/modes/spec/engine.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `encre.modes.spec` |
| Size | 238 lines |
| Tag | — |
| `__all__` | — |
| Source | [engine.py](../../../../harness/encre/modes/spec/engine.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SpecStatus` | class | `class SpecStatus` | Lifecycle state of a specification package. | PUBLIC |
| `SpecFile` | class | `class SpecFile` | One file in the spec package. | PUBLIC |
| `SpecPackage` | class | `class SpecPackage` | A five-file specification package awaiting approval. | PUBLIC |
| `EncreSpecEngine` | class | `class EncreSpecEngine` | Generate, store, review, and approve a five-file spec package. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_loader`, `_DEFAULT_SPEC_PROMPT`, `_KEBAB_RE`, `_kebab`

## Module constants

| Name | Value |
|---|---|
| `_DEFAULT_SPEC_PROMPT` | `_loader.load('spec_generator', category='spec')` |
| `_KEBAB_RE` | `re.compile('[^a-z0-9]+')` |

## Classes

### `SpecStatus` (str, Enum)

Visibility: **PUBLIC** · Lifecycle state of a specification package.

### `SpecFile`

Visibility: **PUBLIC** · One file in the spec package.

| Field | Type | Default |
|---|---|---|
| `rel_path` | `str` | `` |
| `content` | `str` | `` |

### `SpecPackage`

Visibility: **PUBLIC** · A five-file specification package awaiting approval.

| Field | Type | Default |
|---|---|---|
| `title` | `str` | `` |
| `slug` | `str` | `` |
| `dir_name` | `str` | `` |
| `files` | `list[SpecFile]` | `field(default_factory=list)` |
| `status` | `SpecStatus` | `SpecStatus.DRAFT` |
| `feedback` | `str` | `''` |
| `root` | `str` | `''` |
| `metadata` | `dict[str, Any]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` |  | PUBLIC |
| `file` | `def file(rel_path: str) -> SpecFile \| None` |  | PUBLIC |
| `tasks_markdown` | `def tasks_markdown() -> str` |  | PUBLIC |
| `to_plan_items` | `def to_plan_items() -> list[dict[str, Any]]` | Extract checklist items from tasks.md for the standing goal. | PUBLIC |
| `missing_files` | `def missing_files() -> list[str]` |  | PUBLIC |

### `EncreSpecEngine`

Visibility: **PUBLIC** · Generate, store, review, and approve a five-file spec package.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(spec_prompt: str \| None=None) -> None` |  | PUBLIC |
| `current_spec` | `@property def current_spec() -> SpecPackage \| None` |  | PUBLIC |
| `build_spec_prompt` | `def build_spec_prompt(context: str) -> str` |  | PUBLIC |
| `begin` | `def begin(summary: str, root: str='') -> SpecPackage` | Start a new package from a one-line summary of the goal. | PUBLIC |
| `set_file` | `def set_file(rel_path: str, content: str) -> SpecPackage \| None` | Attach/overwrite one file in the current package. | PUBLIC |
| `parse_package` | `def parse_package(title: str, llm_output: str) -> SpecPackage` | Parse a single LLM response into a package using fenced file markers. | PUBLIC |
| `write_to_disk` | `def write_to_disk(root: str) -> str \| None` | Materialize the current package under *root* and return its path. | PUBLIC |
| `submit_for_review` | `def submit_for_review() -> SpecPackage \| None` |  | PUBLIC |
| `approve` | `def approve() -> SpecPackage \| None` |  | PUBLIC |
| `reject` | `def reject(feedback: str) -> SpecPackage \| None` |  | PUBLIC |
| `reset` | `def reset() -> None` |  | PUBLIC |


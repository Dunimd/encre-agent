# `harness/encre/prompts/tester.py`

**Purpose** — Prompt testing and validation framework.

| Field | Value |
|---|---|
| Package | `harness.encre.prompts` |
| Size | 685 lines |
| Tag | — |
| `__all__` | — |
| Source | [tester.py](../../../harness/encre/prompts/tester.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PromptVersion` | class | `class PromptVersion` | A versioned snapshot of a prompt template. | PUBLIC |
| `PromptTestCase` | class | `class PromptTestCase` | A single prompt test case with expected behavior. | PUBLIC |
| `TestResults` | class | `class TestResults` | Aggregated test results. | PUBLIC |
| `PromptTestSuite` | class | `class PromptTestSuite` | A suite of prompt validation tests. | PUBLIC |
| `run_builtin_tests` | function | `def run_builtin_tests() -> TestResults` | Run all built-in prompt validation tests. | PUBLIC |
| `main` | function | `def main() -> int` | CLI entry point: run all prompt validation tests and exit with a status code. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_suite`, `_test_identity_principles`, `_test_tool_usage_table`, `_test_tool_usage_reasoning`, `_test_output_format_diff`, `_test_safety_data`, `_test_safety_risk`, `_test_identity_collaborator`, `_test_identity_injection`, `_test_output_format_user_facing`, `_test_output_format_pyramid`, `_test_coding_minimalism`, `_test_coding_comments`, `_VALID_INTENTS`, `_test_all_files_loadable`, `_test_template_variables`, `_test_cache_boundary`, `_test_priority_invariants`, `_test_conditions_valid`, `_test_domain_gate_placement`, `_test_register_activation`, `_test_skills_output`, `_test_frontmatter_version`

## Module constants

| Name | Value |
|---|---|
| `_VALID_INTENTS` | `frozenset({'general', 'coding', 'research', 'data', 'conversation'})` |

## Classes

### `PromptVersion`

Visibility: **PUBLIC** · A versioned snapshot of a prompt template.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `content` | `str` | `` |
| `version` | `str` | `` |
| `hash` | `str` | `` |
| `created_at` | `float` | `0.0` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `compute_hash` | `@staticmethod def compute_hash(content: str) -> str` |  | PUBLIC |
| `snapshot` | `@staticmethod def snapshot(loader: PromptLoader, name: str, version: str) -> PromptVersion` | Capture a versioned snapshot of a loaded prompt template. | PUBLIC |

### `PromptTestCase`

Visibility: **PUBLIC** · A single prompt test case with expected behavior.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `fn` | `Callable[[PromptLoader], bool]` | `` |
| `description` | `str` | `''` |

### `TestResults`

Visibility: **PUBLIC** · Aggregated test results.

| Field | Type | Default |
|---|---|---|
| `passed` | `list[str]` | `field(default_factory=list)` |
| `failed` | `list[tuple[str, str]]` | `field(default_factory=list)` |
| `errors` | `list[tuple[str, str]]` | `field(default_factory=list)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `total` | `@property def total() -> int` |  | PUBLIC |
| `success` | `@property def success() -> bool` |  | PUBLIC |

### `PromptTestSuite`

Visibility: **PUBLIC** · A suite of prompt validation tests.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `register` | `def register(name: str, description: str='') -> Callable[[Callable[[PromptLoader], bool]], Callable[[PromptLoader], bool]]` | Decorator to register a test case. | PUBLIC |
| `register_case` | `def register_case(case: PromptTestCase) -> None` |  | PUBLIC |
| `run_all` | `def run_all(loader: PromptLoader \| None=None) -> TestResults` | Run all registered test cases and return aggregated results. | PUBLIC |
| `list_cases` | `def list_cases() -> list[PromptTestCase]` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `run_builtin_tests` | `def run_builtin_tests() -> TestResults` | Run all built-in prompt validation tests. | PUBLIC |
| `main` | `def main() -> int` | CLI entry point: run all prompt validation tests and exit with a status code. | PUBLIC |

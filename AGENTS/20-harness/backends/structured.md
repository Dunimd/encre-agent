# `harness/encre/backends/structured.py`

**Purpose** — Structured-output schema normalization, native payload mapping and validation.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 282 lines |
| Tag | — |
| `__all__` | StructuredOutputValidationError, build_response_format, canonical_json, extract_json_candidate, normalize_output_schema, schema_name, schema_system_instruction, validate_structured_text |
| Source | [structured.py](../../../harness/encre/backends/structured.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `StructuredOutputValidationError` | class | `class StructuredOutputValidationError` | Raised internally when extracted JSON fails schema validation. | PUBLIC |
| `normalize_output_schema` | function | `def normalize_output_schema(schema: dict \| type \| Any) -> dict[str, Any]` | Convert ``output_schema`` input to a checked JSON Schema dict. | PUBLIC |
| `schema_name` | function | `def schema_name(schema_input: dict \| type \| Any) -> str` |  | PUBLIC |
| `build_response_format` | function | `def build_response_format(schema_dict: dict[str, Any], *, name: str='structured_output', json_schema_supported: bool=True) -> dict[str, Any]` | OpenAI-shaped response_format payload for a JSON Schema. | PUBLIC |
| `google_response_schema` | function | `def google_response_schema(schema_dict: dict[str, Any]) -> dict[str, Any]` | Strip JSON Schema keys rejected by Gemini ``responseSchema``. | PUBLIC |
| `schema_system_instruction` | function | `def schema_system_instruction(schema_dict: dict[str, Any]) -> str` |  | PUBLIC |
| `extract_json_candidate` | function | `def extract_json_candidate(text: str) -> Any` | Extract a JSON object/array/scalar from a model answer. | PUBLIC |
| `canonical_json` | function | `def canonical_json(value: Any) -> str` |  | PUBLIC |
| `validate_structured_text` | function | `def validate_structured_text(text: str, schema_dict: dict[str, Any], *, schema_type: Any=None) -> tuple[Any, str, str]` | Parse + validate model text against ``schema_dict``. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_py_type_to_schema`, `_dataclass_to_schema`, `_validate_instance`

## Module constants

| Name | Value |
|---|---|
| `_PRIMITIVE_SCHEMAS` | `{str: {'type': 'string'}, int: {'type': 'integer'}, float: {'type': 'number'}, …` |

## Classes

### `StructuredOutputValidationError` (ValueError)

Visibility: **PUBLIC** · Raised internally when extracted JSON fails schema validation.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(errors_text: str) -> None` |  | INTERNAL |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `normalize_output_schema` | `def normalize_output_schema(schema: dict \| type \| Any) -> dict[str, Any]` | Convert ``output_schema`` input to a checked JSON Schema dict. | PUBLIC |
| `schema_name` | `def schema_name(schema_input: dict \| type \| Any) -> str` |  | PUBLIC |
| `build_response_format` | `def build_response_format(schema_dict: dict[str, Any], *, name: str='structured_output', json_schema_supported: bool=True) -> dict[str, Any]` | OpenAI-shaped response_format payload for a JSON Schema. | PUBLIC |
| `google_response_schema` | `def google_response_schema(schema_dict: dict[str, Any]) -> dict[str, Any]` | Strip JSON Schema keys rejected by Gemini ``responseSchema``. | PUBLIC |
| `schema_system_instruction` | `def schema_system_instruction(schema_dict: dict[str, Any]) -> str` |  | PUBLIC |
| `extract_json_candidate` | `def extract_json_candidate(text: str) -> Any` | Extract a JSON object/array/scalar from a model answer. | PUBLIC |
| `canonical_json` | `def canonical_json(value: Any) -> str` |  | PUBLIC |
| `validate_structured_text` | `def validate_structured_text(text: str, schema_dict: dict[str, Any], *, schema_type: Any=None) -> tuple[Any, str, str]` | Parse + validate model text against ``schema_dict``. | PUBLIC |

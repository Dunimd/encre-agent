#!/usr/bin/env python3
# -*- coding: utf-8 -*-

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

from __future__ import annotations

__doc__ = """Structured-output schema normalization, native payload mapping and validation.

Pure, synchronous, zero-loop-coupling helpers used by ``ModelGateway`` (per-call
native ``response_format`` / prompt constraint) and ``EncreLoop.run`` (final-answer
validation + at most one targeted corrective model call).

Supported schema inputs (``dict | type | TypeAdapter``):
* JSON Schema ``dict`` (validated with ``jsonschema``);
* Pydantic ``BaseModel`` subclasses (return validated model instances) and
  ``pydantic.TypeAdapter`` instances;
* Python ``dataclasses`` types, ``Enum`` subclasses and primitive/container types
  (``str``, ``int``, ``float``, ``bool``, ``list[T]``, ``dict[str, T]``).
"""


import copy
import dataclasses
import enum
import json
import re
from types import UnionType
from typing import Any, Union, get_args, get_origin

import jsonschema

__all__ = [
    "StructuredOutputValidationError",
    "build_response_format",
    "canonical_json",
    "extract_json_candidate",
    "normalize_output_schema",
    "schema_name",
    "schema_system_instruction",
    "validate_structured_text",
]

_PRIMITIVE_SCHEMAS: dict[type, dict[str, Any]] = {
    str: {"type": "string"},
    int: {"type": "integer"},
    float: {"type": "number"},
    bool: {"type": "boolean"},
    type(None): {"type": "null"},
    dict: {"type": "object"},
    list: {"type": "array"},
}


class StructuredOutputValidationError(ValueError):
    """Raised internally when extracted JSON fails schema validation."""

    def __init__(self, errors_text: str) -> None:
        self.errors_text = errors_text
        super().__init__(errors_text)


def _py_type_to_schema(tp: Any) -> dict[str, Any]:
    if tp in _PRIMITIVE_SCHEMAS:
        return dict(_PRIMITIVE_SCHEMAS[tp])
    origin = get_origin(tp)
    args = get_args(tp)
    if origin in (Union, UnionType):
        non_none = [a for a in args if a is not type(None)]
        variants = [_py_type_to_schema(a) for a in non_none]
        if len(non_none) == 1 and len(variants) == 1:
            variant = dict(variants[0])
            if variant.get("type") != "null":
                if "type" in variant:
                    t = variant["type"]
                    variant["type"] = [t, "null"] if isinstance(t, str) else [*t, "null"]
                else:
                    return {"anyOf": [variants[0], {"type": "null"}]}
            return variant
        return {"anyOf": [*variants, {"type": "null"}] if len(non_none) != len(args) else variants}
    if origin is list:
        return {"type": "array", "items": _py_type_to_schema(args[0]) if args else {}}
    if origin is dict:
        return {
            "type": "object",
            "additionalProperties": _py_type_to_schema(args[1]) if len(args) == 2 else {},
        }
    if isinstance(tp, type) and issubclass(tp, enum.Enum):
        values = [m.value for m in tp]
        return {"enum": values}
    if dataclasses.is_dataclass(tp) and isinstance(tp, type):
        return _dataclass_to_schema(tp)
    return {}


def _dataclass_to_schema(cls: type) -> dict[str, Any]:
    props: dict[str, Any] = {}
    required: list[str] = []
    for f in dataclasses.fields(cls):
        props[f.name] = _py_type_to_schema(f.type)
        has_default = (
            f.default is not dataclasses.MISSING
            or f.default_factory is not dataclasses.MISSING
        )
        if not has_default:
            required.append(f.name)
    out: dict[str, Any] = {"type": "object", "properties": props}
    if required:
        out["required"] = required
    return out


def normalize_output_schema(schema: dict | type | Any) -> dict[str, Any]:
    """Convert ``output_schema`` input to a checked JSON Schema dict."""
    if isinstance(schema, dict):
        out = copy.deepcopy(schema)
    elif hasattr(schema, "model_json_schema") and isinstance(schema, type):
        out = schema.model_json_schema()
    elif type(schema).__name__ == "TypeAdapter" and hasattr(schema, "json_schema"):
        out = schema.json_schema()
    else:
        out = _py_type_to_schema(schema)
    try:
        cls = jsonschema.validators.validator_for(out)
        cls.check_schema(out)
    except Exception as exc:
        raise ValueError(f"Invalid JSON Schema for output_schema: {exc}") from exc
    return out


def schema_name(schema_input: dict | type | Any) -> str:
    raw = (
        schema_input
        if isinstance(schema_input, str)
        else getattr(schema_input, "__name__", None)
        or (schema_input.get("title") if isinstance(schema_input, dict) else None)
        or "structured_output"
    )
    cleaned = re.sub(r"[^a-zA-Z0-9_-]", "_", str(raw)).strip("_")
    return (cleaned or "structured_output")[:64]


def build_response_format(
    schema_dict: dict[str, Any],
    *,
    name: str = "structured_output",
    json_schema_supported: bool = True,
) -> dict[str, Any]:
    """OpenAI-shaped response_format payload for a JSON Schema."""
    if not json_schema_supported:
        return {"type": "json_object"}
    return {
        "type": "json_schema",
        "json_schema": {
            "name": name,
            "schema": copy.deepcopy(schema_dict),
        },
    }


def google_response_schema(schema_dict: dict[str, Any]) -> dict[str, Any]:
    """Strip JSON Schema keys rejected by Gemini ``responseSchema``."""

    def _clean(node: Any) -> Any:
        if isinstance(node, dict):
            return {
                k: _clean(v)
                for k, v in node.items()
                if k not in ("$schema", "additionalProperties", "$defs", "default", "title")
            }
        if isinstance(node, list):
            return [_clean(v) for v in node]
        return node

    return _clean(schema_dict)


def schema_system_instruction(schema_dict: dict[str, Any]) -> str:
    compact = json.dumps(schema_dict, ensure_ascii=False, separators=(",", ":"))
    return (
        "You must respond with ONLY a single valid JSON value conforming to the "
        "following JSON Schema. Do not wrap it in markdown code fences, do not "
        "add prose before or after it, and satisfy every required field and type:\n"
        f"{compact}"
    )


def extract_json_candidate(text: str) -> Any:
    """Extract a JSON object/array/scalar from a model answer.

    Handles pure JSON, ```` ```json ... ``` ```` markdown fences and prose-wrapped
    JSON via ``JSONDecoder.raw_decode`` scanning (nesting-safe, unlike greedy
    regex extraction).  Raises ``ValueError`` when no valid JSON exists.
    """
    raw = (text or "").strip()
    if not raw:
        raise ValueError("empty response contains no JSON value")
    fence_match = re.fullmatch(r"```(?:json|JSON)?\s*\n?(.*?)\n?```", raw, re.DOTALL)
    if fence_match:
        raw = fence_match.group(1).strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        decoder = json.JSONDecoder()
        for idx, ch in enumerate(raw):
            if ch not in "{[":
                continue
            try:
                obj, _end = decoder.raw_decode(raw, idx)
                return obj
            except json.JSONDecodeError:
                continue
        raise ValueError("no parseable JSON value found in model response") from None


def canonical_json(value: Any) -> str:
    if hasattr(value, "model_dump"):
        value = value.model_dump()
    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
        value = dataclasses.asdict(value)
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _validate_instance(
    instance: Any,
    schema_dict: dict[str, Any],
    schema_type: Any,
) -> Any:
    cls = jsonschema.validators.validator_for(schema_dict)
    validator = cls(schema_dict)
    errors = sorted(validator.iter_errors(instance), key=lambda e: list(e.path))
    if errors:
        lines = []
        for err in errors[:8]:
            path = ".".join(str(p) for p in err.absolute_path) or "<root>"
            lines.append(f"- {path}: {err.message}")
        raise StructuredOutputValidationError("\n".join(lines)[:1500])

    if isinstance(schema_type, type) and hasattr(schema_type, "model_validate"):
        try:
            return schema_type.model_validate(instance)
        except Exception as exc:
            raise StructuredOutputValidationError(str(exc)[:1500]) from exc
    return instance


def validate_structured_text(
    text: str,
    schema_dict: dict[str, Any],
    *,
    schema_type: Any = None,
) -> tuple[Any, str, str]:
    """Parse + validate model text against ``schema_dict``.

    Returns ``(value, error_text, canonical_json_text)``.  ``error_text`` is
    empty on success and carries concrete validation messages on failure.
    """
    try:
        instance = extract_json_candidate(text)
    except ValueError as exc:
        return None, str(exc), ""
    try:
        value = _validate_instance(instance, schema_dict, schema_type)
    except StructuredOutputValidationError as exc:
        return None, exc.errors_text, ""
    return value, "", canonical_json(value)

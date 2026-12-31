# `harness/encre/backends/adaptive.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 799 lines |
| Tag | — |
| `__all__` | CapabilityPlan, apply_to_messages, apply_to_tools, compute_plan, tool_intent_fallback |
| Source | [adaptive.py](../../../harness/encre/backends/adaptive.py) |

## Vision override

`compute_plan` keeps `use_vision=True` when the active model config sets
`multimodal=True` or its per-model `capabilities["multimodal_input"]` is
`"supported"`, and the effective probe state is not `"unsupported"` (a
`capabilities["multimodal_input"]` verdict takes precedence over the legacy
`multimodal_support` field), even if the static `ModelInfo` says otherwise.
Relays and self-hosted aliases routinely serve vision models under unknown
names, so the model's own declared capability plus the live probe are
authoritative; only a definitive probe negative strips image parts. The
backend `supports_vision_input()` flag is a secondary AND constraint, but every
in-tree backend now returns `True` there — the live probe decides, not a
per-class declaration.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `CapabilityPlan` | class | `class CapabilityPlan` | Four-axis degradation plan computed before a backend call. | EXPOSED |
| `compute_plan` | function | `def compute_plan(model_info: ModelInfo \| None, *, backend: Any=None, config: Any=None) -> CapabilityPlan` | Compute the pre-call degradation plan from the model capability matrix. | EXPOSED |
| `apply_to_tools` | function | `def apply_to_tools(tools: list[dict[str, Any]] \| None, plan: CapabilityPlan) -> list[dict[str, Any]] \| None` | Trim the tools schema according to the plan. | EXPOSED |
| `apply_to_messages` | function | `def apply_to_messages(messages: list[dict[str, Any]], plan: CapabilityPlan) -> list[dict[str, Any]]` | Strip image references from messages according to the plan. | EXPOSED |
| `tool_intent_fallback` | function | `def tool_intent_fallback(tool_payload: list[dict[str, Any]] \| None) -> str` | Compress the tool catalogue into a plain-text instruction for the system prompt. | EXPOSED |
| `expand_tool_images` | function | `def expand_tool_images(messages: list[dict[str, Any]] \| None) -> list[dict[str, Any]] \| None` | Project the ``images`` side-key on tool messages into image content parts. | PUBLIC |
| `relocate_tool_images` | function | `def relocate_tool_images(messages: list[dict[str, Any]] \| None, keep_in_place: bool=False) -> list[dict[str, Any]] \| None` | Re-home image parts inside tool messages per provider rules. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_IMAGE_OMITTED_TEXT`, `_TOOL_INTENT_HEADER`, `_call_backend_flag`, `_is_image_part`, `_describe_image_part`, `_describe_url`, `_tool_name_and_description`, `_first_sentence`

## Module constants

| Name | Value |
|---|---|
| `_IMAGE_OMITTED_TEXT` | `'[图片已省略：当前模型不支持图像输入]'` |
| `_TOOL_INTENT_HEADER` | `'[工具意图说明] 当前模型不支持原生工具调用。若需要调用下列工具，请用文本明确表达意图，格式为：<tool_call>{"name": "工具名", "arguments": { ... }}</tool_call>。'` |

## Classes

### `CapabilityPlan`

Visibility: **EXPOSED** · Four-axis degradation plan computed before a backend call.

| Field | Type | Default |
|---|---|---|
| `use_tools` | `bool` | `True` |
| `use_vision` | `bool` | `True` |
| `use_caching` | `bool` | `True` |
| `use_streaming` | `bool` | `True` |
| `reasons` | `dict[str, str]` | `field(default_factory=dict)` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `degraded` | `@property def degraded() -> bool` | Whether any dimension has been turned down. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `compute_plan` | `def compute_plan(model_info: ModelInfo \| None, *, backend: Any=None, config: Any=None) -> CapabilityPlan` | Compute the pre-call degradation plan from the model capability matrix. | EXPOSED |
| `apply_to_tools` | `def apply_to_tools(tools: list[dict[str, Any]] \| None, plan: CapabilityPlan) -> list[dict[str, Any]] \| None` | Trim the tools schema according to the plan. | EXPOSED |
| `apply_to_messages` | `def apply_to_messages(messages: list[dict[str, Any]], plan: CapabilityPlan) -> list[dict[str, Any]]` | Strip image references from messages according to the plan. | EXPOSED |
| `tool_intent_fallback` | `def tool_intent_fallback(tool_payload: list[dict[str, Any]] \| None) -> str` | Compress the tool catalogue into a plain-text instruction for the system prompt (bare default specs render as the tool name alone). | EXPOSED |
| `expand_tool_images` | `def expand_tool_images(messages: list[dict[str, Any]] \| None) -> list[dict[str, Any]] \| None` | Project the ``images`` side-key on tool messages into image content parts. | PUBLIC |
| `relocate_tool_images` | `def relocate_tool_images(messages: list[dict[str, Any]] \| None, keep_in_place: bool=False) -> list[dict[str, Any]] \| None` | Re-home image parts inside tool messages per provider rules. | PUBLIC |

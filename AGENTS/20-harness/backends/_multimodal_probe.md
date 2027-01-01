# `harness/encre/backends/_multimodal_probe.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 719 lines |
| Tag | — |
| `__all__` | — |
| Source | [_multimodal_probe.py](../../../harness/encre/backends/_multimodal_probe.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `probe_multimodal_support` | function | `async def probe_multimodal_support(backend: Any) -> str` | Probe whether a backend endpoint really accepts image input. | PUBLIC |
| `probe_backend_capabilities` | function | `async def probe_backend_capabilities(backend: Any, include_multimodal: bool=False, selected_nodes: Any=None) -> dict[str, str]` | Probe only the requested capability nodes (or all nodes when `selected_nodes` is `None`); an explicit selection bypasses declarative profile defaults so any selected node is tested live; an empty selection performs no capability requests; selecting `multimodal_input` also returns the derived per-kind verdicts for that model. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_probe_anthropic_protocol`, `_probe_google_protocol`, `_status_verdict`, `_probe_error_verdict`, `_node_supported`, `_capability_probe`, `_validate_chat`, `_record_multimodal`, `_multimodal_output_nodes`, `_probe_openai_nodes`, `_probe_anthropic_nodes`, `_probe_google_nodes`, `_consume_chat_with_data`, `_probe_common_protocol`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `probe_multimodal_support` | `async def probe_multimodal_support(backend: Any) -> str` | Probe whether a backend endpoint really accepts image input. | PUBLIC |
| `_probe_anthropic_protocol` | `async def _probe_anthropic_protocol(backend: Any) -> str` |  | INTERNAL |
| `_probe_google_protocol` | `async def _probe_google_protocol(backend: Any) -> str` | Probe Gemini multimodal input with a checkable 128x96 PNG inline_data part. | INTERNAL |
| `_status_verdict` | `def _status_verdict(status: int, body: str='') -> str` | Map an HTTP status (plus error body) from a probe to a verdict. | INTERNAL |
| `_probe_error_verdict` | `def _probe_error_verdict(exc: BaseException) -> str` | Classify a probe failure as ``"unsupported"`` or ``"unknown"``. | INTERNAL |
| `_node_supported` | `async def _node_supported(coro: Any) -> str` | Await a probe request and return the node verdict. | INTERNAL |
| `_capability_probe` | `def _capability_probe(backend: Any)` | Return a predicate that reads an optional backend capability flag. | INTERNAL |
| `_validate_chat` | `async def _validate_chat(backend: Any, max_tokens: int) -> None` | Fire the minimal connectivity chat used by model validation. | INTERNAL |
| `probe_backend_capabilities` | `async def probe_backend_capabilities(backend: Any, include_multimodal: bool=False, selected_nodes: Any=None) -> dict[str, str]` | Probe only the requested capability nodes (or all nodes when `selected_nodes` is `None`); an explicit selection bypasses declarative profile defaults so any selected node is tested live; an empty selection performs no capability requests. | PUBLIC |
| `_record_multimodal` | `async def _record_multimodal(out: dict[str, str], backend: Any) -> None` | Record the per-kind multimodal verdicts for one backend. | INTERNAL |
| `_probe_openai_nodes` | `async def _probe_openai_nodes(backend: Any, include_multimodal: bool, selected_nodes: set[str] \| None=None) -> dict[str, str]` | Probe OpenAI/OpenAI-compatible selected nodes, using public media/decision methods and endpoint checks (including video list and audio transcription/TTS). | INTERNAL |
| `_probe_anthropic_nodes` | `async def _probe_anthropic_nodes(backend: Any, include_multimodal: bool, selected_nodes: set[str] \| None=None) -> dict[str, str]` | Probe only Claude's official Messages / Models / Files / Batches nodes (no speculative OpenAI media endpoints). | INTERNAL |
| `_probe_google_nodes` | `async def _probe_google_nodes(backend: Any, include_multimodal: bool, selected_nodes: set[str] \| None=None) -> dict[str, str]` | Probe Gemini selected nodes via real backend methods: chat, models, embeddings (`gemini-embedding-2` / `gemini-embedding-001`), files, batches, interactions-backed image/TTS/video and tunedModels. | INTERNAL |
| `_consume_chat_with_data` | `async def _consume_chat_with_data(backend: Any, messages: list[dict[str, Any]], max_tokens: int=32) -> tuple[bool, str]` | Run ``backend.chat(...)`` and return ``(ok, assistant_text)``. | INTERNAL |
| `_probe_common_protocol` | `async def _probe_common_protocol(backend: Any) -> str` | Fallback multimodal probe through the backend's own ``chat`` surface. | INTERNAL |

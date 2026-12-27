# `harness/encre/backends/provider_bedrock.py`

**Purpose** — AWS Bedrock Converse API backend. Uses `boto3` for authentication and
the Converse / ConverseStream API. The chat model is supplied by the caller
(no built-in model).

| Field | Value |
|---|---|
| Package | `encre` |
| `__all__` | — |
| Source | [provider_bedrock.py](../../../harness/encre/backends/provider_bedrock.py) |

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `BedrockBackend` | class | `class BedrockBackend(_BedrockBackend_Part1, _BedrockBackend_Part2, BaseBackend)` | Bedrock Converse API access. | PUBLIC |

Key members: `chat` and `create_embeddings` (from `_bedrock_part2.py`), `context_window_size` and `generate_image` (from `_bedrock_part1.py`).

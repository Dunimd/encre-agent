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
| `BedrockBackend` | class | `class BedrockBackend(_BedrockTransportMixin, _BedrockChatMixin, BaseBackend)` | Bedrock Converse API access. | PUBLIC |

Key members: `chat` and `create_embeddings` (from `_bedrock_chat.py`), `context_window_size` and `generate_image` (from `_bedrock_transport.py`).

## Native compaction

AWS Bedrock's Claude server-side compaction beta (`compact-2026-09-04`) exists only on the `InvokeModel` Messages API, not on the Converse API this backend uses (AWS docs explicitly state it is not supported by Converse). `BedrockBackend` keeps `supports_native_compaction() == False` and compacts through the canonical local summariser; no parallel InvokeModel call path is introduced.

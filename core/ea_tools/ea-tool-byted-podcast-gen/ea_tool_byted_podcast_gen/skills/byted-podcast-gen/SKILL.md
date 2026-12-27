---
name: byted-podcast-gen
description: Synthesize a topic, web page or long text into podcast audio with the Volcengine Doubao PodcastTTS WebSocket API and return the local audio file (plus the hosted audio URL when the server provides one).
---

# Byted Podcast Gen

Turns a topic sentence, a web-page/file URL, or long text into podcast audio through the Volcengine Doubao PodcastTTS WebSocket protocol (`wss://openspeech.bytedance.com/api/v3/sami/podcasttts`, resource id `volc.service_type.10050`). The bundled `scripts/podcast.py` drives the full connection/session handshake and prints one JSON object on stdout.

## When to Use

1. The user asks to `generate podcast` or `podcast synthesis`.
2. The user needs podcast audio for a topic.
3. The user needs podcast audio from a web page or a downloadable file (pdf / word / txt).
4. The user needs podcast audio from uploaded file content or a long text.

## Prerequisites

- Run the script from this skill's directory (the folder that holds this `SKILL.md`, i.e. `.../skills/byted-podcast-gen`): `python scripts/podcast.py ...`.
- Python dependency: `websockets>=12.0` (declared by the `ea-tool-byted-podcast-gen` package). Verify with `python -c "import websockets"`; manual fallback: `python -m pip install -r requirements.txt`.
- Auth: set `MODEL_SPEECH_API_KEY` (Volcengine speech API key). When only `ARK_SKILL_API_KEY` + `ARK_SKILL_API_BASE` are configured, `scripts/api_key.py` lists (or creates) a speech key through the Ark control plane and caches it as `MODEL_SPEECH_API_KEY` (also in this script directory's `.env` when `python-dotenv` is installed). If neither yields a key, ask the user for it.
- Never fabricate audio paths, URLs or transcript text when the script fails.

## Mandatory Rules

- Use only this skill's script to generate podcasts.
- **Topic mode**: `--action 4 --prompt_text "<topic>"` (topic normally ≤ 20 characters).
- **Web page / file URL mode**: `--action 0 --input_url "<url>"`.
- **Long text / uploaded file mode**: `--action 0 --text "<content>"` (normally > 200 characters).
- **Dialogue JSON mode**: `--action 3 --nlp_texts <inline JSON or JSON file path>`.

## Script Parameters

| Parameter | Required | Description |
|---|---|---|
| `--action` | no | `0` raw text/URL, `3` dialogue JSON, `4` prompt; default `4`. |
| `--text` | for `action=0` | Raw long text input (alternative to `--input_url`). |
| `--input_url` | for `action=0` | URL of the source text or downloadable file (pdf/word/txt). |
| `--nlp_texts` | for `action=3` | Dialogue JSON (inline or file path). |
| `--prompt_text` | for `action=4` | Topic prompt. |
| `--encoding` | no | Audio format: `mp3` (default), `wav`, `ogg_opus`. |
| `--input_id` | no | Unique input identifier (default `podcast_input`). |
| `--speaker_info` | no | Speaker JSON (default `{"random_order":false}`). |
| `--use_head_music` | no | Add head music. |
| `--use_tail_music` | no | Add tail music. |
| `--aigc_watermark` | no | Add AIGC watermark. |
| `--only_nlp_text` | no | Return only the dialogue text, no audio. |
| `--output` | no | Final audio path (default `output/podcast_<task_id>.<ext>` next to the output dir). |

## Output

One JSON object on stdout (exit code `0` on success, `1` on error):

- `status`: `"success"` or `"error"`.
- `task_id`: session id of the generation task.
- `encoding`: requested audio format.
- `audio_path`: local audio file written by the script.
- `texts`: JSON string listing `{text, speaker}` for every spoken round.
- `audio_url`: hosted download link from the server (expires; return it to the user verbatim, never truncate).
- `error`: message when `status` is `"error"`.

Return `audio_url` when it is present and reachable; otherwise return only the local `audio_path`.

## Error Handling

- `Missing MODEL_SPEECH_API_KEY`: resolve the credential as described in Prerequisites; if the user must supply it, ask, then set the env var and retry once.
- Server `MsgType.Error`: report the message and check account permissions, resource id, and input content.
- Error mentioning `quota`: the account limit is exhausted; the user must upgrade the Volcengine Doubao voice podcast service.
- `ModuleNotFoundError: websockets`: install the dependency as described in Prerequisites.

## Examples

```shell
# Topic -> podcast
python scripts/podcast.py --prompt_text "豆包语音合成服务" --action 4

# Web page -> podcast
python scripts/podcast.py --input_url "https://www.volcengine.com/docs/6561/1668014" --action 0

# Long text -> podcast
python scripts/podcast.py --text "欢迎收听本期节目，我们聊聊人工智能的关键拐点……" --action 0
```

## Reference

- [Doubao Podcast - Product Introduction](https://www.volcengine.com/docs/6561/1668014?lang=zh)

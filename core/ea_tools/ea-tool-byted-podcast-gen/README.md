# Byted Podcast Gen

Synthesizes summaries of topics or web-page content into podcast audio using the Volcengine Doubao voice podcast synthesis protocol.

## What it does

Turns a topic, a web page / downloadable file, a long text, or a dialogue JSON into a finished podcast audio clip. It follows the Doubao PodcastTTS WebSocket protocol: the bundled `scripts/podcast.py` accepts the input, runs the connection/session handshake, collects the audio rounds, and prints one JSON object with the local audio path, the segmented dialogue text, and the hosted audio URL when the server returns one.

Input modes:

- **Topic** — `--action 4 --prompt_text "<topic>"`.
- **Web page / file URL** — `--action 0 --input_url "<url>"` (pdf/word/txt).
- **Long text** — `--action 0 --text "<content>"`.
- **Dialogue JSON** — `--action 3 --nlp_texts <json or path>`.

## How to use

Trigger it when the user wants a podcast audio summary of a topic, web page or long text. Run the script from the skill directory (`skills/byted-podcast-gen`) and return the resulting audio: `audio_url` when present and reachable, plus the local `audio_path`.

## Configuration

- `MODEL_SPEECH_API_KEY` — Volcengine speech API key.
- `ARK_SKILL_API_KEY` + `ARK_SKILL_API_BASE` — optional fallback: `scripts/api_key.py` lists or creates a speech key through the Ark control plane and caches it into `MODEL_SPEECH_API_KEY` (and a skill-local `.env` when `python-dotenv` is installed).

## Requirements

Bundled with Encre Agent; requires the Volcengine Doubao voice-podcast credentials and the Python package `websockets>=12.0` (declared in `pyproject.toml`). Manual fallback: `python -m pip install -r requirements.txt` inside the skill directory.

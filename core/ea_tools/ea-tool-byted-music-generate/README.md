# Byted Music Generate

Generates music using the Volcengine Imagination API — vocal songs, instrumental BGM, and AI lyrics generation.

## What it does

A music-generation skill with three modes:

- **song** — vocal songs, driven either by a text prompt or by provided lyrics.
- **bgm** — instrumental background music / soundtracks, with optional song-structure segments.
- **lyrics** — AI-generated lyrics on their own.

It supports both a text-prompt path and a lyrics path, and handles the full generate → poll → retrieve result flow against the Volcengine Music Generation API.

## How to use

Trigger it when the user wants to create a song (with lyrics or a text prompt), needs background music / instrumental tracks / soundtracks, wants AI-generated lyrics, or mentions "write a song", "music generation", "BGM", "background music", or "lyrics".

## Configuration

Two authentication methods are supported (gateway takes priority):

- **API gateway** — `ARK_SKILL_API_BASE` + `ARK_SKILL_API_KEY`.
- **Direct AK/SK** — `VOLCENGINE_ACCESS_KEY` + `VOLCENGINE_SECRET_KEY`.

## Requirements

Bundled with Encre Agent. The script (`skills/byted-music-generate/scripts/music_generate.py`) runs on Python 3 with `requests` (`requirements.txt` in the skill directory); no external CLI is installed. Credentials come from the environment variables above.

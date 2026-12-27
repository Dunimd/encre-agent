# YouTube Transcript

Extracts transcripts from YouTube videos using `youtube-transcript-api`.

## What it does

A transcript-extraction skill that pulls the caption track for a YouTube video and returns it as text.

- **Input:** a URL (`youtube.com/watch?v=...` or `youtu.be/...`) or a bare video ID.
- **With or without timestamps** (default is with timestamps).
- Runs the bundled extraction script and returns the transcript.

## How to use

Trigger it on "get the transcript of this YouTube video". Pass the URL or video ID, choose whether timestamps are wanted, and run the script.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; `youtube-transcript-api` installed on demand.

---
name: bibigpt
description: "BibiGPT CLI (bibi): summarize videos, audio, podcasts and local media from YouTube, Bilibili, Xiaohongshu, Douyin, TikTok, podcasts and 30+ platforms; extract timestamped transcripts/subtitles, chapter summaries, JSON output and account quota through the terminal."
aliases:
  - bibi
  - bibi-cli
  - bibigpt-cli
  - video-summarizer
when_to_use: "Video or audio summarization tasks: summarize online or local videos, audio files or podcasts, get timestamped transcripts/subtitles, chapter-by-chapter summaries, or JSON results with the BibiGPT bibi CLI."
metadata:
  requires:
    bins:
      - bibi
  cliHelp: "bibi --help"
---

# BibiGPT (bibi CLI)

Every video/audio summarization task runs through the installed `bibi` CLI with the `terminal` tool; do not just print commands. Run `bibi --help` and `bibi summarize --help` for the authoritative flags of the installed version, and run `bibi commands` to list server-defined commands. Never fabricate CLI output.

## Summarize & Transcripts

Quote URLs containing `?` or `&` so the shell does not split them.

```shell
# Markdown summary to stdout (progress goes to stderr)
bibi summarize "<URL or local file>"

# Chapter-by-chapter summary with timestamps
bibi summarize "<URL or local file>" --chapter

# Transcript/subtitles only — no AI summary
bibi summarize "<URL or local file>" --subtitle

# Full JSON response for structured post-processing
bibi summarize "<URL or local file>" --json

# Async mode for long videos (>30 min)
bibi summarize "<URL or local file>" --async

# Combine transcript + JSON
bibi summarize "<URL or local file>" --subtitle --json
```

- `URL or local file`: YouTube, Bilibili, Xiaohongshu, Douyin, TikTok, podcasts (Apple Podcasts, Spotify, Xiaoyuzhou), and other platforms supported by BibiGPT; local audio/video files (e.g. `.mp4`, `.mp3`, `.m4a`) use the same command.
- Default output is Markdown on stdout; `--json` prints pretty-printed JSON on stdout.
- Pipe output as needed: `bibi summarize "<URL>" > summary.md`, or `bibi summarize "<URL>" --json | jq '.summary'`.
- When the user wants notes, an article rewrite, or batch processing, fetch `--chapter`/`--subtitle` and write the result to a workspace file; do not invent workflows or flags outside `bibi --help`.

## Account, Quota & Maintenance

```shell
bibi me                    # account, plan and remaining minutes
bibi version               # CLI/API version
bibi commands              # list all server-defined commands
bibi check-update          # check whether a newer CLI is available
bibi upgrade               # update the CLI (alias: bibi self-update)
```

- Run `bibi me` when the user asks how much quota remains or which plan is active.
- Only run `bibi upgrade` when the user asks to update or a command reports an outdated CLI; `bibi check-update` is a read-only check.

## Errors

- **401 / unauthorized**: the saved login expired — ask the user to sign in again from the BibiGPT plugin configuration (browser login or API token), then retry the command. Never print or echo a token.
- **402 / payment required**: quota exhausted or payment due — BibiGPT returns HTTP 402 / `Payment-Needed` with a `[HTTP/402 Payment Required]` marker on stderr instead of treating the call as broken. Tell the user to check quota in `bibi me` and upgrade or recharge at https://bibigpt.co/shop; the Agent Skill channel includes Plus 100/day and Pro 300/day, extra calls use API balance.
- **429 / rate limited**: wait and retry with backoff; do not loop tightly.
- **Missing daemon or binary errors**: report the CLI error plainly; the host readiness gate handles installation and sign-in, do not claim a summary succeeded without command output.

## Rules

- Do not invent video content, timestamps, or transcripts — only report what `bibi` returned.
- Prefer `--subtitle` when the user only wants the raw text, `--chapter` for long lectures/tutorials, and `--json` when downstream code or structured fields are needed.
- For local files, pass the exact path (quoted if it contains spaces); fail clearly if the path does not exist or is unreadable.
- Keep the final answer focused on the requested summary/transcript; include the source URL and timestamps when present.

# RedBook Skills (Xiaohongshu)

Publishes posts to Xiaohongshu (RED / Little Red Book) as a publishing assistant.

## What it does

A `post-to-xhs` skill that classifies the user's input and takes the right path, in this priority order:

1. **test-browser** — verify the automation browser works.
2. **retrieval/interaction** — `search-feeds`, `get-feed-detail`, `post-comment-to-feed`, `get-notification-mentions`, `content-data`.
3. **title + body + video** — publish a video post.
4. **title + body + image** — publish an image post.
5. **webpage URL** — extract content from a URL → draft → confirm.
6. **incomplete input** — fill in what's missing first, never publish directly.

It uses a dedicated Chrome instance (default headed, `--headless` for silent mode) and only publishes after the user explicitly confirms.

## How to use

Trigger it when the user wants to publish to Xiaohongshu. Classify the input, take the matching path, and always confirm before publishing.

## Configuration

None required beyond the browser automation setup.

## Requirements

Bundled with Encre Agent; requires the dedicated Chrome automation browser.

---
name: byted-las-video-edit
description: "Smart video editing: Use natural language to describe segments/people/events to keep, automatically extract clips from long videos (reference images can be used for person/object matching). Triggered when users want to find segments by description, extract highlights, or perform smart editing."
metadata:
  requires:
    bins:
      - las-cli
  cliHelp: "las-cli operators help las_video_edit"
  operatorId: "las_video_edit"
---

# Smart Video Editing (`las_video_edit`)

Find and extract video segments by natural-language description through Volcengine `las-cli` — keeping a person, speaker, or event, with optional reference images for person/object matching.

## Prerequisites

- **CLI**: `ea-tool-byted-las-video-edit` declares `las-cli` as a required binary and installs `@volcengine/las-cli@0.3.8` automatically on activation. Verify with `las-cli --version`; manual fallback: `npm i -g "@volcengine/las-cli@0.3.8"`. If `las-cli` is still missing, stop and report it.
- **Auth**: reuse existing credentials — check with `las-cli config show` (`las.apiKey`, `volcengine.region`). If unset, ask the user to configure `las-cli config` locally; never ask them to paste AccessKey/SecretKey into the chat.
- **Schema**: run `las-cli operators help las_video_edit` for the authoritative parameter list of the installed CLI.

## Rules

- File download must go through `las-cli tos download`.
- The output of `las-cli price` and `las-cli operators call` must be returned to the user in full — never simplify, summarize, or omit it.

## Workflow

1. **Upload input**: for a local video, run `las-cli tos upload ./input.mp4` and use the returned `tos://...` URL.
2. **Prepare params**: write `params.json` with `input_path`, `output_path`, and `query` (the natural-language description).
3. **Price estimate (requires user confirmation)**:
   ```shell
   las-cli price las_video_edit --params-file ./params.json --format markdown
   ```
   Return the full output, then wait for explicit user confirmation.
4. **Execute**:
   ```shell
   las-cli operators call las_video_edit \
     --params-file ./params.json \
     --format markdown \
     --out ./result.md
   ```
   Return the full output.
5. **Download** results with `las-cli tos download`.

## Troubleshooting

- Check task status: `las-cli task status <task_id> --operator las_video_edit`.
- Verify `input_path` is accessible and `las-cli config show` reports valid credentials and region.

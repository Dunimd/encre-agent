---
name: byted-las-asr-pro
description: "Enhanced speech recognition (ASR Pro): Transcribe audio/video to text, supporting enhanced analysis such as noise reduction and speaker diarization. Triggered when users want to transcribe recordings/videos, generate subtitles, distinguish speakers, or perform speech enhancement analysis."
metadata:
  requires:
    bins:
      - las-cli
  cliHelp: "las-cli operators help las_asr_pro"
  operatorId: "las_asr_pro"
---

# ASR Pro Speech Recognition (`las_asr_pro`)

High-quality speech recognition through Volcengine `las-cli`: noise reduction, VAD, punctuation, language identification, emotion recognition, and speaker diarization.

## Prerequisites

- **CLI**: `ea-tool-byted-las-asr-pro` declares `las-cli` as a required binary and installs `@volcengine/las-cli@0.3.8` automatically on activation. Verify with `las-cli --version`; manual fallback: `npm i -g "@volcengine/las-cli@0.3.8"`. If `las-cli` is still missing, stop and report it.
- **Auth**: reuse existing credentials — check with `las-cli config show` (`las.apiKey`, `volcengine.region`). If unset, ask the user to configure `las-cli config` locally; never ask them to paste AccessKey/SecretKey into the chat.
- **Schema**: run `las-cli operators help las_asr_pro` for the authoritative parameter list of the installed CLI.

## Rules

- File download must go through `las-cli tos download`.
- The output of `las-cli price` and `las-cli operators call` must be returned to the user in full — never simplify, summarize, or omit it.

## Workflow

1. **Upload input**: for a local audio file, run `las-cli tos upload ./input.wav` and use the returned `tos://...` URL.
2. **Prepare params**: write `params.json` with `input_path` and `output_path`.
3. **Price estimate (requires user confirmation)**:
   ```shell
   las-cli price las_asr_pro --params-file ./params.json --format markdown
   ```
   Return the full output, then wait for explicit user confirmation.
4. **Execute**:
   ```shell
   las-cli operators call las_asr_pro \
     --params-file ./params.json \
     --format markdown \
     --out ./result.md
   ```
   Return the full output.
5. **Download** results with `las-cli tos download`.

## Troubleshooting

- Check task status: `las-cli task status <task_id> --operator las_asr_pro`.
- Verify the input TOS object exists, the `output_path` directory is writable, and `las-cli config show` reports valid credentials and region.

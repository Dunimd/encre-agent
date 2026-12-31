# Platform API

Wraps the OpenAI-compatible Files, Batch, Fine-tuning, and Decisions APIs exposed by the configured backend.

## What it does

Four tools wrapping the platform APIs:

- **file_api** — `upload` / `list` / `retrieve` / `delete` / `download` against the Files API. Returns file IDs that other endpoints (batch, fine-tuning, assistants) accept. `purpose` defaults to `assistants`; use `batch` or `fine-tune` when staging for those APIs.
- **batch_api** — `create` / `retrieve` / `list` / `cancel` against the Batch API. `create` accepts a `requests` array of request objects; batches run large volumes of requests off-line at lower cost within a 24h window. Set `endpoint` to match the API version of your requests (`/v1/chat/completions` by default).
- **fine_tuning_api** — `create` / `retrieve` / `list` / `cancel` / `events` against the Fine-tuning API. `training_file` must be a `file_id` from `file_api` upload with `purpose='fine-tune'`; `model` must be a base model the backend allows fine-tuning.
- **decide** — answer predicate, choice, or score questions through the backend's Decisions API (OpenAI `/decisions` or System One `/systemone`, selected by the provider profile's decision dialect). Accepts `state`, `questions`, optional `model`, `images`, and `keep_alive`.

Each action returns an error if the backend does not implement the corresponding operation.

## How to use

Stage a JSONL or training file via `file_api upload` first, then create the batch or fine-tuning job with the returned `file_id`. Poll `retrieve`/`list` periodically — batches and fine-tuning jobs take minutes to hours.

## Configuration

None beyond the configured backend.

## Requirements

Bundled with Encre Agent; the backend must implement the Files / Batch / Fine-tuning / Decisions operations.
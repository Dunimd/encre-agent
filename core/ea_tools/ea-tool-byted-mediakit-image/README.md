# Byted MediaKit Image

Runs Volcengine AI MediaKit image tools via `mediakit-cli` — OCR, erase & inpaint, background removal, quality enhancement, and aesthetic scoring.

## What it does

Five cloud image capabilities exposed by `mediakit-cli image <tool> [flags]`:

- **OCR** — read text out of an image.
- **Erase & inpaint** — remove unwanted content (icons, text, regions).
- **Cutout** — remove the background, with optional contour (e.g. a white 10px contour) or crop to the subject.
- **Enhance / upscale** — restore and upscale quality.
- **Score** — rate how good an image looks (aesthetic/quality score).

Every tool in this domain is **synchronous and cloud only** — the final result comes back in the same call, so no `query-task` polling is needed. All five accept `callback_args` and `client_token` (≤ 64 chars, reused for retries of the same logical request).

## How to use

1. Confirm credentials with `mediakit-cli config show` (shared rules live in the `byted-mediakit-shared` skill).
2. Confirm the parameter surface for the installed version: `mediakit-cli image <tool> --schema`.
3. Call the tool directly (no polling) and parse the returned `image_url` / text payload.
4. For chained work, feed the returned URL into the next tool, or download it to disk with `terminal` before further local processing.
5. Report the output URL plus the fields that matter (format, width/height, size, scores).

## Configuration

Requires `mediakit-cli` installed and authenticated (see `byted-mediakit-shared`).

## Requirements

Bundled with Encre Agent; requires `mediakit-cli` and Volcengine credentials. Activation and the runtime CLI readiness gate declare `requires_bins = ["mediakit-cli"]` and install `@volcengine/mediakit-cli` automatically via `npm install -g` when `mediakit-cli` is missing.

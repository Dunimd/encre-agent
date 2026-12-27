# GPT Image 1.5

Generates and edits images with OpenAI's GPT Image 1.5 model.

## What it does

A CLI wrapper around GPT Image 1.5 supporting text-to-image and image editing (with an optional mask). It is the right tool when the user wants to generate, create, edit, modify, change, alter, or update images, or reference an existing image file to modify.

Quality mapping is built in: `none`→medium, `quick`/`fast`/`draft`→low, and `high quality`/`best`/`detailed`/`high-res`→high. Size and background options are exposed, and edits support both full-image edit and masked (region-specific) edits.

## How to use

Run the script by its absolute path (don't `cd` first). Pass the existing image directly with `--input-image` rather than reading the image file first. Provide an API key and let the script generate the output filename.

## Configuration

Requires an OpenAI API key (via the standard key configuration used by the skill).

## Requirements

Bundled with Encre Agent; requires an OpenAI account with image-generation credits.

# HyperFrames

The entry point for HyperFrames — rendering video from HTML, where a composition is an HTML file whose DOM declares timing with `data-*` attributes, whose animation runtime is seekable, and whose media playback is owned by the framework.

## What it does

The skill routes video work into the HyperFrames system. It starts from the existing project state, keeps the project's CLI current, adapts orthogonal inputs before routing, and routes fresh creation to the correct workflow. It resolves common ambiguities (a direct/resumed workflow route vs. a specific operation or edit) and loads only the domain skills a route needs. The full authoring contract lives in `/hyperframes-core`.

## How to use

Trigger it on any HyperFrames video task. Read the routing table and apply the first matching row, then follow the source adapters and load the required domain skills (`hyperframes-core`, `hyperframes-animation`, `hyperframes-creative`, `hyperframes-cli`, `hyperframes-registry`) for the route taken.

## Configuration

Requires a HyperFrames checkout (Node.js 22+, FFmpeg) and the `hyperframes` CLI.

## Requirements

Bundled with Encre Agent; a HyperFrames project with the CLI installed.

# General Video

The general video-production workflow for HyperFrames — applies cross-cutting source adapters, starts from project state, and interprets the run shape.

## What it does

A general-purpose video workflow. It applies cross-cutting source adapters (which do not change the workflow selected by `/hyperframes`), starts from the current project state, interprets the run shape, loads the required knowledge before each stage, and executes the composition.

- **Apply cross-cutting source adapters** — normalize input regardless of source.
- **Start from project state** — resume from the existing project rather than re-inventing it.
- **Interpret the run shape** — determine what kind of run this is.
- **Load required knowledge before each stage** — read the matching reference before authoring.
- **Execute the composition** — produce the video.

## How to use

Before relying on this workflow, run the companion flow check (a successful no-op means the skill is current). Surface an update failure instead of continuing from memory. Then follow the five steps for the specific video task.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; requires a HyperFrames project and the `/hyperframes` workflow.

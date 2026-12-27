# Systematic Literature Review

Produces a structured systematic literature review (SLR) across multiple academic papers on a research topic.

## What it does

Given a topic query, the skill searches arXiv, extracts structured metadata (research question, methodology, key findings, limitations) from each paper in parallel, synthesizes themes across the full set, and emits a final report with consistent citations.

The five-phase workflow:

1. **Plan** — define the scope and search strategy.
2. **Search arXiv** — run the topic query.
3. **Extract metadata in parallel** — pull structured metadata from each paper.
4. **Synthesize and format** — combine themes, output in APA, IEEE, or BibTeX.
5. **Save and present** — deliver the report with annotated bibliography and cross-paper comparisons.

## How to use

Trigger when the user wants a systematic literature review, survey, or synthesis across multiple papers on a topic — including annotated bibliographies and cross-paper comparisons. Do **not** use for a single paper: use `academic-paper-review` for reviewing one paper.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; requires arXiv access.

# Deep Research

Provides a systematic, multi-angle web-research methodology to replace single superficial searches. Use it for any question that needs online information.

## What it does

The skill runs a four-phase research methodology instead of one-off `web_search` calls:

1. **Broad exploration** — survey the main topic, identify key subtopics/themes/angles, and map the territory (perspectives, stakeholders).
2. **Deep dive** — targeted queries per dimension, multiple keyword phrasings, `web_fetch` important sources in full, and follow cited references.
3. **Diversity & validation** — seek facts/data, real examples/cases, expert opinions, trends, comparisons, and challenges/criticisms for a balanced view.
4. **Synthesis check** — confirm 3–5 angles were searched, full sources read, concrete data gathered, both pros and limitations explored, and information is current.

It also enforces cross-validation rules: a claim is credible only when confirmed by ≥3 independent sources (re-syndicated stories count as one), prefer primary over secondary sources, guard against single-source and confirmation bias, check the publication date before reading, and state confidence + backing sources for every key conclusion.

## How to use

Trigger it on "what is X", "explain X", "compare X and Y", "research X", or "investigate X" queries, and load it **before** any content-generation task (presentations, frontend design, articles/reports, videos). Always check the **Current Date** block in the system context before forming time-sensitive queries, and never generate content from general knowledge alone — a single search is never enough.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; uses the built-in `web_search` and `web_fetch` tools. If those tools are unavailable, the skill requires reporting the failure rather than fabricating results.
